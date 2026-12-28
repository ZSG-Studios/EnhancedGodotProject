/**************************************************************************/
/*  jolt_contact_listener_2d.cpp                                          */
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

#include "jolt_contact_listener_2d.h"

#include "../misc/jolt_2d_conversions.h"
#include "../objects/jolt_area_2d.h"
#include "../objects/jolt_body_2d.h"
#include "../shapes/jolt_shape_2d.h"
#include "../shapes/jolt_shape_instance_2d.h"
#include "jolt_space_2d.h"

#include <Jolt/Physics/Collision/CollideShape.h>
#include <Jolt/Physics/Collision/EstimateCollisionResponse.h>
#include <Jolt/Physics/PhysicsSettings.h>

#include <cfloat>

// Contacts, area overlaps, one-way collision and debug contacts of one 2D space (PLAN-B 5.4, 5.5). The callbacks run
// on Jolt's worker threads and only collect into thread-local lists; post_step merges them on the stepping thread, in
// a sorted order so that events and reports do not depend on thread scheduling (PLAN-B D9, R9).

namespace {

// A manifold whose normal leans further than this out of the XY plane did nothing in 2D (PLAN-B R1).
constexpr float OUT_OF_PLANE_NORMAL_Z = 0.5f;

bool has_one_way_shape(const JoltShapedObject2D &p_object) {
	const int shape_count = p_object.get_shape_count();
	for (int i = 0; i < shape_count; i++) {
		if (p_object.is_shape_one_way(i)) {
			return true;
		}
	}

	return false;
}

// The one-way direction of a shape in global space, as GodotBodyPair2D computes it: the body transform times the
// shape transform (with its scale), then normalised.
Vector2 get_one_way_direction(const JoltShapedObject2D &p_object, const JoltShapeInstance2D &p_instance) {
	const Transform2D shape_transform = p_object.get_transform_scaled() * p_instance.get_transform_scaled();
	return shape_transform.basis_xform(p_instance.get_one_way_direction()).normalized();
}

// StateRecorder inherits IsFailed from both StreamIn and StreamOut; a read checks the StreamIn side.
bool read_failed(JPH::StateRecorder &p_recorder) {
	return static_cast<JPH::StreamIn &>(p_recorder).IsFailed();
}

void write_shape_pair(JPH::StateRecorder &p_recorder, const JPH::SubShapeIDPair &p_pair) {
	p_recorder.Write(p_pair.GetBody1ID().GetIndexAndSequenceNumber());
	p_recorder.Write(p_pair.GetSubShapeID1().GetValue());
	p_recorder.Write(p_pair.GetBody2ID().GetIndexAndSequenceNumber());
	p_recorder.Write(p_pair.GetSubShapeID2().GetValue());
}

bool read_shape_pair(JPH::StateRecorder &p_recorder, JPH::SubShapeIDPair &r_pair) {
	JPH::uint32 body_id1 = JPH::BodyID::cInvalidBodyID;
	JPH::SubShapeID::Type sub_shape_id1 = 0;
	JPH::uint32 body_id2 = JPH::BodyID::cInvalidBodyID;
	JPH::SubShapeID::Type sub_shape_id2 = 0;

	p_recorder.Read(body_id1);
	p_recorder.Read(sub_shape_id1);
	p_recorder.Read(body_id2);
	p_recorder.Read(sub_shape_id2);

	if (read_failed(p_recorder)) {
		return false;
	}

	// Saved pairs only hold real body ids; anything with the broad-phase bit is corrupt data.
	if ((body_id1 & JPH::BodyID::cBroadPhaseBit) != 0 || (body_id2 & JPH::BodyID::cBroadPhaseBit) != 0) {
		return false;
	}

	JPH::SubShapeID sub_shape1;
	sub_shape1.SetValue(sub_shape_id1);
	JPH::SubShapeID sub_shape2;
	sub_shape2.SetValue(sub_shape_id2);

	r_pair = JPH::SubShapeIDPair(JPH::BodyID(body_id1), sub_shape1, JPH::BodyID(body_id2), sub_shape2);
	return true;
}

// -1, 0 or 1 as A comes before, equals or comes after B (x, then y).
int compare_vectors(const Vector2 &p_a, const Vector2 &p_b) {
	if (p_a < p_b) {
		return -1;
	}

	if (p_b < p_a) {
		return 1;
	}

	return 0;
}

int compare_shape_pairs(const JPH::SubShapeIDPair &p_a, const JPH::SubShapeIDPair &p_b) {
	if (p_a < p_b) {
		return -1;
	}

	if (p_b < p_a) {
		return 1;
	}

	return 0;
}

} // namespace

bool JoltContactListener2D::OneWayDecisionComparator::operator()(const OneWayDecision &p_a, const OneWayDecision &p_b) const {
	const int shape_pair_order = compare_shape_pairs(p_a.shape_pair, p_b.shape_pair);
	if (shape_pair_order != 0) {
		return shape_pair_order < 0;
	}

	if (p_a.uncached_body_id != p_b.uncached_body_id) {
		return p_a.uncached_body_id < p_b.uncached_body_id;
	}

	return !p_a.accepted && p_b.accepted;
}

bool JoltContactListener2D::DebugContactComparator::operator()(const DebugContact &p_a, const DebugContact &p_b) const {
	const int shape_pair_order = compare_shape_pairs(p_a.shape_pair, p_b.shape_pair);
	if (shape_pair_order != 0) {
		return shape_pair_order < 0;
	}

	const int point1_order = compare_vectors(p_a.point1, p_b.point1);
	if (point1_order != 0) {
		return point1_order < 0;
	}

	return compare_vectors(p_a.point2, p_b.point2) < 0;
}

