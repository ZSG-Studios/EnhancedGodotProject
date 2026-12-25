#pragma once

#include <godot_cpp/classes/engine.hpp>
#include <godot_cpp/classes/physics_server3d_extension.hpp>
#include <godot_cpp/classes/physics_server3d_rendering_server_handler.hpp>
#include <godot_cpp/templates/hash_set.hpp>
#include <godot_cpp/templates/rid_owner.hpp>

#include <mutex>
#include <thread>
#include <vector>

#include "bodies/box3d_area_3d.h"
#include "bodies/box3d_body_3d.h"
#include "joints/box3d_joint_3d.h"
#include "spaces/box3d_space_3d.h"
#include "spaces/box3d_space_snapshot.h"

#include "box3d_globals.h"
#include "box3d_project_settings.h"

using namespace godot;

class Box3DPhysicsServer3D : public PhysicsServer3DExtension {
	GDCLASS(Box3DPhysicsServer3D, PhysicsServer3DExtension);

public:
	static Box3DPhysicsServer3D *get_singleton();

	// Shape API
	RID _world_boundary_shape_create() override;
	RID _separation_ray_shape_create() override;
	RID _sphere_shape_create() override;
	RID _box_shape_create() override;
	RID _capsule_shape_create() override;
	RID _cylinder_shape_create() override;
	RID _convex_polygon_shape_create() override;
	RID _concave_polygon_shape_create() override;
	RID _heightmap_shape_create() override;
	RID _custom_shape_create() override;
	void _shape_set_data(const RID &p_shape, const Variant &p_data) override;
	void _shape_set_custom_solver_bias(const RID &p_shape, float p_bias) override;
	void _shape_set_margin(const RID &p_shape, float p_margin) override;
	float _shape_get_margin(const RID &p_shape) const override;
	PhysicsServer3D::ShapeType _shape_get_type(const RID &p_shape) const override;
	Variant _shape_get_data(const RID &p_shape) const override;
	float _shape_get_custom_solver_bias(const RID &p_shape) const override;

	// Space API
	RID _space_create() override;
	void _space_set_active(const RID &p_space, bool p_active) override;
	bool _space_is_active(const RID &p_space) const override;
	void _space_set_param(const RID &p_space, PhysicsServer3D::SpaceParameter p_param, float p_value) override;
	float _space_get_param(const RID &p_space, PhysicsServer3D::SpaceParameter p_param) const override;
	PhysicsDirectSpaceState3D *_space_get_direct_state(const RID &p_space) override;
	void _space_set_debug_contacts(const RID &p_space, int32_t p_max_contacts) override;
	PackedVector3Array _space_get_contacts(const RID &p_space) const override;
	int32_t _space_get_contact_count(const RID &p_space) const override;

	// Box3D Space additional APIs
	Ref<Box3DSpaceSnapshot> space_snapshot(const RID &p_space) const;
	bool space_restore(const RID &p_space, const Ref<Box3DSpaceSnapshot> &p_snapshot);
	void space_step(const RID &p_space, float p_step);
	Array space_get_body_move_events(const RID &p_space) const;
	TypedArray<Dictionary> space_get_contact_hit_events(const RID &p_space) const;
	TypedArray<Dictionary> space_get_joint_events(const RID &p_space) const;
	void space_explode(const RID &p_space, const Vector3 &p_position, float p_radius, float p_falloff, float p_impulse_per_area, uint32_t p_collision_mask = UINT32_MAX);
	AABB space_get_bounds(const RID &p_space) const;
	Dictionary space_get_profile(const RID &p_space) const;
	Dictionary space_get_counters(const RID &p_space) const;
	bool space_start_recording(const RID &p_space, int32_t p_initial_capacity = 0);
	bool space_stop_recording(const RID &p_space, const String &p_save_path = String());
	bool validate_replay(const String &p_path) const;

