/**************************************************************************/
/*  jolt_body_2d.h                                                        */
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

#include "core/templates/local_vector.h"
#include "core/templates/self_list.h"
#include "core/variant/callable.h"
#include "core/variant/variant.h"
#include "servers/physics_2d/physics_server_2d_enums.h"

#include <Jolt/Jolt.h>

#include <Jolt/Physics/Body/AllowedDOFs.h>
#include <Jolt/Physics/Body/MassProperties.h>
#include <Jolt/Physics/StateRecorder.h>

class JoltArea2D;
class JoltJoint2D;
class JoltPhysicsDirectBodyState2D;

// A 2D physics body (static, kinematic, rigid or rigid-linear).
// Contract: WP1 owns this header. WP3 owns jolt_body_2d.cpp and fills in the behaviour behind it.
// All values are in Godot units (pixels, radians, seconds); conversion to metres happens inside.
class JoltBody2D final : public JoltShapedObject2D {
public:
	typedef PS2DE::BodyDampMode DampMode;

	struct Contact {
		Vector2 normal;
		Vector2 position;
		Vector2 collider_position;
		Vector2 velocity;
		Vector2 collider_velocity;
		Vector2 impulse;
		ObjectID collider_id;
		RID collider_rid;
		real_t depth = real_t(0.0);
		int shape_index = 0;
		int collider_shape_index = 0;
	};

private:
	friend class JoltBodyActivationListener2D;

	SelfList<JoltBody2D> call_queries_element;

	LocalVector<RID> exceptions;
	LocalVector<Contact> contacts;
	LocalVector<JoltArea2D *> areas;
	LocalVector<uint32_t> area_ref_counts; // Parallel to areas: add_area calls not yet matched by remove_area, as GodotBody2D counts.
	LocalVector<JoltJoint2D *> joints;

	Variant custom_integration_userdata;

	Transform2D kinematic_transform;

	Vector2 center_of_mass_custom;
	Vector2 constant_force;
	Vector2 surface_linear_velocity; // Static and kinematic bodies: Godot's constant linear velocity, in px/s.
	Vector2 total_gravity;

	Callable state_sync_callback;
	Callable custom_integration_callback;

	JoltPhysicsDirectBodyState2D *direct_state = nullptr;

	PS2DE::BodyMode mode = PS2DE::BODY_MODE_RIGID;
	PS2DE::CCDMode ccd_mode = PS2DE::CCD_MODE_DISABLED;

	DampMode linear_damp_mode = PS2DE::BODY_DAMP_MODE_COMBINE;
	DampMode angular_damp_mode = PS2DE::BODY_DAMP_MODE_COMBINE;

	real_t mass = real_t(1.0);
	real_t inertia = real_t(0.0); // Zero means computed from the shapes (Godot 2D formulas, PLAN-B D7).
	real_t constant_torque = real_t(0.0);
	real_t surface_angular_velocity = real_t(0.0); // Static and kinematic bodies: Godot's constant angular velocity.
	real_t gravity_scale = real_t(1.0);
	real_t linear_damp = real_t(0.0);
	real_t angular_damp = real_t(0.0);
	real_t total_linear_damp = real_t(0.0);
	real_t total_angular_damp = real_t(0.0);
	real_t collision_priority = real_t(1.0);
	real_t contacts_reported_depth_threshold = real_t(0.0);

	int contact_count = 0;

	// Seconds the body has been below the space's sleep thresholds (GodotBody2D::still_time).
	real_t still_time = real_t(0.0);

	// The velocities the body had when the space put it to sleep by Godot's rule (save_sleep_velocities). Godot keeps a
	// sleeping body's velocities; Jolt zeroes them when it deactivates the body, so they are kept here, added to what the
	// body reports while the flag is set, and added back to the body when it is next active.
	Vector2 sleep_linear_velocity;
	real_t sleep_angular_velocity = real_t(0.0);
	bool has_sleep_velocities = false;

	uint16_t default_area_changed_count = 0;

	bool sleep_allowed = true;
	bool sleep_initially = false;
	bool custom_center_of_mass = false;
	bool custom_integrator = false;
	bool kinematic_teleport_pending = true; // The first transform after becoming kinematic teleports, as in Godot.

	virtual JPH::BroadPhaseLayer _get_broad_phase_layer() const override;
	virtual JPH::ObjectLayer _get_object_layer() const override;

	virtual JPH::EMotionType _get_motion_type() const override;

	virtual void _add_to_space() override;

	bool _should_call_queries() const { return !state_sync_callback.is_null() || !custom_integration_callback.is_null(); }
	void _enqueue_call_queries();
	void _dequeue_call_queries();

	JPH::EAllowedDOFs _calculate_allowed_dofs() const;

	JPH::MassProperties _calculate_mass_properties() const;