JoltContactListener2D::PairResponse JoltContactListener2D::_get_pair_response(const JPH::Body &p_jolt_body1, const JPH::Body &p_jolt_body2) {
	const JoltObject2D *object1 = reinterpret_cast<const JoltObject2D *>(p_jolt_body1.GetUserData());
	const JoltObject2D *object2 = reinterpret_cast<const JoltObject2D *>(p_jolt_body2.GetUserData());

	// GodotBodyPair2D's collide_A and collide_B: only a rigid body responds, and only to a body in its mask.
	const bool collide1 = p_jolt_body1.IsDynamic() && object1->can_collide_with(*object2);
	const bool collide2 = p_jolt_body2.IsDynamic() && object2->can_collide_with(*object1);

	if (collide1 || collide2) {
		return PairResponse::COLLIDE;
	}

	if (object1->reports_contacts() || object2->reports_contacts()) {
		return PairResponse::REPORT_ONLY;
	}

	return PairResponse::IGNORE;
}

bool JoltContactListener2D::_is_preferred_manifold(const Manifold &p_a, const Manifold &p_b) {
	if (p_a.depth != p_b.depth) {
		return p_a.depth > p_b.depth;
	}

	// Equal depth: the manifolds of one shape pair are ordered by their contents (the shape pair is the same).
	const int normal_order = compare_vectors(p_a.normal1, p_b.normal1);
	if (normal_order != 0) {
		return normal_order < 0;
	}

	if (p_a.contacts.size() != p_b.contacts.size()) {
		return p_a.contacts.size() < p_b.contacts.size();
	}

	for (uint32_t i = 0; i < p_a.contacts.size(); i++) {
		const Contact &contact_a = p_a.contacts[i];
		const Contact &contact_b = p_b.contacts[i];

		const int orders[] = {
			compare_vectors(contact_a.point1, contact_b.point1),
			compare_vectors(contact_a.point2, contact_b.point2),
			compare_vectors(contact_a.velocity1, contact_b.velocity1),
			compare_vectors(contact_a.velocity2, contact_b.velocity2),
			compare_vectors(contact_a.impulse1, contact_b.impulse1),
		};

		for (const int order : orders) {
			if (order != 0) {
				return order < 0;
			}
		}
	}

	// Identical contents: either one gives the same result.
	return false;
}

JPH::SubShapeIDPair JoltContactListener2D::_make_key(const JPH::BodyID &p_body_id1, const JPH::SubShapeID &p_sub_shape_id1, const JPH::BodyID &p_body_id2, const JPH::SubShapeID &p_sub_shape_id2) {
	if (p_body_id2 < p_body_id1) {
		return JPH::SubShapeIDPair(p_body_id2, p_sub_shape_id2, p_body_id1, p_sub_shape_id1);
	}

	return JPH::SubShapeIDPair(p_body_id1, p_sub_shape_id1, p_body_id2, p_sub_shape_id2);
}

JPH::ValidateResult JoltContactListener2D::OnContactValidate(const JPH::Body &p_body1, const JPH::Body &p_body2, JPH::RVec3Arg, const JPH::CollideShapeResult &p_collision_result) {
	if (p_body1.IsSensor() || p_body2.IsSensor()) {
		// Areas ignore one-way collision, as in Godot.
		return JPH::ValidateResult::AcceptAllContactsForThisBodyPair;
	}

	const JoltShapedObject2D *object1 = reinterpret_cast<const JoltObject2D *>(p_body1.GetUserData())->as_shaped();
	const JoltShapedObject2D *object2 = reinterpret_cast<const JoltObject2D *>(p_body2.GetUserData())->as_shaped();
	ERR_FAIL_COND_V(object1 == nullptr || object2 == nullptr, JPH::ValidateResult::AcceptAllContactsForThisBodyPair);

	// A pair Godot ignores (neither side responds and neither reports contacts) never becomes a Jolt contact, so it is
	// not reported, drawn or counted either.
	if (_get_pair_response(p_body1, p_body2) == PairResponse::IGNORE) {
		return JPH::ValidateResult::RejectAllContactsForThisBodyPair;
	}

	if (!has_one_way_shape(*object1) && !has_one_way_shape(*object2)) {
		return JPH::ValidateResult::AcceptAllContactsForThisBodyPair;
	}

	// From here on every sub-shape pair of this body pair is validated on its own, since any of them may be one-way.
	const int shape_index1 = object1->find_shape_index(p_collision_result.mSubShapeID1);
	const int shape_index2 = object2->find_shape_index(p_collision_result.mSubShapeID2);
	if (shape_index1 < 0 || shape_index2 < 0) {
		return JPH::ValidateResult::AcceptContact;
	}

	const JoltShapeInstance2D *instance1 = object1->get_shape_instance(shape_index1);
	const JoltShapeInstance2D *instance2 = object2->get_shape_instance(shape_index2);
	ERR_FAIL_COND_V(instance1 == nullptr || instance2 == nullptr, JPH::ValidateResult::AcceptContact);

	// A shape that never allows one-way collision (the separation ray) bypasses the check (GodotBodyPair2D::setup).
	const bool one_way1 = instance1->is_one_way() && instance2->get_shape() != nullptr && instance2->get_shape()->allows_one_way_collision();
	const bool one_way2 = instance2->is_one_way() && instance1->get_shape() != nullptr && instance1->get_shape()->allows_one_way_collision();
	if (!one_way1 && !one_way2) {
		return JPH::ValidateResult::AcceptContact;
	}

	const JPH::SubShapeIDPair key = _make_key(p_body1.GetID(), p_collision_result.mSubShapeID1, p_body2.GetID(), p_collision_result.mSubShapeID2);

	bool accepted = true;

	if (const bool *previous = one_way_pairs.getptr(key)) {
		// The pair was already touching: Godot keeps the decision taken when it started touching.
		accepted = *previous;
	} else {
		// The direction that pushes shape 2 out of shape 1, in the plane (Godot's contact normal from A to B's side).
		const Vector2 normal = JoltConv2D::dir_to_godot(p_collision_result.mPenetrationAxis);
		const real_t epsilon = real_t(CMP_EPSILON);

		if (one_way1) {
			// Shape 1 is one-way: shape 2 must be pushed out against shape 1's direction.
			accepted = normal.dot(get_one_way_direction(*object1, *instance1)) <= -epsilon;
		}

		if (accepted && one_way2) {
			// Shape 2 is one-way: shape 1 is pushed out along -normal, which must oppose shape 2's direction.
			accepted = normal.dot(get_one_way_direction(*object2, *instance2)) >= epsilon;
		}
	}

	OneWayDecision decision;
	decision.shape_pair = key;
	// Body 1 has the higher motion type, so it is never the static side unless both are static.
	decision.uncached_body_id = p_body1.GetID();
	decision.accepted = accepted;
	_get_thread_locals().one_way_decisions.push_back(decision);

	return accepted ? JPH::ValidateResult::AcceptContact : JPH::ValidateResult::RejectContact;
}

