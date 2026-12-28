/**************************************************************************/
/*  physics_server_2d_dummy.h                                             */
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

#include "servers/physics_2d/direct_states/physics_direct_body_state_2d.h"
#include "servers/physics_2d/direct_states/physics_direct_space_state_2d.h"
#include "servers/physics_2d/physics_server_2d.h"

class PhysicsDirectBodyState2DDummy : public PhysicsDirectBodyState2D {
	GDCLASS(PhysicsDirectBodyState2DDummy, PhysicsDirectBodyState2D);

	PhysicsDirectSpaceState2D *space_state_dummy = nullptr;

public:
	virtual Vector2 get_total_gravity() const override { return Vector2(); }
	virtual real_t get_total_linear_damp() const override { return 0; }
	virtual real_t get_total_angular_damp() const override { return 0; }

	virtual Vector2 get_center_of_mass() const override { return Vector2(); }
	virtual Vector2 get_center_of_mass_local() const override { return Vector2(); }
	virtual real_t get_inverse_mass() const override { return 0; }
	virtual real_t get_inverse_inertia() const override { return 0; }

	virtual void set_linear_velocity([[maybe_unused]] const Vector2 &p_velocity) override {}
	virtual Vector2 get_linear_velocity() const override { return Vector2(); }

	virtual void set_angular_velocity([[maybe_unused]] real_t p_velocity) override {}
	virtual real_t get_angular_velocity() const override { return 0; }

	virtual void set_transform([[maybe_unused]] const Transform2D &p_transform) override {}
	virtual Transform2D get_transform() const override { return Transform2D(); }

	virtual Vector2 get_velocity_at_local_position([[maybe_unused]] const Vector2 &p_position) const override { return Vector2(); }

	virtual void apply_central_impulse([[maybe_unused]] const Vector2 &p_impulse) override {}
	virtual void apply_torque_impulse([[maybe_unused]] real_t p_torque) override {}
	virtual void apply_impulse([[maybe_unused]] const Vector2 &p_impulse, [[maybe_unused]] const Vector2 &p_position = Vector2()) override {}

	virtual void apply_central_force([[maybe_unused]] const Vector2 &p_force) override {}
	virtual void apply_force([[maybe_unused]] const Vector2 &p_force, [[maybe_unused]] const Vector2 &p_position = Vector2()) override {}
	virtual void apply_torque([[maybe_unused]] real_t p_torque) override {}

	virtual void add_constant_central_force([[maybe_unused]] const Vector2 &p_force) override {}
	virtual void add_constant_force([[maybe_unused]] const Vector2 &p_force, [[maybe_unused]] const Vector2 &p_position = Vector2()) override {}
	virtual void add_constant_torque([[maybe_unused]] real_t p_torque) override {}

	virtual void set_constant_force([[maybe_unused]] const Vector2 &p_force) override {}
	virtual Vector2 get_constant_force() const override { return Vector2(); }

	virtual void set_constant_torque([[maybe_unused]] real_t p_torque) override {}
	virtual real_t get_constant_torque() const override { return 0; }

	virtual void set_sleep_state([[maybe_unused]] bool p_enable) override {}
	virtual bool is_sleeping() const override { return false; }

	virtual void set_collision_layer([[maybe_unused]] uint32_t p_layer) override {}
	virtual uint32_t get_collision_layer() const override { return 0; }

	virtual void set_collision_mask([[maybe_unused]] uint32_t p_mask) override {}
	virtual uint32_t get_collision_mask() const override { return 0; }

	virtual int get_contact_count() const override { return 0; }

	virtual Vector2 get_contact_local_position([[maybe_unused]] int p_contact_idx) const override { return Vector2(); }
	virtual Vector2 get_contact_local_normal([[maybe_unused]] int p_contact_idx) const override { return Vector2(); }
	virtual int get_contact_local_shape([[maybe_unused]] int p_contact_idx) const override { return 0; }
	virtual Vector2 get_contact_local_velocity_at_position([[maybe_unused]] int p_contact_idx) const override { return Vector2(); }