	// Area API
	RID _area_create() override;
	void _area_set_space(const RID &p_area, const RID &p_space) override;
	RID _area_get_space(const RID &p_area) const override;
	void _area_add_shape(const RID &p_area, const RID &p_shape, const Transform3D &p_transform, bool p_disabled) override;
	void _area_set_shape(const RID &p_area, int32_t p_shape_idx, const RID &p_shape) override;
	void _area_set_shape_transform(const RID &p_area, int32_t p_shape_idx, const Transform3D &p_transform) override;
	void _area_set_shape_disabled(const RID &p_area, int32_t p_shape_idx, bool p_disabled) override;
	int32_t _area_get_shape_count(const RID &p_area) const override;
	RID _area_get_shape(const RID &p_area, int32_t p_shape_idx) const override;
	Transform3D _area_get_shape_transform(const RID &p_area, int32_t p_shape_idx) const override;
	void _area_remove_shape(const RID &p_area, int32_t p_shape_idx) override;
	void _area_clear_shapes(const RID &p_area) override;
	void _area_attach_object_instance_id(const RID &p_area, uint64_t p_id) override;
	uint64_t _area_get_object_instance_id(const RID &p_area) const override;
	void _area_set_param(const RID &p_area, PhysicsServer3D::AreaParameter p_param, const Variant &p_value) override;
	void _area_set_transform(const RID &p_area, const Transform3D &p_transform) override;
	Variant _area_get_param(const RID &p_area, PhysicsServer3D::AreaParameter p_param) const override;
	Transform3D _area_get_transform(const RID &p_area) const override;
	void _area_set_collision_layer(const RID &p_area, uint32_t p_layer) override;
	uint32_t _area_get_collision_layer(const RID &p_area) const override;
	void _area_set_collision_mask(const RID &p_area, uint32_t p_mask) override;
	uint32_t _area_get_collision_mask(const RID &p_area) const override;
	void _area_set_monitorable(const RID &p_area, bool p_monitorable) override;
	void _area_set_ray_pickable(const RID &p_area, bool p_enable) override;
	void _area_set_monitor_callback(const RID &p_area, const Callable &p_callback) override;
	void _area_set_area_monitor_callback(const RID &p_area, const Callable &p_callback) override;

	// Body API
	RID _body_create() override;
	void _body_set_space(const RID &p_body, const RID &p_space) override;
	RID _body_get_space(const RID &p_body) const override;
	void _body_set_mode(const RID &p_body, PhysicsServer3D::BodyMode p_mode) override;
	PhysicsServer3D::BodyMode _body_get_mode(const RID &p_body) const override;

	// Box3D Body additional APIs
	void body_set_user_data(const RID &p_body, const Variant &p_variant) const;
	Variant body_get_user_data(const RID &p_body) const;
	void body_set_target_transform(const RID &p_body, const Transform3D &p_target, float p_time_step, bool p_wake = true);
	void body_set_allow_fast_rotation(const RID &p_body, bool p_allow);
	bool body_is_fast_rotation_allowed(const RID &p_body) const;
	void body_set_safety_factor(const RID &p_body, float p_factor);
	float body_get_safety_factor(const RID &p_body) const;
	void body_set_enable_contact_recycling(const RID &p_body, bool p_enable);
	bool body_is_contact_recycling_enabled(const RID &p_body) const;
	void body_set_enable_hit_events(const RID &p_body, bool p_enable);
	void body_set_rolling_resistance(const RID &p_body, float p_resistance);
	float body_get_rolling_resistance(const RID &p_body) const;
	void body_set_tangent_velocity(const RID &p_body, const Vector3 &p_velocity);
	Vector3 body_get_tangent_velocity(const RID &p_body) const;
	void body_apply_wind(const RID &p_body, const Vector3 &p_wind, float p_drag, float p_lift, float p_max_speed, bool p_wake = true);

