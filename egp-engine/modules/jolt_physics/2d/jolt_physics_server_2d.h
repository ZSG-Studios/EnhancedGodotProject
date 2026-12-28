/**************************************************************************/
/*  jolt_physics_server_2d.h                                              */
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

#include "egp/jolt_space_egp_2d.h"

#include "core/templates/hash_map.h"
#include "core/templates/local_vector.h"
#include "core/templates/rid_owner.h"
#include "core/templates/self_list.h"
#include "servers/physics_2d/physics_server_2d.h"

class JoltArea2D;
class JoltBody2D;
class JoltJobSystem;
class JoltJoint2D;
class JoltShape2D;
class JoltShapedObject2D;
class JoltSpace2D;
class JoltTempAllocator;

// PhysicsServer2D on Jolt Physics, registered as "Jolt Physics" and the 2D default (PLAN-B). Owned by WP1: the
// dispatch of every PhysicsServer2D method to the 2D objects, RID ownership, frees and the step loop.
class JoltPhysicsServer2D final : public PhysicsServer2D {
	GDCLASS(JoltPhysicsServer2D, PhysicsServer2D)

	inline static JoltPhysicsServer2D *singleton = nullptr;
	// Every live server, oldest first. The static singleton, the C++ entry point, is the newest: when it is destroyed, the
	// one made before it becomes the singleton again. The Engine script singleton follows the oldest instead (the engine's
	// own server). Objects and spaces never use either: they keep the server that made them.
	inline static LocalVector<JoltPhysicsServer2D *> live_servers;

	mutable RID_PtrOwner<JoltSpace2D, true> space_owner;
	mutable RID_PtrOwner<JoltArea2D, true> area_owner;
	mutable RID_PtrOwner<JoltBody2D, true> body_owner{ 65536, 1048576 };
	mutable RID_PtrOwner<JoltShape2D, true> shape_owner;
	mutable RID_PtrOwner<JoltJoint2D, true> joint_owner;

	// Stepped in activation order, so runs repeat exactly (PLAN-B D9).
	LocalVector<JoltSpace2D *> active_spaces;

	// Objects whose shapes changed since the last flush (GodotPhysicsServer2D::pending_shape_update_list). Flushed where
	// Godot flushes it: before a step, and before impulses, axis velocity, motion tests, direct state and frees.
	SelfList<JoltShapedObject2D>::List pending_godot_shape_updates;

	void _flush_godot_shape_updates();

	// For each body RID, the bodies that have it as a collision exception through the server, so freeing it can remove it
	// from their lists. joint_disable_collisions_between_bodies adds its exceptions here too.
	HashMap<RID, LocalVector<RID>> exception_owners;

	void _exception_added(const RID &p_owner, const RID &p_excepted);
	void _exception_removed(const RID &p_owner, const RID &p_excepted);
	void _release_collision_exceptions(const RID &p_freed, const LocalVector<RID> &p_own_exceptions);
	void _detach_space_objects(JoltSpace2D *p_space);

	JoltSpaceEgp2D egp;

	JoltJobSystem *job_system = nullptr;
	JoltTempAllocator *temp_allocator = nullptr;

	bool on_separate_thread = false;
	bool active = true;
	bool flushing_queries = false;
	bool doing_sync = false;

	// True while a space steps, also through `space_step`; frees asked for meanwhile wait (WP6).
	bool stepping = false;

	static void _bind_methods();

	RID _shape_create(PS2DE::ShapeType p_type);

	void _step_space(JoltSpace2D &p_space, float p_step);

	// Runs the frees that had to wait (PLAN-B 6.9).
	void _free_deferred_rids();

	void _free_space(JoltSpace2D *p_space);
	void _free_area(JoltArea2D *p_area);
	void _free_body(JoltBody2D *p_body);
	void _free_shape(JoltShape2D *p_shape);
	void _free_joint(JoltJoint2D *p_joint);

public:
	explicit JoltPhysicsServer2D(bool p_on_separate_thread = false);
	~JoltPhysicsServer2D();
	JoltPhysicsServer2D(const JoltPhysicsServer2D &) = delete;

	// Adds an object to the pending list once (JoltShapedObject2D::_queue_godot_shape_update).
	void queue_godot_shape_update(SelfList<JoltShapedObject2D> *p_element);

	static JoltPhysicsServer2D *get_singleton() { return singleton; }