	virtual RID get_contact_collider([[maybe_unused]] int p_contact_idx) const override { return RID(); }
	virtual Vector2 get_contact_collider_position([[maybe_unused]] int p_contact_idx) const override { return Vector2(); }
	virtual ObjectID get_contact_collider_id([[maybe_unused]] int p_contact_idx) const override { return ObjectID(); }
	virtual Object *get_contact_collider_object([[maybe_unused]] int p_contact_idx) const override { return nullptr; }
	virtual int get_contact_collider_shape([[maybe_unused]] int p_contact_idx) const override { return 0; }
	virtual Vector2 get_contact_collider_velocity_at_position([[maybe_unused]] int p_contact_idx) const override { return Vector2(); }
	virtual Vector2 get_contact_impulse([[maybe_unused]] int p_contact_idx) const override { return Vector2(); }

	virtual real_t get_step() const override { return 0; }
	virtual void integrate_forces() override {}

	virtual RequiredResult<PhysicsDirectSpaceState2D> get_space_state() override { return space_state_dummy; }

	PhysicsDirectBodyState2DDummy(PhysicsDirectSpaceState2D *p_space_state_dummy) {
		space_state_dummy = p_space_state_dummy;
	}
};

class PhysicsDirectSpaceState2DDummy : public PhysicsDirectSpaceState2D {
	GDCLASS(PhysicsDirectSpaceState2DDummy, PhysicsDirectSpaceState2D);

public:
	virtual bool intersect_ray([[maybe_unused]] const PS2DT::RayParameters &p_parameters, [[maybe_unused]] PS2DT::RayResult &r_result) override { return false; }

	virtual int intersect_point([[maybe_unused]] const PS2DT::PointParameters &p_parameters, [[maybe_unused]] PS2DT::ShapeResult *r_results, [[maybe_unused]] int p_result_max) override { return 0; }

	virtual int intersect_shape([[maybe_unused]] const PS2DT::ShapeParameters &p_parameters, [[maybe_unused]] PS2DT::ShapeResult *r_results, [[maybe_unused]] int p_result_max) override { return 0; }
	virtual bool cast_motion([[maybe_unused]] const PS2DT::ShapeParameters &p_parameters, [[maybe_unused]] real_t &p_closest_safe, [[maybe_unused]] real_t &p_closest_unsafe) override { return false; }
	virtual bool collide_shape([[maybe_unused]] const PS2DT::ShapeParameters &p_parameters, [[maybe_unused]] Vector2 *r_results, [[maybe_unused]] int p_result_max, [[maybe_unused]] int &r_result_count) override { return false; }
	virtual bool rest_info([[maybe_unused]] const PS2DT::ShapeParameters &p_parameters, [[maybe_unused]] PS2DT::ShapeRestInfo *r_info) override { return false; }
};

class PhysicsServer2DDummy : public PhysicsServer2D {
	GDCLASS(PhysicsServer2DDummy, PhysicsServer2D);

	PhysicsDirectSpaceState2DDummy *space_state_dummy = nullptr;
	PhysicsDirectBodyState2DDummy *body_state_dummy = nullptr;

public:
	virtual RID world_boundary_shape_create() override { return RID(); }
	virtual RID separation_ray_shape_create() override { return RID(); }
	virtual RID segment_shape_create() override { return RID(); }
	virtual RID circle_shape_create() override { return RID(); }
	virtual RID rectangle_shape_create() override { return RID(); }
	virtual RID capsule_shape_create() override { return RID(); }
	virtual RID convex_polygon_shape_create() override { return RID(); }
	virtual RID concave_polygon_shape_create() override { return RID(); }

	virtual void shape_set_data([[maybe_unused]] RID p_shape, [[maybe_unused]] const Variant &p_data) override {}
	virtual void shape_set_custom_solver_bias([[maybe_unused]] RID p_shape, [[maybe_unused]] real_t p_bias) override {}

	virtual PS2DE::ShapeType shape_get_type([[maybe_unused]] RID p_shape) const override { return PS2DE::ShapeType::SHAPE_CIRCLE; }
	virtual Variant shape_get_data([[maybe_unused]] RID p_shape) const override { return Variant(); }
	virtual real_t shape_get_custom_solver_bias([[maybe_unused]] RID p_shape) const override { return 0; }

	virtual bool shape_collide([[maybe_unused]] RID p_shape_A, [[maybe_unused]] const Transform2D &p_xform_A, [[maybe_unused]] const Vector2 &p_motion_A, [[maybe_unused]] RID p_shape_B, [[maybe_unused]] const Transform2D &p_xform_B, [[maybe_unused]] const Vector2 &p_motion_B, [[maybe_unused]] Vector2 *r_results, [[maybe_unused]] int p_result_max, [[maybe_unused]] int &r_result_count) override { return false; }

