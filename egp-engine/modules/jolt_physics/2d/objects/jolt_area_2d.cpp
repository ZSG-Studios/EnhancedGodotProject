/**************************************************************************/
/*  jolt_area_2d.cpp                                                      */
/**************************************************************************/
/*                         This file is part of:                          */
/*                             GODOT ENGINE                               */
/*                        https://godotengine.org                         */
/**************************************************************************/
/* Copyright (c) 2014-present Godot Engine contributors (see AUTHORS.md). */
/* Copyright (c) 2007-2014 Juan Linietsky, Ariel Manzur.                  */
/*                                                                        */
/* Permission is hereby granted, free of charge, to any person obtaining  */
/* a copy of this software and associated documentation files (the        */
/* "Software"), to deal in the Software without restriction, including    */
/* without limitation the rights to use, copy, modify, merge, publish,    */
/* distribute, sublicense, and/or sell copies of the Software, and to     */
/* permit persons to whom the Software is furnished to do so, subject to  */
/* the following conditions:                                              */
/*                                                                        */
/* The above copyright notice and this permission notice shall be         */
/* included in all copies or substantial portions of the Software.        */
/*                                                                        */
/* THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,        */
/* EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF     */
/* MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. */
/* IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY   */
/* CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT,   */
/* TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE      */
/* SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.                 */
/**************************************************************************/

#include "jolt_area_2d.h"

#include "../../spaces/jolt_broad_phase_layer.h"
#include "../misc/jolt_2d_conversions.h"
#include "../spaces/jolt_contact_listener_2d.h"
#include "../spaces/jolt_space_2d.h"
#include "jolt_body_2d.h"
#include "jolt_group_filter_2d.h"

// The area joins its space as a Jolt sensor (WP1). Overlaps arrive from the contact listener per shape pair, already
// sorted, in post_step; they are counted per Godot shape index pair and reported from call_queries, exits before
// enters, with Godot's monitor callback arguments (PLAN-B 5.4). Bodies inside the area keep it in their area list for
// the gravity and damping overrides (WP3 reads them through apply_override and compute_gravity).

namespace {

// Records one Jolt shape pair of an overlap and queues its enter event. The private overlap types come in as template
// arguments from JoltArea2D's own members.
template <typename TShapeIDPair, typename TShapeIndexPair, typename TOverlap>
void add_shape_pair(const JoltArea2D &p_area, const JoltSpace2D &p_space, TOverlap &p_overlap, const JPH::BodyID &p_body_id, const JPH::SubShapeID &p_other_shape_id, const JPH::SubShapeID &p_self_shape_id) {
	const JoltObject2D *other_object = p_space.try_get_object(p_body_id);
	ERR_FAIL_NULL(other_object);

	p_overlap.rid = other_object->get_rid();
	p_overlap.instance_id = other_object->get_instance_id();

	const TShapeIDPair shape_ids(p_other_shape_id, p_self_shape_id);

	auto shape_pair = p_overlap.shape_pairs.find(shape_ids);
	if (shape_pair == p_overlap.shape_pairs.end()) {
		int other_shape_index = 0;
		if (const JoltShapedObject2D *other_shaped = other_object->as_shaped()) {
			other_shape_index = other_shaped->find_shape_index(p_other_shape_id);
		}

		const int self_shape_index = p_area.find_shape_index(p_self_shape_id);

		shape_pair = p_overlap.shape_pairs.insert(shape_ids, TShapeIndexPair(other_shape_index, self_shape_index));
	}

	p_overlap.pending_added.push_back(shape_pair->value);
}

// Drops one Jolt shape pair of an overlap and queues its exit event. Returns false if the pair was not recorded.
template <typename TShapeIDPair, typename TOverlap>
bool remove_shape_pair(TOverlap &p_overlap, const JPH::SubShapeID &p_other_shape_id, const JPH::SubShapeID &p_self_shape_id) {
	auto shape_pair = p_overlap.shape_pairs.find(TShapeIDPair(p_other_shape_id, p_self_shape_id));
	if (shape_pair == p_overlap.shape_pairs.end()) {
		return false;
	}

	p_overlap.pending_removed.push_back(shape_pair->value);
	p_overlap.shape_pairs.remove(shape_pair);

	return true;
}

// StateRecorder inherits IsFailed from both StreamIn and StreamOut; a read checks the StreamIn side.
bool read_failed(JPH::StateRecorder &p_recorder) {
	return static_cast<JPH::StreamIn &>(p_recorder).IsFailed();
}

// Rollback stream helpers: Jolt ids and shape indices only (PLAN-B 6.9, WP6 rules).
void write_body_id(JPH::StateRecorder &p_recorder, const JPH::BodyID &p_body_id) {
	p_recorder.Write(p_body_id.GetIndexAndSequenceNumber());
}

bool read_body_id(JPH::StateRecorder &p_recorder, JPH::BodyID &r_body_id) {
	JPH::uint32 value = JPH::BodyID::cInvalidBodyID;
	p_recorder.Read(value);

	if (read_failed(p_recorder) || (value & JPH::BodyID::cBroadPhaseBit) != 0) {
		return false;
	}

	r_body_id = JPH::BodyID(value);
	return true;
}

void write_sub_shape_id(JPH::StateRecorder &p_recorder, const JPH::SubShapeID &p_sub_shape_id) {
	p_recorder.Write(p_sub_shape_id.GetValue());
}

bool read_sub_shape_id(JPH::StateRecorder &p_recorder, JPH::SubShapeID &r_sub_shape_id) {
	JPH::SubShapeID::Type value = 0;
	p_recorder.Read(value);

	if (read_failed(p_recorder)) {
		return false;
	}

	r_sub_shape_id.SetValue(value);
	return true;
}

void write_int(JPH::StateRecorder &p_recorder, int p_value) {
	const int32_t value = p_value;
	p_recorder.Write(value);
}

bool read_int(JPH::StateRecorder &p_recorder, int &r_value) {
	int32_t value = 0;
	p_recorder.Read(value);

	if (read_failed(p_recorder)) {
		return false;
	}

	r_value = value;
	return true;
}

} // namespace

