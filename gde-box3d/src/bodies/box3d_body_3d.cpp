#include "box3d_body_3d.h"
#include "../box3d_pair_filter.h"
#include "../box3d_physics_server_3d.h"
#include "../box3d_wind.h"
#include "../spaces/box3d_physics_direct_space_state_3d.h"
#include "../spaces/box3d_space_3d.h"
#include "box3d_area_3d.h"
#include <godot_cpp/classes/animatable_body3d.hpp>
#include <godot_cpp/classes/engine.hpp>
#include <godot_cpp/classes/rigid_body3d.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

Box3DBody3D::Box3DBody3D() :
		Box3DCollisionObject3D(Type::RIGIDBODY) {
	if (Box3DProjectSettings::get_presolve_enabled()) {
		shape_def.enablePreSolveEvents = true;
	}
	// Body pairs are decided by box3d_godot_pair_filter, which Box3D only calls for flagged shapes.
	shape_def.enableCustomFiltering = true;
	shape_def.baseMaterial.restitution = 0.0f;
	shape_def.baseMaterial.friction = 1.0f;

	const uint32_t default_bitmask = 1u << 0;
	set_collision_layer(default_bitmask);
	set_collision_mask(default_bitmask);
}

Box3DBody3D::~Box3DBody3D() {
	if (direct_state) {
		memdelete(direct_state);
		direct_state = nullptr;
	}
}

void Box3DBody3D::set_bullet(bool p_bullet) {
	body_def.isBullet = p_bullet;
	if (in_space()) {
		b3Body_SetBullet(body_id, p_bullet);
	}
}

void Box3DBody3D::set_allow_fast_rotation(bool p_allow) {
	body_def.allowFastRotation = p_allow;
	if (in_space()) {
		b3Body_AllowFastRotation(body_id, p_allow);
	}
}

void Box3DBody3D::set_safety_factor(float p_factor) {
	body_def.safetyFactor = p_factor;
	if (in_space()) {
		b3Body_SetSafetyFactor(body_id, p_factor);
	}
}

void Box3DBody3D::set_enable_contact_recycling(bool p_enable) {
	body_def.enableContactRecycling = p_enable;
	if (in_space()) {
		b3Body_EnableContactRecycling(body_id, p_enable);
	}
}

void Box3DBody3D::set_enable_hit_events(bool p_enable) {
	shape_def.enableHitEvents = p_enable;
	if (in_space()) {
		b3Body_EnableHitEvents(body_id, p_enable);
	}
}

void Box3DBody3D::set_rolling_resistance(float p_resistance) {
	shape_def.baseMaterial.rollingResistance = p_resistance;
	if (!in_space()) {
		return;
	}
	BodyShapeRange range(body_id);
	for (b3ShapeId id : range) {
		b3SurfaceMaterial mat = b3Shape_GetSurfaceMaterial(id);
		mat.rollingResistance = p_resistance;
		b3Shape_SetSurfaceMaterial(id, mat);
	}
}

void Box3DBody3D::set_tangent_velocity(const Vector3 &p_velocity) {
	shape_def.baseMaterial.tangentVelocity = to_box3d(p_velocity);
	if (!in_space()) {
		return;
	}
	BodyShapeRange range(body_id);
	for (b3ShapeId id : range) {
		b3SurfaceMaterial mat = b3Shape_GetSurfaceMaterial(id);
		mat.tangentVelocity = shape_def.baseMaterial.tangentVelocity;
		b3Shape_SetSurfaceMaterial(id, mat);
	}
}

void Box3DBody3D::set_target_transform(const Transform3D &p_target, float p_time_step, bool p_wake) {
	ERR_FAIL_COND(!in_space());
	b3Body_SetTargetTransform(body_id, to_box3d_world(p_target), p_time_step, p_wake);
}

void Box3DBody3D::apply_wind(const Vector3 &p_wind, float p_drag, float p_lift, float p_max_speed, bool p_wake) {
	ERR_FAIL_COND(!in_space());
	b3Vec3 wind = to_box3d(p_wind);
	BodyShapeRange range(body_id);
	for (b3ShapeId id : range) {
		box3d_apply_wind(id, wind, p_drag, p_lift, p_max_speed, p_wake);
	}
}

void Box3DBody3D::set_bounce(float p_bounce) {
	shape_def.baseMaterial.restitution = p_bounce;
	if (!in_space()) {
		return;
	}
	BodyShapeRange range(body_id);
	for (b3ShapeId id : range) {
		b3Shape_SetRestitution(id, p_bounce);
	}
}

void Box3DBody3D::set_friction(float p_friction) {
	shape_def.baseMaterial.friction = p_friction;
	if (!in_space()) {
		return;
	}
	BodyShapeRange range(body_id);
	for (b3ShapeId id : range) {
		b3Shape_SetFriction(id, p_friction);
	}
}

void Box3DBody3D::reset_mass() {
	override_inertia = false;
	override_center_of_mass = false;
	if (in_space()) {
		update_mass();
	}
}