	/* SPACE API */

	virtual RID space_create() override { return RID(); }
	virtual void space_set_active([[maybe_unused]] RID p_space, [[maybe_unused]] bool p_active) override {}
	virtual bool space_is_active([[maybe_unused]] RID p_space) const override { return false; }

	virtual void space_set_param([[maybe_unused]] RID p_space, [[maybe_unused]] PS2DE::SpaceParameter p_param, [[maybe_unused]] real_t p_value) override {}
	virtual real_t space_get_param([[maybe_unused]] RID p_space, [[maybe_unused]] PS2DE::SpaceParameter p_param) const override { return 0; }

	virtual PhysicsDirectSpaceState2D *space_get_direct_state([[maybe_unused]] RID p_space) override { return space_state_dummy; }

	virtual void space_set_debug_contacts([[maybe_unused]] RID p_space, [[maybe_unused]] int p_max_contacts) override {}
	virtual Vector<Vector2> space_get_contacts([[maybe_unused]] RID p_space) const override { return Vector<Vector2>(); }
	virtual int space_get_contact_count([[maybe_unused]] RID p_space) const override { return 0; }

	/* AREA API */

	virtual RID area_create() override { return RID(); }

	virtual void area_set_space([[maybe_unused]] RID p_area, [[maybe_unused]] RID p_space) override {}
	virtual RID area_get_space([[maybe_unused]] RID p_area) const override { return RID(); }

	virtual void area_add_shape([[maybe_unused]] RID p_area, [[maybe_unused]] RID p_shape, [[maybe_unused]] const Transform2D &p_transform = Transform2D(), [[maybe_unused]] bool p_disabled = false) override {}
	virtual void area_set_shape([[maybe_unused]] RID p_area, [[maybe_unused]] int p_shape_idx, [[maybe_unused]] RID p_shape) override {}
	virtual void area_set_shape_transform([[maybe_unused]] RID p_area, [[maybe_unused]] int p_shape_idx, [[maybe_unused]] const Transform2D &p_transform) override {}

	virtual int area_get_shape_count([[maybe_unused]] RID p_area) const override { return 0; }
	virtual RID area_get_shape([[maybe_unused]] RID p_area, [[maybe_unused]] int p_shape_idx) const override { return RID(); }
	virtual Transform2D area_get_shape_transform([[maybe_unused]] RID p_area, [[maybe_unused]] int p_shape_idx) const override { return Transform2D(); }

	virtual void area_remove_shape([[maybe_unused]] RID p_area, [[maybe_unused]] int p_shape_idx) override {}
	virtual void area_clear_shapes([[maybe_unused]] RID p_area) override {}

	virtual void area_set_shape_disabled([[maybe_unused]] RID p_area, [[maybe_unused]] int p_shape, [[maybe_unused]] bool p_disabled) override {}

	virtual void area_attach_object_instance_id([[maybe_unused]] RID p_area, [[maybe_unused]] ObjectID p_id) override {}
	virtual ObjectID area_get_object_instance_id([[maybe_unused]] RID p_area) const override { return ObjectID(); }

	virtual void area_attach_canvas_instance_id([[maybe_unused]] RID p_area, [[maybe_unused]] ObjectID p_id) override {}
	virtual ObjectID area_get_canvas_instance_id([[maybe_unused]] RID p_area) const override { return ObjectID(); }

	virtual void area_set_param([[maybe_unused]] RID p_area, [[maybe_unused]] PS2DE::AreaParameter p_param, [[maybe_unused]] const Variant &p_value) override {}
	virtual void area_set_transform([[maybe_unused]] RID p_area, [[maybe_unused]] const Transform2D &p_transform) override {}

	virtual Variant area_get_param([[maybe_unused]] RID p_parea, [[maybe_unused]] PS2DE::AreaParameter p_param) const override { return Variant(); }
	virtual Transform2D area_get_transform([[maybe_unused]] RID p_area) const override { return Transform2D(); }

	virtual void area_set_collision_layer([[maybe_unused]] RID p_area, [[maybe_unused]] uint32_t p_layer) override {}
	virtual uint32_t area_get_collision_layer([[maybe_unused]] RID p_area) const override { return 0; }

	virtual void area_set_collision_mask([[maybe_unused]] RID p_area, [[maybe_unused]] uint32_t p_mask) override {}
	virtual uint32_t area_get_collision_mask([[maybe_unused]] RID p_area) const override { return 0; }

