#include "box3d_physics_server_3d.h"

#include "joints/box3d_cone_twist_joint_3d.h"
#include "joints/box3d_generic_6dof_joint_3d.h"
#include "joints/box3d_hinge_joint_3d.h"
#include "joints/box3d_native_joints.h"
#include "joints/box3d_pin_joint_3d.h"
#include "joints/box3d_slider_joint_3d.h"
#include "shapes/box3d_box_shape_3d.h"
#include "shapes/box3d_capsule_shape_3d.h"
#include "shapes/box3d_concave_polygon_shape_3d.h"
#include "shapes/box3d_convex_polygon_shape_3d.h"
#include "shapes/box3d_cylinder_shape_3d.h"
#include "shapes/box3d_height_map_shape_3d.h"
#include "shapes/box3d_separation_ray_shape_3d.h"
#include "shapes/box3d_sphere_shape_3d.h"
#include "shapes/box3d_world_boundary_shape_3d.h"

#include <godot_cpp/variant/utility_functions.hpp>

Box3DPhysicsServer3D *Box3DPhysicsServer3D::singleton = nullptr;

Box3DPhysicsServer3D::Box3DPhysicsServer3D() {
	singleton = this;
	Engine::get_singleton()->register_singleton("Box3DPhysicsServer3D", this);
}

Box3DPhysicsServer3D::~Box3DPhysicsServer3D() {
	if (singleton == this) {
		Engine::get_singleton()->unregister_singleton("Box3DPhysicsServer3D");
		singleton = nullptr;
	}
}

Box3DPhysicsServer3D *Box3DPhysicsServer3D::get_singleton() {
	return singleton;
}

void Box3DPhysicsServer3D::_bind_methods() {
	// Space extra APIs
	ClassDB::bind_method(D_METHOD("space_snapshot", "space"), &Box3DPhysicsServer3D::space_snapshot);
	ClassDB::bind_method(D_METHOD("space_restore", "space", "snapshot"), &Box3DPhysicsServer3D::space_restore);
	ClassDB::bind_method(D_METHOD("space_step", "space", "step"), &Box3DPhysicsServer3D::space_step);
	ClassDB::bind_method(D_METHOD("space_get_body_move_events", "space"), &Box3DPhysicsServer3D::space_get_body_move_events);
	ClassDB::bind_method(D_METHOD("space_get_contact_hit_events", "space"), &Box3DPhysicsServer3D::space_get_contact_hit_events);
	ClassDB::bind_method(D_METHOD("space_get_joint_events", "space"), &Box3DPhysicsServer3D::space_get_joint_events);
	ClassDB::bind_method(
			D_METHOD("space_explode", "space", "position", "radius", "falloff", "impulse_per_area", "collision_mask"),
			&Box3DPhysicsServer3D::space_explode,
			DEFVAL(UINT32_MAX));
	ClassDB::bind_method(D_METHOD("space_get_bounds", "space"), &Box3DPhysicsServer3D::space_get_bounds);
	ClassDB::bind_method(D_METHOD("space_get_profile", "space"), &Box3DPhysicsServer3D::space_get_profile);
	ClassDB::bind_method(D_METHOD("space_get_counters", "space"), &Box3DPhysicsServer3D::space_get_counters);
	ClassDB::bind_method(D_METHOD("space_start_recording", "space", "initial_capacity"), &Box3DPhysicsServer3D::space_start_recording, DEFVAL(0));
	ClassDB::bind_method(D_METHOD("space_stop_recording", "space", "save_path"), &Box3DPhysicsServer3D::space_stop_recording, DEFVAL(String()));
	ClassDB::bind_method(D_METHOD("validate_replay", "path"), &Box3DPhysicsServer3D::validate_replay);

	// Body extra APIs
	ClassDB::bind_method(D_METHOD("body_set_user_data", "body", "data"), &Box3DPhysicsServer3D::body_set_user_data);
	ClassDB::bind_method(D_METHOD("body_get_user_data", "body"), &Box3DPhysicsServer3D::body_get_user_data);
	ClassDB::bind_method(D_METHOD("body_set_target_transform", "body", "target", "time_step", "wake"), &Box3DPhysicsServer3D::body_set_target_transform, DEFVAL(true));
	ClassDB::bind_method(D_METHOD("body_set_allow_fast_rotation", "body", "allow"), &Box3DPhysicsServer3D::body_set_allow_fast_rotation);
	ClassDB::bind_method(D_METHOD("body_is_fast_rotation_allowed", "body"), &Box3DPhysicsServer3D::body_is_fast_rotation_allowed);
	ClassDB::bind_method(D_METHOD("body_set_safety_factor", "body", "factor"), &Box3DPhysicsServer3D::body_set_safety_factor);
	ClassDB::bind_method(D_METHOD("body_get_safety_factor", "body"), &Box3DPhysicsServer3D::body_get_safety_factor);
	ClassDB::bind_method(D_METHOD("body_set_enable_contact_recycling", "body", "enable"), &Box3DPhysicsServer3D::body_set_enable_contact_recycling);
	ClassDB::bind_method(D_METHOD("body_is_contact_recycling_enabled", "body"), &Box3DPhysicsServer3D::body_is_contact_recycling_enabled);
	ClassDB::bind_method(D_METHOD("body_set_enable_hit_events", "body", "enable"), &Box3DPhysicsServer3D::body_set_enable_hit_events);
	ClassDB::bind_method(D_METHOD("body_set_rolling_resistance", "body", "resistance"), &Box3DPhysicsServer3D::body_set_rolling_resistance);
	ClassDB::bind_method(D_METHOD("body_get_rolling_resistance", "body"), &Box3DPhysicsServer3D::body_get_rolling_resistance);
	ClassDB::bind_method(D_METHOD("body_set_tangent_velocity", "body", "velocity"), &Box3DPhysicsServer3D::body_set_tangent_velocity);
	ClassDB::bind_method(D_METHOD("body_get_tangent_velocity", "body"), &Box3DPhysicsServer3D::body_get_tangent_velocity);
	ClassDB::bind_method(D_METHOD("body_apply_wind", "body", "wind", "drag", "lift", "max_speed", "wake"), &Box3DPhysicsServer3D::body_apply_wind, DEFVAL(true));

	// Native Box3D Joint APIs
	ClassDB::bind_method(D_METHOD("joint_make_distance", "joint", "body_a", "frame_a", "body_b", "frame_b", "options"), &Box3DPhysicsServer3D::joint_make_distance, DEFVAL(Dictionary()));
	ClassDB::bind_method(D_METHOD("joint_make_weld", "joint", "body_a", "frame_a", "body_b", "frame_b", "options"), &Box3DPhysicsServer3D::joint_make_weld, DEFVAL(Dictionary()));
	ClassDB::bind_method(D_METHOD("joint_make_motor", "joint", "body_a", "frame_a", "body_b", "frame_b", "options"), &Box3DPhysicsServer3D::joint_make_motor, DEFVAL(Dictionary()));
	ClassDB::bind_method(D_METHOD("joint_make_wheel", "joint", "body_a", "frame_a", "body_b", "frame_b", "options"), &Box3DPhysicsServer3D::joint_make_wheel, DEFVAL(Dictionary()));
	ClassDB::bind_method(D_METHOD("joint_make_parallel", "joint", "body_a", "frame_a", "body_b", "frame_b", "options"), &Box3DPhysicsServer3D::joint_make_parallel, DEFVAL(Dictionary()));
	ClassDB::bind_method(D_METHOD("joint_make_motion_lock", "joint", "body_a", "frame_a", "body_b", "frame_b", "options"), &Box3DPhysicsServer3D::joint_make_motion_lock, DEFVAL(Dictionary()));
	ClassDB::bind_method(D_METHOD("joint_make_mover", "joint", "body_a", "frame_a", "body_b", "frame_b", "options"), &Box3DPhysicsServer3D::joint_make_mover, DEFVAL(Dictionary()));
	ClassDB::bind_method(D_METHOD("joint_make_pogo", "joint", "body_a", "frame_a", "body_b", "frame_b", "options"), &Box3DPhysicsServer3D::joint_make_pogo, DEFVAL(Dictionary()));
	ClassDB::bind_method(D_METHOD("joint_make_tire", "joint", "body_a", "frame_a", "body_b", "frame_b", "options"), &Box3DPhysicsServer3D::joint_make_tire, DEFVAL(Dictionary()));

	ClassDB::bind_method(D_METHOD("joint_set_constraint_tuning", "joint", "hertz", "damping_ratio"), &Box3DPhysicsServer3D::joint_set_constraint_tuning);
	ClassDB::bind_method(D_METHOD("joint_get_constraint_tuning", "joint"), &Box3DPhysicsServer3D::joint_get_constraint_tuning);
	ClassDB::bind_method(D_METHOD("joint_set_force_threshold", "joint", "threshold"), &Box3DPhysicsServer3D::joint_set_force_threshold);
	ClassDB::bind_method(D_METHOD("joint_set_torque_threshold", "joint", "threshold"), &Box3DPhysicsServer3D::joint_set_torque_threshold);
	ClassDB::bind_method(D_METHOD("joint_get_constraint_force", "joint"), &Box3DPhysicsServer3D::joint_get_constraint_force);
	ClassDB::bind_method(D_METHOD("joint_get_constraint_torque", "joint"), &Box3DPhysicsServer3D::joint_get_constraint_torque);
	ClassDB::bind_method(D_METHOD("joint_get_linear_separation", "joint"), &Box3DPhysicsServer3D::joint_get_linear_separation);
	ClassDB::bind_method(D_METHOD("joint_get_angular_separation", "joint"), &Box3DPhysicsServer3D::joint_get_angular_separation);

	ClassDB::bind_method(D_METHOD("wheel_joint_set_spin_motor_speed", "joint", "speed"), &Box3DPhysicsServer3D::wheel_joint_set_spin_motor_speed);
	ClassDB::bind_method(D_METHOD("wheel_joint_set_target_steering_angle", "joint", "radians"), &Box3DPhysicsServer3D::wheel_joint_set_target_steering_angle);
	ClassDB::bind_method(D_METHOD("tire_joint_set_contact", "joint", "local_point_a", "normal"), &Box3DPhysicsServer3D::tire_joint_set_contact);
	ClassDB::bind_method(D_METHOD("tire_joint_set_brake_force", "joint", "force"), &Box3DPhysicsServer3D::tire_joint_set_brake_force);
	ClassDB::bind_method(D_METHOD("mover_joint_set_linear_velocity", "joint", "velocity"), &Box3DPhysicsServer3D::mover_joint_set_linear_velocity);
	ClassDB::bind_method(D_METHOD("pogo_joint_set_normal", "joint", "normal"), &Box3DPhysicsServer3D::pogo_joint_set_normal);
	ClassDB::bind_method(D_METHOD("distance_joint_set_length", "joint", "length"), &Box3DPhysicsServer3D::distance_joint_set_length);
	ClassDB::bind_method(D_METHOD("motor_joint_set_linear_velocity", "joint", "velocity"), &Box3DPhysicsServer3D::motor_joint_set_linear_velocity);
	ClassDB::bind_method(D_METHOD("motor_joint_set_angular_velocity", "joint", "velocity"), &Box3DPhysicsServer3D::motor_joint_set_angular_velocity);
}