void JoltContactListener2D::OnContactAdded(const JPH::Body &p_body1, const JPH::Body &p_body2, const JPH::ContactManifold &p_manifold, JPH::ContactSettings &p_settings) {
	_on_contact(p_body1, p_body2, p_manifold, p_settings);
}

void JoltContactListener2D::OnContactPersisted(const JPH::Body &p_body1, const JPH::Body &p_body2, const JPH::ContactManifold &p_manifold, JPH::ContactSettings &p_settings) {
	_on_contact(p_body1, p_body2, p_manifold, p_settings);
}

void JoltContactListener2D::OnContactRemoved(const JPH::SubShapeIDPair &p_shape_pair) {
	_try_remove_area_overlap(p_shape_pair);
}

void JoltContactListener2D::_on_contact(const JPH::Body &p_body1, const JPH::Body &p_body2, const JPH::ContactManifold &p_manifold, JPH::ContactSettings &p_settings) {
	PairResponse response = PairResponse::COLLIDE;
	if (!p_body1.IsSensor() && !p_body2.IsSensor()) {
		response = _get_pair_response(p_body1, p_body2);

		if (response == PairResponse::IGNORE) {
			// OnContactValidate rejects these pairs; this one comes from Jolt's contact cache, validated before a mask,
			// mode or report change. It pushes nothing and is not reported, drawn or counted.
			p_settings.mIsSensor = true;
			return;
		}
	}

	if (response == PairResponse::REPORT_ONLY) {
		// GodotBodyPair2D's report_contacts_only: the contacts are reported and drawn, but neither body is pushed.
		p_settings.mIsSensor = true;
	} else {
		_try_override_collision_response(p_body1, p_body2, response, p_settings);
		_try_apply_surface_velocities(p_body1, p_body2, p_settings);
	}

	_try_add_contacts(p_body1, p_body2, p_manifold, p_settings, response == PairResponse::REPORT_ONLY);
	_try_evaluate_area_overlap(p_body1, p_body2, p_manifold.mSubShapeID1, p_manifold.mSubShapeID2);
	_try_add_debug_contacts(p_body1, p_body2, p_manifold);

	if (!p_body1.IsSensor() && !p_body2.IsSensor()) {
		if (Math::abs(p_manifold.mWorldSpaceNormal.GetZ()) > OUT_OF_PLANE_NORMAL_Z) {
			_get_thread_locals().out_of_plane_count++;
		}
	}
}

bool JoltContactListener2D::_try_override_collision_response(const JPH::Body &p_jolt_body1, const JPH::Body &p_jolt_body2, PairResponse p_response, JPH::ContactSettings &p_settings) {
	if (p_jolt_body1.IsSensor() || p_jolt_body2.IsSensor()) {
		return false;
	}

	if (p_response != PairResponse::COLLIDE) {
		return false;
	}

	if (!p_jolt_body1.IsDynamic() || !p_jolt_body2.IsDynamic()) {
		// One side is static or kinematic: Jolt already gives it infinite mass, and _get_pair_response made sure the
		// dynamic side responds.
		return false;
	}

	const JoltObject2D *object1 = reinterpret_cast<const JoltObject2D *>(p_jolt_body1.GetUserData());
	const JoltObject2D *object2 = reinterpret_cast<const JoltObject2D *>(p_jolt_body2.GetUserData());

	// Godot's one-sided rule between two rigid bodies (PLAN-B 6.2): a body only responds to a body whose layer is in
	// its mask (GodotBodyPair2D's collide_A and collide_B). The other side then acts as if it had infinite mass.
	const bool can_collide1 = object1->can_collide_with(*object2);
	const bool can_collide2 = object2->can_collide_with(*object1);

	if (can_collide1 && !can_collide2) {
		p_settings.mInvMassScale2 = 0.0f;
		p_settings.mInvInertiaScale2 = 0.0f;
	} else if (can_collide2 && !can_collide1) {
		p_settings.mInvMassScale1 = 0.0f;
		p_settings.mInvInertiaScale1 = 0.0f;
	}

	return true;
}