	virtual RID world_boundary_shape_create() override;
	virtual RID separation_ray_shape_create() override;
	virtual RID segment_shape_create() override;
	virtual RID circle_shape_create() override;
	virtual RID rectangle_shape_create() override;
	virtual RID capsule_shape_create() override;
	virtual RID convex_polygon_shape_create() override;
	virtual RID concave_polygon_shape_create() override;

	virtual void shape_set_data(RID p_shape, const Variant &p_data) override;
	virtual void shape_set_custom_solver_bias(RID p_shape, real_t p_bias) override;

	virtual PS2DE::ShapeType shape_get_type(RID p_shape) const override;
	virtual Variant shape_get_data(RID p_shape) const override;
	virtual real_t shape_get_custom_solver_bias(RID p_shape) const override;

	virtual bool shape_collide(RID p_shape_A, const Transform2D &p_xform_A, const Vector2 &p_motion_A, RID p_shape_B, const Transform2D &p_xform_B, const Vector2 &p_motion_B, Vector2 *r_results, int p_result_max, int &r_result_count) override;

	virtual RID space_create() override;
	virtual void space_set_active(RID p_space, bool p_active) override;
	virtual bool space_is_active(RID p_space) const override;

	virtual void space_set_param(RID p_space, PS2DE::SpaceParameter p_param, real_t p_value) override;
	virtual real_t space_get_param(RID p_space, PS2DE::SpaceParameter p_param) const override;

	virtual PhysicsDirectSpaceState2D *space_get_direct_state(RID p_space) override;

	virtual void space_set_debug_contacts(RID p_space, int p_max_contacts) override;
	virtual Vector<Vector2> space_get_contacts(RID p_space) const override;
	virtual int space_get_contact_count(RID p_space) const override;

	virtual RID area_create() override;

	virtual void area_set_space(RID p_area, RID p_space) override;
	virtual RID area_get_space(RID p_area) const override;

	virtual void area_add_shape(RID p_area, RID p_shape, const Transform2D &p_transform = Transform2D(), bool p_disabled = false) override;
	virtual void area_set_shape(RID p_area, int p_shape_idx, RID p_shape) override;
	virtual void area_set_shape_transform(RID p_area, int p_shape_idx, const Transform2D &p_transform) override;

	virtual int area_get_shape_count(RID p_area) const override;
	virtual RID area_get_shape(RID p_area, int p_shape_idx) const override;
	virtual Transform2D area_get_shape_transform(RID p_area, int p_shape_idx) const override;

	virtual void area_remove_shape(RID p_area, int p_shape_idx) override;
	virtual void area_clear_shapes(RID p_area) override;

	virtual void area_set_shape_disabled(RID p_area, int p_shape_idx, bool p_disabled) override;

	virtual void area_attach_object_instance_id(RID p_area, ObjectID p_id) override;
	virtual ObjectID area_get_object_instance_id(RID p_area) const override;

	virtual void area_attach_canvas_instance_id(RID p_area, ObjectID p_id) override;
	virtual ObjectID area_get_canvas_instance_id(RID p_area) const override;

	virtual void area_set_param(RID p_area, PS2DE::AreaParameter p_param, const Variant &p_value) override;
	virtual void area_set_transform(RID p_area, const Transform2D &p_transform) override;

	virtual Variant area_get_param(RID p_area, PS2DE::AreaParameter p_param) const override;
	virtual Transform2D area_get_transform(RID p_area) const override;

	virtual void area_set_collision_layer(RID p_area, uint32_t p_layer) override;
	virtual uint32_t area_get_collision_layer(RID p_area) const override;

	virtual void area_set_collision_mask(RID p_area, uint32_t p_mask) override;
	virtual uint32_t area_get_collision_mask(RID p_area) const override;

	virtual void area_set_monitorable(RID p_area, bool p_monitorable) override;
	virtual void area_set_pickable(RID p_area, bool p_pickable) override;

	virtual void area_set_monitor_callback(RID p_area, const Callable &p_callback) override;
	virtual void area_set_area_monitor_callback(RID p_area, const Callable &p_callback) override;

	virtual RID body_create() override;

	virtual void body_set_space(RID p_body, RID p_space) override;
	virtual RID body_get_space(RID p_body) const override;

	virtual void body_set_mode(RID p_body, PS2DE::BodyMode p_mode) override;
	virtual PS2DE::BodyMode body_get_mode(RID p_body) const override;