// Shape API

RID Box3DPhysicsServer3D::_world_boundary_shape_create() {
	Box3DShape3D *shape = memnew(Box3DWorldBoundaryShape3D);
	RID rid = shape_owner.make_rid(shape);
	shape->set_rid(rid);
	return rid;
}

RID Box3DPhysicsServer3D::_separation_ray_shape_create() {
	Box3DShape3D *shape = memnew(Box3DSeparationRayShape3D);
	RID rid = shape_owner.make_rid(shape);
	shape->set_rid(rid);
	return rid;
}

RID Box3DPhysicsServer3D::_sphere_shape_create() {
	Box3DShape3D *shape = memnew(Box3DSphereShape3D);
	RID rid = shape_owner.make_rid(shape);
	shape->set_rid(rid);
	return rid;
}

RID Box3DPhysicsServer3D::_box_shape_create() {
	Box3DShape3D *shape = memnew(Box3DBoxShape3D);
	RID rid = shape_owner.make_rid(shape);
	shape->set_rid(rid);
	return rid;
}

RID Box3DPhysicsServer3D::_capsule_shape_create() {
	Box3DShape3D *shape = memnew(Box3DCapsuleShape3D);
	RID rid = shape_owner.make_rid(shape);
	shape->set_rid(rid);
	return rid;
}

RID Box3DPhysicsServer3D::_cylinder_shape_create() {
	Box3DShape3D *shape = memnew(Box3DCylinderShape3D);
	RID rid = shape_owner.make_rid(shape);
	shape->set_rid(rid);
	return rid;
}

RID Box3DPhysicsServer3D::_convex_polygon_shape_create() {
	Box3DShape3D *shape = memnew(Box3DConvexPolygonShape3D);
	RID rid = shape_owner.make_rid(shape);
	shape->set_rid(rid);
	return rid;
}

RID Box3DPhysicsServer3D::_concave_polygon_shape_create() {
	Box3DShape3D *shape = memnew(Box3DConcavePolygonShape3D);
	RID rid = shape_owner.make_rid(shape);
	shape->set_rid(rid);
	return rid;
}

RID Box3DPhysicsServer3D::_heightmap_shape_create() {
	Box3DShape3D *shape = memnew(Box3DHeightMapShape3D);
	RID rid = shape_owner.make_rid(shape);
	shape->set_rid(rid);
	return rid;
}

RID Box3DPhysicsServer3D::_custom_shape_create() {
	ERR_FAIL_V_MSG(RID(), "Box3D: Custom shapes are not supported via _custom_shape_create.");
}

void Box3DPhysicsServer3D::_shape_set_data(const RID &p_shape, const Variant &p_data) {
	Box3DShape3D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL(shape);
	shape->set_data(p_data);
}

void Box3DPhysicsServer3D::_shape_set_custom_solver_bias(const RID &p_shape, float p_bias) {
	Box3DShape3D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL(shape);
	shape->set_custom_solver_bias(p_bias);
}

void Box3DPhysicsServer3D::_shape_set_margin(const RID &p_shape, float p_margin) {
	Box3DShape3D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL(shape);
	shape->set_margin(p_margin);
}

float Box3DPhysicsServer3D::_shape_get_margin(const RID &p_shape) const {
	Box3DShape3D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL_V(shape, 0.0f);
	return shape->get_margin();
}

PhysicsServer3D::ShapeType Box3DPhysicsServer3D::_shape_get_type(const RID &p_shape) const {
	Box3DShape3D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL_V(shape, ShapeType::SHAPE_CUSTOM);
	return shape->get_type();
}

Variant Box3DPhysicsServer3D::_shape_get_data(const RID &p_shape) const {
	Box3DShape3D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL_V(shape, Variant());
	return shape->get_data();
}

float Box3DPhysicsServer3D::_shape_get_custom_solver_bias(const RID &p_shape) const {
	Box3DShape3D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL_V(shape, 0.0f);
	return shape->get_custom_solver_bias();
}

// Space API

RID Box3DPhysicsServer3D::_space_create() {
	Box3DSpace3D *space = memnew(Box3DSpace3D);
	RID space_rid = space_owner.make_rid(space);
	space->set_rid(space_rid);

	RID default_area_rid = _area_create();
	Box3DArea3D *default_area = area_owner.get_or_null(default_area_rid);
	ERR_FAIL_NULL_V(default_area, RID());

	space->set_default_area(default_area);
	_area_set_space(default_area_rid, space_rid);

	return space_rid;
}

void Box3DPhysicsServer3D::_space_set_active(const RID &p_space, bool p_active) {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL(space);
	if (p_active) {
		active_spaces.insert(space);
	} else {
		active_spaces.erase(space);
	}
}

bool Box3DPhysicsServer3D::_space_is_active(const RID &p_space) const {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, false);
	return active_spaces.has(space);
}

void Box3DPhysicsServer3D::_space_set_param(const RID &p_space, PhysicsServer3D::SpaceParameter p_param, float p_value) {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL(space);
	space->set_param(p_param, p_value);
}

float Box3DPhysicsServer3D::_space_get_param(const RID &p_space, PhysicsServer3D::SpaceParameter p_param) const {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, 0.0f);
	return space->get_param(p_param);
}

PhysicsDirectSpaceState3D *Box3DPhysicsServer3D::_space_get_direct_state(const RID &p_space) {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, nullptr);
	return space->get_direct_state();
}

void Box3DPhysicsServer3D::_space_set_debug_contacts(const RID &p_space, int32_t p_max_contacts) {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL(space);
	space->set_max_debug_contacts(p_max_contacts);
}

PackedVector3Array Box3DPhysicsServer3D::_space_get_contacts(const RID &p_space) const {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, PackedVector3Array());
	return space->get_debug_contacts();
}

int32_t Box3DPhysicsServer3D::_space_get_contact_count(const RID &p_space) const {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, 0);
	return space->get_debug_contact_count();
}

// Box3D Space extra APIs

Array Box3DPhysicsServer3D::space_get_body_move_events(const RID &p_space) const {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, {});
	ERR_FAIL_COND_V(space->is_locked(), {});

	b3BodyEvents body_events = b3World_GetBodyEvents(space->get_world_id());
	Array results;
	results.resize(body_events.moveCount * 2);

	for (int i = 0; i < body_events.moveCount; i++) {
		const b3BodyMoveEvent &event = body_events.moveEvents[i];
		Box3DCollisionObject3D *object = static_cast<Box3DCollisionObject3D *>(event.userData);
		results[i * 2] = object ? object->get_user_data() : Variant();
		results[i * 2 + 1] = to_godot_world(event.transform);
	}

	return results;
}

TypedArray<Dictionary> Box3DPhysicsServer3D::space_get_contact_hit_events(const RID &p_space) const {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, {});
	ERR_FAIL_COND_V(space->is_locked(), {});

	b3ContactEvents contact_events = b3World_GetContactEvents(space->get_world_id());
	TypedArray<Dictionary> results;

	for (int i = 0; i < contact_events.hitCount; i++) {
		const b3ContactHitEvent &ev = contact_events.hitEvents[i];
		if (!b3Shape_IsValid(ev.shapeIdA) || !b3Shape_IsValid(ev.shapeIdB)) {
			continue;
		}
		Box3DCollisionObject3D *obj_a = static_cast<Box3DCollisionObject3D *>(b3Body_GetUserData(b3Shape_GetBody(ev.shapeIdA)));
		Box3DCollisionObject3D *obj_b = static_cast<Box3DCollisionObject3D *>(b3Body_GetUserData(b3Shape_GetBody(ev.shapeIdB)));
		Box3DShapeInstance *shape_a = static_cast<Box3DShapeInstance *>(b3Shape_GetUserData(ev.shapeIdA));
		Box3DShapeInstance *shape_b = static_cast<Box3DShapeInstance *>(b3Shape_GetUserData(ev.shapeIdB));

		Dictionary d;
		d["point"] = to_godot_pos(ev.point);
		d["normal"] = to_godot(ev.normal);
		d["approach_speed"] = ev.approachSpeed;
		d["rid_a"] = obj_a ? obj_a->get_rid() : RID();
		d["rid_b"] = obj_b ? obj_b->get_rid() : RID();
		d["shape_a"] = shape_a ? shape_a->get_index() : -1;
		d["shape_b"] = shape_b ? shape_b->get_index() : -1;
		d["user_material_id_a"] = (uint64_t)ev.userMaterialIdA;
		d["user_material_id_b"] = (uint64_t)ev.userMaterialIdB;
		results.push_back(d);
	}

	return results;
}

TypedArray<Dictionary> Box3DPhysicsServer3D::space_get_joint_events(const RID &p_space) const {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, {});
	ERR_FAIL_COND_V(space->is_locked(), {});

	b3JointEvents joint_events = b3World_GetJointEvents(space->get_world_id());
	TypedArray<Dictionary> results;

	for (int i = 0; i < joint_events.count; i++) {
		const b3JointEvent &ev = joint_events.jointEvents[i];
		Box3DJoint3D *joint = static_cast<Box3DJoint3D *>(ev.userData);
		Dictionary d;
		d["joint"] = joint ? joint->get_rid() : RID();
		d["force"] = joint ? joint->get_constraint_force() : Vector3();
		d["torque"] = joint ? joint->get_constraint_torque() : Vector3();
		results.push_back(d);
	}

	return results;
}

void Box3DPhysicsServer3D::space_explode(const RID &p_space, const Vector3 &p_position, float p_radius, float p_falloff, float p_impulse_per_area, uint32_t p_collision_mask) {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL(space);
	ERR_FAIL_COND(space->is_locked());

	b3ExplosionDef def = b3DefaultExplosionDef();
	def.maskBits = (uint64_t)p_collision_mask;
	def.position = to_box3d_pos(p_position);
	def.radius = p_radius;
	def.falloff = p_falloff;
	def.impulsePerArea = p_impulse_per_area;
	b3World_Explode(space->get_world_id(), &def);
}

AABB Box3DPhysicsServer3D::space_get_bounds(const RID &p_space) const {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, AABB());
	return to_godot(b3World_GetBounds(space->get_world_id()));
}