void Box3DBody3D::set_mass(float p_mass) {
	mass = p_mass;
	if (in_space()) {
		update_mass();
	}
}

void Box3DBody3D::set_inertia(const Vector3 &p_inertia) {
	if (p_inertia.is_zero_approx()) {
		override_inertia = false;
	} else {
		inertia = p_inertia;
		override_inertia = true;
	}
	if (in_space()) {
		update_mass();
	}
}

Vector3 Box3DBody3D::get_inverse_inertia() const {
	if (!is_dynamic() || body_def.fixedRotation) {
		return Vector3();
	}
	return Vector3(
			cached_inertia_diagonal.x > 0.0f ? (1.0f / cached_inertia_diagonal.x) : 0.0f,
			cached_inertia_diagonal.y > 0.0f ? (1.0f / cached_inertia_diagonal.y) : 0.0f,
			cached_inertia_diagonal.z > 0.0f ? (1.0f / cached_inertia_diagonal.z) : 0.0f);
}

Basis Box3DBody3D::get_inverse_inertia_tensor() const {
	if (!in_space() || !is_dynamic()) {
		return Basis(Vector3(), Vector3(), Vector3());
	}
	return to_godot(b3Body_GetWorldInverseRotationalInertia(body_id));
}

Vector3 Box3DBody3D::get_center_of_mass_global() const {
	ERR_FAIL_COND_V(!in_space(), Vector3());
	return to_godot_pos(b3Body_GetWorldCenter(body_id));
}

void Box3DBody3D::set_center_of_mass(const Vector3 &p_center) {
	center_of_mass = p_center;
	override_center_of_mass = true;
	if (in_space()) {
		update_mass();
	}
}

void Box3DBody3D::set_gravity_scale(float p_scale) {
	body_def.gravityScale = p_scale;
	if (in_space() && !omit_force_integration) {
		b3Body_SetGravityScale(body_id, p_scale);
	}
}

void Box3DBody3D::set_linear_damping(float p_damping) {
	linear_damping = p_damping;
	update_linear_damping();
}

void Box3DBody3D::set_angular_damping(float p_damping) {
	angular_damping = p_damping;
	update_angular_damping();
}

void Box3DBody3D::update_linear_damping() {
	if (!in_space()) {
		return;
	}

	body_def.linearDamping = linear_damping;
	if (linear_damp_mode == PhysicsServer3D::BODY_DAMP_MODE_COMBINE) {
		Box3DArea3D *default_area = space->get_default_area();
		if (default_area) {
			body_def.linearDamping += default_area->get_linear_damp();
		}
	}

	b3Body_SetLinearDamping(body_id, omit_force_integration ? 0.0f : body_def.linearDamping);
}

void Box3DBody3D::update_angular_damping() {
	if (!in_space()) {
		return;
	}

	body_def.angularDamping = angular_damping;
	if (angular_damp_mode == PhysicsServer3D::BODY_DAMP_MODE_COMBINE) {
		Box3DArea3D *default_area = space->get_default_area();
		if (default_area) {
			body_def.angularDamping += default_area->get_angular_damp();
		}
	}

	b3Body_SetAngularDamping(body_id, omit_force_integration ? 0.0f : body_def.angularDamping);
}

void Box3DBody3D::set_omit_force_integration(bool p_omit) {
	if (omit_force_integration == p_omit) {
		return;
	}
	omit_force_integration = p_omit;
	if (!in_space()) {
		return;
	}
	b3Body_SetGravityScale(body_id, omit_force_integration ? 0.0f : body_def.gravityScale);
	update_linear_damping();
	update_angular_damping();
}

void Box3DBody3D::apply_impulse(const Vector3 &p_impulse, const Vector3 &p_position) {
	ERR_FAIL_COND(!in_space());
	Vector3 point = current_transform.origin + p_position;
	b3Body_ApplyLinearImpulse(body_id, to_box3d(p_impulse), to_box3d_pos(point), true);
}

void Box3DBody3D::apply_impulse_global_point(const Vector3 &p_impulse, const Vector3 &p_position) {
	ERR_FAIL_COND(!in_space());
	b3Body_ApplyLinearImpulse(body_id, to_box3d(p_impulse), to_box3d_pos(p_position), true);
}

void Box3DBody3D::apply_impulse_center(const Vector3 &p_impulse) {
	ERR_FAIL_COND(!in_space());
	b3Body_ApplyLinearImpulseToCenter(body_id, to_box3d(p_impulse), true);
}

void Box3DBody3D::apply_torque(const Vector3 &p_torque) {
	ERR_FAIL_COND(!in_space());
	b3Body_ApplyTorque(body_id, to_box3d(p_torque), true);
}

void Box3DBody3D::apply_torque_impulse(const Vector3 &p_impulse) {
	ERR_FAIL_COND(!in_space());
	b3Body_ApplyAngularImpulse(body_id, to_box3d(p_impulse), true);
}