	void _body_add_shape(const RID &p_body, const RID &p_shape, const Transform3D &p_transform, bool p_disabled) override;
	void _body_set_shape(const RID &p_body, int32_t p_shape_idx, const RID &p_shape) override;
	void _body_set_shape_transform(const RID &p_body, int32_t p_shape_idx, const Transform3D &p_transform) override;
	void _body_set_shape_disabled(const RID &p_body, int32_t p_shape_idx, bool p_disabled) override;
	int32_t _body_get_shape_count(const RID &p_body) const override;
	RID _body_get_shape(const RID &p_body, int32_t p_shape_idx) const override;
	Transform3D _body_get_shape_transform(const RID &p_body, int32_t p_shape_idx) const override;
	void _body_remove_shape(const RID &p_body, int32_t p_shape_idx) override;
	void _body_clear_shapes(const RID &p_body) override;
	void _body_attach_object_instance_id(const RID &p_body, uint64_t p_id) override;
	uint64_t _body_get_object_instance_id(const RID &p_body) const override;
	void _body_set_enable_continuous_collision_detection(const RID &p_body, bool p_enable) override;
	bool _body_is_continuous_collision_detection_enabled(const RID &p_body) const override;
	void _body_set_collision_layer(const RID &p_body, uint32_t p_layer) override;
	uint32_t _body_get_collision_layer(const RID &p_body) const override;
	void _body_set_collision_mask(const RID &p_body, uint32_t p_mask) override;
	uint32_t _body_get_collision_mask(const RID &p_body) const override;
	void _body_set_collision_priority(const RID &p_body, float p_priority) override;
	float _body_get_collision_priority(const RID &p_body) const override;
	void _body_set_user_flags(const RID &p_body, uint32_t p_flags) override;
	uint32_t _body_get_user_flags(const RID &p_body) const override;
	void _body_set_param(const RID &p_body, PhysicsServer3D::BodyParameter p_param, const Variant &p_value) override;
	Variant _body_get_param(const RID &p_body, PhysicsServer3D::BodyParameter p_param) const override;
	void _body_reset_mass_properties(const RID &p_body) override;
	void _body_set_state(const RID &p_body, PhysicsServer3D::BodyState p_state, const Variant &p_value) override;
	Variant _body_get_state(const RID &p_body, PhysicsServer3D::BodyState p_state) const override;

	void _body_apply_central_impulse(const RID &p_body, const Vector3 &p_impulse) override;
	void _body_apply_impulse(const RID &p_body, const Vector3 &p_impulse, const Vector3 &p_position) override;
	void _body_apply_torque_impulse(const RID &p_body, const Vector3 &p_impulse) override;
	void _body_apply_central_force(const RID &p_body, const Vector3 &p_force) override;
	void _body_apply_force(const RID &p_body, const Vector3 &p_force, const Vector3 &p_position) override;
	void _body_apply_torque(const RID &p_body, const Vector3 &p_torque) override;
	void _body_add_constant_central_force(const RID &p_body, const Vector3 &p_force) override;
	void _body_add_constant_force(const RID &p_body, const Vector3 &p_force, const Vector3 &p_position) override;
	void _body_add_constant_torque(const RID &p_body, const Vector3 &p_torque) override;
	void _body_set_constant_force(const RID &p_body, const Vector3 &p_force) override;
	Vector3 _body_get_constant_force(const RID &p_body) const override;
	void _body_set_constant_torque(const RID &p_body, const Vector3 &p_torque) override;
	Vector3 _body_get_constant_torque(const RID &p_body) const override;
	void _body_set_axis_velocity(const RID &p_body, const Vector3 &p_axis_velocity) override;
	void _body_set_axis_lock(const RID &p_body, PhysicsServer3D::BodyAxis p_axis, bool p_lock) override;
	bool _body_is_axis_locked(const RID &p_body, PhysicsServer3D::BodyAxis p_axis) const override;
	void _body_add_collision_exception(const RID &p_body, const RID &p_excepted_body) override;
	void _body_remove_collision_exception(const RID &p_body, const RID &p_excepted_body) override;
	TypedArray<RID> _body_get_collision_exceptions(const RID &p_body) const override;
	void _body_set_max_contacts_reported(const RID &p_body, int32_t p_amount) override;
	int32_t _body_get_max_contacts_reported(const RID &p_body) const override;
	void _body_set_contacts_reported_depth_threshold(const RID &p_body, float p_threshold) override;
	float _body_get_contacts_reported_depth_threshold(const RID &p_body) const override;
	void _body_set_omit_force_integration(const RID &p_body, bool p_enable) override;
	bool _body_is_omitting_force_integration(const RID &p_body) const override;
	void _body_set_state_sync_callback(const RID &p_body, const Callable &p_callable) override;
	void _body_set_force_integration_callback(const RID &p_body, const Callable &p_callable, const Variant &p_userdata) override;
	void _body_set_ray_pickable(const RID &p_body, bool p_enable) override;
	bool _body_test_motion(
			const RID &p_body,
			const Transform3D &p_from,
			const Vector3 &p_motion,
			float p_margin,
			int32_t p_max_collisions,
			bool p_collide_separation_ray,
			bool p_recovery_as_collision,
			PhysicsServer3DExtensionMotionResult *p_result) const override;
	PhysicsDirectBodyState3D *_body_get_direct_state(const RID &p_body) override;

