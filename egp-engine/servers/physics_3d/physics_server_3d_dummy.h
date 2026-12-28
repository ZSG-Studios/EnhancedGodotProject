/**************************************************************************/
/*  physics_server_3d_dummy.h                                             */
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

#include "servers/physics_3d/physics_server_3d.h"

class PhysicsDirectBodyState3DDummy : public PhysicsDirectBodyState3D {
	GDCLASS(PhysicsDirectBodyState3DDummy, PhysicsDirectBodyState3D);

	PhysicsDirectSpaceState3D *space_state_dummy = nullptr;

public:
	virtual Vector3 get_total_gravity() const override { return Vector3(); }
	virtual real_t get_total_angular_damp() const override { return 0; }
	virtual real_t get_total_linear_damp() const override { return 0; }

	virtual Vector3 get_center_of_mass() const override { return Vector3(); }
	virtual Vector3 get_center_of_mass_local() const override { return Vector3(); }
	virtual Basis get_principal_inertia_axes() const override { return Basis(); }
	virtual real_t get_inverse_mass() const override { return 0; }
	virtual Vector3 get_inverse_inertia() const override { return Vector3(); }
	virtual Basis get_inverse_inertia_tensor() const override { return Basis(); }

	virtual void set_linear_velocity([[maybe_unused]] const Vector3 &p_velocity) override {}
	virtual Vector3 get_linear_velocity() const override { return Vector3(); }

	virtual void set_angular_velocity([[maybe_unused]] const Vector3 &p_velocity) override {}
	virtual Vector3 get_angular_velocity() const override { return Vector3(); }

	virtual void set_transform([[maybe_unused]] const Transform3D &p_transform) override {}
	virtual Transform3D get_transform() const override { return Transform3D(); }

	virtual Vector3 get_velocity_at_local_position([[maybe_unused]] const Vector3 &p_position) const override { return Vector3(); }

	virtual void apply_central_impulse([[maybe_unused]] const Vector3 &p_impulse) override {}
	virtual void apply_impulse([[maybe_unused]] const Vector3 &p_impulse, [[maybe_unused]] const Vector3 &p_position = Vector3()) override {}
	virtual void apply_torque_impulse([[maybe_unused]] const Vector3 &p_impulse) override {}

	virtual void apply_central_force([[maybe_unused]] const Vector3 &p_force) override {}
	virtual void apply_force([[maybe_unused]] const Vector3 &p_force, [[maybe_unused]] const Vector3 &p_position = Vector3()) override {}
	virtual void apply_torque([[maybe_unused]] const Vector3 &p_torque) override {}

	virtual void add_constant_central_force([[maybe_unused]] const Vector3 &p_force) override {}
	virtual void add_constant_force([[maybe_unused]] const Vector3 &p_force, [[maybe_unused]] const Vector3 &p_position = Vector3()) override {}
	virtual void add_constant_torque([[maybe_unused]] const Vector3 &p_torque) override {}

	virtual void set_constant_force([[maybe_unused]] const Vector3 &p_force) override {}
	virtual Vector3 get_constant_force() const override { return Vector3(); }

	virtual void set_constant_torque([[maybe_unused]] const Vector3 &p_torque) override {}
	virtual Vector3 get_constant_torque() const override { return Vector3(); }

	virtual void set_sleep_state([[maybe_unused]] bool p_sleep) override {}
	virtual bool is_sleeping() const override { return false; }

	virtual void set_collision_layer([[maybe_unused]] uint32_t p_layer) override {}
	virtual uint32_t get_collision_layer() const override { return 0; }

	virtual void set_collision_mask([[maybe_unused]] uint32_t p_mask) override {}
	virtual uint32_t get_collision_mask() const override { return 0; }

	virtual int get_contact_count() const override { return 0; }

	virtual Vector3 get_contact_local_position([[maybe_unused]] int p_contact_idx) const override { return Vector3(); }
	virtual Vector3 get_contact_local_normal([[maybe_unused]] int p_contact_idx) const override { return Vector3(); }
	virtual Vector3 get_contact_impulse([[maybe_unused]] int p_contact_idx) const override { return Vector3(); }
	virtual int get_contact_local_shape([[maybe_unused]] int p_contact_idx) const override { return 0; }
	virtual Vector3 get_contact_local_velocity_at_position([[maybe_unused]] int p_contact_idx) const override { return Vector3(); }