void Box3DBody3D::apply_force(const Vector3 &p_force, const Vector3 &p_position) {
	ERR_FAIL_COND(!in_space());
	Vector3 point = current_transform.origin + p_position;
	b3Body_ApplyForce(body_id, to_box3d(p_force), to_box3d_pos(point), true);
}

void Box3DBody3D::apply_central_force(const Vector3 &p_force) {
	ERR_FAIL_COND(!in_space());
	b3Body_ApplyForceToCenter(body_id, to_box3d(p_force), true);
}

void Box3DBody3D::set_linear_velocity(const Vector3 &p_velocity) {
	if (is_static()) {
		static_linear_velocity = p_velocity;
		// Drive Box3D's native surface conveyor velocity in shape-local space!
		Vector3 local_vel = current_transform.basis.xform_inv(p_velocity);
		set_tangent_velocity(local_vel);
		update_constant_forces_list();
		return;
	}
	if (!in_space()) {
		initial_linear_velocity = p_velocity;
		return;
	}
	b3Body_SetLinearVelocity(body_id, to_box3d(p_velocity));
}

Vector3 Box3DBody3D::get_linear_velocity() const {
	if (is_static()) {
		return static_linear_velocity;
	}
	ERR_FAIL_COND_V(!in_space(), Vector3());
	return to_godot(b3Body_GetLinearVelocity(body_id));
}

Vector3 Box3DBody3D::get_velocity_at_local_point(const Vector3 &p_point) const {
	ERR_FAIL_COND_V(!in_space(), Vector3());
	return get_velocity_at_point(current_transform.origin + p_point);
}

Vector3 Box3DBody3D::get_velocity_at_point(const Vector3 &p_point) const {
	ERR_FAIL_COND_V(!in_space(), Vector3());
	if (is_static()) {
		Vector3 r = p_point - current_transform.origin;
		return static_linear_velocity + static_angular_velocity.cross(r);
	}
	return to_godot(b3Body_GetWorldPointVelocity(body_id, to_box3d_pos(p_point)));
}

void Box3DBody3D::set_angular_velocity(const Vector3 &p_velocity) {
	if (is_static()) {
		static_angular_velocity = p_velocity;
		update_constant_forces_list();
		return;
	}
	if (!in_space()) {
		initial_angular_velocity = p_velocity;
		return;
	}
	b3Body_SetAngularVelocity(body_id, to_box3d(p_velocity));
}

Vector3 Box3DBody3D::get_angular_velocity() const {
	if (is_static()) {
		return static_angular_velocity;
	}
	ERR_FAIL_COND_V(!in_space(), Vector3());
	return to_godot(b3Body_GetAngularVelocity(body_id));
}

void Box3DBody3D::set_axis_velocity(const Vector3 &p_axis_velocity) {
	if (!in_space() || p_axis_velocity.is_zero_approx()) {
		return;
	}
	Vector3 axis = p_axis_velocity.normalized();
	Vector3 vel = get_linear_velocity();
	vel -= axis * vel.dot(axis);
	vel += p_axis_velocity;
	set_linear_velocity(vel);
}

void Box3DBody3D::set_axis_lock(PhysicsServer3D::BodyAxis p_axis, bool p_lock) {
	uint32_t mask = (uint32_t)p_axis;
	uint32_t new_locks = p_lock ? (locked_axes | mask) : (locked_axes & ~mask);
	if (new_locks == locked_axes) {
		return;
	}
	locked_axes = new_locks;
	if (in_space()) {
		rebuild_axis_lock_joint();
	}
}

bool Box3DBody3D::is_axis_locked(PhysicsServer3D::BodyAxis p_axis) const {
	return (locked_axes & (uint32_t)p_axis) != 0;
}