	// Soft Body API (unsupported by Box3D; stubbed cleanly)
	RID _soft_body_create() override;
	void _soft_body_update_rendering_server(const RID &p_body, PhysicsServer3DRenderingServerHandler *p_rendering_server_handler) override {}
	void _soft_body_set_space(const RID &p_body, const RID &p_space) override {}
	RID _soft_body_get_space(const RID &p_body) const override { return RID(); }
	void _soft_body_set_ray_pickable(const RID &p_body, bool p_enable) override {}
	void _soft_body_set_collision_layer(const RID &p_body, uint32_t p_layer) override {}
	uint32_t _soft_body_get_collision_layer(const RID &p_body) const override { return 0; }
	void _soft_body_set_collision_mask(const RID &p_body, uint32_t p_mask) override {}
	uint32_t _soft_body_get_collision_mask(const RID &p_body) const override { return 0; }
	void _soft_body_add_collision_exception(const RID &p_body, const RID &p_body_b) override {}
	void _soft_body_remove_collision_exception(const RID &p_body, const RID &p_body_b) override {}
	TypedArray<RID> _soft_body_get_collision_exceptions(const RID &p_body) const override { return TypedArray<RID>(); }
	void _soft_body_set_state(const RID &p_body, PhysicsServer3D::BodyState p_state, const Variant &p_variant) override {}
	Variant _soft_body_get_state(const RID &p_body, PhysicsServer3D::BodyState p_state) const override { return Variant(); }
	void _soft_body_set_transform(const RID &p_body, const Transform3D &p_transform) override {}
	void _soft_body_set_simulation_precision(const RID &p_body, int32_t p_simulation_precision) override {}
	int32_t _soft_body_get_simulation_precision(const RID &p_body) const override { return 0; }
	void _soft_body_set_total_mass(const RID &p_body, float p_total_mass) override {}
	float _soft_body_get_total_mass(const RID &p_body) const override { return 0.0f; }
	void _soft_body_set_linear_stiffness(const RID &p_body, float p_linear_stiffness) override {}
	float _soft_body_get_linear_stiffness(const RID &p_body) const override { return 0.0f; }
	void _soft_body_set_shrinking_factor(const RID &p_body, float p_shrinking_factor) override {}
	float _soft_body_get_shrinking_factor(const RID &p_body) const override { return 0.0f; }
	void _soft_body_set_pressure_coefficient(const RID &p_body, float p_pressure_coefficient) override {}
	float _soft_body_get_pressure_coefficient(const RID &p_body) const override { return 0.0f; }
	void _soft_body_set_damping_coefficient(const RID &p_body, float p_damping_coefficient) override {}
	float _soft_body_get_damping_coefficient(const RID &p_body) const override { return 0.0f; }
	void _soft_body_set_drag_coefficient(const RID &p_body, float p_drag_coefficient) override {}
	float _soft_body_get_drag_coefficient(const RID &p_body) const override { return 0.0f; }
	void _soft_body_set_mesh(const RID &p_body, const RID &p_mesh) override {}
	AABB _soft_body_get_bounds(const RID &p_body) const override { return AABB(); }
	void _soft_body_move_point(const RID &p_body, int32_t p_point_index, const Vector3 &p_global_position) override {}
	Vector3 _soft_body_get_point_global_position(const RID &p_body, int32_t p_point_index) const override { return Vector3(); }
	void _soft_body_remove_all_pinned_points(const RID &p_body) override {}
	void _soft_body_pin_point(const RID &p_body, int32_t p_point_index, bool p_pin) override {}
	bool _soft_body_is_point_pinned(const RID &p_body, int32_t p_point_index) const override { return false; }
	void _soft_body_apply_point_impulse(const RID &p_body, int32_t p_point_index, const Vector3 &p_impulse) override {}
	void _soft_body_apply_point_force(const RID &p_body, int32_t p_point_index, const Vector3 &p_force) override {}
	void _soft_body_apply_central_impulse(const RID &p_body, const Vector3 &p_impulse) override {}
	void _soft_body_apply_central_force(const RID &p_body, const Vector3 &p_force) override {}