bool JoltContactListener2D::_try_apply_surface_velocities(const JPH::Body &p_jolt_body1, const JPH::Body &p_jolt_body2, JPH::ContactSettings &p_settings) {
	// A static or kinematic body with a constant velocity carries the dynamic bodies touching it (a conveyor,
	// PLAN-B 6.6 and T-B13), as in the 3D module's listener.
	if (p_jolt_body1.IsSensor() || p_jolt_body2.IsSensor()) {
		return false;
	}

	const bool supports_surface_velocity1 = !p_jolt_body1.IsDynamic();
	const bool supports_surface_velocity2 = !p_jolt_body2.IsDynamic();

	if (supports_surface_velocity1 == supports_surface_velocity2) {
		return false;
	}

	const JoltObject2D *object1 = reinterpret_cast<const JoltObject2D *>(p_jolt_body1.GetUserData());
	const JoltObject2D *object2 = reinterpret_cast<const JoltObject2D *>(p_jolt_body2.GetUserData());

	const JoltBody2D *body1 = object1->as_body();
	const JoltBody2D *body2 = object2->as_body();

	if (body1 == nullptr || body2 == nullptr) {
		return false;
	}

	const Vector2 linear_surface_velocity1 = body1->get_linear_surface_velocity();
	const real_t angular_surface_velocity1 = body1->get_angular_surface_velocity();
	const Vector2 linear_surface_velocity2 = body2->get_linear_surface_velocity();
	const real_t angular_surface_velocity2 = body2->get_angular_surface_velocity();

	const bool has_surface_velocity1 = supports_surface_velocity1 && (linear_surface_velocity1 != Vector2() || angular_surface_velocity1 != real_t(0.0));
	const bool has_surface_velocity2 = supports_surface_velocity2 && (linear_surface_velocity2 != Vector2() || angular_surface_velocity2 != real_t(0.0));

	if (has_surface_velocity1 == has_surface_velocity2) {
		return false;
	}

	const JPH::Vec3 linear_velocity1 = JoltConv2D::vec_to_jolt(linear_surface_velocity1);
	const JPH::Vec3 angular_velocity1 = JoltConv2D::angular_velocity_to_jolt(angular_surface_velocity1);

	const JPH::Vec3 linear_velocity2 = JoltConv2D::vec_to_jolt(linear_surface_velocity2);
	const JPH::Vec3 angular_velocity2 = JoltConv2D::angular_velocity_to_jolt(angular_surface_velocity2);

	const JPH::RVec3 com1 = p_jolt_body1.GetCenterOfMassPosition();
	const JPH::RVec3 com2 = p_jolt_body2.GetCenterOfMassPosition();
	const JPH::Vec3 rel_com2 = JPH::Vec3(com2 - com1);

	const JPH::Vec3 angular_linear_velocity2 = rel_com2.Cross(angular_velocity2);
	const JPH::Vec3 total_linear_velocity2 = linear_velocity2 + angular_linear_velocity2;

	p_settings.mRelativeLinearSurfaceVelocity = total_linear_velocity2 - linear_velocity1;
	p_settings.mRelativeAngularSurfaceVelocity = angular_velocity2 - angular_velocity1;

	return true;
}

bool JoltContactListener2D::_try_add_contacts(const JPH::Body &p_jolt_body1, const JPH::Body &p_jolt_body2, const JPH::ContactManifold &p_manifold, const JPH::ContactSettings &p_settings, bool p_report_only) {
	if (p_jolt_body1.IsSensor() || p_jolt_body2.IsSensor()) {
		return false;
	}

	const JoltObject2D *object1 = reinterpret_cast<const JoltObject2D *>(p_jolt_body1.GetUserData());
	const JoltObject2D *object2 = reinterpret_cast<const JoltObject2D *>(p_jolt_body2.GetUserData());

	if (!object1->reports_contacts() && !object2->reports_contacts()) {
		return false;
	}

	const JPH::uint contact_count = p_manifold.mRelativeContactPointsOn1.size();
	if (contact_count == 0) {
		return false;
	}

	// A report-only pair is never solved, so its contacts carry no impulse (GodotBodyPair2D never accumulates one).
	JPH::CollisionEstimationResult collision;
	collision.mFrictionImpulse = JPH::Vec3::sZero();
	collision.mContactImpulse.resize(contact_count);
	for (JPH::uint i = 0; i < contact_count; ++i) {
		collision.mContactImpulse[i] = 0.0f;
	}

	if (!p_report_only) {
		// GodotBodyPair2D applies bounce at any approach speed, so there is no restitution threshold.
		JPH::EstimateCollisionResponse(p_jolt_body1, p_jolt_body2, p_manifold, collision, p_settings, 0.0f, 5u);
	}

	const JPH::Vec3 friction_impulse = collision.mFrictionImpulse / static_cast<float>(contact_count);

	// GodotBodyPair2D reports only points with depth > 0, and its bodies rest at the penetration slop, so a resting point is
	// always reported. The space has no speculative contacts, so Jolt's bodies rest at the slop too; a point whose depth
	// is about zero (a body just touching) can still come out slightly negative from the error of finding it, and is
	// reported as touching, which keeps Godot's behaviour, so this is not a departure. The error has two parts, both in
	// metres and independent of pixels_per_meter: GJK and EPA stop within the collision tolerance on each shape, and the
	// world positions carry float rounding that grows with their distance from the origin (some ulps of it). The sum stays
	// far below the penetration slop (0.3 px by default), so a body that only approaches is not reported.
	const float position_magnitude = JPH::Vec3(p_manifold.mBaseOffset).Length();
	const float touching_tolerance = 2.0f * JPH::cDefaultCollisionTolerance + 8.0f * FLT_EPSILON * position_magnitude;

	const real_t merge_distance = JoltUnits2D::length_to_godot(touching_tolerance);

	Manifold manifold;
	manifold.shape_pair = JPH::SubShapeIDPair(p_jolt_body1.GetID(), p_manifold.mSubShapeID1, p_jolt_body2.GetID(), p_manifold.mSubShapeID2);
	manifold.normal1 = JoltConv2D::dir_to_godot(-p_manifold.mWorldSpaceNormal);
	manifold.depth = JoltUnits2D::length_to_godot(p_manifold.mPenetrationDepth);

	for (JPH::uint i = 0; i < contact_count; ++i) {
		const JPH::Vec3 relative_point1 = p_manifold.mRelativeContactPointsOn1[i];
		const JPH::Vec3 relative_point2 = p_manifold.mRelativeContactPointsOn2[i];

		// Speculative points (the shapes are still apart) are not reported, as in Godot and Box2D (PLAN-B 6.6).
		const float point_depth = (relative_point1 - relative_point2).Dot(p_manifold.mWorldSpaceNormal);
		if (point_depth < -touching_tolerance) {
			continue;
		}

		const JPH::RVec3 world_point1 = p_manifold.mBaseOffset + relative_point1;
		const JPH::RVec3 world_point2 = p_manifold.mBaseOffset + relative_point2;

		const JPH::Vec3 contact_impulse = p_manifold.mWorldSpaceNormal * collision.mContactImpulse[i];
		const JPH::Vec3 combined_impulse = contact_impulse + friction_impulse;

		Contact contact;
		contact.point1 = JoltConv2D::vec_to_godot(world_point1);
		contact.point2 = JoltConv2D::vec_to_godot(world_point2);
		contact.velocity1 = JoltConv2D::vec_to_godot(p_jolt_body1.GetPointVelocity(world_point1));
		contact.velocity2 = JoltConv2D::vec_to_godot(p_jolt_body2.GetPointVelocity(world_point2));
		contact.impulse1 = JoltConv2D::vec_to_godot(-combined_impulse);

		// Shapes are prisms along Z, so a face contact has its points at both ends of the depth, which are one point in
		// the plane. It is reported once, as in Godot, with the impulses of both.
		bool merged = false;
		for (Contact &other : manifold.contacts) {
			if (other.point1.distance_to(contact.point1) <= merge_distance && other.point2.distance_to(contact.point2) <= merge_distance) {
				other.impulse1 += contact.impulse1;
				merged = true;
				break;
			}
		}
		if (!merged) {
			manifold.contacts.push_back(contact);
		}
	}

	if (manifold.contacts.is_empty()) {
		return false;
	}

	_get_thread_locals().manifolds.push_back(manifold);

	return true;
}