void Box3DBody3D::rebuild_axis_lock_joint() {
	if (b3Joint_IsValid(axis_lock_joint)) {
		b3DestroyJoint(axis_lock_joint, false);
		axis_lock_joint = b3_nullJointId;
	}

	if (!in_space()) {
		return;
	}

	bool lock_lx = (locked_axes & PhysicsServer3D::BODY_AXIS_LINEAR_X) != 0;
	bool lock_ly = (locked_axes & PhysicsServer3D::BODY_AXIS_LINEAR_Y) != 0;
	bool lock_lz = (locked_axes & PhysicsServer3D::BODY_AXIS_LINEAR_Z) != 0;
	bool lock_ax = (locked_axes & PhysicsServer3D::BODY_AXIS_ANGULAR_X) != 0;
	bool lock_ay = (locked_axes & PhysicsServer3D::BODY_AXIS_ANGULAR_Y) != 0;
	bool lock_az = (locked_axes & PhysicsServer3D::BODY_AXIS_ANGULAR_Z) != 0;

	bool all_angular_locked = (lock_ax && lock_ay && lock_az) || (mode == PhysicsServer3D::BODY_MODE_RIGID_LINEAR);
	body_def.fixedRotation = all_angular_locked;
	b3Body_SetFixedRotation(body_id, all_angular_locked);

	// Planar 2D-in-3D case (two angular axes locked, one free) or linear locks map natively to b3MotionLockJoint!
	int angular_lock_count = (int)lock_ax + (int)lock_ay + (int)lock_az;
	bool use_planar_angular_lock = (!all_angular_locked && angular_lock_count == 2);

	if (lock_lx || lock_ly || lock_lz || use_planar_angular_lock) {
		b3MotionLockJointDef def = b3DefaultMotionLockJointDef();
		def.base.bodyIdA = space->get_world_anchor_body();
		def.base.bodyIdB = body_id;
		def.base.collideConnected = false;

		// Frame A sits at the body's current position so locking keeps it on that plane/line/point.
		b3WorldTransform body_xf = b3Body_GetTransform(body_id);
		def.base.localFrameA.p = b3ToVec3(body_xf.p);
		def.base.localFrameB.p = b3Vec3_zero;

		if (use_planar_angular_lock) {
			// b3MotionLockJoint's lockAngularXY permits rotation only around frame A's local Z axis.
			// Rotate frame A and B so the single unlocked world axis becomes local Z.
			b3Quat frame_rot = b3Quat_identity;
			if (!lock_ax) {
				// Map world +X -> local +Z: rotate +90 deg around Y (q: Z -> X)
				frame_rot = b3MakeQuatFromAxisAngle(b3Vec3_axisY, 0.5f * B3_PI);
				def.lockLinearX = lock_lz;
				def.lockLinearY = lock_ly;
				def.lockLinearZ = lock_lx;
			} else if (!lock_ay) {
				// Map world +Y -> local +Z: rotate -90 deg around X (q: Z -> Y)
				frame_rot = b3MakeQuatFromAxisAngle(b3Vec3_axisX, -0.5f * B3_PI);
				def.lockLinearX = lock_lx;
				def.lockLinearY = lock_lz;
				def.lockLinearZ = lock_ly;
			} else {
				// World +Z is already local +Z
				frame_rot = b3Quat_identity;
				def.lockLinearX = lock_lx;
				def.lockLinearY = lock_ly;
				def.lockLinearZ = lock_lz;
			}
			def.base.localFrameA.q = frame_rot;
			def.base.localFrameB.q = b3InvMulQuat(body_xf.q, frame_rot);
			def.lockAngularXY = true;
		} else {
			def.base.localFrameA.q = b3Quat_identity;
			def.base.localFrameB.q = b3InvMulQuat(body_xf.q, b3Quat_identity);
			def.lockLinearX = lock_lx;
			def.lockLinearY = lock_ly;
			def.lockLinearZ = lock_lz;
			def.lockAngularXY = false;
		}

		axis_lock_joint = b3CreateMotionLockJoint(space->get_world_id(), &def);
	}

	// Single angular axis lock (1 of 3 locked) is enforced via pre/post-step velocity projection.
	if (!all_angular_locked && angular_lock_count == 1) {
		space->add_axis_locked_body(this);
	} else {
		space->remove_axis_locked_body(this);
	}
}

void Box3DBody3D::enforce_axis_locks_pre_step() {
	if (!in_space() || !is_dynamic() || locked_axes == 0) {
		return;
	}
	b3Vec3 ang = b3Body_GetAngularVelocity(body_id);
	bool changed = false;
	if ((locked_axes & PhysicsServer3D::BODY_AXIS_ANGULAR_X) && ang.x != 0.0f) {
		ang.x = 0.0f;
		changed = true;
	}
	if ((locked_axes & PhysicsServer3D::BODY_AXIS_ANGULAR_Y) && ang.y != 0.0f) {
		ang.y = 0.0f;
		changed = true;
	}
	if ((locked_axes & PhysicsServer3D::BODY_AXIS_ANGULAR_Z) && ang.z != 0.0f) {
		ang.z = 0.0f;
		changed = true;
	}
	if (changed) {
		b3Body_SetAngularVelocity(body_id, ang);
	}
}

void Box3DBody3D::enforce_axis_locks_post_step() {
	enforce_axis_locks_pre_step();
}

void Box3DBody3D::set_sleep_state(bool p_sleeping) {
	sleeping = p_sleeping;
	if (!in_space()) {
		body_def.isAwake = !p_sleeping;
		return;
	}
	b3Body_SetAwake(body_id, !p_sleeping);
}

void Box3DBody3D::set_sleep_enabled(bool p_can_sleep) {
	body_def.enableSleep = p_can_sleep;
	if (in_space()) {
		b3Body_EnableSleep(body_id, p_can_sleep);
	}
}

static void set_rotation_and_position_3d(Transform3D &p_xf, const Quaternion &p_rot, const Vector3 &p_pos) {
	Vector3 scale = p_xf.basis.get_scale();
	p_xf.basis = Basis(p_rot).scaled_local(scale);
	p_xf.origin = p_pos;
}