JPH::BroadPhaseLayer JoltArea2D::_get_broad_phase_layer() const {
	return monitorable ? JoltBroadPhaseLayer::AREA_DETECTABLE : JoltBroadPhaseLayer::AREA_UNDETECTABLE;
}

JPH::ObjectLayer JoltArea2D::_get_object_layer() const {
	ERR_FAIL_NULL_V(space, 0);

	if (jolt_shape == nullptr || jolt_shape->GetType() == JPH::EShapeType::Empty) {
		// No point doing collision checks against a shapeless object.
		return space->map_to_object_layer(_get_broad_phase_layer(), 0, 0);
	}

	return space->map_to_object_layer(_get_broad_phase_layer(), collision_layer, collision_mask);
}

void JoltArea2D::_add_to_space() {
	jolt_shape = build_shapes(true);

	JPH::CollisionGroup::GroupID group_id = 0;
	JPH::CollisionGroup::SubGroupID sub_group_id = 0;
	JoltGroupFilter2D::encode_object(this, group_id, sub_group_id);

	jolt_settings->mUserData = reinterpret_cast<JPH::uint64>(this);
	jolt_settings->mObjectLayer = _get_object_layer();
	jolt_settings->mCollisionGroup = JPH::CollisionGroup(nullptr, group_id, sub_group_id);
	jolt_settings->mMotionType = _get_motion_type();
	jolt_settings->mIsSensor = true;
	jolt_settings->mCollideKinematicVsNonDynamic = true;
	jolt_settings->mUseManifoldReduction = false;
	jolt_settings->mOverrideMassProperties = JPH::EOverrideMassProperties::MassAndInertiaProvided;
	jolt_settings->mMassPropertiesOverride.mMass = 1.0f;
	jolt_settings->mMassPropertiesOverride.mInertia = JPH::Mat44::sIdentity();

	jolt_settings->SetShape(jolt_shape);

	JPH::Body *new_jolt_body = space->add_object(*this, *jolt_settings, _should_sleep());
	if (new_jolt_body == nullptr) {
		return;
	}

	jolt_body = new_jolt_body;

	delete jolt_settings;
	jolt_settings = nullptr;
}

void JoltArea2D::_enqueue_call_queries() {
	if (space != nullptr) {
		space->enqueue_call_queries(&call_queries_element);
	}
}

void JoltArea2D::_dequeue_call_queries() {
	if (space != nullptr) {
		space->dequeue_call_queries(&call_queries_element);
	}
}

void JoltArea2D::_remove_all_overlaps() {
	// The bodies drop this area's overrides. No exit events: Godot reports none when an area leaves its space
	// (PLAN-B 6.5).
	if (space != nullptr) {
		for (const KeyValue<JPH::BodyID, Overlap> &E : bodies_by_id) {
			if (JoltBody2D *body = space->try_get_body(E.key)) {
				body->remove_area(this);
			}
		}
	}

	bodies_by_id.clear();
	areas_by_id.clear();
}

void JoltArea2D::_update_sleeping() {
	if (!in_space()) {
		return;
	}

	space->set_is_object_sleeping(jolt_body->GetID(), _should_sleep());
}

void JoltArea2D::_space_changing() {
	JoltShapedObject2D::_space_changing();

	_remove_all_overlaps();
	_dequeue_call_queries();
}