Dictionary Box3DPhysicsServer3D::space_get_profile(const RID &p_space) const {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, Dictionary());

	b3Profile p = b3World_GetProfile(space->get_world_id());
	Dictionary d;
	d["step"] = p.step;
	d["pairs"] = p.pairs;
	d["collide"] = p.collide;
	d["solve"] = p.solve;
	d["solver_setup"] = p.solverSetup;
	d["constraints"] = p.constraints;
	d["prepare_constraints"] = p.prepareConstraints;
	d["integrate_velocities"] = p.integrateVelocities;
	d["warm_start"] = p.warmStart;
	d["solve_impulses"] = p.solveImpulses;
	d["integrate_positions"] = p.integratePositions;
	d["relax_impulses"] = p.relaxImpulses;
	d["restitution"] = p.restitution;
	d["store_impulses"] = p.storeImpulses;
	d["split_islands"] = p.splitIslands;
	d["transforms"] = p.transforms;
	d["sensor_hits"] = p.sensorHits;
	d["joint_events"] = p.jointEvents;
	d["hit_events"] = p.hitEvents;
	d["refit"] = p.refit;
	d["bullets"] = p.bullets;
	d["sleep_islands"] = p.sleepIslands;
	d["sensors"] = p.sensors;
	return d;
}

Dictionary Box3DPhysicsServer3D::space_get_counters(const RID &p_space) const {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, Dictionary());

	b3Counters c = b3World_GetCounters(space->get_world_id());
	Dictionary d;
	d["byte_count"] = (int64_t)c.byteCount;
	d["body_count"] = c.bodyCount;
	d["awake_body_count"] = b3World_GetAwakeBodyCount(space->get_world_id());
	d["shape_count"] = c.shapeCount;
	d["contact_count"] = c.contactCount;
	d["awake_contact_count"] = c.awakeContactCount;
	d["recycled_contact_count"] = c.recycledContactCount;
	d["joint_count"] = c.jointCount;
	d["island_count"] = c.islandCount;
	d["static_tree_height"] = c.staticTreeHeight;
	d["tree_height"] = c.treeHeight;
	d["sat_call_count"] = c.satCallCount;
	d["sat_cache_hit_count"] = c.satCacheHitCount;
	d["task_count"] = c.taskCount;
	return d;
}

Ref<Box3DSpaceSnapshot> Box3DPhysicsServer3D::space_snapshot(const RID &p_space) const {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	if (!space || space->is_locked() || flushing_queries || active_spaces.has(space)) {
		return {};
	}
	b3LiveSnapshot *image = b3CaptureLiveSnapshot(space->get_world_id());
	if (!image) {
		return {};
	}
	Ref<Box3DSpaceSnapshot> snapshot;
	snapshot.instantiate();
	snapshot->space = p_space;
	snapshot->image = image;
	return snapshot;
}

bool Box3DPhysicsServer3D::space_restore(const RID &p_space, const Ref<Box3DSpaceSnapshot> &p_snapshot) {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	if (!space || space->is_locked() || flushing_queries || active_spaces.has(space) ||
			p_snapshot.is_null() || p_snapshot->space != p_space ||
			!b3RestoreLiveSnapshot(space->get_world_id(), p_snapshot->image)) {
		return false;
	}
	flushing_queries = true;
	space->refresh_restored_state();
	flushing_queries = false;
	return true;
}

void Box3DPhysicsServer3D::space_step(const RID &p_space, float p_step) {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL(space);
	ERR_FAIL_COND(space->is_locked() || flushing_queries || active_spaces.has(space));
	ERR_FAIL_COND(!Math::is_finite(p_step) || p_step <= 0.0f);

	space->rebuild_exception_joints(this);
	space->step(p_step);
	flushing_queries = true;
	space->sync_state();
	flushing_queries = false;
}

bool Box3DPhysicsServer3D::space_start_recording(const RID &p_space, int32_t p_initial_capacity) {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, false);
	return space->start_recording(p_initial_capacity);
}

bool Box3DPhysicsServer3D::space_stop_recording(const RID &p_space, const String &p_save_path) {
	Box3DSpace3D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, false);
	return space->stop_recording(p_save_path);
}

bool Box3DPhysicsServer3D::validate_replay(const String &p_path) const {
	CharString utf8 = p_path.utf8();
	b3Recording *rec = b3LoadRecordingFromFile(utf8.get_data());
	if (!rec) {
		return false;
	}
	bool valid = b3ValidateReplay(b3Recording_GetData(rec), b3Recording_GetSize(rec), 1);
	b3DestroyRecording(rec);
	return valid;
}

// Area API

RID Box3DPhysicsServer3D::_area_create() {
	Box3DArea3D *area = memnew(Box3DArea3D);
	RID rid = area_owner.make_rid(area);
	area->set_rid(rid);
	return rid;
}

void Box3DPhysicsServer3D::_area_set_space(const RID &p_area, const RID &p_space) {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);
	Box3DSpace3D *space = p_space.is_valid() ? space_owner.get_or_null(p_space) : nullptr;
	area->set_space(space);
}

RID Box3DPhysicsServer3D::_area_get_space(const RID &p_area) const {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL_V(area, RID());
	Box3DSpace3D *space = area->get_space();
	return space ? space->get_rid() : RID();
}

void Box3DPhysicsServer3D::_area_add_shape(const RID &p_area, const RID &p_shape, const Transform3D &p_transform, bool p_disabled) {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);
	Box3DShape3D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL(shape);
	area->add_shape(shape, p_transform, p_disabled);
}

void Box3DPhysicsServer3D::_area_set_shape(const RID &p_area, int32_t p_shape_idx, const RID &p_shape) {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);
	Box3DShape3D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL(shape);
	area->set_shape(p_shape_idx, shape);
}

void Box3DPhysicsServer3D::_area_set_shape_transform(const RID &p_area, int32_t p_shape_idx, const Transform3D &p_transform) {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);
	area->set_shape_transform(p_shape_idx, p_transform);
}

void Box3DPhysicsServer3D::_area_set_shape_disabled(const RID &p_area, int32_t p_shape_idx, bool p_disabled) {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);
	area->set_shape_disabled(p_shape_idx, p_disabled);
}

int32_t Box3DPhysicsServer3D::_area_get_shape_count(const RID &p_area) const {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL_V(area, 0);
	return area->get_shape_count();
}

RID Box3DPhysicsServer3D::_area_get_shape(const RID &p_area, int32_t p_shape_idx) const {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL_V(area, RID());
	return area->get_shape_rid(p_shape_idx);
}

Transform3D Box3DPhysicsServer3D::_area_get_shape_transform(const RID &p_area, int32_t p_shape_idx) const {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL_V(area, Transform3D());
	return area->get_shape_transform(p_shape_idx);
}

void Box3DPhysicsServer3D::_area_remove_shape(const RID &p_area, int32_t p_shape_idx) {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);
	area->remove_shape(p_shape_idx);
}

void Box3DPhysicsServer3D::_area_clear_shapes(const RID &p_area) {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);
	area->clear_shapes();
}

void Box3DPhysicsServer3D::_area_attach_object_instance_id(const RID &p_area, uint64_t p_id) {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);
	area->set_instance_id(ObjectID(p_id));
}

uint64_t Box3DPhysicsServer3D::_area_get_object_instance_id(const RID &p_area) const {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL_V(area, 0);
	return area->get_instance_id();
}

void Box3DPhysicsServer3D::_area_set_param(const RID &p_area, PhysicsServer3D::AreaParameter p_param, const Variant &p_value) {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	if (!area && space_owner.owns(p_area)) {
		Box3DSpace3D *space = space_owner.get_or_null(p_area);
		area = space ? space->get_default_area() : nullptr;
	}
	ERR_FAIL_NULL(area);

	switch (p_param) {
		case AREA_PARAM_GRAVITY_OVERRIDE_MODE:
			area->set_gravity_override_mode((AreaSpaceOverrideMode)(int)p_value);
			break;
		case AREA_PARAM_GRAVITY:
			area->set_gravity_strength(p_value);
			break;
		case AREA_PARAM_GRAVITY_VECTOR:
			area->set_gravity_direction(p_value);
			break;
		case AREA_PARAM_GRAVITY_IS_POINT:
			area->set_gravity_point_enabled(p_value);
			break;
		case AREA_PARAM_GRAVITY_POINT_UNIT_DISTANCE:
			area->set_gravity_point_unit_distance(p_value);
			break;
		case AREA_PARAM_LINEAR_DAMP_OVERRIDE_MODE:
			area->set_linear_damp_override_mode((AreaSpaceOverrideMode)(int)p_value);
			break;
		case AREA_PARAM_LINEAR_DAMP:
			area->set_linear_damp(p_value);
			break;
		case AREA_PARAM_ANGULAR_DAMP_OVERRIDE_MODE:
			area->set_angular_damp_override_mode((AreaSpaceOverrideMode)(int)p_value);
			break;
		case AREA_PARAM_ANGULAR_DAMP:
			area->set_angular_damp(p_value);
			break;
		case AREA_PARAM_PRIORITY:
			area->set_priority(p_value);
			break;
		case AREA_PARAM_WIND_FORCE_MAGNITUDE:
			area->set_wind_force_magnitude(p_value);
			break;
		case AREA_PARAM_WIND_SOURCE:
			area->set_wind_source(p_value);
			break;
		case AREA_PARAM_WIND_DIRECTION:
			area->set_wind_direction(p_value);
			break;
		case AREA_PARAM_WIND_ATTENUATION_FACTOR:
			area->set_wind_attenuation_factor(p_value);
			break;
		default:
			break;
	}
}

Variant Box3DPhysicsServer3D::_area_get_param(const RID &p_area, PhysicsServer3D::AreaParameter p_param) const {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	if (!area && space_owner.owns(p_area)) {
		Box3DSpace3D *space = space_owner.get_or_null(p_area);
		area = space ? space->get_default_area() : nullptr;
	}
	ERR_FAIL_NULL_V(area, Variant());

	switch (p_param) {
		case AREA_PARAM_GRAVITY_OVERRIDE_MODE:
			return area->get_gravity_override_mode();
		case AREA_PARAM_GRAVITY:
			return area->get_gravity_strength();
		case AREA_PARAM_GRAVITY_VECTOR:
			return area->get_gravity_direction();
		case AREA_PARAM_GRAVITY_IS_POINT:
			return area->get_gravity_point_enabled();
		case AREA_PARAM_GRAVITY_POINT_UNIT_DISTANCE:
			return area->get_gravity_point_unit_distance();
		case AREA_PARAM_LINEAR_DAMP_OVERRIDE_MODE:
			return area->get_linear_damp_override_mode();
		case AREA_PARAM_LINEAR_DAMP:
			return area->get_linear_damp();
		case AREA_PARAM_ANGULAR_DAMP_OVERRIDE_MODE:
			return area->get_angular_damp_override_mode();
		case AREA_PARAM_ANGULAR_DAMP:
			return area->get_angular_damp();
		case AREA_PARAM_PRIORITY:
			return area->get_priority();
		case AREA_PARAM_WIND_FORCE_MAGNITUDE:
			return area->get_wind_force_magnitude();
		case AREA_PARAM_WIND_SOURCE:
			return area->get_wind_source();
		case AREA_PARAM_WIND_DIRECTION:
			return area->get_wind_direction();
		case AREA_PARAM_WIND_ATTENUATION_FACTOR:
			return area->get_wind_attenuation_factor();
		default:
			return Variant();
	}
}