void Box3DBody3D::sync_state(const b3WorldTransform &p_transform, bool p_fell_asleep, bool p_notify) {
	if (!in_space()) {
		return;
	}

	queried_contacts = false;
	sleeping = p_fell_asleep;

	set_rotation_and_position_3d(current_transform, to_godot(p_transform.q), to_godot_pos(p_transform.p));

	if (p_notify && (body_state_callback_is_valid || body_state_callback.is_valid())) {
		Array arguments;
		arguments.resize(1);

		arguments[0] = get_direct_state();
		body_state_callback.callv(arguments);
	}
}

void Box3DBody3D::update_contacts() {
	if (!in_space() || queried_contacts) {
		return;
	}
	if (max_contact_count <= 0) {
		return;
	}
	get_contacts(max_contact_count);
	queried_contacts = true;
}

void Box3DBody3D::get_contacts(int p_max_count) {
	ERR_FAIL_COND(!in_space());

	contacts.clear();

	int capacity = b3Body_GetContactCapacity(body_id);
	if (capacity <= 0) {
		return;
	}

	if (p_max_count < 0) {
		p_max_count = capacity * B3_MAX_MANIFOLDS * B3_MAX_MANIFOLD_POINTS;
	}

	LocalVector<b3ContactData> data;
	data.resize(capacity);
	int contact_count = b3Body_GetContactData(body_id, data.ptr(), capacity);

	for (int i = 0; i < contact_count; i++) {
		const b3ContactData &box3d_contact = data[i];

		Box3DShapeInstance *shape_a = static_cast<Box3DShapeInstance *>(b3Shape_GetUserData(box3d_contact.shapeIdA));
		Box3DShapeInstance *shape_b = static_cast<Box3DShapeInstance *>(b3Shape_GetUserData(box3d_contact.shapeIdB));
		if (!shape_a || !shape_b) {
			continue;
		}

		bool owns_shape_a = shape_a->get_collision_object() == this;
		Box3DShapeInstance *local_shape = owns_shape_a ? shape_a : shape_b;
		Box3DShapeInstance *other_shape = owns_shape_a ? shape_b : shape_a;
		Box3DBody3D *other_body = other_shape->get_collision_object()->as_body();
		if (!other_body) {
			continue;
		}

		b3Pos center_a = b3Body_GetWorldCenter(b3Shape_GetBody(box3d_contact.shapeIdA));
		b3Pos center_b = b3Body_GetWorldCenter(b3Shape_GetBody(box3d_contact.shapeIdB));

		for (int m = 0; m < box3d_contact.manifoldCount; m++) {
			const b3Manifold &manifold = box3d_contact.manifolds[m];
			// Manifold normal points from shape A to shape B. Godot expects local normal pointing from collider to self.
			Vector3 world_normal = to_godot_normalized(manifold.normal);
			if (owns_shape_a) {
				world_normal = -world_normal;
			}
			Vector3 friction_impulse = to_godot(manifold.frictionImpulse);
			float inv_pts = manifold.pointCount > 0 ? (1.0f / (float)manifold.pointCount) : 1.0f;

			for (int p = 0; p < manifold.pointCount; p++) {
				const b3ManifoldPoint &pt = manifold.points[p];
				float depth = -to_godot(pt.separation);

				if (contact_ignore_speculative && pt.totalNormalImpulse <= 0.0f) {
					continue;
				}
				if (depth < contact_depth_threshold) {
					continue;
				}

				Vector3 world_pos_a = to_godot_pos(b3OffsetPos(center_a, pt.anchorA));
				Vector3 world_pos_b = to_godot_pos(b3OffsetPos(center_b, pt.anchorB));

				Vector3 local_world_pos = owns_shape_a ? world_pos_a : world_pos_b;
				Vector3 other_world_pos = owns_shape_a ? world_pos_b : world_pos_a;

				Contact contact;
				contact.body = other_body;
				contact.normal_impulse = to_godot(pt.normalImpulse);
				contact.local_position = local_world_pos - current_transform.origin;
				contact.local_normal = world_normal;
				contact.depth = depth;
				contact.local_shape = local_shape->get_index();
				contact.local_velocity = get_velocity_at_point(local_world_pos);
				contact.collider_position = other_world_pos - other_body->get_transform().origin;
				contact.collider_shape = other_shape->get_index();
				contact.collider_instance_id = other_body->get_instance_id();
				contact.collider = other_body->get_rid();
				contact.collider_velocity = other_body->get_velocity_at_point(other_world_pos);
				contact.impulse = (world_normal * pt.normalImpulse) + (friction_impulse * inv_pts);

				contacts.push_back(contact);
				if ((int)contacts.size() >= p_max_count) {
					return;
				}
			}
		}
	}
}

int32_t Box3DBody3D::get_contact_count() {
	ERR_FAIL_COND_V(!in_space(), 0);
	update_contacts();
	return (int32_t)contacts.size();
}