void JoltArea2D::_space_changed() {
	JoltShapedObject2D::_space_changed();

	if (in_space()) {
		jolt_body->GetCollisionGroup().SetGroupFilter(JoltGroupFilter2D::instance);
	}
}

void JoltArea2D::_events_changed() {
	_enqueue_call_queries();
}

JoltArea2D::JoltArea2D() :
		JoltShapedObject2D(OBJECT_TYPE_AREA),
		call_queries_element(this) {
}

bool JoltArea2D::_is_godot_static() const {
	return !monitorable;
}

void JoltArea2D::set_transform(const Transform2D &p_transform) {
	Transform2D area_linear;
	const Transform2D transform = _decompose(p_transform, area_linear, vformat("An invalid transform was passed to area '%s'.", to_string()));
	_set_transform_linear(area_linear);

	JPH::RVec3 position;
	JPH::Quat rotation;
	JoltConv2D::transform_to_jolt(transform, position, rotation);

	if (!in_space()) {
		jolt_settings->mPosition = position;
		jolt_settings->mRotation = rotation;
	} else {
		space->get_body_iface().SetPositionAndRotation(jolt_body->GetID(), position, rotation, JPH::EActivation::DontActivate);

		// GodotCollisionObject2D::_set_transform moves the shapes in the broad phase at once.
		update_godot_shapes();
	}
}

Variant JoltArea2D::get_param(PS2DE::AreaParameter p_param) const {
	switch (p_param) {
		case PS2DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE: {
			return get_gravity_mode();
		}
		case PS2DE::AREA_PARAM_GRAVITY: {
			return get_gravity();
		}
		case PS2DE::AREA_PARAM_GRAVITY_VECTOR: {
			return get_gravity_vector();
		}
		case PS2DE::AREA_PARAM_GRAVITY_IS_POINT: {
			return is_point_gravity();
		}
		case PS2DE::AREA_PARAM_GRAVITY_POINT_UNIT_DISTANCE: {
			return get_point_gravity_distance();
		}
		case PS2DE::AREA_PARAM_LINEAR_DAMP_OVERRIDE_MODE: {
			return get_linear_damp_mode();
		}
		case PS2DE::AREA_PARAM_LINEAR_DAMP: {
			return get_linear_damp();
		}
		case PS2DE::AREA_PARAM_ANGULAR_DAMP_OVERRIDE_MODE: {
			return get_angular_damp_mode();
		}
		case PS2DE::AREA_PARAM_ANGULAR_DAMP: {
			return get_angular_damp();
		}
		case PS2DE::AREA_PARAM_PRIORITY: {
			return get_priority();
		}
		default: {
			ERR_FAIL_V_MSG(Variant(), vformat("Unhandled area parameter: '%d'. This should not happen. Please report this.", static_cast<int>(p_param)));
		}
	}
}

void JoltArea2D::set_param(PS2DE::AreaParameter p_param, const Variant &p_value) {
	switch (p_param) {
		case PS2DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE: {
			set_gravity_mode(static_cast<OverrideMode>(static_cast<int>(p_value)));
		} break;
		case PS2DE::AREA_PARAM_GRAVITY: {
			set_gravity(p_value);
		} break;
		case PS2DE::AREA_PARAM_GRAVITY_VECTOR: {
			set_gravity_vector(p_value);
		} break;
		case PS2DE::AREA_PARAM_GRAVITY_IS_POINT: {
			set_point_gravity(p_value);
		} break;
		case PS2DE::AREA_PARAM_GRAVITY_POINT_UNIT_DISTANCE: {
			set_point_gravity_distance(p_value);
		} break;
		case PS2DE::AREA_PARAM_LINEAR_DAMP_OVERRIDE_MODE: {
			set_linear_damp_mode(static_cast<OverrideMode>(static_cast<int>(p_value)));
		} break;
		case PS2DE::AREA_PARAM_LINEAR_DAMP: {
			set_linear_damp(p_value);
		} break;
		case PS2DE::AREA_PARAM_ANGULAR_DAMP_OVERRIDE_MODE: {
			set_angular_damp_mode(static_cast<OverrideMode>(static_cast<int>(p_value)));
		} break;
		case PS2DE::AREA_PARAM_ANGULAR_DAMP: {
			set_angular_damp(p_value);
		} break;
		case PS2DE::AREA_PARAM_PRIORITY: {
			set_priority(p_value);
		} break;
		default: {
			ERR_FAIL_MSG(vformat("Unhandled area parameter: '%d'. This should not happen. Please report this.", static_cast<int>(p_param)));
		} break;
	}
}