void Box3DPhysicsServer3D::_area_set_transform(const RID &p_area, const Transform3D &p_transform) {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);
	area->set_transform(p_transform);
}

Transform3D Box3DPhysicsServer3D::_area_get_transform(const RID &p_area) const {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL_V(area, Transform3D());
	return area->get_transform();
}

void Box3DPhysicsServer3D::_area_set_collision_layer(const RID &p_area, uint32_t p_layer) {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);
	area->set_collision_layer(p_layer);
}

uint32_t Box3DPhysicsServer3D::_area_get_collision_layer(const RID &p_area) const {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL_V(area, 0);
	return area->get_collision_layer();
}

void Box3DPhysicsServer3D::_area_set_collision_mask(const RID &p_area, uint32_t p_mask) {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);
	area->set_collision_mask(p_mask);
}

uint32_t Box3DPhysicsServer3D::_area_get_collision_mask(const RID &p_area) const {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL_V(area, 0);
	return area->get_collision_mask();
}

void Box3DPhysicsServer3D::_area_set_monitorable(const RID &p_area, bool p_monitorable) {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);
	area->set_monitorable(p_monitorable);
}

void Box3DPhysicsServer3D::_area_set_ray_pickable(const RID &p_area, bool p_enable) {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);
	area->set_ray_pickable(p_enable);
}

void Box3DPhysicsServer3D::_area_set_monitor_callback(const RID &p_area, const Callable &p_callback) {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);
	area->set_body_monitor_callback(p_callback);
}

void Box3DPhysicsServer3D::_area_set_area_monitor_callback(const RID &p_area, const Callable &p_callback) {
	Box3DArea3D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);
	area->set_area_monitor_callback(p_callback);
}

// Body API

RID Box3DPhysicsServer3D::_body_create() {
	Box3DBody3D *body = memnew(Box3DBody3D);
	RID rid = body_owner.make_rid(body);
	body->set_rid(rid);
	return rid;
}

void Box3DPhysicsServer3D::_body_set_space(const RID &p_body, const RID &p_space) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	Box3DSpace3D *space = p_space.is_valid() ? space_owner.get_or_null(p_space) : nullptr;
	body->set_space(space);
}

RID Box3DPhysicsServer3D::_body_get_space(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, RID());
	Box3DSpace3D *space = body->get_space();
	return space ? space->get_rid() : RID();
}

void Box3DPhysicsServer3D::_body_set_mode(const RID &p_body, PhysicsServer3D::BodyMode p_mode) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_mode(p_mode);
}

PhysicsServer3D::BodyMode Box3DPhysicsServer3D::_body_get_mode(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, BODY_MODE_STATIC);
	return body->get_mode();
}

// Box3D Body extra APIs

void Box3DPhysicsServer3D::body_set_user_data(const RID &p_body, const Variant &p_variant) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_user_data(p_variant);
}

Variant Box3DPhysicsServer3D::body_get_user_data(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, Variant());
	return body->get_user_data();
}

void Box3DPhysicsServer3D::body_set_target_transform(const RID &p_body, const Transform3D &p_target, float p_time_step, bool p_wake) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_target_transform(p_target, p_time_step, p_wake);
}

void Box3DPhysicsServer3D::body_set_allow_fast_rotation(const RID &p_body, bool p_allow) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_allow_fast_rotation(p_allow);
}

bool Box3DPhysicsServer3D::body_is_fast_rotation_allowed(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, false);
	return body->get_allow_fast_rotation();
}

void Box3DPhysicsServer3D::body_set_safety_factor(const RID &p_body, float p_factor) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_safety_factor(p_factor);
}

float Box3DPhysicsServer3D::body_get_safety_factor(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, 0.5f);
	return body->get_safety_factor();
}

void Box3DPhysicsServer3D::body_set_enable_contact_recycling(const RID &p_body, bool p_enable) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_enable_contact_recycling(p_enable);
}

bool Box3DPhysicsServer3D::body_is_contact_recycling_enabled(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, true);
	return body->get_enable_contact_recycling();
}

void Box3DPhysicsServer3D::body_set_enable_hit_events(const RID &p_body, bool p_enable) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_enable_hit_events(p_enable);
}

void Box3DPhysicsServer3D::body_set_rolling_resistance(const RID &p_body, float p_resistance) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_rolling_resistance(p_resistance);
}

float Box3DPhysicsServer3D::body_get_rolling_resistance(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, 0.0f);
	return body->get_rolling_resistance();
}

void Box3DPhysicsServer3D::body_set_tangent_velocity(const RID &p_body, const Vector3 &p_velocity) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_tangent_velocity(p_velocity);
}

Vector3 Box3DPhysicsServer3D::body_get_tangent_velocity(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, Vector3());
	return body->get_tangent_velocity();
}

void Box3DPhysicsServer3D::body_apply_wind(const RID &p_body, const Vector3 &p_wind, float p_drag, float p_lift, float p_max_speed, bool p_wake) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->apply_wind(p_wind, p_drag, p_lift, p_max_speed, p_wake);
}

void Box3DPhysicsServer3D::_body_add_shape(const RID &p_body, const RID &p_shape, const Transform3D &p_transform, bool p_disabled) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	Box3DShape3D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL(shape);
	body->add_shape(shape, p_transform, p_disabled);
}

void Box3DPhysicsServer3D::_body_set_shape(const RID &p_body, int32_t p_shape_idx, const RID &p_shape) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	Box3DShape3D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL(shape);
	body->set_shape(p_shape_idx, shape);
}

void Box3DPhysicsServer3D::_body_set_shape_transform(const RID &p_body, int32_t p_shape_idx, const Transform3D &p_transform) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_shape_transform(p_shape_idx, p_transform);
}

void Box3DPhysicsServer3D::_body_set_shape_disabled(const RID &p_body, int32_t p_shape_idx, bool p_disabled) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_shape_disabled(p_shape_idx, p_disabled);
}

int32_t Box3DPhysicsServer3D::_body_get_shape_count(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, 0);
	return body->get_shape_count();
}

RID Box3DPhysicsServer3D::_body_get_shape(const RID &p_body, int32_t p_shape_idx) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, RID());
	return body->get_shape_rid(p_shape_idx);
}

Transform3D Box3DPhysicsServer3D::_body_get_shape_transform(const RID &p_body, int32_t p_shape_idx) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, Transform3D());
	return body->get_shape_transform(p_shape_idx);
}

void Box3DPhysicsServer3D::_body_remove_shape(const RID &p_body, int32_t p_shape_idx) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->remove_shape(p_shape_idx);
}

void Box3DPhysicsServer3D::_body_clear_shapes(const RID &p_body) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->clear_shapes();
}

void Box3DPhysicsServer3D::_body_attach_object_instance_id(const RID &p_body, uint64_t p_id) {
	if (uint64_t *instance_id = unsupported_soft_body_owner.get_or_null(p_body)) {
		*instance_id = p_id;
		return;
	}
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_instance_id(ObjectID(p_id));
}

uint64_t Box3DPhysicsServer3D::_body_get_object_instance_id(const RID &p_body) const {
	if (const uint64_t *instance_id = unsupported_soft_body_owner.get_or_null(p_body)) {
		return *instance_id;
	}
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, 0);
	return body->get_instance_id();
}

void Box3DPhysicsServer3D::_body_set_enable_continuous_collision_detection(const RID &p_body, bool p_enable) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_bullet(p_enable);
}

bool Box3DPhysicsServer3D::_body_is_continuous_collision_detection_enabled(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, false);
	return body->get_bullet();
}

void Box3DPhysicsServer3D::_body_set_collision_layer(const RID &p_body, uint32_t p_layer) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_collision_layer(p_layer);
}

uint32_t Box3DPhysicsServer3D::_body_get_collision_layer(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, 0);
	return body->get_collision_layer();
}

void Box3DPhysicsServer3D::_body_set_collision_mask(const RID &p_body, uint32_t p_mask) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_collision_mask(p_mask);
}

uint32_t Box3DPhysicsServer3D::_body_get_collision_mask(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, 0);
	return body->get_collision_mask();
}

void Box3DPhysicsServer3D::_body_set_collision_priority(const RID &p_body, float p_priority) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_character_collision_priority(p_priority);
}

float Box3DPhysicsServer3D::_body_get_collision_priority(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, 0.0f);
	return body->get_character_collision_priority();
}

void Box3DPhysicsServer3D::_body_set_user_flags(const RID &p_body, uint32_t p_flags) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_user_flags(p_flags);
}

uint32_t Box3DPhysicsServer3D::_body_get_user_flags(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, 0);
	return body->get_user_flags();
}

void Box3DPhysicsServer3D::_body_set_param(const RID &p_body, PhysicsServer3D::BodyParameter p_param, const Variant &p_value) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	switch (p_param) {
		case BODY_PARAM_BOUNCE:
			body->set_bounce(p_value);
			break;
		case BODY_PARAM_FRICTION:
			body->set_friction(p_value);
			break;
		case BODY_PARAM_MASS:
			body->set_mass(p_value);
			break;
		case BODY_PARAM_INERTIA:
			body->set_inertia(p_value);
			break;
		case BODY_PARAM_CENTER_OF_MASS:
			body->set_center_of_mass(p_value);
			break;
		case BODY_PARAM_GRAVITY_SCALE:
			body->set_gravity_scale(p_value);
			break;
		case BODY_PARAM_LINEAR_DAMP_MODE:
			body->set_linear_damp_mode((BodyDampMode)(int)p_value);
			break;
		case BODY_PARAM_ANGULAR_DAMP_MODE:
			body->set_angular_damp_mode((BodyDampMode)(int)p_value);
			break;
		case BODY_PARAM_LINEAR_DAMP:
			body->set_linear_damping(p_value);
			break;
		case BODY_PARAM_ANGULAR_DAMP:
			body->set_angular_damping(p_value);
			break;
		default:
			break;
	}
}