	virtual RID get_contact_collider([[maybe_unused]] int p_contact_idx) const override { return RID(); }
	virtual Vector3 get_contact_collider_position([[maybe_unused]] int p_contact_idx) const override { return Vector3(); }
	virtual ObjectID get_contact_collider_id([[maybe_unused]] int p_contact_idx) const override { return ObjectID(); }
	virtual Object *get_contact_collider_object([[maybe_unused]] int p_contact_idx) const override { return nullptr; }
	virtual int get_contact_collider_shape([[maybe_unused]] int p_contact_idx) const override { return 0; }
	virtual Vector3 get_contact_collider_velocity_at_position([[maybe_unused]] int p_contact_idx) const override { return Vector3(); }

	virtual real_t get_step() const override { return 0; }
	virtual void integrate_forces() override {}

	virtual RequiredResult<PhysicsDirectSpaceState3D> get_space_state() override { return space_state_dummy; }

	PhysicsDirectBodyState3DDummy(PhysicsDirectSpaceState3D *p_space_state_dummy) {
		space_state_dummy = p_space_state_dummy;
	}
};

class PhysicsDirectSpaceState3DDummy : public PhysicsDirectSpaceState3D {
	GDCLASS(PhysicsDirectSpaceState3DDummy, PhysicsDirectSpaceState3D);

public:
	virtual bool intersect_ray([[maybe_unused]] const PS3DT::RayParameters &p_parameters, [[maybe_unused]] PS3DT::RayResult &r_result) override { return false; }

	virtual int intersect_point([[maybe_unused]] const PS3DT::PointParameters &p_parameters, [[maybe_unused]] PS3DT::ShapeResult *r_results, [[maybe_unused]] int p_result_max) override { return 0; }

	virtual int intersect_shape([[maybe_unused]] const PS3DT::ShapeParameters &p_parameters, [[maybe_unused]] PS3DT::ShapeResult *r_results, [[maybe_unused]] int p_result_max) override { return 0; }
	virtual bool cast_motion([[maybe_unused]] const PS3DT::ShapeParameters &p_parameters, [[maybe_unused]] real_t &p_closest_safe, [[maybe_unused]] real_t &p_closest_unsafe, [[maybe_unused]] PS3DT::ShapeRestInfo *r_info = nullptr) override { return false; }
	virtual bool collide_shape([[maybe_unused]] const PS3DT::ShapeParameters &p_parameters, [[maybe_unused]] Vector3 *r_results, [[maybe_unused]] int p_result_max, [[maybe_unused]] int &r_result_count) override { return false; }
	virtual bool rest_info([[maybe_unused]] const PS3DT::ShapeParameters &p_parameters, [[maybe_unused]] PS3DT::ShapeRestInfo *r_info) override { return false; }

	virtual Vector3 get_closest_point_to_object_volume([[maybe_unused]] RID p_object, [[maybe_unused]] const Vector3 p_point) const override { return Vector3(); }
};

class PhysicsServer3DDummy : public PhysicsServer3D {
	GDCLASS(PhysicsServer3DDummy, PhysicsServer3D);

	PhysicsDirectBodyState3DDummy *body_state_dummy = nullptr;
	PhysicsDirectSpaceState3DDummy *space_state_dummy = nullptr;

public:
	virtual RID world_boundary_shape_create() override { return RID(); }
	virtual RID separation_ray_shape_create() override { return RID(); }
	virtual RID sphere_shape_create() override { return RID(); }
	virtual RID box_shape_create() override { return RID(); }
	virtual RID capsule_shape_create() override { return RID(); }
	virtual RID cylinder_shape_create() override { return RID(); }
	virtual RID convex_polygon_shape_create() override { return RID(); }
	virtual RID concave_polygon_shape_create() override { return RID(); }
	virtual RID heightmap_shape_create() override { return RID(); }
	virtual RID custom_shape_create() override { return RID(); }

	virtual void shape_set_data([[maybe_unused]] RID p_shape, [[maybe_unused]] const Variant &p_data) override {}
	virtual void shape_set_custom_solver_bias([[maybe_unused]] RID p_shape, [[maybe_unused]] real_t p_bias) override {}