void JoltArea2D::set_body_monitor_callback(const Callable &p_callback) {
	if (p_callback == body_monitor_callback) {
		return;
	}

	const bool was_monitoring = !body_monitor_callback.is_null();

	body_monitor_callback = p_callback;

	if (was_monitoring != !p_callback.is_null()) {
		// Bodies can be tracked without monitoring, for the overrides (see `can_interact_with`). Their counts restart
		// here: when monitoring starts, every body already inside enters, as Godot reports when the callback is set.
		const bool monitoring = !p_callback.is_null();

		for (KeyValue<JPH::BodyID, Overlap> &E : bodies_by_id) {
			Overlap &overlap = E.value;
			overlap.ref_counts.clear();
			overlap.pending_added.clear();
			overlap.pending_removed.clear();

			if (monitoring) {
				for (const KeyValue<ShapeIDPair, ShapeIndexPair> &shape_pair : overlap.shape_pairs) {
					overlap.pending_added.push_back(shape_pair.value);
				}
			}
		}

		if (monitoring && !bodies_by_id.is_empty()) {
			_events_changed();
		}
	}

	_update_sleeping();
}

void JoltArea2D::set_area_monitor_callback(const Callable &p_callback) {
	if (p_callback == area_monitor_callback) {
		return;
	}

	area_monitor_callback = p_callback;
	_update_sleeping();
}

void JoltArea2D::set_monitorable(bool p_monitorable) {
	if (p_monitorable == monitorable) {
		return;
	}

	monitorable = p_monitorable;
	_update_object_layer();

	// GodotArea2D::set_monitorable: only a monitorable area is in Godot's dynamic tree.
	_godot_static_changed();
}

bool JoltArea2D::can_monitor(const JoltBody2D &p_other) const {
	return is_monitoring_bodies() && (collision_mask & p_other.get_collision_layer()) != 0;
}

bool JoltArea2D::can_monitor(const JoltArea2D &p_other) const {
	return is_monitoring_areas() && p_other.is_monitorable() && (collision_mask & p_other.get_collision_layer()) != 0;
}

bool JoltArea2D::can_interact_with(const JoltBody2D &p_other) const {
	if (can_monitor(p_other)) {
		return true;
	}

	// Godot 2D applies an area's gravity and damping overrides whether or not it monitors (GodotAreaPair2D), so an
	// overriding area keeps track of the bodies in its mask too. It reports them only while monitoring.
	const bool overrides = gravity_mode != PS2DE::AREA_SPACE_OVERRIDE_DISABLED || linear_damp_mode != PS2DE::AREA_SPACE_OVERRIDE_DISABLED || angular_damp_mode != PS2DE::AREA_SPACE_OVERRIDE_DISABLED;

	return overrides && (collision_mask & p_other.get_collision_layer()) != 0;
}

bool JoltArea2D::can_interact_with(const JoltArea2D &p_other) const {
	return can_monitor(p_other) || p_other.can_monitor(*this);
}

void JoltArea2D::set_priority(real_t p_priority) {
	if (p_priority == priority) {
		return;
	}

	priority = p_priority;

	// Bodies keep their areas sorted by priority (JoltBody2D::add_area). The area is moved behind the areas of its new
	// priority, as if it had just arrived, so it takes a new arrival first.
	if (in_space() && space->get_default_area() != this) {
		JoltContactListener2D *contact_listener = space->get_contact_listener();

		for (KeyValue<JPH::BodyID, Overlap> &E : bodies_by_id) {
			if (!E.value.shape_pairs.is_empty()) {
				E.value.arrival = contact_listener->take_area_arrival();
			}

			if (JoltBody2D *body = space->try_get_body(E.key)) {
				body->update_area(this, true);
			}
		}
	}
}

void JoltArea2D::set_gravity(real_t p_gravity) {
	gravity = p_gravity;
}

void JoltArea2D::set_point_gravity(bool p_enabled) {
	point_gravity = p_enabled;
}

void JoltArea2D::set_point_gravity_distance(real_t p_distance) {
	point_gravity_distance = p_distance;
}

void JoltArea2D::set_linear_damp(real_t p_damp) {
	linear_damp = p_damp;
}

void JoltArea2D::set_angular_damp(real_t p_damp) {
	angular_damp = p_damp;
}

void JoltArea2D::set_gravity_mode(OverrideMode p_mode) {
	gravity_mode = p_mode;
	_update_sleeping();
}

void JoltArea2D::set_linear_damp_mode(OverrideMode p_mode) {
	linear_damp_mode = p_mode;
	_update_sleeping();
}

void JoltArea2D::set_angular_damp_mode(OverrideMode p_mode) {
	angular_damp_mode = p_mode;
	_update_sleeping();
}

void JoltArea2D::set_gravity_vector(const Vector2 &p_vector) {
	gravity_vector = p_vector;
}