	// Joint API
	RID _joint_create() override;
	void _joint_clear(const RID &p_joint) override;
	void _joint_make_pin(const RID &p_joint, const RID &p_body_a, const Vector3 &p_local_a, const RID &p_body_b, const Vector3 &p_local_b) override;
	void _pin_joint_set_param(const RID &p_joint, PhysicsServer3D::PinJointParam p_param, float p_value) override;
	float _pin_joint_get_param(const RID &p_joint, PhysicsServer3D::PinJointParam p_param) const override;
	void _pin_joint_set_local_a(const RID &p_joint, const Vector3 &p_local_a) override;
	Vector3 _pin_joint_get_local_a(const RID &p_joint) const override;
	void _pin_joint_set_local_b(const RID &p_joint, const Vector3 &p_local_b) override;
	Vector3 _pin_joint_get_local_b(const RID &p_joint) const override;
	float _pin_joint_get_applied_force(const RID &p_joint) const override;

	void _joint_make_hinge(const RID &p_joint, const RID &p_body_a, const Transform3D &p_hinge_a, const RID &p_body_b, const Transform3D &p_hinge_b) override;
	void _joint_make_hinge_simple(const RID &p_joint, const RID &p_body_a, const Vector3 &p_pivot_a, const Vector3 &p_axis_a, const RID &p_body_b, const Vector3 &p_pivot_b, const Vector3 &p_axis_b) override;
	void _hinge_joint_set_param(const RID &p_joint, PhysicsServer3D::HingeJointParam p_param, float p_value) override;
	float _hinge_joint_get_param(const RID &p_joint, PhysicsServer3D::HingeJointParam p_param) const override;
	void _hinge_joint_set_flag(const RID &p_joint, PhysicsServer3D::HingeJointFlag p_flag, bool p_enabled) override;
	bool _hinge_joint_get_flag(const RID &p_joint, PhysicsServer3D::HingeJointFlag p_flag) const override;
	float _hinge_joint_get_applied_force(const RID &p_joint) const override;
	float _hinge_joint_get_applied_torque(const RID &p_joint) const override;

	void _joint_make_slider(const RID &p_joint, const RID &p_body_a, const Transform3D &p_local_ref_a, const RID &p_body_b, const Transform3D &p_local_ref_b) override;
	void _slider_joint_set_param(const RID &p_joint, PhysicsServer3D::SliderJointParam p_param, float p_value) override;
	float _slider_joint_get_param(const RID &p_joint, PhysicsServer3D::SliderJointParam p_param) const override;
	float _slider_joint_get_applied_force(const RID &p_joint) const override;
	float _slider_joint_get_applied_torque(const RID &p_joint) const override;