	void _update_mass_properties();
	void _update_sleep_allowed();
	void _restore_sleep_velocities();
	void _update_group_filter();
	void _insert_area_by_priority(JoltArea2D *p_area, uint32_t p_ref_count);

	void _mode_changed();
	virtual void _shapes_committed() override;
	virtual void _space_changing() override;
	virtual void _space_changed() override;
	virtual bool _is_godot_static() const override { return is_static(); }
	void _exceptions_changed();

public:
	JoltBody2D();
	virtual ~JoltBody2D() override;

	void set_transform(const Transform2D &p_transform);

	Variant get_state(PS2DE::BodyState p_state) const;
	void set_state(PS2DE::BodyState p_state, const Variant &p_value);

	Variant get_param(PS2DE::BodyParameter p_param) const;
	void set_param(PS2DE::BodyParameter p_param, const Variant &p_value);

	bool has_state_sync_callback() const { return !state_sync_callback.is_null(); }
	void set_state_sync_callback(const Callable &p_callback);

	bool has_custom_integration_callback() const { return !custom_integration_callback.is_null(); }
	void set_custom_integration_callback(const Callable &p_callback, const Variant &p_userdata);

	bool has_custom_integrator() const { return custom_integrator; }
	void set_custom_integrator(bool p_enabled);

	bool is_sleeping() const;
	void set_is_sleeping(bool p_enabled);
	void put_to_sleep() { set_is_sleeping(true); }
	void wake_up() { set_is_sleeping(false); }

	// Called by the space just before it puts the body to sleep by Godot's rule (JoltSpace2D::_update_sleep). Godot's
	// GodotBody2D::set_active(false) keeps the velocities, which Jolt's deactivation clears: they are kept, reported
	// while the body sleeps, and given back when it wakes, however it wakes.
	void save_sleep_velocities();

	// The body's velocities, with those it had when the space put it to sleep (they hide JoltShapedObject2D's).
	Vector2 get_linear_velocity() const;
	real_t get_angular_velocity() const;

	bool is_sleep_allowed() const { return sleep_allowed; }

	// GodotBody2D::sleep_test: true once the body has been still for longer than p_time_to_sleep. Static and kinematic
	// bodies always pass; a body that may not sleep never does.
	bool sleep_test(real_t p_step, real_t p_linear_threshold, real_t p_angular_threshold, real_t p_time_to_sleep);

	const LocalVector<JoltJoint2D *> &get_joints() const { return joints; }
	bool is_sleep_actually_allowed() const;
	void set_is_sleep_allowed(bool p_enabled);

	real_t get_inverse_mass() const;
	real_t get_inverse_inertia() const;

	void set_linear_velocity(const Vector2 &p_velocity);
	void set_angular_velocity(real_t p_velocity);
	void set_axis_velocity(const Vector2 &p_axis_velocity);

	virtual Vector2 get_velocity_at_position(const Vector2 &p_position) const override;

	// Surface velocity of a static or kinematic body (constant_linear_velocity, in px/s; constant_angular_velocity, in
	// rad/s), which the contact listener applies to bodies touching it. Zero for rigid bodies.
	Vector2 get_linear_surface_velocity() const { return is_static() || is_kinematic() ? surface_linear_velocity : Vector2(); }
	real_t get_angular_surface_velocity() const { return is_static() || is_kinematic() ? surface_angular_velocity : real_t(0.0); }

	virtual bool has_custom_center_of_mass() const override { return custom_center_of_mass; }
	virtual Vector2 get_center_of_mass_custom() const override { return center_of_mass_custom; }
	void set_center_of_mass_custom(const Vector2 &p_center_of_mass);

	int get_max_contacts_reported() const { return static_cast<int>(contacts.size()); }
	void set_max_contacts_reported(int p_count);

	real_t get_contacts_reported_depth_threshold() const { return contacts_reported_depth_threshold; }
	void set_contacts_reported_depth_threshold(real_t p_threshold) { contacts_reported_depth_threshold = p_threshold; }

	int get_contact_count() const { return contact_count; }
	const Contact &get_contact(int p_index) const { return contacts[p_index]; }

	virtual bool reports_contacts() const override { return !contacts.is_empty(); }

	// Called by the contact listener (WP4) for each reported contact, in Godot units.
	void add_contact(const JoltBody2D *p_collider, real_t p_depth, int p_shape_index, int p_collider_shape_index, const Vector2 &p_normal, const Vector2 &p_position, const Vector2 &p_collider_position, const Vector2 &p_velocity, const Vector2 &p_collider_velocity, const Vector2 &p_impulse);

	void reset_mass_properties();

	void apply_force(const Vector2 &p_force, const Vector2 &p_position);
	void apply_central_force(const Vector2 &p_force);
	void apply_impulse(const Vector2 &p_impulse, const Vector2 &p_position);
	void apply_central_impulse(const Vector2 &p_impulse);
	void apply_torque(real_t p_torque);
	void apply_torque_impulse(real_t p_impulse);