Vector2 JoltArea2D::compute_gravity(const Vector2 &p_position) const {
	if (!point_gravity) {
		return gravity_vector * gravity;
	}

	// Point gravity, exactly GodotArea2D::compute_gravity: the vector is the centre in the area's local frame. With a
	// unit distance the strength falls off with the squared distance and is zero at the centre; without one it is
	// constant. Distances are in pixels on both sides, so the unit scale cancels out. As in Godot, the centre is placed
	// with the full transform, the area's scale included.
	const Vector2 to_point = get_transform_scaled().xform(gravity_vector) - p_position;

	if (point_gravity_distance > real_t(0.0)) {
		const real_t to_point_dist_sq = to_point.length_squared();
		if (to_point_dist_sq > real_t(0.0)) {
			const real_t gravity_strength = gravity * point_gravity_distance * point_gravity_distance / to_point_dist_sq;
			return to_point.normalized() * gravity_strength;
		}

		return Vector2();
	}

	return to_point.normalized() * gravity;
}

void JoltArea2D::body_shape_entered(const JPH::BodyID &p_body_id, const JPH::SubShapeID &p_other_shape_id, const JPH::SubShapeID &p_self_shape_id) {
	ERR_FAIL_NULL(space);

	Overlap &overlap = bodies_by_id[p_body_id];

	if (overlap.shape_pairs.is_empty()) {
		// The arrival first: the body reads it to place this area among the areas of equal priority.
		overlap.arrival = space->get_contact_listener()->take_area_arrival();

		if (JoltBody2D *body = space->try_get_body(p_body_id)) {
			body->add_area(this);
		}
	}

	add_shape_pair<ShapeIDPair, ShapeIndexPair>(*this, *space, overlap, p_body_id, p_other_shape_id, p_self_shape_id);

	_events_changed();
}

bool JoltArea2D::body_shape_exited(const JPH::BodyID &p_body_id, const JPH::SubShapeID &p_other_shape_id, const JPH::SubShapeID &p_self_shape_id) {
	Overlap *overlap = bodies_by_id.getptr(p_body_id);
	if (overlap == nullptr) {
		return false;
	}

	if (!remove_shape_pair<ShapeIDPair>(*overlap, p_other_shape_id, p_self_shape_id)) {
		return false;
	}

	if (overlap->shape_pairs.is_empty() && space != nullptr) {
		if (JoltBody2D *body = space->try_get_body(p_body_id)) {
			body->remove_area(this);
		}
	}

	_events_changed();

	return true;
}

void JoltArea2D::area_shape_entered(const JPH::BodyID &p_body_id, const JPH::SubShapeID &p_other_shape_id, const JPH::SubShapeID &p_self_shape_id) {
	ERR_FAIL_NULL(space);

	add_shape_pair<ShapeIDPair, ShapeIndexPair>(*this, *space, areas_by_id[p_body_id], p_body_id, p_other_shape_id, p_self_shape_id);

	_events_changed();
}

bool JoltArea2D::area_shape_exited(const JPH::BodyID &p_body_id, const JPH::SubShapeID &p_other_shape_id, const JPH::SubShapeID &p_self_shape_id) {
	Overlap *overlap = areas_by_id.getptr(p_body_id);
	if (overlap == nullptr) {
		return false;
	}

	if (!remove_shape_pair<ShapeIDPair>(*overlap, p_other_shape_id, p_self_shape_id)) {
		return false;
	}

	_events_changed();

	return true;
}

uint64_t JoltArea2D::get_body_arrival(const JPH::BodyID &p_body_id) const {
	// Set before the area joins the body's list (body_shape_entered), so the body can read it while inserting.
	const Overlap *overlap = bodies_by_id.getptr(p_body_id);
	return overlap != nullptr ? overlap->arrival : 0;
}

bool JoltArea2D::shape_exited(const JPH::BodyID &p_body_id, const JPH::SubShapeID &p_other_shape_id, const JPH::SubShapeID &p_self_shape_id) {
	return body_shape_exited(p_body_id, p_other_shape_id, p_self_shape_id) || area_shape_exited(p_body_id, p_other_shape_id, p_self_shape_id);
}