	void _joint_make_cone_twist(const RID &p_joint, const RID &p_body_a, const Transform3D &p_local_ref_a, const RID &p_body_b, const Transform3D &p_local_ref_b) override;
	void _cone_twist_joint_set_param(const RID &p_joint, PhysicsServer3D::ConeTwistJointParam p_param, float p_value) override;
	float _cone_twist_joint_get_param(const RID &p_joint, PhysicsServer3D::ConeTwistJointParam p_param) const override;
	float _cone_twist_joint_get_applied_force(const RID &p_joint) const override;
	float _cone_twist_joint_get_applied_torque(const RID &p_joint) const override;

	void _joint_make_generic_6dof(const RID &p_joint, const RID &p_body_a, const Transform3D &p_local_ref_a, const RID &p_body_b, const Transform3D &p_local_ref_b) override;
	void _generic_6dof_joint_set_param(const RID &p_joint, Vector3::Axis p_axis, PhysicsServer3D::G6DOFJointAxisParam p_param, float p_value) override;
	float _generic_6dof_joint_get_param(const RID &p_joint, Vector3::Axis p_axis, PhysicsServer3D::G6DOFJointAxisParam p_param) const override;
	void _generic_6dof_joint_set_flag(const RID &p_joint, Vector3::Axis p_axis, PhysicsServer3D::G6DOFJointAxisFlag p_flag, bool p_enable) override;
	bool _generic_6dof_joint_get_flag(const RID &p_joint, Vector3::Axis p_axis, PhysicsServer3D::G6DOFJointAxisFlag p_flag) const override;
	float _generic_6dof_joint_get_applied_force(const RID &p_joint) const override;
	float _generic_6dof_joint_get_applied_torque(const RID &p_joint) const override;
	void _generic_6dof_joint_set_angular_target_rotation(const RID &p_joint, const Quaternion &p_target_rotation) override;
	Quaternion _generic_6dof_joint_get_angular_target_rotation(const RID &p_joint) const override;

	PhysicsServer3D::JointType _joint_get_type(const RID &p_joint) const override;
	void _joint_set_solver_priority(const RID &p_joint, int32_t p_priority) override;
	int32_t _joint_get_solver_priority(const RID &p_joint) const override;
	void _joint_disable_collisions_between_bodies(const RID &p_joint, bool p_disable) override;
	bool _joint_is_disabled_collisions_between_bodies(const RID &p_joint) const override;

	// Box3D Native Joint additional APIs
	void joint_make_distance(const RID &p_joint, const RID &p_body_a, const Transform3D &p_frame_a, const RID &p_body_b, const Transform3D &p_frame_b, const Dictionary &p_options = Dictionary());
	void joint_make_weld(const RID &p_joint, const RID &p_body_a, const Transform3D &p_frame_a, const RID &p_body_b, const Transform3D &p_frame_b, const Dictionary &p_options = Dictionary());
	void joint_make_motor(const RID &p_joint, const RID &p_body_a, const Transform3D &p_frame_a, const RID &p_body_b, const Transform3D &p_frame_b, const Dictionary &p_options = Dictionary());
	void joint_make_wheel(const RID &p_joint, const RID &p_body_a, const Transform3D &p_frame_a, const RID &p_body_b, const Transform3D &p_frame_b, const Dictionary &p_options = Dictionary());
	void joint_make_parallel(const RID &p_joint, const RID &p_body_a, const Transform3D &p_frame_a, const RID &p_body_b, const Transform3D &p_frame_b, const Dictionary &p_options = Dictionary());
	void joint_make_motion_lock(const RID &p_joint, const RID &p_body_a, const Transform3D &p_frame_a, const RID &p_body_b, const Transform3D &p_frame_b, const Dictionary &p_options = Dictionary());
	void joint_make_mover(const RID &p_joint, const RID &p_body_a, const Transform3D &p_frame_a, const RID &p_body_b, const Transform3D &p_frame_b, const Dictionary &p_options = Dictionary());
	void joint_make_pogo(const RID &p_joint, const RID &p_body_a, const Transform3D &p_frame_a, const RID &p_body_b, const Transform3D &p_frame_b, const Dictionary &p_options = Dictionary());
	void joint_make_tire(const RID &p_joint, const RID &p_body_a, const Transform3D &p_frame_a, const RID &p_body_b, const Transform3D &p_frame_b, const Dictionary &p_options = Dictionary());