Variant Box3DPhysicsServer3D::_body_get_param(const RID &p_body, PhysicsServer3D::BodyParameter p_param) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, Variant());

	switch (p_param) {
		case BODY_PARAM_BOUNCE:
			return body->get_bounce();
		case BODY_PARAM_FRICTION:
			return body->get_friction();
		case BODY_PARAM_MASS:
			return body->get_mass();
		case BODY_PARAM_INERTIA:
			return body->get_inertia();
		case BODY_PARAM_CENTER_OF_MASS:
			return body->get_center_of_mass();
		case BODY_PARAM_GRAVITY_SCALE:
			return body->get_gravity_scale();
		case BODY_PARAM_LINEAR_DAMP_MODE:
			return body->get_linear_damp_mode();
		case BODY_PARAM_ANGULAR_DAMP_MODE:
			return body->get_angular_damp_mode();
		case BODY_PARAM_LINEAR_DAMP:
			return body->get_linear_damping();
		case BODY_PARAM_ANGULAR_DAMP:
			return body->get_angular_damping();
		default:
			return Variant();
	}
}

void Box3DPhysicsServer3D::_body_reset_mass_properties(const RID &p_body) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->reset_mass();
}

void Box3DPhysicsServer3D::_body_set_state(const RID &p_body, PhysicsServer3D::BodyState p_state, const Variant &p_value) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	switch (p_state) {
		case BODY_STATE_TRANSFORM:
			body->set_transform(p_value);
			break;
		case BODY_STATE_LINEAR_VELOCITY:
			body->set_linear_velocity(p_value);
			break;
		case BODY_STATE_ANGULAR_VELOCITY:
			body->set_angular_velocity(p_value);
			break;
		case BODY_STATE_SLEEPING:
			body->set_sleep_state(p_value);
			break;
		case BODY_STATE_CAN_SLEEP:
			body->set_sleep_enabled(p_value);
			break;
		default:
			break;
	}
}

Variant Box3DPhysicsServer3D::_body_get_state(const RID &p_body, PhysicsServer3D::BodyState p_state) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, Variant());

	switch (p_state) {
		case BODY_STATE_TRANSFORM:
			return body->get_transform();
		case BODY_STATE_LINEAR_VELOCITY:
			return body->get_linear_velocity();
		case BODY_STATE_ANGULAR_VELOCITY:
			return body->get_angular_velocity();
		case BODY_STATE_SLEEPING:
			return body->is_sleeping();
		case BODY_STATE_CAN_SLEEP:
			return body->can_sleep();
		default:
			return Variant();
	}
}

void Box3DPhysicsServer3D::_body_apply_central_impulse(const RID &p_body, const Vector3 &p_impulse) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->apply_impulse_center(p_impulse);
}

void Box3DPhysicsServer3D::_body_apply_impulse(const RID &p_body, const Vector3 &p_impulse, const Vector3 &p_position) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->apply_impulse(p_impulse, p_position);
}

void Box3DPhysicsServer3D::_body_apply_torque_impulse(const RID &p_body, const Vector3 &p_impulse) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->apply_torque_impulse(p_impulse);
}

void Box3DPhysicsServer3D::_body_apply_central_force(const RID &p_body, const Vector3 &p_force) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->apply_central_force(p_force);
}

void Box3DPhysicsServer3D::_body_apply_force(const RID &p_body, const Vector3 &p_force, const Vector3 &p_position) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->apply_force(p_force, p_position);
}

void Box3DPhysicsServer3D::_body_apply_torque(const RID &p_body, const Vector3 &p_torque) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->apply_torque(p_torque);
}

void Box3DPhysicsServer3D::_body_add_constant_central_force(const RID &p_body, const Vector3 &p_force) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->add_constant_central_force(p_force);
}

void Box3DPhysicsServer3D::_body_add_constant_force(const RID &p_body, const Vector3 &p_force, const Vector3 &p_position) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->add_constant_force(p_force, p_position);
}

void Box3DPhysicsServer3D::_body_add_constant_torque(const RID &p_body, const Vector3 &p_torque) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->add_constant_torque(p_torque);
}

void Box3DPhysicsServer3D::_body_set_constant_force(const RID &p_body, const Vector3 &p_force) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_constant_force(p_force);
}

Vector3 Box3DPhysicsServer3D::_body_get_constant_force(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, Vector3());
	return body->get_constant_force();
}

void Box3DPhysicsServer3D::_body_set_constant_torque(const RID &p_body, const Vector3 &p_torque) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_constant_torque(p_torque);
}

Vector3 Box3DPhysicsServer3D::_body_get_constant_torque(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, Vector3());
	return body->get_constant_torque();
}

void Box3DPhysicsServer3D::_body_set_axis_velocity(const RID &p_body, const Vector3 &p_axis_velocity) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_axis_velocity(p_axis_velocity);
}

void Box3DPhysicsServer3D::_body_set_axis_lock(const RID &p_body, PhysicsServer3D::BodyAxis p_axis, bool p_lock) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_axis_lock(p_axis, p_lock);
}

bool Box3DPhysicsServer3D::_body_is_axis_locked(const RID &p_body, PhysicsServer3D::BodyAxis p_axis) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, false);
	return body->is_axis_locked(p_axis);
}

void Box3DPhysicsServer3D::_body_add_collision_exception(const RID &p_body, const RID &p_excepted_body) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->add_collision_exception(p_excepted_body);
}

void Box3DPhysicsServer3D::_body_remove_collision_exception(const RID &p_body, const RID &p_excepted_body) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->remove_collision_exception(p_excepted_body);
}

TypedArray<RID> Box3DPhysicsServer3D::_body_get_collision_exceptions(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, TypedArray<RID>());
	return body->get_collision_exceptions();
}

void Box3DPhysicsServer3D::_body_set_max_contacts_reported(const RID &p_body, int32_t p_amount) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_max_contacts_reported(p_amount);
}

int32_t Box3DPhysicsServer3D::_body_get_max_contacts_reported(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, 0);
	return body->get_max_contacts_reported();
}

void Box3DPhysicsServer3D::_body_set_contacts_reported_depth_threshold(const RID &p_body, float p_threshold) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_contact_depth_threshold(p_threshold);
}

float Box3DPhysicsServer3D::_body_get_contacts_reported_depth_threshold(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, 0.0f);
	return body->get_contact_depth_threshold();
}

void Box3DPhysicsServer3D::_body_set_omit_force_integration(const RID &p_body, bool p_enable) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_omit_force_integration(p_enable);
}

bool Box3DPhysicsServer3D::_body_is_omitting_force_integration(const RID &p_body) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, false);
	return body->is_omitting_force_integration();
}

void Box3DPhysicsServer3D::_body_set_state_sync_callback(const RID &p_body, const Callable &p_callable) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_state_sync_callback(p_callable);
}

void Box3DPhysicsServer3D::_body_set_force_integration_callback(const RID &p_body, const Callable &p_callable, const Variant &p_userdata) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_force_integration_callback(p_callable, p_userdata);
}

void Box3DPhysicsServer3D::_body_set_ray_pickable(const RID &p_body, bool p_enable) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	body->set_ray_pickable(p_enable);
}

PhysicsDirectBodyState3D *Box3DPhysicsServer3D::_body_get_direct_state(const RID &p_body) {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, nullptr);
	return body->get_direct_state();
}

bool Box3DPhysicsServer3D::_body_test_motion(
		const RID &p_body,
		const Transform3D &p_from,
		const Vector3 &p_motion,
		float p_margin,
		int32_t p_max_collisions,
		bool p_collide_separation_ray,
		bool p_recovery_as_collision,
		PhysicsServer3DExtensionMotionResult *p_result) const {
	Box3DBody3D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, false);
	ERR_FAIL_COND_V(!body->in_space(), false);

	const int max_recover_attempts = 4;
	const float recover_ratio = 0.4f;
	const float min_contact_depth = B3_LINEAR_SLOP;

	Transform3D transform = p_from;
	Vector3 recovery;
	bool recovered = false;

	// A nontrivial TLS destructor would pin this extension past engine shutdown.
	LocalVector<CharacterCollideResult> character_collide_results;

	// 1) Depenetration recovery
	for (int attempt = 0; attempt < max_recover_attempts; attempt++) {
		int count = body->character_collide(transform, p_margin, character_collide_results, this);
		if (count == 0) {
			break;
		}

		bool any_collided = false;
		for (const CharacterCollideResult &collision : character_collide_results) {
			if (collision.depth < min_contact_depth) {
				continue;
			}
			any_collided = true;
			recovered = true;

			float recover_amount = collision.depth * recover_ratio;
			Vector3 recover_step = collision.normal * recover_amount;
			recovery += recover_step;
			transform.origin += recover_step;
		}

		if (!any_collided) {
			break;
		}
	}

	// 2) Shape cast + optional separation ray cast
	CharacterCastResult cast_result = body->character_cast(transform, p_margin, p_motion, p_collide_separation_ray, this);

	if (!p_result) {
		return cast_result.hit || (recovered && p_recovery_as_collision);
	}

	p_result->collision_count = 0;
	int max_cols = Math::clamp(p_max_collisions, 1, 32);

	auto fill_collision = [](PhysicsServer3DExtensionMotionCollision &r_col, const Vector3 &p_point, const Vector3 &p_normal, float p_depth, Box3DShapeInstance *p_local_shape, Box3DShapeInstance *p_other_shape) {
		Box3DCollisionObject3D *object = p_other_shape->get_collision_object();
		r_col.position = p_point;
		r_col.normal = p_normal;
		r_col.depth = p_depth;
		r_col.local_shape = p_local_shape ? p_local_shape->get_index() : 0;
		r_col.collider_id = object->get_instance_id();
		r_col.collider = object->get_rid();
		r_col.collider_shape = p_other_shape->get_index();

		Box3DBody3D *other_body = object->as_body();
		if (other_body) {
			r_col.collider_velocity = other_body->get_velocity_at_point(p_point);
			r_col.collider_angular_velocity = other_body->get_angular_velocity();
		} else {
			r_col.collider_velocity = Vector3();
			r_col.collider_angular_velocity = Vector3();
		}
	};

	// 3) Populate MotionResult
	if (cast_result.hit) {
		float safe_fraction = box3d_compute_safe_fraction(cast_result.unsafe_fraction, p_motion.length());

		p_result->travel = (p_motion * safe_fraction) + recovery;
		p_result->remainder = p_motion * (1.0f - safe_fraction);
		p_result->collision_depth = cast_result.depth;
		p_result->collision_safe_fraction = safe_fraction;
		p_result->collision_unsafe_fraction = cast_result.unsafe_fraction;

		fill_collision(p_result->collisions[0], cast_result.point, cast_result.normal, cast_result.depth, cast_result.shape, cast_result.other_shape);
		p_result->collision_count = 1;

		// Gather additional resting contacts at the unsafe destination when max_collisions > 1.
		if (max_cols > 1) {
			Transform3D unsafe_xf = transform;
			unsafe_xf.origin += p_motion * cast_result.unsafe_fraction;
			body->character_collide(unsafe_xf, p_margin, character_collide_results, this);
			character_collide_results.sort();

			for (const CharacterCollideResult &col : character_collide_results) {
				if (p_result->collision_count >= max_cols) {
					break;
				}
				if (B3_ID_EQUALS(col.other_shape_id, cast_result.other_shape_id)) {
					continue;
				}
				fill_collision(p_result->collisions[p_result->collision_count], col.point, col.normal, col.depth, col.shape, col.other_shape);
				p_result->collision_count++;
			}
		}

		return true;
	}

	if (recovered && p_recovery_as_collision) {
		Transform3D end_xf = transform;
		end_xf.origin += p_motion;
		body->character_collide(end_xf, p_margin, character_collide_results, this);
		character_collide_results.sort();

		if (!character_collide_results.is_empty()) {
			p_result->travel = p_motion + recovery;
			p_result->remainder = Vector3();
			p_result->collision_safe_fraction = 1.0f;
			p_result->collision_unsafe_fraction = 1.0f;
			p_result->collision_depth = character_collide_results[0].depth;

			for (uint32_t i = 0; i < character_collide_results.size() && p_result->collision_count < max_cols; i++) {
				const CharacterCollideResult &col = character_collide_results[i];
				fill_collision(p_result->collisions[p_result->collision_count], col.point, col.normal, col.depth, col.shape, col.other_shape);
				p_result->collision_count++;
			}
			return true;
		}
	}

	p_result->travel = p_motion + recovery;
	p_result->remainder = Vector3();
	p_result->collision_safe_fraction = 1.0f;
	p_result->collision_unsafe_fraction = 1.0f;
	p_result->collision_depth = 0.0f;
	return false;
}