	virtual void body_add_shape(RID p_body, RID p_shape, const Transform2D &p_transform = Transform2D(), bool p_disabled = false) override;
	virtual void body_set_shape(RID p_body, int p_shape_idx, RID p_shape) override;
	virtual void body_set_shape_transform(RID p_body, int p_shape_idx, const Transform2D &p_transform) override;

	virtual int body_get_shape_count(RID p_body) const override;
	virtual RID body_get_shape(RID p_body, int p_shape_idx) const override;
	virtual Transform2D body_get_shape_transform(RID p_body, int p_shape_idx) const override;

	virtual void body_set_shape_disabled(RID p_body, int p_shape_idx, bool p_disabled) override;
	virtual void body_set_shape_as_one_way_collision(RID p_body, int p_shape_idx, bool p_enabled, real_t p_margin = 0, const Vector2 &p_direction = Vector2(0, 1)) override;

	virtual void body_remove_shape(RID p_body, int p_shape_idx) override;
	virtual void body_clear_shapes(RID p_body) override;

	virtual void body_attach_object_instance_id(RID p_body, ObjectID p_id) override;
	virtual ObjectID body_get_object_instance_id(RID p_body) const override;

	virtual void body_attach_canvas_instance_id(RID p_body, ObjectID p_id) override;
	virtual ObjectID body_get_canvas_instance_id(RID p_body) const override;

	virtual void body_set_continuous_collision_detection_mode(RID p_body, PS2DE::CCDMode p_mode) override;
	virtual PS2DE::CCDMode body_get_continuous_collision_detection_mode(RID p_body) const override;

	virtual void body_set_collision_layer(RID p_body, uint32_t p_layer) override;
	virtual uint32_t body_get_collision_layer(RID p_body) const override;

	virtual void body_set_collision_mask(RID p_body, uint32_t p_mask) override;
	virtual uint32_t body_get_collision_mask(RID p_body) const override;

	virtual void body_set_collision_priority(RID p_body, real_t p_priority) override;
	virtual real_t body_get_collision_priority(RID p_body) const override;

	virtual void body_set_param(RID p_body, PS2DE::BodyParameter p_param, const Variant &p_value) override;
	virtual Variant body_get_param(RID p_body, PS2DE::BodyParameter p_param) const override;

	virtual void body_reset_mass_properties(RID p_body) override;

	virtual void body_set_state(RID p_body, PS2DE::BodyState p_state, const Variant &p_value) override;
	virtual Variant body_get_state(RID p_body, PS2DE::BodyState p_state) const override;

	virtual void body_apply_central_impulse(RID p_body, const Vector2 &p_impulse) override;
	virtual void body_apply_torque_impulse(RID p_body, real_t p_torque) override;
	virtual void body_apply_impulse(RID p_body, const Vector2 &p_impulse, const Vector2 &p_position = Vector2()) override;

	virtual void body_apply_central_force(RID p_body, const Vector2 &p_force) override;
	virtual void body_apply_force(RID p_body, const Vector2 &p_force, const Vector2 &p_position = Vector2()) override;
	virtual void body_apply_torque(RID p_body, real_t p_torque) override;

	virtual void body_add_constant_central_force(RID p_body, const Vector2 &p_force) override;
	virtual void body_add_constant_force(RID p_body, const Vector2 &p_force, const Vector2 &p_position = Vector2()) override;
	virtual void body_add_constant_torque(RID p_body, real_t p_torque) override;

	virtual void body_set_constant_force(RID p_body, const Vector2 &p_force) override;
	virtual Vector2 body_get_constant_force(RID p_body) const override;

	virtual void body_set_constant_torque(RID p_body, real_t p_torque) override;
	virtual real_t body_get_constant_torque(RID p_body) const override;

	virtual void body_set_axis_velocity(RID p_body, const Vector2 &p_axis_velocity) override;

	virtual void body_add_collision_exception(RID p_body, RID p_excepted_body) override;
	virtual void body_remove_collision_exception(RID p_body, RID p_excepted_body) override;
	virtual void body_get_collision_exceptions(RID p_body, List<RID> *p_exceptions) override;

	virtual void body_set_max_contacts_reported(RID p_body, int p_contacts) override;
	virtual int body_get_max_contacts_reported(RID p_body) const override;

	virtual void body_set_contacts_reported_depth_threshold(RID p_body, real_t p_threshold) override;
	virtual real_t body_get_contacts_reported_depth_threshold(RID p_body) const override;