bool JoltContactListener2D::_try_add_debug_contacts(const JPH::Body &p_jolt_body1, const JPH::Body &p_jolt_body2, const JPH::ContactManifold &p_manifold) {
	if (max_debug_contacts == 0) {
		return false;
	}

	if (p_jolt_body1.IsSensor() || p_jolt_body2.IsSensor()) {
		return false;
	}

	LocalVector<DebugContact> &tl_debug_contacts = _get_thread_locals().debug_contacts;

	const JPH::SubShapeIDPair shape_pair(p_jolt_body1.GetID(), p_manifold.mSubShapeID1, p_jolt_body2.GetID(), p_manifold.mSubShapeID2);

	const JPH::uint contact_count = p_manifold.mRelativeContactPointsOn1.size();
	for (JPH::uint i = 0; i < contact_count; ++i) {
		const JPH::Vec3 relative_point1 = p_manifold.mRelativeContactPointsOn1[i];
		const JPH::Vec3 relative_point2 = p_manifold.mRelativeContactPointsOn2[i];

		// GodotBodyPair2D draws only penetrating points, both sides of each.
		if ((relative_point1 - relative_point2).Dot(p_manifold.mWorldSpaceNormal) <= 0.0f) {
			continue;
		}

		DebugContact debug_contact;
		debug_contact.shape_pair = shape_pair;
		debug_contact.point1 = JoltConv2D::vec_to_godot(p_manifold.mBaseOffset + relative_point1);
		debug_contact.point2 = JoltConv2D::vec_to_godot(p_manifold.mBaseOffset + relative_point2);
		tl_debug_contacts.push_back(debug_contact);
	}

	return true;
}

bool JoltContactListener2D::_try_evaluate_area_overlap(const JPH::Body &p_jolt_body1, const JPH::Body &p_jolt_body2, const JPH::SubShapeID &p_shape_id1, const JPH::SubShapeID &p_shape_id2) {
	if (!p_jolt_body1.IsSensor() && !p_jolt_body2.IsSensor()) {
		return false;
	}

	const JPH::SubShapeIDPair shape_pair1(p_jolt_body1.GetID(), p_shape_id1, p_jolt_body2.GetID(), p_shape_id2);
	const JPH::SubShapeIDPair shape_pair2(p_jolt_body2.GetID(), p_shape_id2, p_jolt_body1.GetID(), p_shape_id1);

	const JoltObject2D *object1 = reinterpret_cast<const JoltObject2D *>(p_jolt_body1.GetUserData());
	const JoltObject2D *object2 = reinterpret_cast<const JoltObject2D *>(p_jolt_body2.GetUserData());

	const JoltArea2D *area1 = object1->as_area();
	const JoltArea2D *area2 = object2->as_area();

	const JoltBody2D *body1 = object1->as_body();
	const JoltBody2D *body2 = object2->as_body();

	if (area1 != nullptr && area2 != nullptr) {
		_evaluate_area_overlap(area1->can_monitor(*area2), *area1, *area2, shape_pair1);
		_evaluate_area_overlap(area2->can_monitor(*area1), *area2, *area1, shape_pair2);
	} else if (area1 != nullptr && body2 != nullptr) {
		_evaluate_area_overlap(area1->can_interact_with(*body2), *area1, *body2, shape_pair1);
	} else if (area2 != nullptr && body1 != nullptr) {
		_evaluate_area_overlap(area2->can_interact_with(*body1), *area2, *body1, shape_pair2);
	}

	return true;
}