void JoltArea2D::call_queries() {
	struct Event {
		RID rid;
		ObjectID instance_id;
		int other_shape_index = 0;
		int self_shape_index = 0;
	};

	// Folds the queued shape pair changes into the per-index-pair counts. Like GodotArea2D, only the net change of a
	// flush is reported: a pair that entered and left (or left and re-entered) within it reports nothing.
	const auto collect_events = [](OverlapsById &p_objects, bool p_report, LocalVector<Event> &r_exits, LocalVector<Event> &r_enters) {
		for (OverlapsById::Iterator E = p_objects.begin(); E;) {
			Overlap &overlap = E->value;

			if (p_report) {
				HashMap<ShapeIndexPair, int, ShapeIndexPair> deltas;

				for (const ShapeIndexPair &shape_indices : overlap.pending_added) {
					deltas[shape_indices] += 1;
				}

				for (const ShapeIndexPair &shape_indices : overlap.pending_removed) {
					deltas[shape_indices] -= 1;
				}

				for (const KeyValue<ShapeIndexPair, int> &delta : deltas) {
					const int *ref_count = overlap.ref_counts.getptr(delta.key);
					const int old_count = ref_count != nullptr ? *ref_count : 0;
					int new_count = old_count + delta.value;

					if (unlikely(new_count < 0)) {
						ERR_PRINT_ONCE("An area shape pair left more often than it entered. This should not happen. Please report this.");
						new_count = 0;
					}

					Event event;
					event.rid = overlap.rid;
					event.instance_id = overlap.instance_id;
					event.other_shape_index = delta.key.other;
					event.self_shape_index = delta.key.self;

					if (old_count == 0 && new_count > 0) {
						r_enters.push_back(event);
					} else if (old_count > 0 && new_count == 0) {
						r_exits.push_back(event);
					}

					if (new_count == 0) {
						overlap.ref_counts.erase(delta.key);
					} else {
						overlap.ref_counts[delta.key] = new_count;
					}
				}
			}

			overlap.pending_removed.clear();
			overlap.pending_added.clear();

			OverlapsById::Iterator next = E;
			++next;

			if (overlap.shape_pairs.is_empty()) {
				p_objects.remove(E);
			}

			E = next;
		}
	};

	const auto report_event = [this](Callable &p_callback, PS2DE::AreaBodyStatus p_status, const Event &p_event) {
		if (p_callback.is_null()) {
			return;
		}

		const Variant arg1 = p_status;
		const Variant arg2 = p_event.rid;
		const Variant arg3 = p_event.instance_id;
		const Variant arg4 = p_event.other_shape_index;
		const Variant arg5 = p_event.self_shape_index;
		const Variant *args[5] = { &arg1, &arg2, &arg3, &arg4, &arg5 };

		Callable::CallError ce;
		Variant ret;
		p_callback.callp(args, 5, ret, ce);

		if (unlikely(ce.error != Callable::CallError::CALL_OK)) {
			if (ce.error == Callable::CallError::CALL_ERROR_INSTANCE_IS_NULL) {
				// Godot's own servers check `is_valid` before calling, so a freed target is dropped silently.
				p_callback = Callable();
			} else {
				ERR_PRINT_ONCE(vformat("Failed to call area monitor callback for '%s'. It returned the following error: '%s'.", to_string(), Variant::get_callable_error_text(p_callback, args, 5, ce)));
			}
		}
	};

	const auto flush = [&collect_events, &report_event](OverlapsById &p_objects, Callable &p_callback) {
		LocalVector<Event> exits;
		LocalVector<Event> enters;
		collect_events(p_objects, !p_callback.is_null(), exits, enters);

		// Exits before enters (PLAN-B 5.4).
		for (const Event &event : exits) {
			report_event(p_callback, PS2DE::AREA_BODY_REMOVED, event);
		}

		for (const Event &event : enters) {
			report_event(p_callback, PS2DE::AREA_BODY_ADDED, event);
		}
	};

	flush(bodies_by_id, body_monitor_callback);
	flush(areas_by_id, area_monitor_callback);
}