	virtual PS3DE::ShapeType shape_get_type([[maybe_unused]] RID p_shape) const override { return PS3DE::SHAPE_SPHERE; }
	virtual Variant shape_get_data([[maybe_unused]] RID p_shape) const override { return Variant(); }

	virtual void shape_set_margin([[maybe_unused]] RID p_shape, [[maybe_unused]] real_t p_margin) override {}
	virtual real_t shape_get_margin([[maybe_unused]] RID p_shape) const override { return 0; }

	virtual real_t shape_get_custom_solver_bias([[maybe_unused]] RID p_shape) const override { return 0; }

	/* SPACE API */

	virtual RID space_create() override { return RID(); }
	virtual void space_set_active([[maybe_unused]] RID p_space, [[maybe_unused]] bool p_active) override {}
	virtual bool space_is_active([[maybe_unused]] RID p_space) const override { return false; }

	virtual void space_set_param([[maybe_unused]] RID p_space, [[maybe_unused]] PS3DE::SpaceParameter p_param, [[maybe_unused]] real_t p_value) override {}
	virtual real_t space_get_param([[maybe_unused]] RID p_space, [[maybe_unused]] PS3DE::SpaceParameter p_param) const override { return 0; }

	virtual PhysicsDirectSpaceState3D *space_get_direct_state([[maybe_unused]] RID p_space) override { return space_state_dummy; }

	virtual void space_set_debug_contacts([[maybe_unused]] RID p_space, [[maybe_unused]] int p_max_contacts) override {}
	virtual Vector<Vector3> space_get_contacts([[maybe_unused]] RID p_space) const override { return Vector<Vector3>(); }
	virtual int space_get_contact_count([[maybe_unused]] RID p_space) const override { return 0; }

	/* AREA API */

	virtual RID area_create() override { return RID(); }

	virtual void area_set_space([[maybe_unused]] RID p_area, [[maybe_unused]] RID p_space) override {}
	virtual RID area_get_space([[maybe_unused]] RID p_area) const override { return RID(); }

	virtual void area_add_shape([[maybe_unused]] RID p_area, [[maybe_unused]] RID p_shape, [[maybe_unused]] const Transform3D &p_transform = Transform3D(), [[maybe_unused]] bool p_disabled = false) override {}
	virtual void area_set_shape([[maybe_unused]] RID p_area, [[maybe_unused]] int p_shape_idx, [[maybe_unused]] RID p_shape) override {}
	virtual void area_set_shape_transform([[maybe_unused]] RID p_area, [[maybe_unused]] int p_shape_idx, [[maybe_unused]] const Transform3D &p_transform) override {}

	virtual int area_get_shape_count([[maybe_unused]] RID p_area) const override { return 0; }
	virtual RID area_get_shape([[maybe_unused]] RID p_area, [[maybe_unused]] int p_shape_idx) const override { return RID(); }
	virtual Transform3D area_get_shape_transform([[maybe_unused]] RID p_area, [[maybe_unused]] int p_shape_idx) const override { return Transform3D(); }

	virtual void area_remove_shape([[maybe_unused]] RID p_area, [[maybe_unused]] int p_shape_idx) override {}
	virtual void area_clear_shapes([[maybe_unused]] RID p_area) override {}

	virtual void area_set_shape_disabled([[maybe_unused]] RID p_area, [[maybe_unused]] int p_shape_idx, [[maybe_unused]] bool p_disabled) override {}

	virtual void area_attach_object_instance_id([[maybe_unused]] RID p_area, [[maybe_unused]] ObjectID p_id) override {}
	virtual ObjectID area_get_object_instance_id([[maybe_unused]] RID p_area) const override { return ObjectID(); }

	virtual void area_set_param([[maybe_unused]] RID p_area, [[maybe_unused]] PS3DE::AreaParameter p_param, [[maybe_unused]] const Variant &p_value) override {}
	virtual void area_set_transform([[maybe_unused]] RID p_area, [[maybe_unused]] const Transform3D &p_transform) override {}

	virtual Variant area_get_param([[maybe_unused]] RID p_parea, [[maybe_unused]] PS3DE::AreaParameter p_param) const override { return Variant(); }
	virtual Transform3D area_get_transform([[maybe_unused]] RID p_area) const override { return Transform3D(); }