	virtual void area_set_monitorable([[maybe_unused]] RID p_area, [[maybe_unused]] bool p_monitorable) override {}
	virtual void area_set_pickable([[maybe_unused]] RID p_area, [[maybe_unused]] bool p_pickable) override {}

	virtual void area_set_monitor_callback([[maybe_unused]] RID p_area, [[maybe_unused]] const Callable &p_callback) override {}
	virtual void area_set_area_monitor_callback([[maybe_unused]] RID p_area, [[maybe_unused]] const Callable &p_callback) override {}

	/* BODY API */

	virtual RID body_create() override { return RID(); }

	virtual void body_set_space([[maybe_unused]] RID p_body, [[maybe_unused]] RID p_space) override {}
	virtual RID body_get_space([[maybe_unused]] RID p_body) const override { return RID(); }

	virtual void body_set_mode([[maybe_unused]] RID p_body, [[maybe_unused]] PS2DE::BodyMode p_mode) override {}
	virtual PS2DE::BodyMode body_get_mode([[maybe_unused]] RID p_body) const override { return PS2DE::BodyMode::BODY_MODE_STATIC; }

	virtual void body_add_shape([[maybe_unused]] RID p_body, [[maybe_unused]] RID p_shape, [[maybe_unused]] const Transform2D &p_transform = Transform2D(), [[maybe_unused]] bool p_disabled = false) override {}
	virtual void body_set_shape([[maybe_unused]] RID p_body, [[maybe_unused]] int p_shape_idx, [[maybe_unused]] RID p_shape) override {}
	virtual void body_set_shape_transform([[maybe_unused]] RID p_body, [[maybe_unused]] int p_shape_idx, [[maybe_unused]] const Transform2D &p_transform) override {}

	virtual int body_get_shape_count([[maybe_unused]] RID p_body) const override { return 0; }
	virtual RID body_get_shape([[maybe_unused]] RID p_body, [[maybe_unused]] int p_shape_idx) const override { return RID(); }
	virtual Transform2D body_get_shape_transform([[maybe_unused]] RID p_body, [[maybe_unused]] int p_shape_idx) const override { return Transform2D(); }

	virtual void body_set_shape_disabled([[maybe_unused]] RID p_body, [[maybe_unused]] int p_shape, [[maybe_unused]] bool p_disabled) override {}
	virtual void body_set_shape_as_one_way_collision([[maybe_unused]] RID p_body, [[maybe_unused]] int p_shape, [[maybe_unused]] bool p_enabled, [[maybe_unused]] real_t p_margin = 0, [[maybe_unused]] const Vector2 &p_direction = Vector2(0, 1)) override {}

	virtual void body_remove_shape([[maybe_unused]] RID p_body, [[maybe_unused]] int p_shape_idx) override {}
	virtual void body_clear_shapes([[maybe_unused]] RID p_body) override {}

	virtual void body_attach_object_instance_id([[maybe_unused]] RID p_body, [[maybe_unused]] ObjectID p_id) override {}
	virtual ObjectID body_get_object_instance_id([[maybe_unused]] RID p_body) const override { return ObjectID(); }

	virtual void body_attach_canvas_instance_id([[maybe_unused]] RID p_body, [[maybe_unused]] ObjectID p_id) override {}
	virtual ObjectID body_get_canvas_instance_id([[maybe_unused]] RID p_body) const override { return ObjectID(); }

	virtual void body_set_continuous_collision_detection_mode([[maybe_unused]] RID p_body, [[maybe_unused]] PS2DE::CCDMode p_mode) override {}
	virtual PS2DE::CCDMode body_get_continuous_collision_detection_mode([[maybe_unused]] RID p_body) const override { return PS2DE::CCDMode::CCD_MODE_DISABLED; }

	virtual void body_set_collision_layer([[maybe_unused]] RID p_body, [[maybe_unused]] uint32_t p_layer) override {}
	virtual uint32_t body_get_collision_layer([[maybe_unused]] RID p_body) const override { return 0; }

	virtual void body_set_collision_mask([[maybe_unused]] RID p_body, [[maybe_unused]] uint32_t p_mask) override {}
	virtual uint32_t body_get_collision_mask([[maybe_unused]] RID p_body) const override { return 0; }