// Any change to the bytes written here must bump SNAPSHOT_FORMAT_VERSION in 2d/egp/jolt_rollback_2d.cpp in the same commit.
void JoltArea2D::save_rollback_state(JPH::StateRecorder &p_recorder) const {
	struct SavedRefCount {
		ShapeIndexPair indices;
		int count = 0;

		bool operator<(const SavedRefCount &p_other) const {
			if (indices.other != p_other.indices.other) {
				return indices.other < p_other.indices.other;
			}
			return indices.self < p_other.indices.self;
		}
	};

	const auto save_shape_indices = [&p_recorder](const LocalVector<ShapeIndexPair> &p_list) {
		p_recorder.Write(p_list.size());
		for (const ShapeIndexPair &indices : p_list) {
			write_int(p_recorder, indices.other);
			write_int(p_recorder, indices.self);
		}
	};

	// The objects and their shape pairs in map order, which is the order they first entered (the order the monitor
	// callbacks follow); the queued events in queue order; the counts, which are only looked up, by shape indices. All
	// of these orders come from the listener's sorted dispatch, so they are the same on every run.
	const auto save_overlaps = [&p_recorder, &save_shape_indices](const OverlapsById &p_objects) {
		p_recorder.Write(p_objects.size());

		for (const KeyValue<JPH::BodyID, Overlap> &E : p_objects) {
			const Overlap &overlap = E.value;

			write_body_id(p_recorder, E.key);
			p_recorder.Write(overlap.arrival);

			p_recorder.Write(overlap.shape_pairs.size());
			for (const KeyValue<ShapeIDPair, ShapeIndexPair> &shape_pair : overlap.shape_pairs) {
				write_sub_shape_id(p_recorder, shape_pair.key.other);
				write_sub_shape_id(p_recorder, shape_pair.key.self);
				write_int(p_recorder, shape_pair.value.other);
				write_int(p_recorder, shape_pair.value.self);
			}

			LocalVector<SavedRefCount> ref_counts;
			ref_counts.reserve(overlap.ref_counts.size());
			for (const KeyValue<ShapeIndexPair, int> &ref_count : overlap.ref_counts) {
				SavedRefCount saved;
				saved.indices = ref_count.key;
				saved.count = ref_count.value;
				ref_counts.push_back(saved);
			}
			ref_counts.sort();

			p_recorder.Write(ref_counts.size());
			for (const SavedRefCount &saved : ref_counts) {
				write_int(p_recorder, saved.indices.other);
				write_int(p_recorder, saved.indices.self);
				write_int(p_recorder, saved.count);
			}

			save_shape_indices(overlap.pending_added);
			save_shape_indices(overlap.pending_removed);
		}
	};

	save_overlaps(bodies_by_id);
	save_overlaps(areas_by_id);

	// Whether events wait for the next flush_queries (a snapshot taken between a step and the flush).
	uint8_t queued = 0;
	if (call_queries_element.in_list()) {
		queued = 1;
	}
	p_recorder.Write(queued);

	// The scale and skew Godot set: the area's Jolt shape is built with them.
	for (int i = 0; i < 2; i++) {
		p_recorder.Write(get_transform_linear().columns[i].x);
		p_recorder.Write(get_transform_linear().columns[i].y);
	}

	// A pending drop of the cached pairs, which Jolt's own state does not record.
	p_recorder.Write(static_cast<JPH::uint8>(is_contact_cache_invalid() ? 1 : 0));
	// Whether the shape is a mutable compound waiting for its optimization: Jolt's contact cache names its sub-shapes.
	p_recorder.Write(static_cast<JPH::uint8>(is_optimization_pending() ? 1 : 0));
	// Whether the shapes changed since the last step, which decides the next step's area overlaps.
	p_recorder.Write(static_cast<JPH::uint8>(get_previous_jolt_shape() != nullptr ? 1 : 0));
}