void JoltContactListener2D::_try_remove_area_overlap(const JPH::SubShapeIDPair &p_shape_pair) {
	const JPH::SubShapeIDPair swapped_shape_pair(p_shape_pair.GetBody2ID(), p_shape_pair.GetSubShapeID2(), p_shape_pair.GetBody1ID(), p_shape_pair.GetSubShapeID1());

	if (area_overlaps.has(p_shape_pair)) {
		_get_thread_locals().area_exits.push_back(p_shape_pair);
	}

	if (area_overlaps.has(swapped_shape_pair)) {
		_get_thread_locals().area_exits.push_back(swapped_shape_pair);
	}
}

bool JoltContactListener2D::_have_shapes_changed(const JoltShapedObject2D &p_object) const {
	// The previous shape is kept from a shape change until the end of the next step (JoltSpace2D::_post_step).
	return p_object.get_previous_jolt_shape() != nullptr;
}

void JoltContactListener2D::_evaluate_area_overlap(bool p_can_monitor, const JoltShapedObject2D &p_area, const JoltShapedObject2D &p_other, const JPH::SubShapeIDPair &p_shape_pair) {
	if (p_can_monitor) {
		if (!area_overlaps.has(p_shape_pair)) {
			_get_thread_locals().area_enters.push_back(p_shape_pair);
		} else if (_have_shapes_changed(p_area) || _have_shapes_changed(p_other)) {
			// The shapes of one side changed: a sub-shape id may now belong to another shape (the shape-shifting rule of
			// the 3D module), and even the same shape may have moved to another Godot index (a shape before it was
			// removed). The pair exits and enters again so the area maps it afresh; the area reports only the net
			// change, so a pair whose indices did not change reports nothing, as in GodotArea2D.
			ThreadLocals &tl = _get_thread_locals();
			tl.area_exits.push_back(p_shape_pair);
			tl.area_enters.push_back(p_shape_pair);
		}
	} else if (area_overlaps.has(p_shape_pair)) {
		_get_thread_locals().area_exits.push_back(p_shape_pair);
	}
}

void JoltContactListener2D::_flush_contacts() {
	// One manifold per shape pair: the deepest, as in 3D (a CCD body can report a pair twice in one step). The threads
	// are visited in any order, so equal depths are decided by the manifolds' contents (_is_preferred_manifold).
	HashMap<JPH::SubShapeIDPair, const Manifold *, ShapePairHasher> deepest_manifolds;
	LocalVector<JPH::SubShapeIDPair> shape_pairs;

	for (const ThreadLocals &tl : ThreadLocals::instances) {
		for (const Manifold &manifold : tl.manifolds) {
			const Manifold **deepest_manifold = deepest_manifolds.getptr(manifold.shape_pair);
			if (deepest_manifold == nullptr) {
				deepest_manifolds.insert(manifold.shape_pair, &manifold);
				shape_pairs.push_back(manifold.shape_pair);
			} else if (_is_preferred_manifold(manifold, **deepest_manifold)) {
				*deepest_manifold = &manifold;
			}
		}
	}

	// Sorted, so each body's contacts come in the same order on every run and platform.
	shape_pairs.sort();

	for (const JPH::SubShapeIDPair &shape_pair : shape_pairs) {
		const Manifold &manifold = *deepest_manifolds[shape_pair];

		JoltBody2D *body1 = space->try_get_body(shape_pair.GetBody1ID());
		ERR_CONTINUE(body1 == nullptr);

		JoltBody2D *body2 = space->try_get_body(shape_pair.GetBody2ID());
		ERR_CONTINUE(body2 == nullptr);

		const int shape_index1 = body1->find_shape_index(shape_pair.GetSubShapeID1());
		const int shape_index2 = body2->find_shape_index(shape_pair.GetSubShapeID2());

		for (const Contact &contact : manifold.contacts) {
			// Each body gets the normal that pushes it away from the other, like GodotBodyPair2D.
			// A touching point may be a little apart (_try_add_contacts); it is reported as touching.
			const real_t depth = MAX((contact.point1 - contact.point2).dot(-manifold.normal1), real_t(0.0));
			body1->add_contact(body2, depth, shape_index1, shape_index2, manifold.normal1, contact.point1, contact.point2, contact.velocity1, contact.velocity2, contact.impulse1);
			body2->add_contact(body1, depth, shape_index2, shape_index1, -manifold.normal1, contact.point2, contact.point1, contact.velocity2, contact.velocity1, -contact.impulse1);
		}
	}

	for (ThreadLocals &tl : ThreadLocals::instances) {
		tl.manifolds.clear();
	}
}

void JoltContactListener2D::_flush_area_events() {
	LocalVector<JPH::SubShapeIDPair> exits;
	LocalVector<JPH::SubShapeIDPair> enters;

	for (ThreadLocals &tl : ThreadLocals::instances) {
		for (const JPH::SubShapeIDPair &shape_pair : tl.area_exits) {
			exits.push_back(shape_pair);
		}

		for (const JPH::SubShapeIDPair &shape_pair : tl.area_enters) {
			enters.push_back(shape_pair);
		}

		tl.area_exits.clear();
		tl.area_enters.clear();
	}

	exits.sort();
	enters.sort();

	// Exits must be dispatched before enters, as shape-shifting relies on it. A pair queued twice is dispatched once.
	for (const JPH::SubShapeIDPair &shape_pair : exits) {
		if (area_overlaps.erase(shape_pair)) {
			_dispatch_area_exit(shape_pair);
		}
	}

	for (const JPH::SubShapeIDPair &shape_pair : enters) {
		if (!area_overlaps.has(shape_pair)) {
			area_overlaps.insert(shape_pair);
			_dispatch_area_enter(shape_pair);
		}
	}
}