Vector3 Box3DBody3D::get_contact_local_position(int p_contact_idx) {
	ERR_FAIL_COND_V(!in_space(), Vector3());
	update_contacts();
	ERR_FAIL_INDEX_V(p_contact_idx, (int)contacts.size(), Vector3());
	return contacts[p_contact_idx].local_position;
}

Vector3 Box3DBody3D::get_contact_local_normal(int p_contact_idx) {
	ERR_FAIL_COND_V(!in_space(), Vector3());
	update_contacts();
	ERR_FAIL_INDEX_V(p_contact_idx, (int)contacts.size(), Vector3());
	return contacts[p_contact_idx].local_normal;
}

int Box3DBody3D::get_contact_local_shape(int p_contact_idx) {
	ERR_FAIL_COND_V(!in_space(), -1);
	update_contacts();
	ERR_FAIL_INDEX_V(p_contact_idx, (int)contacts.size(), -1);
	return contacts[p_contact_idx].local_shape;
}

Vector3 Box3DBody3D::get_contact_local_velocity_at_position(int p_contact_idx) {
	ERR_FAIL_COND_V(!in_space(), Vector3());
	update_contacts();
	ERR_FAIL_INDEX_V(p_contact_idx, (int)contacts.size(), Vector3());
	return contacts[p_contact_idx].local_velocity;
}

RID Box3DBody3D::get_contact_collider(int p_contact_idx) {
	ERR_FAIL_COND_V(!in_space(), RID());
	update_contacts();
	ERR_FAIL_INDEX_V(p_contact_idx, (int)contacts.size(), RID());
	return contacts[p_contact_idx].collider;
}

Vector3 Box3DBody3D::get_contact_collider_position(int p_contact_idx) {
	ERR_FAIL_COND_V(!in_space(), Vector3());
	update_contacts();
	ERR_FAIL_INDEX_V(p_contact_idx, (int)contacts.size(), Vector3());
	return contacts[p_contact_idx].collider_position;
}

uint64_t Box3DBody3D::get_contact_collider_id(int p_contact_idx) {
	ERR_FAIL_COND_V(!in_space(), 0);
	update_contacts();
	ERR_FAIL_INDEX_V(p_contact_idx, (int)contacts.size(), 0);
	return contacts[p_contact_idx].collider_instance_id;
}

Object *Box3DBody3D::get_contact_collider_object(int p_contact_idx) {
	uint64_t id = get_contact_collider_id(p_contact_idx);
	if (id == 0) {
		return nullptr;
	}
	return Box3DDirectSpaceState3D::get_collider(id);
}

int Box3DBody3D::get_contact_collider_shape(int p_contact_idx) {
	ERR_FAIL_COND_V(!in_space(), -1);
	update_contacts();
	ERR_FAIL_INDEX_V(p_contact_idx, (int)contacts.size(), -1);
	return contacts[p_contact_idx].collider_shape;
}

Vector3 Box3DBody3D::get_contact_impulse(int p_contact_idx) {
	ERR_FAIL_COND_V(!in_space(), Vector3());
	update_contacts();
	ERR_FAIL_INDEX_V(p_contact_idx, (int)contacts.size(), Vector3());
	return contacts[p_contact_idx].impulse;
}

Vector3 Box3DBody3D::get_contact_collider_velocity_at_position(int p_contact_idx) {
	ERR_FAIL_COND_V(!in_space(), Vector3());
	update_contacts();
	ERR_FAIL_INDEX_V(p_contact_idx, (int)contacts.size(), Vector3());
	return contacts[p_contact_idx].collider_velocity;
}

void Box3DBody3D::add_collision_exception(RID p_rid) {
	if (p_rid == get_rid()) {
		return;
	}

	exceptions.insert(p_rid);
	if (space) {
		space->add_body_with_exceptions(this);
		space->mark_exceptions_dirty();
	}
}

void Box3DBody3D::remove_collision_exception(RID p_rid) {
	exceptions.erase(p_rid);
	if (space) {
		space->mark_exceptions_dirty();
	}
}

void Box3DBody3D::destroy_exception_joints() {
	for (b3JointId joint_id : exception_joints) {
		if (b3Joint_IsValid(joint_id)) {
			b3DestroyJoint(joint_id, false);
		}
	}
	exception_joints.clear();
}

void Box3DBody3D::rebuild_exception_joints(const Box3DPhysicsServer3D *p_server) {
	destroy_exception_joints();

	if (!in_space()) {
		return;
	}

	for (RID other_rid : exceptions) {
		Box3DBody3D *other = p_server->get_body(other_rid);
		if (!other || other->get_space() != space) {
			continue;
		}

		b3FilterJointDef joint_def = b3DefaultFilterJointDef();
		joint_def.base.bodyIdA = body_id;
		joint_def.base.bodyIdB = other->get_body_id();
		exception_joints.push_back(b3CreateFilterJoint(space->get_world_id(), &joint_def));
	}
}