	virtual void body_set_collision_priority([[maybe_unused]] RID p_body, [[maybe_unused]] real_t p_priority) override {}
	virtual real_t body_get_collision_priority([[maybe_unused]] RID p_body) const override { return 0; }

	virtual void body_set_param([[maybe_unused]] RID p_body, [[maybe_unused]] PS2DE::BodyParameter p_param, [[maybe_unused]] const Variant &p_value) override {}
	virtual Variant body_get_param([[maybe_unused]] RID p_body, [[maybe_unused]] PS2DE::BodyParameter p_param) const override { return Variant(); }

	virtual void body_reset_mass_properties([[maybe_unused]] RID p_body) override {}

	virtual void body_set_state([[maybe_unused]] RID p_body, [[maybe_unused]] PS2DE::BodyState p_state, [[maybe_unused]] const Variant &p_variant) override {}
	virtual Variant body_get_state([[maybe_unused]] RID p_body, [[maybe_unused]] PS2DE::BodyState p_state) const override { return Variant(); }

	virtual void body_apply_central_impulse([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector2 &p_impulse) override {}
	virtual void body_apply_torque_impulse([[maybe_unused]] RID p_body, [[maybe_unused]] real_t p_torque) override {}
	virtual void body_apply_impulse([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector2 &p_impulse, [[maybe_unused]] const Vector2 &p_position = Vector2()) override {}

	virtual void body_apply_central_force([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector2 &p_force) override {}
	virtual void body_apply_force([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector2 &p_force, [[maybe_unused]] const Vector2 &p_position = Vector2()) override {}
	virtual void body_apply_torque([[maybe_unused]] RID p_body, [[maybe_unused]] real_t p_torque) override {}

	virtual void body_add_constant_central_force([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector2 &p_force) override {}
	virtual void body_add_constant_force([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector2 &p_force, [[maybe_unused]] const Vector2 &p_position = Vector2()) override {}
	virtual void body_add_constant_torque([[maybe_unused]] RID p_body, [[maybe_unused]] real_t p_torque) override {}

	virtual void body_set_constant_force([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector2 &p_force) override {}
	virtual Vector2 body_get_constant_force([[maybe_unused]] RID p_body) const override { return Vector2(); }

	virtual void body_set_constant_torque([[maybe_unused]] RID p_body, [[maybe_unused]] real_t p_torque) override {}
	virtual real_t body_get_constant_torque([[maybe_unused]] RID p_body) const override { return 0; }

	virtual void body_set_axis_velocity([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector2 &p_axis_velocity) override {}

	virtual void body_add_collision_exception([[maybe_unused]] RID p_body, [[maybe_unused]] RID p_body_b) override {}
	virtual void body_remove_collision_exception([[maybe_unused]] RID p_body, [[maybe_unused]] RID p_body_b) override {}
	virtual void body_get_collision_exceptions([[maybe_unused]] RID p_body, [[maybe_unused]] List<RID> *p_exceptions) override {}

	virtual void body_set_max_contacts_reported([[maybe_unused]] RID p_body, [[maybe_unused]] int p_contacts) override {}
	virtual int body_get_max_contacts_reported([[maybe_unused]] RID p_body) const override { return 0; }

	virtual void body_set_contacts_reported_depth_threshold([[maybe_unused]] RID p_body, [[maybe_unused]] real_t p_threshold) override {}
	virtual real_t body_get_contacts_reported_depth_threshold([[maybe_unused]] RID p_body) const override { return 0; }

	virtual void body_set_omit_force_integration([[maybe_unused]] RID p_body, [[maybe_unused]] bool p_omit) override {}
	virtual bool body_is_omitting_force_integration([[maybe_unused]] RID p_body) const override { return false; }

	virtual void body_set_state_sync_callback([[maybe_unused]] RID p_body, [[maybe_unused]] const Callable &p_callable) override {}
	virtual void body_set_force_integration_callback([[maybe_unused]] RID p_body, [[maybe_unused]] const Callable &p_callable, [[maybe_unused]] const Variant &p_udata = Variant()) override {}

	virtual bool body_collide_shape([[maybe_unused]] RID p_body, [[maybe_unused]] int p_body_shape, [[maybe_unused]] RID p_shape, [[maybe_unused]] const Transform2D &p_shape_xform, [[maybe_unused]] const Vector2 &p_motion, [[maybe_unused]] Vector2 *r_results, [[maybe_unused]] int p_result_max, [[maybe_unused]] int &r_result_count) override { return false; }

	virtual void body_set_pickable([[maybe_unused]] RID p_body, [[maybe_unused]] bool p_pickable) override {}

	virtual PhysicsDirectBodyState2D *body_get_direct_state([[maybe_unused]] RID p_body) override { return body_state_dummy; }

	virtual bool body_test_motion([[maybe_unused]] RID p_body, [[maybe_unused]] const PS2DT::MotionParameters &p_parameters, [[maybe_unused]] PS2DT::MotionResult *r_result = nullptr) override { return false; }

	/* JOINT API */

	virtual RID joint_create() override { return RID(); }

	virtual void joint_clear([[maybe_unused]] RID p_joint) override {}

	virtual void joint_set_param([[maybe_unused]] RID p_joint, [[maybe_unused]] PS2DE::JointParam p_param, [[maybe_unused]] real_t p_value) override {}
	virtual real_t joint_get_param([[maybe_unused]] RID p_joint, [[maybe_unused]] PS2DE::JointParam p_param) const override { return 0; }

	virtual void joint_disable_collisions_between_bodies([[maybe_unused]] RID p_joint, [[maybe_unused]] const bool p_disable) override {}
	virtual bool joint_is_disabled_collisions_between_bodies([[maybe_unused]] RID p_joint) const override { return false; }

	virtual void joint_make_pin([[maybe_unused]] RID p_joint, [[maybe_unused]] const Vector2 &p_anchor, [[maybe_unused]] RID p_body_a, [[maybe_unused]] RID p_body_b = RID()) override {}
	virtual void joint_make_groove([[maybe_unused]] RID p_joint, [[maybe_unused]] const Vector2 &p_a_groove1, [[maybe_unused]] const Vector2 &p_a_groove2, [[maybe_unused]] const Vector2 &p_b_anchor, [[maybe_unused]] RID p_body_a, [[maybe_unused]] RID p_body_b) override {}
	virtual void joint_make_damped_spring([[maybe_unused]] RID p_joint, [[maybe_unused]] const Vector2 &p_anchor_a, [[maybe_unused]] const Vector2 &p_anchor_b, [[maybe_unused]] RID p_body_a, [[maybe_unused]] RID p_body_b = RID()) override {}

	virtual void pin_joint_set_param([[maybe_unused]] RID p_joint, [[maybe_unused]] PS2DE::PinJointParam p_param, [[maybe_unused]] real_t p_value) override {}
	virtual real_t pin_joint_get_param([[maybe_unused]] RID p_joint, [[maybe_unused]] PS2DE::PinJointParam p_param) const override { return 0; }

	virtual void pin_joint_set_flag([[maybe_unused]] RID p_joint, [[maybe_unused]] PS2DE::PinJointFlag p_flag, [[maybe_unused]] bool p_enabled) override {}
	virtual bool pin_joint_get_flag([[maybe_unused]] RID p_joint, [[maybe_unused]] PS2DE::PinJointFlag p_flag) const override { return false; }

	virtual void damped_spring_joint_set_param([[maybe_unused]] RID p_joint, [[maybe_unused]] PS2DE::DampedSpringParam p_param, [[maybe_unused]] real_t p_value) override {}
	virtual real_t damped_spring_joint_get_param([[maybe_unused]] RID p_joint, [[maybe_unused]] PS2DE::DampedSpringParam p_param) const override { return 0; }

	virtual PS2DE::JointType joint_get_type([[maybe_unused]] RID p_joint) const override { return PS2DE::JointType::JOINT_TYPE_PIN; }

	/* MISC */

	virtual void free_rid([[maybe_unused]] RID p_rid) override {}

	virtual void set_active([[maybe_unused]] bool p_active) override {}
	virtual void init() override {
		space_state_dummy = memnew(PhysicsDirectSpaceState2DDummy);
		body_state_dummy = memnew(PhysicsDirectBodyState2DDummy(space_state_dummy));
	}
	virtual void step([[maybe_unused]] real_t p_step) override {}
	virtual void sync() override {}
	virtual void flush_queries() override {}
	virtual void end_sync() override {}
	virtual void finish() override {
		memdelete(body_state_dummy);
		memdelete(space_state_dummy);
	}

	virtual bool is_flushing_queries() const override { return false; }

	virtual int get_process_info([[maybe_unused]] PS2DE::ProcessInfo p_info) override { return 0; }
};