void JoltContactListener2D::_flush_one_way_pairs() {
	LocalVector<OneWayDecision> decisions;

	for (ThreadLocals &tl : ThreadLocals::instances) {
		for (const OneWayDecision &decision : tl.one_way_decisions) {
			decisions.push_back(decision);
		}

		tl.one_way_decisions.clear();
	}

	// Sorted, so the map is built and the caches invalidated in the same order whatever thread validated each pair.
	decisions.sort_custom<OneWayDecisionComparator>();

	HashMap<JPH::SubShapeIDPair, bool, ShapePairHasher> new_pairs;
	LocalVector<JPH::BodyID> uncached_body_ids;

	for (const OneWayDecision &decision : decisions) {
		bool *accepted = new_pairs.getptr(decision.shape_pair);
		if (accepted == nullptr) {
			new_pairs.insert(decision.shape_pair, decision.accepted);
		} else {
			// A CCD body can validate a pair twice in one step; colliding wins.
			*accepted = *accepted || decision.accepted;
		}

		uncached_body_ids.push_back(decision.uncached_body_id);
	}

	// Only the pairs validated in this step are kept: a pair that is no longer touching is forgotten, and starts over
	// as a new contact (GodotBodyPair2D's prev_collided). Jolt's body-pair cache would skip OnContactValidate for a pair
	// that barely moved and make it look gone, so the cache is turned off for the next step of every body that has a
	// one-way pair (PLAN-B R4). The request is the object's until the next step, so snapshots record it.
	one_way_pairs = std::move(new_pairs);

	for (const JPH::BodyID &body_id : uncached_body_ids) {
		if (JoltObject2D *object = space->try_get_object(body_id)) {
			object->as_shaped()->invalidate_contact_cache();
		}
	}
}

void JoltContactListener2D::_flush_debug_contacts_and_counters() {
	int out_of_plane_step_count = 0;
	LocalVector<DebugContact> step_debug_contacts;

	for (ThreadLocals &tl : ThreadLocals::instances) {
		for (const DebugContact &debug_contact : tl.debug_contacts) {
			step_debug_contacts.push_back(debug_contact);
		}

		out_of_plane_step_count += tl.out_of_plane_count;

		tl.debug_contacts.clear();
		tl.out_of_plane_count = 0;
	}

	// Sorted before the cap, so the same points are drawn, in the same order, whatever thread found each contact. The
	// out-of-plane counter is a sum and needs no order.
	step_debug_contacts.sort_custom<DebugContactComparator>();

	int debug_count = 0;
	for (const DebugContact &debug_contact : step_debug_contacts) {
		if (debug_count < max_debug_contacts) {
			debug_contacts[static_cast<uint32_t>(debug_count)] = debug_contact.point1;
			debug_count++;
		}

		if (debug_count < max_debug_contacts) {
			debug_contacts[static_cast<uint32_t>(debug_count)] = debug_contact.point2;
			debug_count++;
		}

		if (debug_count >= max_debug_contacts) {
			break;
		}
	}

	debug_contact_count = debug_count;

	if (out_of_plane_step_count > 0) {
		out_of_plane_count += static_cast<uint64_t>(out_of_plane_step_count);
		WARN_PRINT_ONCE("Jolt Physics 2D found contacts whose normal points out of the 2D plane. They push nothing in 2D, so the shapes may stay overlapped. "
						"This happens when shapes overlap deeper than the shape half depth; consider increasing physics/jolt_physics_2d/collisions/shape_half_depth.");
	}
}

void JoltContactListener2D::_dispatch_area_enter(const JPH::SubShapeIDPair &p_shape_pair) {
	const JPH::BodyID &body_id1 = p_shape_pair.GetBody1ID();
	const JPH::BodyID &body_id2 = p_shape_pair.GetBody2ID();

	JoltObject2D *object1 = space->try_get_object(body_id1);
	JoltObject2D *object2 = space->try_get_object(body_id2);

	if (object1 == nullptr || object2 == nullptr) {
		return;
	}

	JoltArea2D *area1 = object1->as_area();
	JoltArea2D *area2 = object2->as_area();

	const JPH::SubShapeID &sub_shape_id1 = p_shape_pair.GetSubShapeID1();
	const JPH::SubShapeID &sub_shape_id2 = p_shape_pair.GetSubShapeID2();

	if (area1 != nullptr && area2 != nullptr) {
		area1->area_shape_entered(body_id2, sub_shape_id2, sub_shape_id1);
	} else if (area1 != nullptr && area2 == nullptr) {
		area1->body_shape_entered(body_id2, sub_shape_id2, sub_shape_id1);
	} else if (area1 == nullptr && area2 != nullptr) {
		area2->body_shape_entered(body_id1, sub_shape_id1, sub_shape_id2);
	}
}

void JoltContactListener2D::_dispatch_area_exit(const JPH::SubShapeIDPair &p_shape_pair) {
	const JPH::BodyID &body_id1 = p_shape_pair.GetBody1ID();
	const JPH::BodyID &body_id2 = p_shape_pair.GetBody2ID();

	JoltObject2D *object1 = space->try_get_object(body_id1);
	JoltObject2D *object2 = space->try_get_object(body_id2);

	JoltArea2D *area1 = object1 != nullptr ? object1->as_area() : nullptr;
	JoltArea2D *area2 = object2 != nullptr ? object2->as_area() : nullptr;

	const JPH::SubShapeID &sub_shape_id1 = p_shape_pair.GetSubShapeID1();
	const JPH::SubShapeID &sub_shape_id2 = p_shape_pair.GetSubShapeID2();

	if (area1 != nullptr && area2 != nullptr) {
		area1->area_shape_exited(body_id2, sub_shape_id2, sub_shape_id1);
	} else if (area1 != nullptr && object2 != nullptr) {
		area1->body_shape_exited(body_id2, sub_shape_id2, sub_shape_id1);
	} else if (object1 != nullptr && area2 != nullptr) {
		area2->body_shape_exited(body_id1, sub_shape_id1, sub_shape_id2);
	} else if (area1 != nullptr) {
		// The other object is gone: the area looks the pair up in both of its lists.
		area1->shape_exited(body_id2, sub_shape_id2, sub_shape_id1);
	} else if (area2 != nullptr) {
		area2->shape_exited(body_id1, sub_shape_id1, sub_shape_id2);
	}
}