// Soft Body API

RID Box3DPhysicsServer3D::_soft_body_create() {
	WARN_PRINT_ONCE("Box3D: SoftBody3D is not supported by Box3D.");
	return unsupported_soft_body_owner.make_rid(0);
}

// Joint API

RID Box3DPhysicsServer3D::_joint_create() {
	Box3DJoint3D *joint = memnew(Box3DJoint3D);
	RID joint_rid = joint_owner.make_rid(joint);
	joint->set_rid(joint_rid);
	return joint_rid;
}

void Box3DPhysicsServer3D::_joint_clear(const RID &p_joint) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);

	if (joint->get_type() != JOINT_TYPE_MAX) {
		Box3DJoint3D *empty_joint = memnew(Box3DJoint3D);
		empty_joint->copy_settings_from(joint);
		memdelete(joint);
		joint_owner.replace(p_joint, empty_joint);
	}
}

void Box3DPhysicsServer3D::_joint_make_pin(const RID &p_joint, const RID &p_body_a, const Vector3 &p_local_a, const RID &p_body_b, const Vector3 &p_local_b) {
	Box3DJoint3D *old_joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(old_joint);

	Box3DBody3D *body_a = body_owner.get_or_null(p_body_a);
	ERR_FAIL_NULL(body_a);
	Box3DBody3D *body_b = p_body_b.is_valid() ? body_owner.get_or_null(p_body_b) : nullptr;
	ERR_FAIL_COND(body_a == body_b);

	Box3DJoint3D *new_joint = memnew(Box3DPinJoint3D(body_a, p_local_a, body_b, p_local_b));
	new_joint->copy_settings_from(old_joint);
	joint_owner.replace(p_joint, new_joint);
	memdelete(old_joint);
}

void Box3DPhysicsServer3D::_pin_joint_set_param(const RID &p_joint, PhysicsServer3D::PinJointParam p_param, float p_value) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	ERR_FAIL_COND(joint->get_type() != JOINT_TYPE_PIN);
	static_cast<Box3DPinJoint3D *>(joint)->set_param(p_param, p_value);
}

// Applied joint force (N) and torque (N*m), with the meaning Jolt gives the same calls.
// Box3D already divides its impulses by the substep length, so no time step appears here.

// A joint Box3D is not solving keeps the impulses of its last solved step, so report zero for it.
static bool is_joint_solving(b3JointId p_joint_id) {
	return b3Joint_IsValid(p_joint_id) &&
			b3Body_IsEnabled(b3Joint_GetBodyA(p_joint_id)) &&
			b3Body_IsEnabled(b3Joint_GetBodyB(p_joint_id));
}

static float applied_force(const Box3DJoint3D *p_joint) {
	return is_joint_solving(p_joint->get_joint_id()) ? p_joint->get_constraint_force().length() : 0.0f;
}

static float applied_torque(const Box3DJoint3D *p_joint) {
	return is_joint_solving(p_joint->get_joint_id()) ? p_joint->get_constraint_torque().length() : 0.0f;
}

// Jolt's hinge torque covers only the two axes that keep the hinge aligned, not the limit
// or motor about the hinge axis. A hinge whose limits leave no travel is a fixed joint in
// Jolt, which reports the whole torque.
static float applied_hinge_torque(const Box3DJoint3D *p_joint) {
	const b3JointId joint_id = p_joint->get_joint_id();
	if (!is_joint_solving(joint_id)) {
		return 0.0f;
	}
	const Vector3 torque = p_joint->get_constraint_torque();
	if (b3RevoluteJoint_IsLimitEnabled(joint_id) && b3RevoluteJoint_GetLowerLimit(joint_id) >= b3RevoluteJoint_GetUpperLimit(joint_id)) {
		return torque.length();
	}
	// The hinge axis is the local Z axis of frame A.
	const b3Quat frame = b3MulQuat(b3Body_GetRotation(b3Joint_GetBodyA(joint_id)), b3Joint_GetLocalFrameA(joint_id).q);
	const Vector3 axis = to_godot(b3RotateVector(frame, b3Vec3_axisZ));
	return (torque - axis * torque.dot(axis)).length();
}

float Box3DPhysicsServer3D::_pin_joint_get_applied_force(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, 0.0f);
	ERR_FAIL_COND_V(joint->get_type() != JOINT_TYPE_PIN, 0.0f);
	return applied_force(joint);
}

float Box3DPhysicsServer3D::_pin_joint_get_param(const RID &p_joint, PhysicsServer3D::PinJointParam p_param) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, 0.0f);
	ERR_FAIL_COND_V(joint->get_type() != JOINT_TYPE_PIN, 0.0f);
	return static_cast<Box3DPinJoint3D *>(joint)->get_param(p_param);
}

void Box3DPhysicsServer3D::_pin_joint_set_local_a(const RID &p_joint, const Vector3 &p_local_a) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	ERR_FAIL_COND(joint->get_type() != JOINT_TYPE_PIN);
	static_cast<Box3DPinJoint3D *>(joint)->set_local_a(p_local_a);
}

Vector3 Box3DPhysicsServer3D::_pin_joint_get_local_a(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, Vector3());
	ERR_FAIL_COND_V(joint->get_type() != JOINT_TYPE_PIN, Vector3());
	return static_cast<Box3DPinJoint3D *>(joint)->get_local_a();
}

void Box3DPhysicsServer3D::_pin_joint_set_local_b(const RID &p_joint, const Vector3 &p_local_b) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	ERR_FAIL_COND(joint->get_type() != JOINT_TYPE_PIN);
	static_cast<Box3DPinJoint3D *>(joint)->set_local_b(p_local_b);
}

Vector3 Box3DPhysicsServer3D::_pin_joint_get_local_b(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, Vector3());
	ERR_FAIL_COND_V(joint->get_type() != JOINT_TYPE_PIN, Vector3());
	return static_cast<Box3DPinJoint3D *>(joint)->get_local_b();
}

void Box3DPhysicsServer3D::_joint_make_hinge(const RID &p_joint, const RID &p_body_a, const Transform3D &p_hinge_a, const RID &p_body_b, const Transform3D &p_hinge_b) {
	Box3DJoint3D *old_joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(old_joint);

	Box3DBody3D *body_a = body_owner.get_or_null(p_body_a);
	ERR_FAIL_NULL(body_a);
	Box3DBody3D *body_b = p_body_b.is_valid() ? body_owner.get_or_null(p_body_b) : nullptr;
	ERR_FAIL_COND(body_a == body_b);

	Box3DJoint3D *new_joint = memnew(Box3DHingeJoint3D(body_a, p_hinge_a, body_b, p_hinge_b));
	new_joint->copy_settings_from(old_joint);
	joint_owner.replace(p_joint, new_joint);
	memdelete(old_joint);
}

void Box3DPhysicsServer3D::_joint_make_hinge_simple(const RID &p_joint, const RID &p_body_a, const Vector3 &p_pivot_a, const Vector3 &p_axis_a, const RID &p_body_b, const Vector3 &p_pivot_b, const Vector3 &p_axis_b) {
	Box3DJoint3D *old_joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(old_joint);

	Box3DBody3D *body_a = body_owner.get_or_null(p_body_a);
	ERR_FAIL_NULL(body_a);
	Box3DBody3D *body_b = p_body_b.is_valid() ? body_owner.get_or_null(p_body_b) : nullptr;
	ERR_FAIL_COND(body_a == body_b);

	Box3DJoint3D *new_joint = memnew(Box3DHingeJoint3D(body_a, p_pivot_a, p_axis_a, body_b, p_pivot_b, p_axis_b));
	new_joint->copy_settings_from(old_joint);
	joint_owner.replace(p_joint, new_joint);
	memdelete(old_joint);
}

void Box3DPhysicsServer3D::_hinge_joint_set_param(const RID &p_joint, PhysicsServer3D::HingeJointParam p_param, float p_value) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	ERR_FAIL_COND(joint->get_type() != JOINT_TYPE_HINGE);
	static_cast<Box3DHingeJoint3D *>(joint)->set_param(p_param, p_value);
}

float Box3DPhysicsServer3D::_hinge_joint_get_param(const RID &p_joint, PhysicsServer3D::HingeJointParam p_param) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, 0.0f);
	ERR_FAIL_COND_V(joint->get_type() != JOINT_TYPE_HINGE, 0.0f);
	return static_cast<Box3DHingeJoint3D *>(joint)->get_param(p_param);
}

void Box3DPhysicsServer3D::_hinge_joint_set_flag(const RID &p_joint, PhysicsServer3D::HingeJointFlag p_flag, bool p_enabled) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	ERR_FAIL_COND(joint->get_type() != JOINT_TYPE_HINGE);
	static_cast<Box3DHingeJoint3D *>(joint)->set_flag(p_flag, p_enabled);
}

bool Box3DPhysicsServer3D::_hinge_joint_get_flag(const RID &p_joint, PhysicsServer3D::HingeJointFlag p_flag) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, false);
	ERR_FAIL_COND_V(joint->get_type() != JOINT_TYPE_HINGE, false);
	return static_cast<Box3DHingeJoint3D *>(joint)->get_flag(p_flag);
}

float Box3DPhysicsServer3D::_hinge_joint_get_applied_force(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, 0.0f);
	ERR_FAIL_COND_V(joint->get_type() != JOINT_TYPE_HINGE, 0.0f);
	return applied_force(joint);
}