TypedArray<RID> Box3DBody3D::get_collision_exceptions() const {
	TypedArray<RID> result;
	result.resize(exceptions.size());

	int index = 0;
	for (RID ex_rid : exceptions) {
		result[index++] = ex_rid;
	}
	return result;
}

void Box3DBody3D::update_mass() {
	if (!in_space()) {
		return;
	}

	if (!is_dynamic()) {
		mass_data = {};
		cached_inertia_diagonal = Vector3();
		cached_principal_axes = Basis();
		return;
	}

	b3Body_ApplyMassFromShapes(body_id);
	mass_data = b3Body_GetMassData(body_id);

	// Rescale Box3D's density-computed inertia tensor to match Godot's explicit mass.
	if (mass > 0.0f && mass_data.mass > 0.0f) {
		float scale = mass / mass_data.mass;
		mass_data.inertia = b3MulSM(scale, mass_data.inertia);
	}

	mass_data.mass = mass;

	if (override_inertia) {
		mass_data.inertia = b3Matrix3{
			{ (float)inertia.x, 0.0f, 0.0f },
			{ 0.0f, (float)inertia.y, 0.0f },
			{ 0.0f, 0.0f, (float)inertia.z },
		};
	}

	if (override_center_of_mass) {
		mass_data.center = to_box3d(center_of_mass);
	}

	b3Body_SetMassData(body_id, mass_data);
	box3d_diagonalize_inertia(mass_data.inertia, cached_principal_axes, cached_inertia_diagonal);
}

Box3DDirectBodyState3D *Box3DBody3D::get_direct_state() {
	if (!direct_state) {
		direct_state = memnew(Box3DDirectBodyState3D(this));
	}
	return direct_state;
}

void Box3DBody3D::set_state_sync_callback(const Callable &p_callable) {
	body_state_callback = p_callable;
	Object *object = p_callable.get_object();

	RigidBody3D *rigidbody = Object::cast_to<RigidBody3D>(object);
	body_state_callback_is_valid = rigidbody && rigidbody->get_rid() == get_rid() && p_callable.is_custom();

	AnimatableBody3D *animatable_body = Object::cast_to<AnimatableBody3D>(object);
	is_animatable_body = animatable_body && animatable_body->get_rid() == get_rid();
}

void Box3DBody3D::set_force_integration_callback(const Callable &p_callable, const Variant &p_user_data) {
	force_integration_callback = p_callable;
	force_integration_user_data = p_user_data;
	update_force_integration_list();
}

void Box3DBody3D::set_linear_damp_mode(PhysicsServer3D::BodyDampMode p_mode) {
	linear_damp_mode = p_mode;
	update_linear_damping();
}

void Box3DBody3D::set_angular_damp_mode(PhysicsServer3D::BodyDampMode p_mode) {
	angular_damp_mode = p_mode;
	update_angular_damping();
}

void Box3DBody3D::add_constant_force(const Vector3 &p_force, const Vector3 &p_position) {
	constant_force += p_force;
	constant_torque += (p_position - get_center_of_mass()).cross(p_force);
	update_constant_forces_list();
}

void Box3DBody3D::add_constant_central_force(const Vector3 &p_force) {
	constant_force += p_force;
	update_constant_forces_list();
}

void Box3DBody3D::add_constant_torque(const Vector3 &p_torque) {
	constant_torque += p_torque;
	update_constant_forces_list();
}

void Box3DBody3D::set_constant_force(const Vector3 &p_force) {
	constant_force = p_force;
	update_constant_forces_list();
}

void Box3DBody3D::set_constant_torque(const Vector3 &p_torque) {
	constant_torque = p_torque;
	update_constant_forces_list();
}

void Box3DBody3D::update_constant_forces_list() {
	if (!in_space()) {
		return;
	}

	ERR_FAIL_NULL(space);

	if (has_constant_forces() || !static_angular_velocity.is_zero_approx()) {
		if (!in_constant_forces_list) {
			space->add_constant_force_body(this);
			in_constant_forces_list = true;
		}
	} else {
		if (in_constant_forces_list) {
			space->remove_constant_force_body(this);
			in_constant_forces_list = false;
		}
	}
}

void Box3DBody3D::apply_constant_forces() {
	ERR_FAIL_COND(!in_space());

	if (!omit_force_integration) {
		if (!constant_torque.is_zero_approx()) {
			apply_torque(constant_torque);
		}
		if (!constant_force.is_zero_approx()) {
			apply_central_force(constant_force);
		}
	}

	// Static constant angular velocity transfer (constant linear velocity is already handled natively by b3SurfaceMaterial::tangentVelocity).
	if (is_static() && !static_angular_velocity.is_zero_approx()) {
		get_contacts();
		for (const Contact &contact : contacts) {
			Box3DBody3D *other = contact.body;
			if (!other || !other->is_dynamic()) {
				continue;
			}

			Vector3 contact_world = current_transform.origin + contact.local_position;
			Vector3 r_a = contact.local_position;
			Vector3 surface_vel = static_angular_velocity.cross(r_a);
			Vector3 other_vel = other->get_velocity_at_point(contact_world);

			Vector3 normal = contact.local_normal;
			Vector3 delta_v = surface_vel - other_vel;
			// Project onto tangent plane of contact.
			delta_v -= normal * delta_v.dot(normal);

			float inv_mass = other->get_inverse_mass();
			if (inv_mass > 0.0f && !delta_v.is_zero_approx()) {
				other->apply_impulse_global_point(delta_v * (0.25f / inv_mass), contact_world);
			}
		}
	}
}

