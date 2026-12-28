/**************************************************************************/
/*  jolt_area_2d.h                                                        */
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

#pragma once

#include "jolt_shaped_object_2d.h"

#include "core/templates/hash_map.h"
#include "core/templates/local_vector.h"
#include "core/templates/self_list.h"
#include "core/variant/callable.h"
#include "core/variant/variant.h"
#include "servers/physics_2d/physics_server_2d_enums.h"

#include <Jolt/Jolt.h>

#include <Jolt/Physics/Body/BodyID.h>
#include <Jolt/Physics/Collision/Shape/SubShapeID.h>

// A 2D area: a Jolt sensor that reports overlaps and overrides gravity and damping.
// Contract: WP1 owns this header. WP4 owns jolt_area_2d.cpp (overlap events, override application).
// All values are in Godot units (pixels, seconds).
class JoltArea2D final : public JoltShapedObject2D {
public:
	typedef PS2DE::AreaSpaceOverrideMode OverrideMode;

private:
	struct BodyIDHasher {
		static uint32_t hash(const JPH::BodyID &p_id) { return hash_fmix32(p_id.GetIndexAndSequenceNumber()); }
	};

	struct ShapeIDPair {
		JPH::SubShapeID other;
		JPH::SubShapeID self;

		ShapeIDPair(JPH::SubShapeID p_other, JPH::SubShapeID p_self) :
				other(p_other), self(p_self) {}

		static uint32_t hash(const ShapeIDPair &p_pair) {
			uint32_t hash = hash_murmur3_one_32(p_pair.other.GetValue());
			hash = hash_murmur3_one_32(p_pair.self.GetValue(), hash);
			return hash_fmix32(hash);
		}

		friend bool operator==(const ShapeIDPair &p_lhs, const ShapeIDPair &p_rhs) {
			return (p_lhs.other == p_rhs.other) && (p_lhs.self == p_rhs.self);
		}
	};

	struct ShapeIndexPair {
		int other = -1;
		int self = -1;

		ShapeIndexPair() = default;

		ShapeIndexPair(int p_other, int p_self) :
				other(p_other), self(p_self) {}

		static uint32_t hash(const ShapeIndexPair &p_pair) {
			uint32_t hash = hash_murmur3_one_32(static_cast<uint32_t>(p_pair.other));
			hash = hash_murmur3_one_32(static_cast<uint32_t>(p_pair.self), hash);
			return hash_fmix32(hash);
		}

		friend bool operator==(const ShapeIndexPair &p_lhs, const ShapeIndexPair &p_rhs) {
			return (p_lhs.other == p_rhs.other) && (p_lhs.self == p_rhs.self);
		}
	};

	struct Overlap {
		HashMap<ShapeIDPair, ShapeIndexPair, ShapeIDPair> shape_pairs;
		HashMap<ShapeIndexPair, int, ShapeIndexPair> ref_counts;
		LocalVector<ShapeIndexPair> pending_added;
		LocalVector<ShapeIndexPair> pending_removed;
		RID rid;
		ObjectID instance_id;

		// For a body: when this area last joined the body's area list (JoltContactListener2D::take_area_arrival), so
		// the body can keep areas of equal priority in arrival order, also after a rollback restore.
		uint64_t arrival = 0;
	};

	typedef HashMap<JPH::BodyID, Overlap, BodyIDHasher> OverlapsById;

	SelfList<JoltArea2D> call_queries_element;

	OverlapsById bodies_by_id;
	OverlapsById areas_by_id;

	Vector2 gravity_vector = Vector2(0, 1);

	Callable body_monitor_callback;
	Callable area_monitor_callback;

	real_t priority = real_t(0.0);
	real_t gravity = real_t(980.0);
	real_t point_gravity_distance = real_t(0.0);
	real_t linear_damp = real_t(0.1);
	real_t angular_damp = real_t(1.0);

	OverrideMode gravity_mode = PS2DE::AREA_SPACE_OVERRIDE_DISABLED;
	OverrideMode linear_damp_mode = PS2DE::AREA_SPACE_OVERRIDE_DISABLED;
	OverrideMode angular_damp_mode = PS2DE::AREA_SPACE_OVERRIDE_DISABLED;

	bool monitorable = false;
	bool point_gravity = false;

	virtual JPH::BroadPhaseLayer _get_broad_phase_layer() const override;
	virtual JPH::ObjectLayer _get_object_layer() const override;

	virtual JPH::EMotionType _get_motion_type() const override { return JPH::EMotionType::Kinematic; }

	// An area that overrides gravity or damping must stay awake too, monitoring or not: when nothing is awake, Jolt's step
	// reports every contact of the step before as removed, so a sleeping area would drop its sleeping bodies and wake them.
	bool _should_sleep() const { return !is_monitoring() && gravity_mode == PS2DE::AREA_SPACE_OVERRIDE_DISABLED && linear_damp_mode == PS2DE::AREA_SPACE_OVERRIDE_DISABLED && angular_damp_mode == PS2DE::AREA_SPACE_OVERRIDE_DISABLED; }

	virtual void _add_to_space() override;

	void _enqueue_call_queries();
	void _dequeue_call_queries();

	void _remove_all_overlaps();

	void _update_sleeping();

	virtual void _space_changing() override;
	virtual void _space_changed() override;
	virtual bool _is_godot_static() const override;

	void _events_changed();

public:
	JoltArea2D();

	void set_transform(const Transform2D &p_transform);