void JoltContactListener2D::pre_step() {
	debug_contact_count = 0;
}

void JoltContactListener2D::post_step() {
	const MutexLock lock(ThreadLocals::instances_mutex);

	_flush_contacts();
	_flush_area_events();
	_flush_one_way_pairs();
	_flush_debug_contacts_and_counters();
}

Vector<Vector2> JoltContactListener2D::get_debug_contacts() const {
	Vector<Vector2> result;
	result.resize(debug_contact_count);

	Vector2 *write = result.ptrw();
	for (int i = 0; i < debug_contact_count; i++) {
		write[i] = debug_contacts[static_cast<uint32_t>(i)];
	}

	return result;
}

void JoltContactListener2D::set_max_debug_contacts(int p_count) {
	ERR_FAIL_COND(p_count < 0);

	max_debug_contacts = p_count;
	debug_contacts.resize(static_cast<uint32_t>(p_count));
	debug_contact_count = MIN(debug_contact_count, p_count);
}

bool JoltContactListener2D::is_one_way_pair_accepted(const JPH::BodyID &p_body_id1, const JPH::SubShapeID &p_sub_shape_id1, const JPH::BodyID &p_body_id2, const JPH::SubShapeID &p_sub_shape_id2) const {
	// Only pairs that touched in the last step have a decision; any other pair was not accepted (yet).
	const bool *accepted = one_way_pairs.getptr(_make_key(p_body_id1, p_sub_shape_id1, p_body_id2, p_sub_shape_id2));
	return accepted != nullptr && *accepted;
}

// Any change to the bytes written here must bump SNAPSHOT_FORMAT_VERSION in 2d/egp/jolt_rollback_2d.cpp in the same commit.
void JoltContactListener2D::save_rollback_state(JPH::StateRecorder &p_recorder) const {
	LocalVector<JPH::SubShapeIDPair> overlaps;
	overlaps.reserve(area_overlaps.size());
	for (const JPH::SubShapeIDPair &shape_pair : area_overlaps) {
		overlaps.push_back(shape_pair);
	}
	overlaps.sort();

	p_recorder.Write(overlaps.size());
	for (const JPH::SubShapeIDPair &shape_pair : overlaps) {
		write_shape_pair(p_recorder, shape_pair);
	}

	LocalVector<JPH::SubShapeIDPair> one_way_keys;
	one_way_keys.reserve(one_way_pairs.size());
	for (const KeyValue<JPH::SubShapeIDPair, bool> &E : one_way_pairs) {
		one_way_keys.push_back(E.key);
	}
	one_way_keys.sort();

	p_recorder.Write(one_way_keys.size());
	for (const JPH::SubShapeIDPair &shape_pair : one_way_keys) {
		write_shape_pair(p_recorder, shape_pair);

		uint8_t accepted = 0;
		if (*one_way_pairs.getptr(shape_pair)) {
			accepted = 1;
		}
		p_recorder.Write(accepted);
	}

	p_recorder.Write(last_area_arrival);
}

bool JoltContactListener2D::restore_rollback_state(JPH::StateRecorder &p_recorder) {
	ERR_FAIL_COND_V_MSG(space->is_stepping(), false, "Jolt Physics 2D contact state can't be restored while the space is stepping.");

	HashSet<JPH::SubShapeIDPair, ShapePairHasher> new_overlaps;
	HashMap<JPH::SubShapeIDPair, bool, ShapePairHasher> new_one_way_pairs;

	uint32_t overlap_count = 0;
	p_recorder.Read(overlap_count);
	if (read_failed(p_recorder)) {
		return false;
	}

	for (uint32_t i = 0; i < overlap_count; i++) {
		JPH::SubShapeIDPair shape_pair;
		if (!read_shape_pair(p_recorder, shape_pair)) {
			return false;
		}
		new_overlaps.insert(shape_pair);
	}

	uint32_t one_way_count = 0;
	p_recorder.Read(one_way_count);
	if (read_failed(p_recorder)) {
		return false;
	}

	for (uint32_t i = 0; i < one_way_count; i++) {
		JPH::SubShapeIDPair shape_pair;
		if (!read_shape_pair(p_recorder, shape_pair)) {
			return false;
		}

		uint8_t accepted = 0;
		p_recorder.Read(accepted);
		if (read_failed(p_recorder) || accepted > 1) {
			return false;
		}

		new_one_way_pairs.insert(shape_pair, accepted == 1);
	}

	uint64_t new_last_area_arrival = 0;
	p_recorder.Read(new_last_area_arrival);
	if (read_failed(p_recorder)) {
		return false;
	}

	// Nothing collected during a step may survive into the restored state.
	const MutexLock lock(ThreadLocals::instances_mutex);
	for (ThreadLocals &tl : ThreadLocals::instances) {
		tl.manifolds.clear();
		tl.area_enters.clear();
		tl.area_exits.clear();
		tl.one_way_decisions.clear();
		tl.debug_contacts.clear();
		tl.out_of_plane_count = 0;
	}

	area_overlaps = std::move(new_overlaps);
	one_way_pairs = std::move(new_one_way_pairs);
	last_area_arrival = new_last_area_arrival;

	return true;
}