bool JoltArea2D::restore_rollback_state(JPH::StateRecorder &p_recorder) {
	const auto restore_shape_indices = [&p_recorder](LocalVector<ShapeIndexPair> &r_list) -> bool {
		uint32_t count = 0;
		p_recorder.Read(count);
		if (read_failed(p_recorder)) {
			return false;
		}

		for (uint32_t i = 0; i < count; i++) {
			ShapeIndexPair indices;
			if (!read_int(p_recorder, indices.other) || !read_int(p_recorder, indices.self)) {
				return false;
			}
			r_list.push_back(indices);
		}

		return true;
	};

	// Reads one overlap list into `r_objects`, in the saved order. The other objects must exist: they give the RID and
	// instance id that the monitor callbacks report (those are not in the stream).
	const auto restore_overlaps = [this, &p_recorder, &restore_shape_indices](OverlapsById &r_objects) -> bool {
		uint32_t object_count = 0;
		p_recorder.Read(object_count);
		if (read_failed(p_recorder)) {
			return false;
		}

		ERR_FAIL_COND_V(object_count > 0 && space == nullptr, false);

		for (uint32_t i = 0; i < object_count; i++) {
			JPH::BodyID body_id;
			if (!read_body_id(p_recorder, body_id)) {
				return false;
			}

			const JoltObject2D *other_object = space->try_get_object(body_id);
			if (other_object == nullptr || r_objects.has(body_id)) {
				return false;
			}

			Overlap overlap;
			overlap.rid = other_object->get_rid();
			overlap.instance_id = other_object->get_instance_id();

			p_recorder.Read(overlap.arrival);

			uint32_t shape_pair_count = 0;
			p_recorder.Read(shape_pair_count);
			if (read_failed(p_recorder)) {
				return false;
			}

			for (uint32_t j = 0; j < shape_pair_count; j++) {
				JPH::SubShapeID other_shape_id;
				JPH::SubShapeID self_shape_id;
				ShapeIndexPair indices;

				if (!read_sub_shape_id(p_recorder, other_shape_id) || !read_sub_shape_id(p_recorder, self_shape_id) || !read_int(p_recorder, indices.other) || !read_int(p_recorder, indices.self)) {
					return false;
				}

				const ShapeIDPair shape_ids(other_shape_id, self_shape_id);
				if (overlap.shape_pairs.has(shape_ids)) {
					return false;
				}

				overlap.shape_pairs.insert(shape_ids, indices);
			}

			uint32_t ref_count_count = 0;
			p_recorder.Read(ref_count_count);
			if (read_failed(p_recorder)) {
				return false;
			}

			for (uint32_t j = 0; j < ref_count_count; j++) {
				ShapeIndexPair indices;
				int count = 0;

				if (!read_int(p_recorder, indices.other) || !read_int(p_recorder, indices.self) || !read_int(p_recorder, count) || count <= 0 || overlap.ref_counts.has(indices)) {
					return false;
				}

				overlap.ref_counts.insert(indices, count);
			}

			if (!restore_shape_indices(overlap.pending_added) || !restore_shape_indices(overlap.pending_removed)) {
				return false;
			}

			r_objects.insert(body_id, overlap);
		}

		return true;
	};

	OverlapsById new_bodies_by_id;
	OverlapsById new_areas_by_id;

	if (!restore_overlaps(new_bodies_by_id) || !restore_overlaps(new_areas_by_id)) {
		return false;
	}

	uint8_t queued = 0;
	p_recorder.Read(queued);

	Transform2D new_transform_linear;
	for (int i = 0; i < 2; i++) {
		p_recorder.Read(new_transform_linear.columns[i].x);
		p_recorder.Read(new_transform_linear.columns[i].y);
	}
	JPH::uint8 new_contact_cache_invalid = 0;
	p_recorder.Read(new_contact_cache_invalid);
	JPH::uint8 new_optimization_pending = 0;
	p_recorder.Read(new_optimization_pending);
	JPH::uint8 new_shapes_changed = 0;
	p_recorder.Read(new_shapes_changed);

	if (read_failed(p_recorder) || queued > 1 || new_contact_cache_invalid > 1 || new_optimization_pending > 1 || new_shapes_changed > 1) {
		return false;
	}

	// Areas have no centre of mass of their own to restore.
	_restore_shape(new_transform_linear, new_optimization_pending != 0, get_built_center_of_mass_local());
	_restore_shapes_changed(new_shapes_changed != 0);
	set_contact_cache_invalid(new_contact_cache_invalid != 0);

	// The area is in a body's area list exactly while it has a shape pair with the body. Only the bodies whose
	// membership or arrival changes are touched: the others already hold this area in the right place.
	const auto is_listed = [](const OverlapsById &p_objects, const JPH::BodyID &p_body_id, uint64_t *r_arrival) {
		const Overlap *overlap = p_objects.getptr(p_body_id);
		if (overlap == nullptr || overlap->shape_pairs.is_empty()) {
			return false;
		}

		if (r_arrival != nullptr) {
			*r_arrival = overlap->arrival;
		}
		return true;
	};

	LocalVector<JPH::BodyID> bodies_to_add;

	if (space != nullptr) {
		for (const KeyValue<JPH::BodyID, Overlap> &E : bodies_by_id) {
			if (E.value.shape_pairs.is_empty()) {
				continue;
			}

			uint64_t new_arrival = 0;
			if (is_listed(new_bodies_by_id, E.key, &new_arrival) && new_arrival == E.value.arrival) {
				continue;
			}

			// The bodies are restored first, sleep state included, so a restore must not wake them (nor below).
			if (JoltBody2D *body = space->try_get_body(E.key)) {
				body->remove_area(this, false);
			}
		}

		for (const KeyValue<JPH::BodyID, Overlap> &E : new_bodies_by_id) {
			if (E.value.shape_pairs.is_empty()) {
				continue;
			}

			uint64_t old_arrival = 0;
			if (is_listed(bodies_by_id, E.key, &old_arrival) && old_arrival == E.value.arrival) {
				continue;
			}

			bodies_to_add.push_back(E.key);
		}
	}

	// The restored overlaps first: a body reads the restored arrival (get_body_arrival) to place this area among the
	// areas of equal priority, so the lists come out in arrival order whatever order the areas are restored in.
	bodies_by_id = std::move(new_bodies_by_id);
	areas_by_id = std::move(new_areas_by_id);

	for (const JPH::BodyID &body_id : bodies_to_add) {
		if (JoltBody2D *body = space->try_get_body(body_id)) {
			body->add_area(this, false);
		}
	}

	// The restored queue is reported by the next flush_queries; the restore itself reports nothing.
	if (queued == 1) {
		_enqueue_call_queries();
	} else {
		_dequeue_call_queries();
	}

	return true;
}