	virtual void body_set_omit_force_integration(RID p_body, bool p_omit) override;
	virtual bool body_is_omitting_force_integration(RID p_body) const override;

	virtual void body_set_state_sync_callback(RID p_body, const Callable &p_callable) override;
	virtual void body_set_force_integration_callback(RID p_body, const Callable &p_callable, const Variant &p_udata = Variant()) override;

	virtual bool body_collide_shape(RID p_body, int p_body_shape, RID p_shape, const Transform2D &p_shape_xform, const Vector2 &p_motion, Vector2 *r_results, int p_result_max, int &r_result_count) override;

	virtual void body_set_pickable(RID p_body, bool p_pickable) override;

	virtual PhysicsDirectBodyState2D *body_get_direct_state(RID p_body) override;

	virtual bool body_test_motion(RID p_body, const PS2DT::MotionParameters &p_parameters, PS2DT::MotionResult *r_result = nullptr) override;

	virtual RID joint_create() override;

	virtual void joint_clear(RID p_joint) override;

	virtual void joint_set_param(RID p_joint, PS2DE::JointParam p_param, real_t p_value) override;
	virtual real_t joint_get_param(RID p_joint, PS2DE::JointParam p_param) const override;

	virtual void joint_disable_collisions_between_bodies(RID p_joint, const bool p_disable) override;
	virtual bool joint_is_disabled_collisions_between_bodies(RID p_joint) const override;

	virtual void joint_make_pin(RID p_joint, const Vector2 &p_anchor, RID p_body_a, RID p_body_b = RID()) override;
	virtual void joint_make_groove(RID p_joint, const Vector2 &p_a_groove1, const Vector2 &p_a_groove2, const Vector2 &p_b_anchor, RID p_body_a, RID p_body_b) override;
	virtual void joint_make_damped_spring(RID p_joint, const Vector2 &p_anchor_a, const Vector2 &p_anchor_b, RID p_body_a, RID p_body_b = RID()) override;

	virtual void pin_joint_set_param(RID p_joint, PS2DE::PinJointParam p_param, real_t p_value) override;
	virtual real_t pin_joint_get_param(RID p_joint, PS2DE::PinJointParam p_param) const override;

	virtual void pin_joint_set_flag(RID p_joint, PS2DE::PinJointFlag p_flag, bool p_enabled) override;
	virtual bool pin_joint_get_flag(RID p_joint, PS2DE::PinJointFlag p_flag) const override;

	virtual void damped_spring_joint_set_param(RID p_joint, PS2DE::DampedSpringParam p_param, real_t p_value) override;
	virtual real_t damped_spring_joint_get_param(RID p_joint, PS2DE::DampedSpringParam p_param) const override;

	virtual PS2DE::JointType joint_get_type(RID p_joint) const override;

	virtual void free_rid(RID p_rid) override;

	virtual void set_active(bool p_active) override;
	virtual void init() override;
	virtual void step(real_t p_step) override;
	virtual void sync() override;
	virtual void flush_queries() override;
	virtual void end_sync() override;
	virtual void finish() override;

	virtual bool is_flushing_queries() const override;

	virtual int get_process_info(PS2DE::ProcessInfo p_info) override;

	// Shape lookup for the direct space state queries (WP5), as on the 3D server.
	JoltShape2D *get_shape(const RID &p_rid) const { return shape_owner.get_or_null(p_rid); }
	// Object lookup for the module's tests.
	JoltBody2D *get_body(const RID &p_rid) const { return body_owner.get_or_null(p_rid); }
	JoltArea2D *get_area(const RID &p_rid) const { return area_owner.get_or_null(p_rid); }

	bool is_active() const { return active; }
	bool is_on_separate_thread() const { return on_separate_thread; }

	// EGP extras (PLAN-B 6.9, PLAN-C D4), bound for scripts and C#. Scripts reach them
	// through the Engine singleton "JoltPhysicsServer2D" (the "PhysicsServer2D" singleton is a PhysicsServer2DWrapMT),
	// and must call them on the server's thread.
	PackedByteArray space_snapshot(RID p_space);
	bool space_restore(RID p_space, const PackedByteArray &p_bytes);
	bool space_step(RID p_space, real_t p_step);
	uint64_t space_get_state_hash(RID p_space);
	Array space_get_body_move_events(RID p_space) const;
	void body_set_user_data(RID p_body, const Variant &p_user_data);
	Variant body_get_user_data(RID p_body) const;
};