	virtual void area_set_collision_layer([[maybe_unused]] RID p_area, [[maybe_unused]] uint32_t p_layer) override {}
	virtual uint32_t area_get_collision_layer([[maybe_unused]] RID p_area) const override { return 0; }

	virtual void area_set_collision_mask([[maybe_unused]] RID p_area, [[maybe_unused]] uint32_t p_mask) override {}
	virtual uint32_t area_get_collision_mask([[maybe_unused]] RID p_area) const override { return 0; }

	virtual void area_set_monitorable([[maybe_unused]] RID p_area, [[maybe_unused]] bool p_monitorable) override {}

	virtual void area_set_monitor_callback([[maybe_unused]] RID p_area, [[maybe_unused]] const Callable &p_callback) override {}
	virtual void area_set_area_monitor_callback([[maybe_unused]] RID p_area, [[maybe_unused]] const Callable &p_callback) override {}

	virtual void area_set_ray_pickable([[maybe_unused]] RID p_area, [[maybe_unused]] bool p_enable) override {}

	/* BODY API */

	virtual RID body_create() override { return RID(); }

	virtual void body_set_space([[maybe_unused]] RID p_body, [[maybe_unused]] RID p_space) override {}
	virtual RID body_get_space([[maybe_unused]] RID p_body) const override { return RID(); }

	virtual void body_set_mode([[maybe_unused]] RID p_body, [[maybe_unused]] PS3DE::BodyMode p_mode) override {}
	virtual PS3DE::BodyMode body_get_mode([[maybe_unused]] RID p_body) const override { return PS3DE::BodyMode::BODY_MODE_STATIC; }

	virtual void body_add_shape([[maybe_unused]] RID p_body, [[maybe_unused]] RID p_shape, [[maybe_unused]] const Transform3D &p_transform = Transform3D(), [[maybe_unused]] bool p_disabled = false) override {}
	virtual void body_set_shape([[maybe_unused]] RID p_body, [[maybe_unused]] int p_shape_idx, [[maybe_unused]] RID p_shape) override {}
	virtual void body_set_shape_transform([[maybe_unused]] RID p_body, [[maybe_unused]] int p_shape_idx, [[maybe_unused]] const Transform3D &p_transform) override {}

	virtual int body_get_shape_count([[maybe_unused]] RID p_body) const override { return 0; }
	virtual RID body_get_shape([[maybe_unused]] RID p_body, [[maybe_unused]] int p_shape_idx) const override { return RID(); }
	virtual Transform3D body_get_shape_transform([[maybe_unused]] RID p_body, [[maybe_unused]] int p_shape_idx) const override { return Transform3D(); }

	virtual void body_remove_shape([[maybe_unused]] RID p_body, [[maybe_unused]] int p_shape_idx) override {}
	virtual void body_clear_shapes([[maybe_unused]] RID p_body) override {}

	virtual void body_set_shape_disabled([[maybe_unused]] RID p_body, [[maybe_unused]] int p_shape_idx, [[maybe_unused]] bool p_disabled) override {}

	virtual void body_attach_object_instance_id([[maybe_unused]] RID p_body, [[maybe_unused]] ObjectID p_id) override {}
	virtual ObjectID body_get_object_instance_id([[maybe_unused]] RID p_body) const override { return ObjectID(); }

	virtual void body_set_enable_continuous_collision_detection([[maybe_unused]] RID p_body, [[maybe_unused]] bool p_enable) override {}
	virtual bool body_is_continuous_collision_detection_enabled([[maybe_unused]] RID p_body) const override { return false; }

	virtual void body_set_collision_layer([[maybe_unused]] RID p_body, [[maybe_unused]] uint32_t p_layer) override {}
	virtual uint32_t body_get_collision_layer([[maybe_unused]] RID p_body) const override { return 0; }

	virtual void body_set_collision_mask([[maybe_unused]] RID p_body, [[maybe_unused]] uint32_t p_mask) override {}
	virtual uint32_t body_get_collision_mask([[maybe_unused]] RID p_body) const override { return 0; }

	virtual void body_set_collision_priority([[maybe_unused]] RID p_body, [[maybe_unused]] real_t p_priority) override {}
	virtual real_t body_get_collision_priority([[maybe_unused]] RID p_body) const override { return 0; }