void Box3DBody3D::update_force_integration_list() {
	if (!in_space()) {
		return;
	}

	ERR_FAIL_NULL(space);

	if (force_integration_callback.is_valid()) {
		if (!in_force_integration_list) {
			space->add_force_integration_body(this);
			in_force_integration_list = true;
		}
	} else {
		if (in_force_integration_list) {
			space->remove_force_integration_body(this);
			in_force_integration_list = false;
		}
	}
}

void Box3DBody3D::call_force_integration_callback() {
	if (!in_space() || !force_integration_callback.is_valid()) {
		return;
	}

	if (force_integration_user_data.get_type() != Variant::NIL) {
		Array arguments;
		arguments.resize(2);
		arguments[0] = get_direct_state();
		arguments[1] = force_integration_user_data;
		force_integration_callback.callv(arguments);
	} else {
		Array arguments;
		arguments.resize(1);
		arguments[0] = get_direct_state();
		force_integration_callback.callv(arguments);
	}
}

void Box3DBody3D::shapes_changed() {
	update_mass();
}

void Box3DBody3D::on_added_to_space() {
	space->add_body(this);

	body_def.isAwake = true;

	if (!initial_linear_velocity.is_zero_approx()) {
		b3Body_SetLinearVelocity(body_id, to_box3d(initial_linear_velocity));
		initial_linear_velocity = Vector3();
	}

	if (!initial_angular_velocity.is_zero_approx()) {
		b3Body_SetAngularVelocity(body_id, to_box3d(initial_angular_velocity));
		initial_angular_velocity = Vector3();
	}

	if (omit_force_integration) {
		b3Body_SetGravityScale(body_id, 0.0f);
	}

	update_constant_forces_list();
	update_force_integration_list();
	update_linear_damping();
	update_angular_damping();
	rebuild_axis_lock_joint();

	if (has_collision_exceptions()) {
		space->add_body_with_exceptions(this);
	}
	space->mark_exceptions_dirty();
}

void Box3DBody3D::on_remove_from_space() {
	space->remove_body(this);
	space->remove_axis_locked_body(this);
	axis_lock_joint = b3_nullJointId;

	if (in_constant_forces_list) {
		space->remove_constant_force_body(this);
		in_constant_forces_list = false;
	}

	if (in_force_integration_list) {
		space->remove_force_integration_body(this);
		in_force_integration_list = false;
	}

	// Body is already destroyed, so attached Box3D filter joints were destroyed with it.
	exception_joints.clear();
	space->mark_exceptions_dirty();
	space->remove_body_with_exceptions(this);
}

uint64_t Box3DBody3D::modify_mask_bits(uint32_t p_mask) {
	return box3d_godot_body_mask(p_mask);
}

uint64_t Box3DBody3D::modify_layer_bits(uint32_t p_layer) {
	return box3d_godot_body_category(p_layer);
}

void Box3DBody3D::apply_area_overrides() {
	if (!in_space()) {
		return;
	}

	if (!omit_force_integration) {
		if (area_overrides.skip_world_gravity) {
			b3Body_SetGravityScale(body_id, 0.0f);
		} else {
			b3Body_SetGravityScale(body_id, body_def.gravityScale);
		}

		if (!area_overrides.total_gravity.is_zero_approx()) {
			b3Body_ApplyForceToCenter(body_id, to_box3d(mass_data.mass * body_def.gravityScale * area_overrides.total_gravity), false);
		}

		if (linear_damp_mode == PhysicsServer3D::BODY_DAMP_MODE_COMBINE && area_overrides.total_linear_damp != body_def.linearDamping) {
			b3Body_SetLinearDamping(body_id, area_overrides.total_linear_damp);
		} else {
			b3Body_SetLinearDamping(body_id, body_def.linearDamping);
		}

		if (angular_damp_mode == PhysicsServer3D::BODY_DAMP_MODE_COMBINE && area_overrides.total_angular_damp != body_def.angularDamping) {
			b3Body_SetAngularDamping(body_id, area_overrides.total_angular_damp);
		} else {
			b3Body_SetAngularDamping(body_id, body_def.angularDamping);
		}
	}

	area_overrides = AreaOverrideAccumulator();
	area_overrides.total_linear_damp = body_def.linearDamping;
	area_overrides.total_angular_damp = body_def.angularDamping;
}