	void joint_set_constraint_tuning(const RID &p_joint, float p_hertz, float p_damping_ratio);
	Vector2 joint_get_constraint_tuning(const RID &p_joint) const;
	void joint_set_force_threshold(const RID &p_joint, float p_threshold);
	void joint_set_torque_threshold(const RID &p_joint, float p_threshold);
	Vector3 joint_get_constraint_force(const RID &p_joint) const;
	Vector3 joint_get_constraint_torque(const RID &p_joint) const;
	float joint_get_linear_separation(const RID &p_joint) const;
	float joint_get_angular_separation(const RID &p_joint) const;

	void wheel_joint_set_spin_motor_speed(const RID &p_joint, float p_speed);
	void wheel_joint_set_target_steering_angle(const RID &p_joint, float p_radians);
	void tire_joint_set_contact(const RID &p_joint, const Vector3 &p_local_point_a, const Vector3 &p_normal);
	void tire_joint_set_brake_force(const RID &p_joint, float p_force);
	void mover_joint_set_linear_velocity(const RID &p_joint, const Vector3 &p_velocity);
	void pogo_joint_set_normal(const RID &p_joint, const Vector3 &p_normal);
	void distance_joint_set_length(const RID &p_joint, float p_length);
	void motor_joint_set_linear_velocity(const RID &p_joint, const Vector3 &p_velocity);
	void motor_joint_set_angular_velocity(const RID &p_joint, const Vector3 &p_velocity);

	// Misc API
	void _free_rid(const RID &p_rid) override;
	void _set_active(bool p_active) override;
	void _init() override;
	void _step(float p_step) override;
	void _sync() override;
	void _flush_queries() override;
	void _end_sync() override {}
	void _finish() override;
	bool _is_flushing_queries() const override;
	int32_t _get_process_info(PhysicsServer3D::ProcessInfo p_process_info) override;

	Box3DPhysicsServer3D();
	~Box3DPhysicsServer3D() override;

	Box3DShape3D *get_shape(const RID &p_rid) const { return shape_owner.get_or_null(p_rid); }
	Box3DBody3D *get_body(const RID &p_rid) const { return body_owner.get_or_null(p_rid); }
	Box3DArea3D *get_area(const RID &p_rid) const { return area_owner.get_or_null(p_rid); }
	Box3DSpace3D *get_space(const RID &p_rid) const { return space_owner.get_or_null(p_rid); }
	Box3DJoint3D *get_joint(const RID &p_rid) const { return joint_owner.get_or_null(p_rid); }

private:
	static void _bind_methods();
	void free_rid_on_owner(const RID &p_rid);
	void drain_pending_rid_frees();

	const std::thread::id owner_thread = std::this_thread::get_id();
	std::mutex pending_rid_frees_mutex;
	std::vector<RID> pending_rid_frees;

	bool active = true;
	bool flushing_queries = false;

	LocalVector<Box3DBody3D *> bodies_to_delete;
	LocalVector<Box3DArea3D *> areas_to_delete;

	mutable RID_PtrOwner<Box3DSpace3D> space_owner;
	mutable RID_PtrOwner<Box3DBody3D> body_owner;
	// Unsupported SoftBody nodes still need owned RIDs for attach/free lifecycle.
	// This metadata never allocates a Box3D body or enters a physics space.
	mutable RID_Owner<uint64_t> unsupported_soft_body_owner;
	mutable RID_PtrOwner<Box3DArea3D> area_owner;
	mutable RID_PtrOwner<Box3DShape3D> shape_owner;
	mutable RID_PtrOwner<Box3DJoint3D> joint_owner;

	HashSet<Box3DSpace3D *> active_spaces;

	static Box3DPhysicsServer3D *singleton;
};