	virtual void body_set_user_flags([[maybe_unused]] RID p_body, [[maybe_unused]] uint32_t p_flags) override {}
	virtual uint32_t body_get_user_flags([[maybe_unused]] RID p_body) const override { return 0; }

	virtual void body_set_param([[maybe_unused]] RID p_body, [[maybe_unused]] PS3DE::BodyParameter p_param, [[maybe_unused]] const Variant &p_value) override {}
	virtual Variant body_get_param([[maybe_unused]] RID p_body, [[maybe_unused]] PS3DE::BodyParameter p_param) const override { return Variant(); }

	virtual void body_reset_mass_properties([[maybe_unused]] RID p_body) override {}

	virtual void body_set_state([[maybe_unused]] RID p_body, [[maybe_unused]] PS3DE::BodyState p_state, [[maybe_unused]] const Variant &p_variant) override {}
	virtual Variant body_get_state([[maybe_unused]] RID p_body, [[maybe_unused]] PS3DE::BodyState p_state) const override { return Variant(); }

	virtual void body_apply_central_impulse([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector3 &p_impulse) override {}
	virtual void body_apply_impulse([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector3 &p_impulse, [[maybe_unused]] const Vector3 &p_position = Vector3()) override {}
	virtual void body_apply_torque_impulse([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector3 &p_impulse) override {}

	virtual void body_apply_central_force([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector3 &p_force) override {}
	virtual void body_apply_force([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector3 &p_force, [[maybe_unused]] const Vector3 &p_position = Vector3()) override {}
	virtual void body_apply_torque([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector3 &p_torque) override {}

	virtual void body_add_constant_central_force([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector3 &p_force) override {}
	virtual void body_add_constant_force([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector3 &p_force, [[maybe_unused]] const Vector3 &p_position = Vector3()) override {}
	virtual void body_add_constant_torque([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector3 &p_torque) override {}

	virtual void body_set_constant_force([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector3 &p_force) override {}
	virtual Vector3 body_get_constant_force([[maybe_unused]] RID p_body) const override { return Vector3(); }

	virtual void body_set_constant_torque([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector3 &p_torque) override {}
	virtual Vector3 body_get_constant_torque([[maybe_unused]] RID p_body) const override { return Vector3(); }

	virtual void body_set_axis_velocity([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector3 &p_axis_velocity) override {}

	virtual void body_set_axis_lock([[maybe_unused]] RID p_body, [[maybe_unused]] PS3DE::BodyAxis p_axis, [[maybe_unused]] bool p_lock) override {}
	virtual bool body_is_axis_locked([[maybe_unused]] RID p_body, [[maybe_unused]] PS3DE::BodyAxis p_axis) const override { return false; }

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

	virtual void body_set_ray_pickable([[maybe_unused]] RID p_body, [[maybe_unused]] bool p_enable) override {}

	virtual PhysicsDirectBodyState3D *body_get_direct_state([[maybe_unused]] RID p_body) override { return body_state_dummy; }

	virtual bool body_test_motion([[maybe_unused]] RID p_body, [[maybe_unused]] const PS3DT::MotionParameters &p_parameters, [[maybe_unused]] PS3DT::MotionResult *r_result = nullptr) override { return false; }

	/* SOFT BODY */

	virtual RID soft_body_create() override { return RID(); }

	virtual void soft_body_update_rendering_server([[maybe_unused]] RID p_body, [[maybe_unused]] RequiredParam<PhysicsServer3DRenderingServerHandler> p_rendering_server_handler) override {}

	virtual void soft_body_set_space([[maybe_unused]] RID p_body, [[maybe_unused]] RID p_space) override {}
	virtual RID soft_body_get_space([[maybe_unused]] RID p_body) const override { return RID(); }

	virtual void soft_body_set_mesh([[maybe_unused]] RID p_body, [[maybe_unused]] RID p_mesh) override {}

	virtual AABB soft_body_get_bounds([[maybe_unused]] RID p_body) const override { return AABB(); }

	virtual void soft_body_set_collision_layer([[maybe_unused]] RID p_body, [[maybe_unused]] uint32_t p_layer) override {}
	virtual uint32_t soft_body_get_collision_layer([[maybe_unused]] RID p_body) const override { return 0; }

	virtual void soft_body_set_collision_mask([[maybe_unused]] RID p_body, [[maybe_unused]] uint32_t p_mask) override {}
	virtual uint32_t soft_body_get_collision_mask([[maybe_unused]] RID p_body) const override { return 0; }

	virtual void soft_body_add_collision_exception([[maybe_unused]] RID p_body, [[maybe_unused]] RID p_body_b) override {}
	virtual void soft_body_remove_collision_exception([[maybe_unused]] RID p_body, [[maybe_unused]] RID p_body_b) override {}
	virtual void soft_body_get_collision_exceptions([[maybe_unused]] RID p_body, [[maybe_unused]] List<RID> *p_exceptions) override {}

	virtual void soft_body_set_state([[maybe_unused]] RID p_body, [[maybe_unused]] PS3DE::BodyState p_state, [[maybe_unused]] const Variant &p_variant) override {}
	virtual Variant soft_body_get_state([[maybe_unused]] RID p_body, [[maybe_unused]] PS3DE::BodyState p_state) const override { return Variant(); }

	virtual void soft_body_set_transform([[maybe_unused]] RID p_body, [[maybe_unused]] const Transform3D &p_transform) override {}

	virtual void soft_body_set_ray_pickable([[maybe_unused]] RID p_body, [[maybe_unused]] bool p_enable) override {}

	virtual void soft_body_set_simulation_precision([[maybe_unused]] RID p_body, [[maybe_unused]] int p_simulation_precision) override {}
	virtual int soft_body_get_simulation_precision([[maybe_unused]] RID p_body) const override { return 0; }

	virtual void soft_body_set_total_mass([[maybe_unused]] RID p_body, [[maybe_unused]] real_t p_total_mass) override {}
	virtual real_t soft_body_get_total_mass([[maybe_unused]] RID p_body) const override { return 0; }

	virtual void soft_body_set_linear_stiffness([[maybe_unused]] RID p_body, [[maybe_unused]] real_t p_stiffness) override {}
	virtual real_t soft_body_get_linear_stiffness([[maybe_unused]] RID p_body) const override { return 0; }

	virtual void soft_body_set_shrinking_factor([[maybe_unused]] RID p_body, [[maybe_unused]] real_t p_shrinking_factor) override {}
	virtual real_t soft_body_get_shrinking_factor([[maybe_unused]] RID p_body) const override { return 0; }

	virtual void soft_body_set_pressure_coefficient([[maybe_unused]] RID p_body, [[maybe_unused]] real_t p_pressure_coefficient) override {}
	virtual real_t soft_body_get_pressure_coefficient([[maybe_unused]] RID p_body) const override { return 0; }

	virtual void soft_body_set_damping_coefficient([[maybe_unused]] RID p_body, [[maybe_unused]] real_t p_damping_coefficient) override {}
	virtual real_t soft_body_get_damping_coefficient([[maybe_unused]] RID p_body) const override { return 0; }

	virtual void soft_body_set_drag_coefficient([[maybe_unused]] RID p_body, [[maybe_unused]] real_t p_drag_coefficient) override {}
	virtual real_t soft_body_get_drag_coefficient([[maybe_unused]] RID p_body) const override { return 0; }

	virtual void soft_body_move_point([[maybe_unused]] RID p_body, [[maybe_unused]] int p_point_index, [[maybe_unused]] const Vector3 &p_global_position) override {}
	virtual Vector3 soft_body_get_point_global_position([[maybe_unused]] RID p_body, [[maybe_unused]] int p_point_index) const override { return Vector3(); }

	virtual void soft_body_remove_all_pinned_points([[maybe_unused]] RID p_body) override {}
	virtual void soft_body_pin_point([[maybe_unused]] RID p_body, [[maybe_unused]] int p_point_index, [[maybe_unused]] bool p_pin) override {}
	virtual bool soft_body_is_point_pinned([[maybe_unused]] RID p_body, [[maybe_unused]] int p_point_index) const override { return false; }

	virtual void soft_body_apply_point_impulse([[maybe_unused]] RID p_body, [[maybe_unused]] int p_point_index, [[maybe_unused]] const Vector3 &p_impulse) override {}
	virtual void soft_body_apply_point_force([[maybe_unused]] RID p_body, [[maybe_unused]] int p_point_index, [[maybe_unused]] const Vector3 &p_force) override {}
	virtual void soft_body_apply_central_impulse([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector3 &p_impulse) override {}
	virtual void soft_body_apply_central_force([[maybe_unused]] RID p_body, [[maybe_unused]] const Vector3 &p_force) override {}

	/* JOINT API */

	virtual RID joint_create() override { return RID(); }

	virtual void joint_clear([[maybe_unused]] RID p_joint) override {}

	virtual PS3DE::JointType joint_get_type([[maybe_unused]] RID p_joint) const override { return PS3DE::JointType::JOINT_TYPE_PIN; }

	virtual void joint_set_solver_priority([[maybe_unused]] RID p_joint, [[maybe_unused]] int p_priority) override {}
	virtual int joint_get_solver_priority([[maybe_unused]] RID p_joint) const override { return 0; }

	virtual void joint_disable_collisions_between_bodies([[maybe_unused]] RID p_joint, [[maybe_unused]] bool p_disable) override {}
	virtual bool joint_is_disabled_collisions_between_bodies([[maybe_unused]] RID p_joint) const override { return false; }

	virtual void joint_make_pin([[maybe_unused]] RID p_joint, [[maybe_unused]] RID p_body_A, [[maybe_unused]] const Vector3 &p_local_A, [[maybe_unused]] RID p_body_B, [[maybe_unused]] const Vector3 &p_local_B) override {}

	virtual void pin_joint_set_param([[maybe_unused]] RID p_joint, [[maybe_unused]] PS3DE::PinJointParam p_param, [[maybe_unused]] real_t p_value) override {}
	virtual real_t pin_joint_get_param([[maybe_unused]] RID p_joint, [[maybe_unused]] PS3DE::PinJointParam p_param) const override { return 0; }

	virtual void pin_joint_set_local_a([[maybe_unused]] RID p_joint, [[maybe_unused]] const Vector3 &p_A) override {}
	virtual Vector3 pin_joint_get_local_a([[maybe_unused]] RID p_joint) const override { return Vector3(); }

	virtual void pin_joint_set_local_b([[maybe_unused]] RID p_joint, [[maybe_unused]] const Vector3 &p_B) override {}
	virtual Vector3 pin_joint_get_local_b([[maybe_unused]] RID p_joint) const override { return Vector3(); }

	virtual float pin_joint_get_applied_force([[maybe_unused]] RID p_joint) const override { return 0.0f; }

	virtual void joint_make_hinge([[maybe_unused]] RID p_joint, [[maybe_unused]] RID p_body_A, [[maybe_unused]] const Transform3D &p_hinge_A, [[maybe_unused]] RID p_body_B, [[maybe_unused]] const Transform3D &p_hinge_B) override {}
	virtual void joint_make_hinge_simple([[maybe_unused]] RID p_joint, [[maybe_unused]] RID p_body_A, [[maybe_unused]] const Vector3 &p_pivot_A, [[maybe_unused]] const Vector3 &p_axis_A, [[maybe_unused]] RID p_body_B, [[maybe_unused]] const Vector3 &p_pivot_B, [[maybe_unused]] const Vector3 &p_axis_B) override {}

	virtual void hinge_joint_set_param([[maybe_unused]] RID p_joint, [[maybe_unused]] PS3DE::HingeJointParam p_param, [[maybe_unused]] real_t p_value) override {}
	virtual real_t hinge_joint_get_param([[maybe_unused]] RID p_joint, [[maybe_unused]] PS3DE::HingeJointParam p_param) const override { return 0; }

	virtual void hinge_joint_set_flag([[maybe_unused]] RID p_joint, [[maybe_unused]] PS3DE::HingeJointFlag p_flag, [[maybe_unused]] bool p_enabled) override {}
	virtual bool hinge_joint_get_flag([[maybe_unused]] RID p_joint, [[maybe_unused]] PS3DE::HingeJointFlag p_flag) const override { return false; }

	virtual float hinge_joint_get_applied_force([[maybe_unused]] RID p_joint) const override { return 0.0f; }
	virtual float hinge_joint_get_applied_torque([[maybe_unused]] RID p_joint) const override { return 0.0f; }

	virtual void joint_make_slider([[maybe_unused]] RID p_joint, [[maybe_unused]] RID p_body_A, [[maybe_unused]] const Transform3D &p_local_frame_A, [[maybe_unused]] RID p_body_B, [[maybe_unused]] const Transform3D &p_local_frame_B) override {}

	virtual void slider_joint_set_param([[maybe_unused]] RID p_joint, [[maybe_unused]] PS3DE::SliderJointParam p_param, [[maybe_unused]] real_t p_value) override {}
	virtual real_t slider_joint_get_param([[maybe_unused]] RID p_joint, [[maybe_unused]] PS3DE::SliderJointParam p_param) const override { return 0; }

	virtual float slider_joint_get_applied_force([[maybe_unused]] RID p_joint) const override { return 0.0f; }
	virtual float slider_joint_get_applied_torque([[maybe_unused]] RID p_joint) const override { return 0.0f; }

	virtual void joint_make_cone_twist([[maybe_unused]] RID p_joint, [[maybe_unused]] RID p_body_A, [[maybe_unused]] const Transform3D &p_local_frame_A, [[maybe_unused]] RID p_body_B, [[maybe_unused]] const Transform3D &p_local_frame_B) override {}

	virtual void cone_twist_joint_set_param([[maybe_unused]] RID p_joint, [[maybe_unused]] PS3DE::ConeTwistJointParam p_param, [[maybe_unused]] real_t p_value) override {}
	virtual real_t cone_twist_joint_get_param([[maybe_unused]] RID p_joint, [[maybe_unused]] PS3DE::ConeTwistJointParam p_param) const override { return 0; }

	virtual float cone_twist_joint_get_applied_force([[maybe_unused]] RID p_joint) const override { return 0.0f; }
	virtual float cone_twist_joint_get_applied_torque([[maybe_unused]] RID p_joint) const override { return 0.0f; }

	virtual void joint_make_generic_6dof([[maybe_unused]] RID p_joint, [[maybe_unused]] RID p_body_A, [[maybe_unused]] const Transform3D &p_local_frame_A, [[maybe_unused]] RID p_body_B, [[maybe_unused]] const Transform3D &p_local_frame_B) override {}

	virtual void generic_6dof_joint_set_param([[maybe_unused]] RID p_joint, Vector3::Axis, [[maybe_unused]] PS3DE::G6DOFJointAxisParam p_param, [[maybe_unused]] real_t p_value) override {}
	virtual real_t generic_6dof_joint_get_param([[maybe_unused]] RID p_joint, Vector3::Axis, [[maybe_unused]] PS3DE::G6DOFJointAxisParam p_param) const override { return 0; }

	virtual void generic_6dof_joint_set_flag([[maybe_unused]] RID p_joint, Vector3::Axis, [[maybe_unused]] PS3DE::G6DOFJointAxisFlag p_flag, [[maybe_unused]] bool p_enable) override {}
	virtual bool generic_6dof_joint_get_flag([[maybe_unused]] RID p_joint, Vector3::Axis, [[maybe_unused]] PS3DE::G6DOFJointAxisFlag p_flag) const override { return false; }

	virtual void generic_6dof_joint_set_angular_target_rotation([[maybe_unused]] RID p_joint, [[maybe_unused]] const Quaternion &p_target_rotation) override {}
	virtual Quaternion generic_6dof_joint_get_angular_target_rotation([[maybe_unused]] RID p_joint) const override { return Quaternion(); }

	virtual float generic_6dof_joint_get_applied_force([[maybe_unused]] RID p_joint) const override { return 0.0f; }
	virtual float generic_6dof_joint_get_applied_torque([[maybe_unused]] RID p_joint) const override { return 0.0f; }

	/* MISC */

	virtual void free_rid([[maybe_unused]] RID p_rid) override {}

	virtual void set_active([[maybe_unused]] bool p_active) override {}
	virtual void init() override {
		space_state_dummy = memnew(PhysicsDirectSpaceState3DDummy);
		body_state_dummy = memnew(PhysicsDirectBodyState3DDummy(space_state_dummy));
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

	virtual int get_process_info([[maybe_unused]] PS3DE::ProcessInfo p_info) override { return 0; }
};