	void add_constant_central_force(const Vector2 &p_force);
	void add_constant_force(const Vector2 &p_force, const Vector2 &p_position);
	void add_constant_torque(real_t p_torque);

	Vector2 get_constant_force() const { return constant_force; }
	void set_constant_force(const Vector2 &p_force);

	real_t get_constant_torque() const { return constant_torque; }
	void set_constant_torque(real_t p_torque);

	void add_collision_exception(const RID &p_excepted_body);
	void remove_collision_exception(const RID &p_excepted_body);
	bool has_collision_exception(const RID &p_excepted_body) const;

	const LocalVector<RID> &get_collision_exceptions() const { return exceptions; }

	// Areas overlapping this body, kept by the area code (WP4) for gravity and damping overrides.
	// p_wake false leaves the sleep state alone, for a rollback restore that has already restored it.
	void add_area(JoltArea2D *p_area, bool p_wake = true);
	void remove_area(JoltArea2D *p_area, bool p_wake = true);
	void update_area(JoltArea2D *p_area, bool p_priority_changed = false);

	void add_joint(JoltJoint2D *p_joint);
	void remove_joint(JoltJoint2D *p_joint);

	void call_queries();

	// Integrates gravity, damping and forces before Jolt's step (PLAN-B D8).
	virtual void pre_step(float p_step) override;

	// GodotCollisionObject2D::_shape_changed: the shapes move in the broad phase, then the mass is shared again by their
	// new rects (GodotBody2D::update_mass_properties).
	virtual void godot_shape_changed() override;

	// GodotBody2D::integrate_velocities: a rigid body that was awake for a step has only its rotation and origin after
	// it, so any scale, skew or reflection it had goes. Called by the space after each step.
	void integrate_transform();

	// Called from the body activation listener, on Jolt's threads, while stepping.
	void on_wake_up();

	JoltPhysicsDirectBodyState2D *get_direct_state();

	PS2DE::BodyMode get_mode() const { return mode; }
	void set_mode(PS2DE::BodyMode p_mode);

	bool is_static() const { return mode == PS2DE::BODY_MODE_STATIC; }
	bool is_kinematic() const { return mode == PS2DE::BODY_MODE_KINEMATIC; }
	bool is_rigid_free() const { return mode == PS2DE::BODY_MODE_RIGID; }
	bool is_rigid_linear() const { return mode == PS2DE::BODY_MODE_RIGID_LINEAR; }
	bool is_rigid() const { return is_rigid_free() || is_rigid_linear(); }

	PS2DE::CCDMode get_ccd_mode() const { return ccd_mode; }
	void set_ccd_mode(PS2DE::CCDMode p_mode);

	real_t get_mass() const { return mass; }
	void set_mass(real_t p_mass);

	real_t get_inertia() const { return inertia; }
	void set_inertia(real_t p_inertia);

	real_t get_bounce() const;
	void set_bounce(real_t p_bounce);

	real_t get_friction() const;
	void set_friction(real_t p_friction);

	real_t get_gravity_scale() const { return gravity_scale; }
	void set_gravity_scale(real_t p_scale);

	Vector2 get_total_gravity() const { return total_gravity; }

	real_t get_linear_damp() const { return linear_damp; }
	void set_linear_damp(real_t p_damp);

	real_t get_angular_damp() const { return angular_damp; }
	void set_angular_damp(real_t p_damp);

	real_t get_total_linear_damp() const { return total_linear_damp; }
	real_t get_total_angular_damp() const { return total_angular_damp; }

	real_t get_collision_priority() const { return collision_priority; }
	void set_collision_priority(real_t p_priority) { collision_priority = p_priority; }

	DampMode get_linear_damp_mode() const { return linear_damp_mode; }
	void set_linear_damp_mode(DampMode p_mode);

	DampMode get_angular_damp_mode() const { return angular_damp_mode; }
	void set_angular_damp_mode(DampMode p_mode);

	// Velocity at a global position of whatever this body stands on, for the motion queries (WP5).
	Vector2 get_collider_velocity_at(const Vector2 &p_position) const { return get_velocity_at_position(p_position); }

	virtual bool can_interact_with(const JoltBody2D &p_other) const override;
	virtual bool can_interact_with(const JoltArea2D &p_other) const override;

	// Adapter state Jolt's SaveState does not hold (WP6 rollback): constant force and torque, the kinematic target, the
	// surface velocity and the sleep, integrator and first-kinematic-teleport flags. The areas own the overlap set and restore it after the bodies.
	// Called only between steps; restoring fires no callbacks and changes nothing when the bytes cannot be read.
	virtual void save_rollback_state(JPH::StateRecorder &p_recorder) const override;
	virtual bool restore_rollback_state(JPH::StateRecorder &p_recorder) override;
};