float Box3DPhysicsServer3D::_hinge_joint_get_applied_torque(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, 0.0f);
	ERR_FAIL_COND_V(joint->get_type() != JOINT_TYPE_HINGE, 0.0f);
	return applied_hinge_torque(joint);
}

void Box3DPhysicsServer3D::_joint_make_slider(const RID &p_joint, const RID &p_body_a, const Transform3D &p_local_ref_a, const RID &p_body_b, const Transform3D &p_local_ref_b) {
	Box3DJoint3D *old_joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(old_joint);

	Box3DBody3D *body_a = body_owner.get_or_null(p_body_a);
	ERR_FAIL_NULL(body_a);
	Box3DBody3D *body_b = p_body_b.is_valid() ? body_owner.get_or_null(p_body_b) : nullptr;
	ERR_FAIL_COND(body_a == body_b);

	Box3DJoint3D *new_joint = memnew(Box3DSliderJoint3D(body_a, p_local_ref_a, body_b, p_local_ref_b));
	new_joint->copy_settings_from(old_joint);
	joint_owner.replace(p_joint, new_joint);
	memdelete(old_joint);
}

void Box3DPhysicsServer3D::_slider_joint_set_param(const RID &p_joint, PhysicsServer3D::SliderJointParam p_param, float p_value) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	ERR_FAIL_COND(joint->get_type() != JOINT_TYPE_SLIDER);
	static_cast<Box3DSliderJoint3D *>(joint)->set_param(p_param, p_value);
}

float Box3DPhysicsServer3D::_slider_joint_get_param(const RID &p_joint, PhysicsServer3D::SliderJointParam p_param) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, 0.0f);
	ERR_FAIL_COND_V(joint->get_type() != JOINT_TYPE_SLIDER, 0.0f);
	return static_cast<Box3DSliderJoint3D *>(joint)->get_param(p_param);
}

float Box3DPhysicsServer3D::_slider_joint_get_applied_force(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, 0.0f);
	ERR_FAIL_COND_V(joint->get_type() != JOINT_TYPE_SLIDER, 0.0f);
	return applied_force(joint);
}

float Box3DPhysicsServer3D::_slider_joint_get_applied_torque(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, 0.0f);
	ERR_FAIL_COND_V(joint->get_type() != JOINT_TYPE_SLIDER, 0.0f);
	return applied_torque(joint);
}

void Box3DPhysicsServer3D::_joint_make_cone_twist(const RID &p_joint, const RID &p_body_a, const Transform3D &p_local_ref_a, const RID &p_body_b, const Transform3D &p_local_ref_b) {
	Box3DJoint3D *old_joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(old_joint);

	Box3DBody3D *body_a = body_owner.get_or_null(p_body_a);
	ERR_FAIL_NULL(body_a);
	Box3DBody3D *body_b = p_body_b.is_valid() ? body_owner.get_or_null(p_body_b) : nullptr;
	ERR_FAIL_COND(body_a == body_b);

	Box3DJoint3D *new_joint = memnew(Box3DConeTwistJoint3D(body_a, p_local_ref_a, body_b, p_local_ref_b));
	new_joint->copy_settings_from(old_joint);
	joint_owner.replace(p_joint, new_joint);
	memdelete(old_joint);
}

void Box3DPhysicsServer3D::_cone_twist_joint_set_param(const RID &p_joint, PhysicsServer3D::ConeTwistJointParam p_param, float p_value) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	ERR_FAIL_COND(joint->get_type() != JOINT_TYPE_CONE_TWIST);
	static_cast<Box3DConeTwistJoint3D *>(joint)->set_param(p_param, p_value);
}

float Box3DPhysicsServer3D::_cone_twist_joint_get_param(const RID &p_joint, PhysicsServer3D::ConeTwistJointParam p_param) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, 0.0f);
	ERR_FAIL_COND_V(joint->get_type() != JOINT_TYPE_CONE_TWIST, 0.0f);
	return static_cast<Box3DConeTwistJoint3D *>(joint)->get_param(p_param);
}

float Box3DPhysicsServer3D::_cone_twist_joint_get_applied_force(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, 0.0f);
	ERR_FAIL_COND_V(joint->get_type() != JOINT_TYPE_CONE_TWIST, 0.0f);
	return applied_force(joint);
}

float Box3DPhysicsServer3D::_cone_twist_joint_get_applied_torque(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, 0.0f);
	ERR_FAIL_COND_V(joint->get_type() != JOINT_TYPE_CONE_TWIST, 0.0f);
	return applied_torque(joint);
}

void Box3DPhysicsServer3D::_joint_make_generic_6dof(const RID &p_joint, const RID &p_body_a, const Transform3D &p_local_ref_a, const RID &p_body_b, const Transform3D &p_local_ref_b) {
	Box3DJoint3D *old_joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(old_joint);

	Box3DBody3D *body_a = body_owner.get_or_null(p_body_a);
	ERR_FAIL_NULL(body_a);
	Box3DBody3D *body_b = p_body_b.is_valid() ? body_owner.get_or_null(p_body_b) : nullptr;
	ERR_FAIL_COND(body_a == body_b);

	Box3DJoint3D *new_joint = memnew(Box3DGeneric6DOFJoint3D(body_a, p_local_ref_a, body_b, p_local_ref_b));
	new_joint->copy_settings_from(old_joint);
	joint_owner.replace(p_joint, new_joint);
	memdelete(old_joint);
}

void Box3DPhysicsServer3D::_generic_6dof_joint_set_param(const RID &p_joint, Vector3::Axis p_axis, PhysicsServer3D::G6DOFJointAxisParam p_param, float p_value) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	ERR_FAIL_COND(joint->get_type() != JOINT_TYPE_6DOF);
	static_cast<Box3DGeneric6DOFJoint3D *>(joint)->set_param(p_axis, p_param, p_value);
}

float Box3DPhysicsServer3D::_generic_6dof_joint_get_param(const RID &p_joint, Vector3::Axis p_axis, PhysicsServer3D::G6DOFJointAxisParam p_param) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, 0.0f);
	ERR_FAIL_COND_V(joint->get_type() != JOINT_TYPE_6DOF, 0.0f);
	return static_cast<Box3DGeneric6DOFJoint3D *>(joint)->get_param(p_axis, p_param);
}

void Box3DPhysicsServer3D::_generic_6dof_joint_set_flag(const RID &p_joint, Vector3::Axis p_axis, PhysicsServer3D::G6DOFJointAxisFlag p_flag, bool p_enable) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	ERR_FAIL_COND(joint->get_type() != JOINT_TYPE_6DOF);
	static_cast<Box3DGeneric6DOFJoint3D *>(joint)->set_flag(p_axis, p_flag, p_enable);
}

bool Box3DPhysicsServer3D::_generic_6dof_joint_get_flag(const RID &p_joint, Vector3::Axis p_axis, PhysicsServer3D::G6DOFJointAxisFlag p_flag) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, false);
	ERR_FAIL_COND_V(joint->get_type() != JOINT_TYPE_6DOF, false);
	return static_cast<Box3DGeneric6DOFJoint3D *>(joint)->get_flag(p_axis, p_flag);
}

void Box3DPhysicsServer3D::_generic_6dof_joint_set_angular_target_rotation(const RID &p_joint, const Quaternion &p_target_rotation) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	ERR_FAIL_COND(joint->get_type() != JOINT_TYPE_6DOF);
	static_cast<Box3DGeneric6DOFJoint3D *>(joint)->set_angular_target_rotation(p_target_rotation);
}

Quaternion Box3DPhysicsServer3D::_generic_6dof_joint_get_angular_target_rotation(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, Quaternion());
	ERR_FAIL_COND_V(joint->get_type() != JOINT_TYPE_6DOF, Quaternion());
	return static_cast<Box3DGeneric6DOFJoint3D *>(joint)->get_angular_target_rotation();
}

float Box3DPhysicsServer3D::_generic_6dof_joint_get_applied_force(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, 0.0f);
	ERR_FAIL_COND_V(joint->get_type() != JOINT_TYPE_6DOF, 0.0f);
	return applied_force(joint);
}

float Box3DPhysicsServer3D::_generic_6dof_joint_get_applied_torque(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, 0.0f);
	ERR_FAIL_COND_V(joint->get_type() != JOINT_TYPE_6DOF, 0.0f);
	return applied_torque(joint);
}

PhysicsServer3D::JointType Box3DPhysicsServer3D::_joint_get_type(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, JOINT_TYPE_MAX);
	return joint->get_type();
}

void Box3DPhysicsServer3D::_joint_set_solver_priority(const RID &p_joint, int32_t p_priority) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	joint->set_solver_priority(p_priority);
}

int32_t Box3DPhysicsServer3D::_joint_get_solver_priority(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, 0);
	return joint->get_solver_priority();
}

void Box3DPhysicsServer3D::_joint_disable_collisions_between_bodies(const RID &p_joint, bool p_disable) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	joint->disable_collisions_between_bodies(p_disable);
}

bool Box3DPhysicsServer3D::_joint_is_disabled_collisions_between_bodies(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, false);
	return joint->is_disabled_collisions_between_bodies();
}

// Native Box3D Joint APIs

#define MAKE_NATIVE_JOINT(METHOD_NAME, B3_TYPE, CREATE_CALL) \
	void Box3DPhysicsServer3D::METHOD_NAME(const RID &p_joint, const RID &p_body_a, const Transform3D &p_frame_a, const RID &p_body_b, const Transform3D &p_frame_b, const Dictionary &p_options) { \
		Box3DJoint3D *old_joint = joint_owner.get_or_null(p_joint); \
		ERR_FAIL_NULL(old_joint); \
		Box3DBody3D *body_a = body_owner.get_or_null(p_body_a); \
		ERR_FAIL_NULL(body_a); \
		Box3DBody3D *body_b = p_body_b.is_valid() ? body_owner.get_or_null(p_body_b) : nullptr; \
		ERR_FAIL_COND(body_a == body_b); \
		Box3DNativeJoint3D *new_joint = memnew(Box3DNativeJoint3D(body_a, body_b, B3_TYPE)); \
		new_joint->copy_settings_from(old_joint); \
		new_joint->CREATE_CALL(p_frame_a, p_frame_b, p_options); \
		joint_owner.replace(p_joint, new_joint); \
		memdelete(old_joint); \
	}

MAKE_NATIVE_JOINT(joint_make_distance, b3_distanceJoint, create_distance)
MAKE_NATIVE_JOINT(joint_make_weld, b3_weldJoint, create_weld)
MAKE_NATIVE_JOINT(joint_make_motor, b3_motorJoint, create_motor)
MAKE_NATIVE_JOINT(joint_make_wheel, b3_wheelJoint, create_wheel)
MAKE_NATIVE_JOINT(joint_make_parallel, b3_parallelJoint, create_parallel)
MAKE_NATIVE_JOINT(joint_make_motion_lock, b3_motionLockJoint, create_motion_lock)
MAKE_NATIVE_JOINT(joint_make_mover, b3_moverJoint, create_mover)
MAKE_NATIVE_JOINT(joint_make_pogo, b3_pogoJoint, create_pogo)
MAKE_NATIVE_JOINT(joint_make_tire, b3_tireJoint, create_tire)