	Variant get_param(PS2DE::AreaParameter p_param) const;
	void set_param(PS2DE::AreaParameter p_param, const Variant &p_value);

	bool has_body_monitor_callback() const { return !body_monitor_callback.is_null(); }
	void set_body_monitor_callback(const Callable &p_callback);

	bool has_area_monitor_callback() const { return !area_monitor_callback.is_null(); }
	void set_area_monitor_callback(const Callable &p_callback);

	bool is_monitoring_bodies() const { return has_body_monitor_callback(); }
	bool is_monitoring_areas() const { return has_area_monitor_callback(); }
	bool is_monitoring() const { return is_monitoring_bodies() || is_monitoring_areas(); }

	bool is_monitorable() const { return monitorable; }
	void set_monitorable(bool p_monitorable);

	bool can_monitor(const JoltBody2D &p_other) const;
	bool can_monitor(const JoltArea2D &p_other) const;

	virtual bool can_interact_with(const JoltBody2D &p_other) const override;
	virtual bool can_interact_with(const JoltArea2D &p_other) const override;

	virtual Vector2 get_velocity_at_position(const Vector2 &) const override { return Vector2(); }

	virtual bool reports_contacts() const override { return false; }

	real_t get_priority() const { return priority; }
	void set_priority(real_t p_priority);

	real_t get_gravity() const { return gravity; }
	void set_gravity(real_t p_gravity);

	bool is_point_gravity() const { return point_gravity; }
	void set_point_gravity(bool p_enabled);

	real_t get_point_gravity_distance() const { return point_gravity_distance; }
	void set_point_gravity_distance(real_t p_distance);

	real_t get_linear_damp() const { return linear_damp; }
	void set_linear_damp(real_t p_damp);

	real_t get_angular_damp() const { return angular_damp; }
	void set_angular_damp(real_t p_damp);

	OverrideMode get_gravity_mode() const { return gravity_mode; }
	void set_gravity_mode(OverrideMode p_mode);

	OverrideMode get_linear_damp_mode() const { return linear_damp_mode; }
	void set_linear_damp_mode(OverrideMode p_mode);

	OverrideMode get_angular_damp_mode() const { return angular_damp_mode; }
	void set_angular_damp_mode(OverrideMode p_mode);

	Vector2 get_gravity_vector() const { return gravity_vector; }
	void set_gravity_vector(const Vector2 &p_vector);

	// Gravity (pixels per second squared) this area applies at a global position.
	Vector2 compute_gravity(const Vector2 &p_position) const;

	// Overlap events from the contact listener (WP4). Shape ids are Jolt sub-shape ids on the two bodies.
	void body_shape_entered(const JPH::BodyID &p_body_id, const JPH::SubShapeID &p_other_shape_id, const JPH::SubShapeID &p_self_shape_id);
	bool body_shape_exited(const JPH::BodyID &p_body_id, const JPH::SubShapeID &p_other_shape_id, const JPH::SubShapeID &p_self_shape_id);

	void area_shape_entered(const JPH::BodyID &p_body_id, const JPH::SubShapeID &p_other_shape_id, const JPH::SubShapeID &p_self_shape_id);
	bool area_shape_exited(const JPH::BodyID &p_body_id, const JPH::SubShapeID &p_other_shape_id, const JPH::SubShapeID &p_self_shape_id);

	bool shape_exited(const JPH::BodyID &p_body_id, const JPH::SubShapeID &p_other_shape_id, const JPH::SubShapeID &p_self_shape_id);

	void call_queries();

	// When this area last joined the area list of the body, 0 if it never did. Areas of equal priority are listed by
	// it, earliest first: the arrival order at runtime and after a rollback restore alike.
	uint64_t get_body_arrival(const JPH::BodyID &p_body_id) const;

	// Rollback (WP6): the overlaps by Jolt body and sub-shape id in first-enter order, with their shape index pairs,
	// reported counts, arrival in the bodies' area lists and the queued, not yet reported events. Restoring fires no
	// monitor callback; the restored queue is reported by the next flush.
	virtual void save_rollback_state(JPH::StateRecorder &p_recorder) const override;
	virtual bool restore_rollback_state(JPH::StateRecorder &p_recorder) override;

	virtual bool has_custom_center_of_mass() const override { return false; }
	virtual Vector2 get_center_of_mass_custom() const override { return Vector2(); }

	// Folds this area's value into `p_value` according to `p_mode`. Returns true when later areas must not change it
	// (REPLACE and COMBINE_REPLACE), as in the 3D module.
	template <typename TValue, typename TGetter>
	bool apply_override(TValue &p_value, OverrideMode p_mode, TGetter &&p_getter) const {
		switch (p_mode) {
			case PS2DE::AREA_SPACE_OVERRIDE_DISABLED: {
				return false;
			}
			case PS2DE::AREA_SPACE_OVERRIDE_COMBINE: {
				p_value += p_getter();
				return false;
			}
			case PS2DE::AREA_SPACE_OVERRIDE_COMBINE_REPLACE: {
				p_value += p_getter();
				return true;
			}
			case PS2DE::AREA_SPACE_OVERRIDE_REPLACE: {
				p_value = p_getter();
				return true;
			}
			case PS2DE::AREA_SPACE_OVERRIDE_REPLACE_COMBINE: {
				p_value = p_getter();
				return false;
			}
			default: {
				ERR_FAIL_V_MSG(false, vformat("Unhandled override mode: '%d'. This should not happen. Please report this.", static_cast<int>(p_mode)));
			}
		}
	}
};