#undef MAKE_NATIVE_JOINT

void Box3DPhysicsServer3D::joint_set_constraint_tuning(const RID &p_joint, float p_hertz, float p_damping_ratio) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	joint->set_constraint_tuning(p_hertz, p_damping_ratio);
}

Vector2 Box3DPhysicsServer3D::joint_get_constraint_tuning(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, Vector2());
	return joint->get_constraint_tuning();
}

void Box3DPhysicsServer3D::joint_set_force_threshold(const RID &p_joint, float p_threshold) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	joint->set_force_threshold(p_threshold);
}

void Box3DPhysicsServer3D::joint_set_torque_threshold(const RID &p_joint, float p_threshold) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	joint->set_torque_threshold(p_threshold);
}

Vector3 Box3DPhysicsServer3D::joint_get_constraint_force(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, Vector3());
	return joint->get_constraint_force();
}

Vector3 Box3DPhysicsServer3D::joint_get_constraint_torque(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, Vector3());
	return joint->get_constraint_torque();
}

float Box3DPhysicsServer3D::joint_get_linear_separation(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, 0.0f);
	return joint->get_linear_separation();
}

float Box3DPhysicsServer3D::joint_get_angular_separation(const RID &p_joint) const {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, 0.0f);
	return joint->get_angular_separation();
}

void Box3DPhysicsServer3D::wheel_joint_set_spin_motor_speed(const RID &p_joint, float p_speed) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	b3JointId id = joint->get_joint_id();
	ERR_FAIL_COND(!b3Joint_IsValid(id) || b3Joint_GetType(id) != b3_wheelJoint);
	b3WheelJoint_SetSpinMotorSpeed(id, p_speed);
	b3Joint_WakeBodies(id);
}

void Box3DPhysicsServer3D::wheel_joint_set_target_steering_angle(const RID &p_joint, float p_radians) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	b3JointId id = joint->get_joint_id();
	ERR_FAIL_COND(!b3Joint_IsValid(id) || b3Joint_GetType(id) != b3_wheelJoint);
	b3WheelJoint_SetTargetSteeringAngle(id, p_radians);
	b3Joint_WakeBodies(id);
}

void Box3DPhysicsServer3D::tire_joint_set_contact(const RID &p_joint, const Vector3 &p_local_point_a, const Vector3 &p_normal) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	b3JointId id = joint->get_joint_id();
	ERR_FAIL_COND(!b3Joint_IsValid(id) || b3Joint_GetType(id) != b3_tireJoint);
	b3TireJoint_SetContact(id, to_box3d(p_local_point_a), to_box3d_normalized(p_normal));
}

void Box3DPhysicsServer3D::tire_joint_set_brake_force(const RID &p_joint, float p_force) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	b3JointId id = joint->get_joint_id();
	ERR_FAIL_COND(!b3Joint_IsValid(id) || b3Joint_GetType(id) != b3_tireJoint);
	b3TireJoint_SetBrakeForce(id, p_force);
}

void Box3DPhysicsServer3D::mover_joint_set_linear_velocity(const RID &p_joint, const Vector3 &p_velocity) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	b3JointId id = joint->get_joint_id();
	ERR_FAIL_COND(!b3Joint_IsValid(id) || b3Joint_GetType(id) != b3_moverJoint);
	b3MoverJoint_SetLinearVelocity(id, to_box3d(p_velocity));
	b3Joint_WakeBodies(id);
}

void Box3DPhysicsServer3D::pogo_joint_set_normal(const RID &p_joint, const Vector3 &p_normal) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	b3JointId id = joint->get_joint_id();
	ERR_FAIL_COND(!b3Joint_IsValid(id) || b3Joint_GetType(id) != b3_pogoJoint);
	b3PogoJoint_SetNormal(id, to_box3d_normalized(p_normal));
}

void Box3DPhysicsServer3D::distance_joint_set_length(const RID &p_joint, float p_length) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	b3JointId id = joint->get_joint_id();
	ERR_FAIL_COND(!b3Joint_IsValid(id) || b3Joint_GetType(id) != b3_distanceJoint);
	b3DistanceJoint_SetLength(id, p_length);
	b3Joint_WakeBodies(id);
}

void Box3DPhysicsServer3D::motor_joint_set_linear_velocity(const RID &p_joint, const Vector3 &p_velocity) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	b3JointId id = joint->get_joint_id();
	ERR_FAIL_COND(!b3Joint_IsValid(id) || b3Joint_GetType(id) != b3_motorJoint);
	b3MotorJoint_SetLinearVelocity(id, to_box3d(p_velocity));
	b3Joint_WakeBodies(id);
}

void Box3DPhysicsServer3D::motor_joint_set_angular_velocity(const RID &p_joint, const Vector3 &p_velocity) {
	Box3DJoint3D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	b3JointId id = joint->get_joint_id();
	ERR_FAIL_COND(!b3Joint_IsValid(id) || b3Joint_GetType(id) != b3_motorJoint);
	b3MotorJoint_SetAngularVelocity(id, to_box3d(p_velocity));
	b3Joint_WakeBodies(id);
}

// Misc API

void Box3DPhysicsServer3D::_free_rid(const RID &p_rid) {
	if (std::this_thread::get_id() != owner_thread) {
		// RefCounted shape resources can be destroyed by Mono's finalizer thread.
		// Only the owner thread may access the RID tables or mutate attached bodies.
		const std::lock_guard<std::mutex> lock(pending_rid_frees_mutex);
		pending_rid_frees.push_back(p_rid);
		return;
	}
	free_rid_on_owner(p_rid);
}

void Box3DPhysicsServer3D::drain_pending_rid_frees() {
	ERR_FAIL_COND(std::this_thread::get_id() != owner_thread);
	std::vector<RID> ready;
	{
		const std::lock_guard<std::mutex> lock(pending_rid_frees_mutex);
		ready.swap(pending_rid_frees);
	}
	for (const RID &rid : ready) {
		free_rid_on_owner(rid);
	}
}

void Box3DPhysicsServer3D::free_rid_on_owner(const RID &p_rid) {
	if (shape_owner.owns(p_rid)) {
		Box3DShape3D *shape = shape_owner.get_or_null(p_rid);
		ERR_FAIL_NULL(shape);
		shape_owner.free(p_rid);
		memdelete(shape);
	} else if (body_owner.owns(p_rid)) {
		Box3DBody3D *body = body_owner.get_or_null(p_rid);
		ERR_FAIL_NULL(body);
		body->free();
		body_owner.free(p_rid);
		bodies_to_delete.push_back(body);
	} else if (area_owner.owns(p_rid)) {
		Box3DArea3D *area = area_owner.get_or_null(p_rid);
		ERR_FAIL_NULL(area);
		area->free();
		area_owner.free(p_rid);
		areas_to_delete.push_back(area);
	} else if (space_owner.owns(p_rid)) {
		Box3DSpace3D *space = space_owner.get_or_null(p_rid);
		ERR_FAIL_NULL(space);
		Box3DArea3D *default_area = space->get_default_area();
		if (default_area) {
			free_rid_on_owner(default_area->get_rid());
		}
		active_spaces.erase(space);
		space_owner.free(p_rid);
		memdelete(space);
	} else if (joint_owner.owns(p_rid)) {
		Box3DJoint3D *joint = joint_owner.get_or_null(p_rid);
		joint_owner.free(p_rid);
		memdelete(joint);
	} else if (unsupported_soft_body_owner.owns(p_rid)) {
		unsupported_soft_body_owner.free(p_rid);
	} else {
		ERR_FAIL_MSG("Attempted to free invalid RID.");
	}
}

void Box3DPhysicsServer3D::_set_active(bool p_active) {
	active = p_active;
}

static int box3d_assert_callback(const char *p_condition, const char *p_file, int p_line) {
	_err_print_error("Box3D", p_file, p_line, String("Box3D assertion failed: ") + p_condition);
	return 0;
}

static void box3d_log_callback(const char *p_message) {
	WARN_PRINT(String("Box3D: ") + String(p_message).strip_edges());
}

void Box3DPhysicsServer3D::_init() {
	b3SetAssertFcn(box3d_assert_callback);
	b3SetLogFcn(box3d_log_callback);

	// Runs before the first world, body, or shape def is built.
	box3d_set_length_units_per_meter(Box3DProjectSettings::get_length_units_per_meter());
}

void Box3DPhysicsServer3D::_step(float p_step) {
	drain_pending_rid_frees();
	for (Box3DSpace3D *active_space : active_spaces) {
		active_space->rebuild_exception_joints(this);
	}

	if (active) {
		for (Box3DSpace3D *active_space : active_spaces) {
			active_space->step(p_step);
		}
	}

	for (Box3DArea3D *p_area : areas_to_delete) {
		memdelete(p_area);
	}
	areas_to_delete.clear();

	for (Box3DBody3D *p_body : bodies_to_delete) {
		memdelete(p_body);
	}
	bodies_to_delete.clear();
}

void Box3DPhysicsServer3D::_sync() {
	drain_pending_rid_frees();
}

void Box3DPhysicsServer3D::_flush_queries() {
	if (!active) {
		return;
	}

	flushing_queries = true;

	for (Box3DSpace3D *space : active_spaces) {
		space->sync_state();
	}

	flushing_queries = false;
}

void Box3DPhysicsServer3D::_finish() {
	// Godot finishes script languages before it finishes and deletes physics servers.
	drain_pending_rid_frees();
	for (Box3DArea3D *p_area : areas_to_delete) {
		memdelete(p_area);
	}
	areas_to_delete.clear();

	for (Box3DBody3D *p_body : bodies_to_delete) {
		memdelete(p_body);
	}
	bodies_to_delete.clear();
}

bool Box3DPhysicsServer3D::_is_flushing_queries() const {
	return flushing_queries;
}

int32_t Box3DPhysicsServer3D::_get_process_info(PhysicsServer3D::ProcessInfo p_process_info) {
	int32_t total = 0;
	for (Box3DSpace3D *space : active_spaces) {
		b3WorldId world = space->get_world_id();
		if (!b3World_IsValid(world)) {
			continue;
		}
		switch (p_process_info) {
			case INFO_ACTIVE_OBJECTS:
				total += b3World_GetAwakeBodyCount(world);
				break;
			case INFO_COLLISION_PAIRS:
				total += b3World_GetCounters(world).contactCount;
				break;
			case INFO_ISLAND_COUNT:
				total += b3World_GetCounters(world).islandCount;
				break;
			default:
				break;
		}
	}
	return total;
}
