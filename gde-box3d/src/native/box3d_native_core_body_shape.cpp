#include "box3d_native_core.h"

#include "../box3d_wind.h"

#include <algorithm>
#include <cmath>
#include <cstring>

namespace b3n {

namespace {

static b3ShapeProxy make_clamped_proxy(const std::vector<b3Vec3> &points, float radius) {
	int count = static_cast<int>(points.size());
	if (count > B3_MAX_SHAPE_CAST_POINTS) count = B3_MAX_SHAPE_CAST_POINTS;
	b3ShapeProxy proxy = {};
	proxy.points = count > 0 ? points.data() : nullptr;
	proxy.count = count;
	proxy.radius = radius < 0.0f ? 0.0f : radius;
	return proxy;
}

static OwnedContactData copy_contact_data(const b3ContactData &src) {
	OwnedContactData out;
	out.contact_id = pack_contact_id(src.contactId);
	out.shape_id_a = pack_shape_id(src.shapeIdA);
	out.shape_id_b = pack_shape_id(src.shapeIdB);
	if (src.manifolds && src.manifoldCount > 0) {
		out.manifolds.assign(src.manifolds, src.manifolds + src.manifoldCount);
	}
	return out;
}

static OwnedLocalManifold copy_local_manifold(const b3LocalManifold &src) {
	OwnedLocalManifold out;
	out.normal = src.normal;
	out.triangle_normal = src.triangleNormal;
	out.triangle_index = src.triangleIndex;
	out.feature = src.feature;
	if (src.points && src.pointCount > 0) {
		out.points.assign(src.points, src.points + src.pointCount);
	}
	return out;
}

struct OverlapCollectCtx {
	std::vector<int64_t> *ids = nullptr;
	int max_results = 64;
};

static bool overlap_collect_cb(b3ShapeId shape_id, void *context) {
	auto *ctx = static_cast<OverlapCollectCtx *>(context);
	ctx->ids->push_back(pack_shape_id(shape_id));
	return static_cast<int>(ctx->ids->size()) < ctx->max_results;
}

struct CastCollectCtx {
	std::vector<WorldCastHit> *hits = nullptr;
	int max_results = 64;
	bool closest_only = false;
};

static float cast_collect_cb(b3ShapeId shape_id, b3Pos point, b3Vec3 normal, float fraction, uint64_t user_material_id, int triangle_index, int child_index, void *context) {
	auto *ctx = static_cast<CastCollectCtx *>(context);
	WorldCastHit hit{ pack_shape_id(shape_id), point, normal, fraction, user_material_id, triangle_index, child_index };
	if (ctx->closest_only) {
		ctx->hits->clear();
		ctx->hits->push_back(hit);
		return fraction;
	}
	ctx->hits->push_back(hit);
	return static_cast<int>(ctx->hits->size()) >= ctx->max_results ? 0.0f : 1.0f;
}

struct MoverFilterCtx {
	const std::vector<int64_t> *excluded = nullptr;
};

static bool mover_filter_cb(b3ShapeId shape_id, void *context) {
	auto *ctx = static_cast<MoverFilterCtx *>(context);
	if (!ctx || !ctx->excluded || ctx->excluded->empty()) return true;
	int64_t packed = pack_shape_id(shape_id);
	for (int64_t ex : *ctx->excluded) {
		if (ex == packed) return false;
	}
	return true;
}

struct MoverPlaneCollectCtx {
	std::vector<WorldMoverPlane> *planes = nullptr;
	int max_planes = 32;
};

static bool mover_plane_cb(b3ShapeId shape_id, const b3PlaneResult *plane, int plane_count, void *context) {
	auto *ctx = static_cast<MoverPlaneCollectCtx *>(context);
	int64_t packed = pack_shape_id(shape_id);
	for (int i = 0; i < plane_count; ++i) {
		if (static_cast<int>(ctx->planes->size()) >= ctx->max_planes) return false;
		ctx->planes->push_back(WorldMoverPlane{ packed, plane[i] });
	}
	return static_cast<int>(ctx->planes->size()) < ctx->max_planes;
}

struct MeshTriCollectCtx {
	std::vector<QueryTriangle> *tris = nullptr;
	int max_triangles = 256;
};

static bool mesh_tri_cb(b3Vec3 a, b3Vec3 b, b3Vec3 c, int triangle_index, void *context) {
	auto *ctx = static_cast<MeshTriCollectCtx *>(context);
	if (static_cast<int>(ctx->tris->size()) >= ctx->max_triangles) {
		return false;
	}
	ctx->tris->push_back(QueryTriangle{ a, b, c, triangle_index });
	return static_cast<int>(ctx->tris->size()) < ctx->max_triangles;
}

struct CompoundQueryCtx {
	std::vector<int> *indices = nullptr;
	int max_results = 64;
};

static bool compound_query_cb(const b3CompoundData *, int child_index, void *context) {
	auto *ctx = static_cast<CompoundQueryCtx *>(context);
	ctx->indices->push_back(child_index);
	return static_cast<int>(ctx->indices->size()) < ctx->max_results;
}

} // namespace

// -----------------------------------------------------------------------------
// Body API
// -----------------------------------------------------------------------------

int64_t create_body(int64_t world_id, const b3BodyDef &def) {
	b3WorldId wid = unpack_world_id(world_id);
	if (!b3World_IsValid(wid)) return 0;
	b3BodyDef d = def;
	d.rotation = b3NormalizeQuat(d.rotation);
	return pack_body_id(b3CreateBody(wid, &d));
}

void destroy_body(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3DestroyBody(id);
}

bool body_is_valid(int64_t body_id) { return b3Body_IsValid(unpack_body_id(body_id)); }

b3BodyType body_get_type(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetType(id) : b3_staticBody;
}

void body_set_type(int64_t body_id, b3BodyType type) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id) && type >= b3_staticBody && type < b3_bodyTypeCount) b3Body_SetType(id, type);
}

void body_set_name(int64_t body_id, const std::string &name) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_SetName(id, name.c_str());
}

std::string body_get_name(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	if (!b3Body_IsValid(id)) return {};
	const char *n = b3Body_GetName(id);
	return n ? std::string(n) : std::string();
}

void body_set_user_data(int64_t body_id, int64_t user_data) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_SetUserData(id, reinterpret_cast<void *>(static_cast<uintptr_t>(user_data)));
}

int64_t body_get_user_data(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? static_cast<int64_t>(reinterpret_cast<uintptr_t>(b3Body_GetUserData(id))) : 0;
}

b3Pos body_get_position(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetPosition(id) : b3Pos_zero;
}

b3Quat body_get_rotation(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetRotation(id) : b3Quat_identity;
}

b3WorldTransform body_get_transform(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetTransform(id) : b3WorldTransform_identity;
}

void body_set_transform(int64_t body_id, b3Pos position, b3Quat rotation) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_SetTransform(id, position, b3NormalizeQuat(rotation));
}

b3Vec3 body_get_local_point(int64_t body_id, b3Pos world_point) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetLocalPoint(id, world_point) : b3Vec3_zero;
}

b3Pos body_get_world_point(int64_t body_id, b3Vec3 local_point) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetWorldPoint(id, local_point) : b3Pos_zero;
}

b3Vec3 body_get_local_vector(int64_t body_id, b3Vec3 world_vector) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetLocalVector(id, world_vector) : b3Vec3_zero;
}

b3Vec3 body_get_world_vector(int64_t body_id, b3Vec3 local_vector) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetWorldVector(id, local_vector) : b3Vec3_zero;
}

b3Vec3 body_get_linear_velocity(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetLinearVelocity(id) : b3Vec3_zero;
}

b3Vec3 body_get_angular_velocity(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetAngularVelocity(id) : b3Vec3_zero;
}

void body_set_linear_velocity(int64_t body_id, b3Vec3 linear_velocity) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_SetLinearVelocity(id, linear_velocity);
}

void body_set_angular_velocity(int64_t body_id, b3Vec3 angular_velocity) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_SetAngularVelocity(id, angular_velocity);
}

void body_set_target_transform(int64_t body_id, b3WorldTransform target, float time_step, bool wake) {
	b3BodyId id = unpack_body_id(body_id);
	if (!b3Body_IsValid(id) || time_step <= 0.0f) return;
	target.q = b3NormalizeQuat(target.q);
	b3Body_SetTargetTransform(id, target, time_step, wake);
}

b3Vec3 body_get_local_point_velocity(int64_t body_id, b3Vec3 local_point) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetLocalPointVelocity(id, local_point) : b3Vec3_zero;
}

b3Vec3 body_get_world_point_velocity(int64_t body_id, b3Pos world_point) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetWorldPointVelocity(id, world_point) : b3Vec3_zero;
}

void body_apply_force(int64_t body_id, b3Vec3 force, b3Pos point, bool wake) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_ApplyForce(id, force, point, wake);
}
void body_apply_force_to_center(int64_t body_id, b3Vec3 force, bool wake) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_ApplyForceToCenter(id, force, wake);
}
void body_apply_torque(int64_t body_id, b3Vec3 torque, bool wake) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_ApplyTorque(id, torque, wake);
}
void body_apply_linear_impulse(int64_t body_id, b3Vec3 impulse, b3Pos point, bool wake) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_ApplyLinearImpulse(id, impulse, point, wake);
}
void body_apply_linear_impulse_to_center(int64_t body_id, b3Vec3 impulse, bool wake) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_ApplyLinearImpulseToCenter(id, impulse, wake);
}
void body_apply_angular_impulse(int64_t body_id, b3Vec3 impulse, bool wake) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_ApplyAngularImpulse(id, impulse, wake);
}

float body_get_mass(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetMass(id) : 0.0f;
}
b3Matrix3 body_get_local_rotational_inertia(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetLocalRotationalInertia(id) : b3Mat3_zero;
}
float body_get_inverse_mass(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetInverseMass(id) : 0.0f;
}
b3Matrix3 body_get_world_inverse_rotational_inertia(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetWorldInverseRotationalInertia(id) : b3Mat3_zero;
}
b3Vec3 body_get_local_center(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetLocalCenter(id) : b3Vec3_zero;
}
b3Pos body_get_world_center(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetWorldCenter(id) : b3Pos_zero;
}
void body_set_mass_data(int64_t body_id, const b3MassData &mass_data) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id) && mass_data.mass >= 0.0f) b3Body_SetMassData(id, mass_data);
}
b3MassData body_get_mass_data(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetMassData(id) : b3MassData{};
}
void body_apply_mass_from_shapes(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_ApplyMassFromShapes(id);
}

void body_set_linear_damping(int64_t body_id, float linear_damping) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id) && std::isfinite(linear_damping) && linear_damping >= 0.0f) b3Body_SetLinearDamping(id, linear_damping);
}
float body_get_linear_damping(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetLinearDamping(id) : 0.0f;
}
void body_set_angular_damping(int64_t body_id, float angular_damping) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id) && std::isfinite(angular_damping) && angular_damping >= 0.0f) b3Body_SetAngularDamping(id, angular_damping);
}
float body_get_angular_damping(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetAngularDamping(id) : 0.0f;
}
void body_set_gravity_scale(int64_t body_id, float gravity_scale) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id) && std::isfinite(gravity_scale)) b3Body_SetGravityScale(id, gravity_scale);
}
float body_get_gravity_scale(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetGravityScale(id) : 0.0f;
}
bool body_is_awake(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_IsAwake(id) : false;
}
void body_set_awake(int64_t body_id, bool awake) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_SetAwake(id, awake);
}
void body_enable_sleep(int64_t body_id, bool enable_sleep) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_EnableSleep(id, enable_sleep);
}
bool body_is_sleep_enabled(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_IsSleepEnabled(id) : false;
}
void body_set_sleep_threshold(int64_t body_id, float sleep_threshold) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id) && std::isfinite(sleep_threshold) && sleep_threshold >= 0.0f) b3Body_SetSleepThreshold(id, sleep_threshold);
}
float body_get_sleep_threshold(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetSleepThreshold(id) : 0.0f;
}
void body_set_safety_factor(int64_t body_id, float safety_factor) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id) && std::isfinite(safety_factor) && safety_factor > 0.0f) b3Body_SetSafetyFactor(id, safety_factor);
}
float body_get_safety_factor(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetSafetyFactor(id) : 0.0f;
}
bool body_is_enabled(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_IsEnabled(id) : false;
}
void body_disable(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_Disable(id);
}
void body_enable(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_Enable(id);
}
void body_set_fixed_rotation(int64_t body_id, bool flag) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_SetFixedRotation(id, flag);
}
bool body_is_fixed_rotation(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_IsFixedRotation(id) : false;
}
void body_set_bullet(int64_t body_id, bool flag) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_SetBullet(id, flag);
}
bool body_is_bullet(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_IsBullet(id) : false;
}
void body_allow_fast_rotation(int64_t body_id, bool flag) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_AllowFastRotation(id, flag);
}
bool body_is_fast_rotation_allowed(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_IsFastRotationAllowed(id) : false;
}
void body_enable_contact_recycling(int64_t body_id, bool flag) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_EnableContactRecycling(id, flag);
}
bool body_is_contact_recycling_enabled(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_IsContactRecyclingEnabled(id) : false;
}
void body_enable_hit_events(int64_t body_id, bool flag) {
	b3BodyId id = unpack_body_id(body_id);
	if (b3Body_IsValid(id)) b3Body_EnableHitEvents(id, flag);
}
int64_t body_get_world(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? pack_world_id(b3Body_GetWorld(id)) : 0;
}
int body_get_shape_count(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetShapeCount(id) : 0;
}
std::vector<int64_t> body_get_shapes(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	if (!b3Body_IsValid(id)) return {};
	int count = b3Body_GetShapeCount(id);
	if (count <= 0) return {};
	std::vector<b3ShapeId> raw(static_cast<size_t>(count));
	int got = b3Body_GetShapes(id, raw.data(), count);
	std::vector<int64_t> out;
	out.reserve(static_cast<size_t>(got));
	for (int i = 0; i < got; ++i) out.push_back(pack_shape_id(raw[i]));
	return out;
}
int body_get_joint_count(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetJointCount(id) : 0;
}
std::vector<int64_t> body_get_joints(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	if (!b3Body_IsValid(id)) return {};
	int count = b3Body_GetJointCount(id);
	if (count <= 0) return {};
	std::vector<b3JointId> raw(static_cast<size_t>(count));
	int got = b3Body_GetJoints(id, raw.data(), count);
	std::vector<int64_t> out;
	out.reserve(static_cast<size_t>(got));
	for (int i = 0; i < got; ++i) out.push_back(pack_joint_id(raw[i]));
	return out;
}
int body_get_contact_capacity(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetContactCapacity(id) : 0;
}
std::vector<OwnedContactData> body_get_contact_data(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	if (!b3Body_IsValid(id)) return {};
	int cap = b3Body_GetContactCapacity(id);
	if (cap <= 0) return {};
	std::vector<b3ContactData> raw(static_cast<size_t>(cap));
	int got = b3Body_GetContactData(id, raw.data(), cap);
	std::vector<OwnedContactData> out;
	out.reserve(static_cast<size_t>(got));
	for (int i = 0; i < got; ++i) out.push_back(copy_contact_data(raw[i]));
	return out;
}
b3AABB body_compute_aabb(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_ComputeAABB(id) : b3AABB{ b3Vec3_zero, b3Vec3_zero };
}
float body_get_min_extent(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetMinExtent(id) : 0.0f;
}
b3Vec3 body_get_max_extent(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetMaxExtent(id) : b3Vec3_zero;
}
b3Vec3 body_get_max_extent_origin(int64_t body_id) {
	b3BodyId id = unpack_body_id(body_id);
	return b3Body_IsValid(id) ? b3Body_GetMaxExtentOrigin(id) : b3Vec3_zero;
}
ClosestPointResult body_get_closest_point(int64_t body_id, b3Vec3 target) {
	ClosestPointResult out;
	b3BodyId id = unpack_body_id(body_id);
	if (!b3Body_IsValid(id) || b3Body_GetShapeCount(id) == 0) return out;
	out.distance = b3Body_GetClosestPoint(id, &out.point, target);
	out.valid = true;
	return out;
}
b3BodyCastResult body_cast_ray(int64_t body_id, b3Pos origin, b3Vec3 translation, b3QueryFilter filter, float max_fraction, b3WorldTransform body_transform) {
	b3BodyId id = unpack_body_id(body_id);
	if (!b3Body_IsValid(id)) return b3BodyCastResult{};
	body_transform.q = b3NormalizeQuat(body_transform.q);
	return b3Body_CastRay(id, origin, translation, filter, max_fraction, body_transform);
}
b3BodyCastResult body_cast_shape(int64_t body_id, b3Pos origin, const std::vector<b3Vec3> &proxy_points, float proxy_radius, b3Vec3 translation, b3QueryFilter filter, float max_fraction, bool can_encroach, b3WorldTransform body_transform) {
	b3BodyId id = unpack_body_id(body_id);
	if (!b3Body_IsValid(id) || proxy_points.empty()) return b3BodyCastResult{};
	b3ShapeProxy proxy = make_clamped_proxy(proxy_points, proxy_radius);
	body_transform.q = b3NormalizeQuat(body_transform.q);
	return b3Body_CastShape(id, origin, &proxy, translation, filter, max_fraction, can_encroach, body_transform);
}
bool body_overlap_shape(int64_t body_id, b3Pos origin, const std::vector<b3Vec3> &proxy_points, float proxy_radius, b3QueryFilter filter, b3WorldTransform body_transform) {
	b3BodyId id = unpack_body_id(body_id);
	if (!b3Body_IsValid(id) || proxy_points.empty()) return false;
	b3ShapeProxy proxy = make_clamped_proxy(proxy_points, proxy_radius);
	body_transform.q = b3NormalizeQuat(body_transform.q);
	return b3Body_OverlapShape(id, origin, &proxy, filter, body_transform);
}
std::vector<b3BodyPlaneResult> body_collide_mover(int64_t body_id, int max_planes, b3Pos origin, b3Capsule mover, b3QueryFilter filter, b3WorldTransform body_transform) {
	b3BodyId id = unpack_body_id(body_id);
	if (!b3Body_IsValid(id) || max_planes <= 0 || mover.radius <= 0.0f) return {};
	std::vector<b3BodyPlaneResult> planes(static_cast<size_t>(max_planes));
	body_transform.q = b3NormalizeQuat(body_transform.q);
	int count = b3Body_CollideMover(id, planes.data(), max_planes, origin, &mover, filter, body_transform);
	planes.resize(static_cast<size_t>(std::max(0, count)));
	return planes;
}
b3BodyTOIResult body_time_of_impact_mover(int64_t body_id, b3Pos origin, b3Capsule mover, b3Vec3 mover_translation, b3QueryFilter filter, b3WorldTransform body_transform_1, b3WorldTransform body_transform_2) {
	b3BodyTOIResult miss = {};
	miss.fraction = 1.0f;
	b3BodyId id = unpack_body_id(body_id);
	if (!b3Body_IsValid(id) || mover.radius <= 0.0f) return miss;
	body_transform_1.q = b3NormalizeQuat(body_transform_1.q);
	body_transform_2.q = b3NormalizeQuat(body_transform_2.q);
	return b3Body_TimeOfImpactMover(id, origin, &mover, mover_translation, filter, body_transform_1, body_transform_2);
}

// -----------------------------------------------------------------------------
// Shape & Geometry API
// -----------------------------------------------------------------------------

int64_t create_sphere_shape(int64_t body_id, const b3ShapeDef &def, const b3Sphere &sphere) {
	b3BodyId bid = unpack_body_id(body_id);
	if (!b3Body_IsValid(bid) || sphere.radius <= 0.0f) return 0;
	return pack_shape_id(b3CreateSphereShape(bid, &def, &sphere));
}
int64_t create_capsule_shape(int64_t body_id, const b3ShapeDef &def, const b3Capsule &capsule) {
	b3BodyId bid = unpack_body_id(body_id);
	if (!b3Body_IsValid(bid) || capsule.radius <= 0.0f) return 0;
	return pack_shape_id(b3CreateCapsuleShape(bid, &def, &capsule));
}
int64_t create_hull_shape(int64_t body_id, const b3ShapeDef &def, int64_t hull_handle) {
	b3BodyId bid = unpack_body_id(body_id);
	const b3HullData *hull = resolve_hull(hull_handle);
	if (!b3Body_IsValid(bid) || !hull) return 0;
	return pack_shape_id(b3CreateHullShape(bid, &def, hull));
}
int64_t create_transformed_hull_shape(int64_t body_id, const b3ShapeDef &def, int64_t hull_handle, b3Transform transform, b3Vec3 scale) {
	b3BodyId bid = unpack_body_id(body_id);
	const b3HullData *hull = resolve_hull(hull_handle);
	if (!b3Body_IsValid(bid) || !hull) return 0;
	transform.q = b3NormalizeQuat(transform.q);
	return pack_shape_id(b3CreateTransformedHullShape(bid, &def, hull, transform, b3SafeScale(scale)));
}
int64_t create_mesh_shape(int64_t body_id, const b3ShapeDef &def, int64_t mesh_handle, b3Vec3 scale) {
	b3BodyId bid = unpack_body_id(body_id);
	const b3MeshData *mesh = resolve_mesh(mesh_handle);
	if (!b3Body_IsValid(bid) || !mesh) return 0;
	return pack_shape_id(b3CreateMeshShape(bid, &def, mesh, b3SafeScale(scale)));
}
int64_t create_height_field_shape(int64_t body_id, const b3ShapeDef &def, int64_t height_field_handle) {
	b3BodyId bid = unpack_body_id(body_id);
	const b3HeightFieldData *hf = resolve_height_field(height_field_handle);
	if (!b3Body_IsValid(bid) || !hf || b3Body_GetType(bid) != b3_staticBody) return 0;
	return pack_shape_id(b3CreateHeightFieldShape(bid, &def, hf));
}
int64_t create_baked_compound_shape(int64_t body_id, b3ShapeDef def, int64_t compound_handle) {
	b3BodyId bid = unpack_body_id(body_id);
	const b3CompoundData *compound = resolve_compound(compound_handle);
	if (!b3Body_IsValid(bid) || !compound || b3Body_GetType(bid) != b3_staticBody) return 0;
	return pack_shape_id(b3CreateBakedCompoundShape(bid, &def, compound));
}
void destroy_shape(int64_t shape_id, bool update_body_mass) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (b3Shape_IsValid(id)) b3DestroyShape(id, update_body_mass);
}

bool shape_is_valid(int64_t shape_id) { return b3Shape_IsValid(unpack_shape_id(shape_id)); }
b3ShapeType shape_get_type(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? b3Shape_GetType(id) : b3_shapeTypeCount;
}
int64_t shape_get_body(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? pack_body_id(b3Shape_GetBody(id)) : 0;
}
int64_t shape_get_world(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? pack_world_id(b3Shape_GetWorld(id)) : 0;
}
bool shape_is_sensor(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? b3Shape_IsSensor(id) : false;
}
void shape_set_name(int64_t shape_id, const std::string &name) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (b3Shape_IsValid(id)) b3Shape_SetName(id, name.c_str());
}
std::string shape_get_name(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (!b3Shape_IsValid(id)) return {};
	const char *n = b3Shape_GetName(id);
	return n ? std::string(n) : std::string();
}
void shape_set_user_data(int64_t shape_id, int64_t user_data) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (b3Shape_IsValid(id)) b3Shape_SetUserData(id, reinterpret_cast<void *>(static_cast<uintptr_t>(user_data)));
}
int64_t shape_get_user_data(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? static_cast<int64_t>(reinterpret_cast<uintptr_t>(b3Shape_GetUserData(id))) : 0;
}
void shape_set_density(int64_t shape_id, float density, bool update_body_mass) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (b3Shape_IsValid(id) && std::isfinite(density) && density >= 0.0f) b3Shape_SetDensity(id, density, update_body_mass);
}
float shape_get_density(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? b3Shape_GetDensity(id) : 0.0f;
}
void shape_set_friction(int64_t shape_id, float friction) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (b3Shape_IsValid(id) && std::isfinite(friction) && friction >= 0.0f) b3Shape_SetFriction(id, friction);
}
float shape_get_friction(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? b3Shape_GetFriction(id) : 0.0f;
}
void shape_set_restitution(int64_t shape_id, float restitution) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (b3Shape_IsValid(id) && std::isfinite(restitution) && restitution >= 0.0f) b3Shape_SetRestitution(id, restitution);
}
float shape_get_restitution(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? b3Shape_GetRestitution(id) : 0.0f;
}
void shape_set_surface_material(int64_t shape_id, const b3SurfaceMaterial &material) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (!b3Shape_IsValid(id)) return;
	b3SurfaceMaterial m = material;
	m.padding = 0;
	b3Shape_SetSurfaceMaterial(id, m);
}
b3SurfaceMaterial shape_get_surface_material(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? b3Shape_GetSurfaceMaterial(id) : b3DefaultSurfaceMaterial();
}
int shape_get_mesh_material_count(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? b3Shape_GetMeshMaterialCount(id) : 0;
}
void shape_set_mesh_material(int64_t shape_id, const b3SurfaceMaterial &material, int index) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (!b3Shape_IsValid(id) || b3Shape_GetType(id) == b3_compoundShape) return;
	if (index < 0 || index >= b3Shape_GetMeshMaterialCount(id)) return;
	b3SurfaceMaterial m = material;
	m.padding = 0;
	b3Shape_SetMeshMaterial(id, m, index);
}
b3SurfaceMaterial shape_get_mesh_surface_material(int64_t shape_id, int index) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (!b3Shape_IsValid(id) || index < 0 || index >= b3Shape_GetMeshMaterialCount(id)) return b3DefaultSurfaceMaterial();
	return b3Shape_GetMeshSurfaceMaterial(id, index);
}
b3Filter shape_get_filter(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? b3Shape_GetFilter(id) : b3DefaultFilter();
}
void shape_set_filter(int64_t shape_id, const b3Filter &filter, bool invoke_contacts) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (b3Shape_IsValid(id)) b3Shape_SetFilter(id, filter, invoke_contacts);
}
void shape_enable_sensor_events(int64_t shape_id, bool flag) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (b3Shape_IsValid(id)) b3Shape_EnableSensorEvents(id, flag);
}
bool shape_are_sensor_events_enabled(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? b3Shape_AreSensorEventsEnabled(id) : false;
}
void shape_enable_contact_events(int64_t shape_id, bool flag) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (b3Shape_IsValid(id)) b3Shape_EnableContactEvents(id, flag);
}
bool shape_are_contact_events_enabled(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? b3Shape_AreContactEventsEnabled(id) : false;
}
void shape_enable_pre_solve_events(int64_t shape_id, bool flag) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (b3Shape_IsValid(id)) b3Shape_EnablePreSolveEvents(id, flag);
}
bool shape_are_pre_solve_events_enabled(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? b3Shape_ArePreSolveEventsEnabled(id) : false;
}
void shape_enable_hit_events(int64_t shape_id, bool flag) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (b3Shape_IsValid(id)) b3Shape_EnableHitEvents(id, flag);
}
bool shape_are_hit_events_enabled(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? b3Shape_AreHitEventsEnabled(id) : false;
}
b3WorldCastOutput shape_ray_cast(int64_t shape_id, b3Pos origin, b3Vec3 translation) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? b3Shape_RayCast(id, origin, translation) : b3WorldCastOutput{};
}
b3Sphere shape_get_sphere(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return (b3Shape_IsValid(id) && b3Shape_GetType(id) == b3_sphereShape) ? b3Shape_GetSphere(id) : b3Sphere{ b3Vec3_zero, 0.0f };
}
b3Capsule shape_get_capsule(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return (b3Shape_IsValid(id) && b3Shape_GetType(id) == b3_capsuleShape) ? b3Shape_GetCapsule(id) : b3Capsule{ b3Vec3_zero, b3Vec3_zero, 0.0f };
}
int64_t shape_get_hull(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (!b3Shape_IsValid(id) || b3Shape_GetType(id) != b3_hullShape) return 0;
	return register_hull_borrowed(b3Shape_GetHull(id));
}
ShapeMeshInfo shape_get_mesh(int64_t shape_id) {
	ShapeMeshInfo out;
	b3ShapeId id = unpack_shape_id(shape_id);
	if (!b3Shape_IsValid(id) || b3Shape_GetType(id) != b3_meshShape) return out;
	b3Mesh m = b3Shape_GetMesh(id);
	out.mesh_handle = register_mesh_borrowed(m.data);
	out.scale = m.scale;
	out.valid = m.data != nullptr;
	return out;
}
int64_t shape_get_height_field(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (!b3Shape_IsValid(id) || b3Shape_GetType(id) != b3_heightShape) return 0;
	return register_height_field_borrowed(b3Shape_GetHeightField(id));
}
int64_t shape_get_compound(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (!b3Shape_IsValid(id) || b3Shape_GetType(id) != b3_compoundShape) return 0;
	return register_compound_borrowed(b3Shape_GetCompound(id));
}
void shape_set_sphere(int64_t shape_id, const b3Sphere &sphere) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (b3Shape_IsValid(id) && sphere.radius > 0.0f) b3Shape_SetSphere(id, &sphere);
}
void shape_set_capsule(int64_t shape_id, const b3Capsule &capsule) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (b3Shape_IsValid(id) && capsule.radius > 0.0f) b3Shape_SetCapsule(id, &capsule);
}
void shape_set_hull(int64_t shape_id, int64_t hull_handle) {
	b3ShapeId id = unpack_shape_id(shape_id);
	const b3HullData *hull = resolve_hull(hull_handle);
	if (b3Shape_IsValid(id) && hull) b3Shape_SetHull(id, hull);
}
void shape_set_mesh(int64_t shape_id, int64_t mesh_handle, b3Vec3 scale) {
	b3ShapeId id = unpack_shape_id(shape_id);
	const b3MeshData *mesh = resolve_mesh(mesh_handle);
	if (b3Shape_IsValid(id) && mesh) b3Shape_SetMesh(id, mesh, b3SafeScale(scale));
}
int shape_get_contact_capacity(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? b3Shape_GetContactCapacity(id) : 0;
}
std::vector<OwnedContactData> shape_get_contact_data(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (!b3Shape_IsValid(id)) return {};
	int cap = b3Shape_GetContactCapacity(id);
	if (cap <= 0) return {};
	std::vector<b3ContactData> raw(static_cast<size_t>(cap));
	int got = b3Shape_GetContactData(id, raw.data(), cap);
	std::vector<OwnedContactData> out;
	out.reserve(static_cast<size_t>(got));
	for (int i = 0; i < got; ++i) out.push_back(copy_contact_data(raw[i]));
	return out;
}
int shape_get_sensor_capacity(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? b3Shape_GetSensorCapacity(id) : 0;
}
std::vector<int64_t> shape_get_sensor_data(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (!b3Shape_IsValid(id)) return {};
	int cap = b3Shape_GetSensorCapacity(id);
	if (cap <= 0) return {};
	std::vector<b3ShapeId> raw(static_cast<size_t>(cap));
	int got = b3Shape_GetSensorData(id, raw.data(), cap);
	std::vector<int64_t> out;
	out.reserve(static_cast<size_t>(got));
	for (int i = 0; i < got; ++i) out.push_back(pack_shape_id(raw[i]));
	return out;
}
b3AABB shape_get_aabb(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? b3Shape_GetAABB(id) : b3AABB{ b3Vec3_zero, b3Vec3_zero };
}
b3MassData shape_compute_mass_data(int64_t shape_id) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? b3Shape_ComputeMassData(id) : b3MassData{};
}
b3Vec3 shape_get_closest_point(int64_t shape_id, b3Vec3 target) {
	b3ShapeId id = unpack_shape_id(shape_id);
	return b3Shape_IsValid(id) ? b3Shape_GetClosestPoint(id, target) : b3Vec3_zero;
}
void shape_apply_wind(int64_t shape_id, b3Vec3 wind, float drag, float lift, float max_speed, bool wake) {
	b3ShapeId id = unpack_shape_id(shape_id);
	if (b3Shape_IsValid(id)) box3d_apply_wind(id, wind, drag, lift, max_speed, wake);
}

// Hull builders & inspectors
int64_t create_cylinder_hull(float height, float radius, float y_offset, int sides) {
	if (height <= 0.0f || radius <= 0.0f) return 0;
	return register_hull_owned(b3CreateCylinder(height, radius, y_offset, std::clamp(sides, 3, 32)));
}
int64_t create_cone_hull(float height, float radius1, float radius2, int slices) {
	if (height <= 0.0f || radius1 <= 0.0f || radius2 <= 0.0f) return 0;
	return register_hull_owned(b3CreateCone(height, radius1, radius2, std::clamp(slices, 4, 32)));
}
int64_t create_rock_hull(float radius) { return radius > 0.0f ? register_hull_owned(b3CreateRock(radius)) : 0; }
int64_t create_complex_hull(float radius) { return radius > 0.0f ? register_hull_owned(b3CreateComplexHull(radius)) : 0; }
int64_t create_hull(const std::vector<b3Vec3> &points, int max_vertex_count) {
	if (points.size() < 4) return 0;
	return register_hull_owned(b3CreateHull(points.data(), static_cast<int>(points.size()), max_vertex_count));
}
int64_t clone_hull(int64_t hull_handle) {
	const b3HullData *src = resolve_hull(hull_handle);
	return src ? register_hull_owned(b3CloneHull(src)) : 0;
}
int64_t clone_and_transform_hull(int64_t hull_handle, b3Transform transform, b3Vec3 scale) {
	const b3HullData *src = resolve_hull(hull_handle);
	if (!src) return 0;
	transform.q = b3NormalizeQuat(transform.q);
	return register_hull_owned(b3CloneAndTransformHull(src, transform, b3SafeScale(scale)));
}
int64_t make_cube_hull(float half_width) { return half_width > 0.0f ? register_box_hull_owned(b3MakeCubeHull(half_width)) : 0; }
int64_t make_box_hull(float hx, float hy, float hz) {
	return (hx > 0.0f && hy > 0.0f && hz > 0.0f) ? register_box_hull_owned(b3MakeBoxHull(hx, hy, hz)) : 0;
}
int64_t make_offset_box_hull(float hx, float hy, float hz, b3Vec3 offset) {
	return (hx > 0.0f && hy > 0.0f && hz > 0.0f) ? register_box_hull_owned(b3MakeOffsetBoxHull(hx, hy, hz, offset)) : 0;
}
int64_t make_transformed_box_hull(float hx, float hy, float hz, b3Transform transform) {
	if (hx <= 0.0f || hy <= 0.0f || hz <= 0.0f) return 0;
	transform.q = b3NormalizeQuat(transform.q);
	return register_box_hull_owned(b3MakeTransformedBoxHull(hx, hy, hz, transform));
}
int64_t make_scaled_box_hull(b3Vec3 half_widths, b3Transform transform, b3Vec3 post_scale) {
	if (half_widths.x <= 0.0f || half_widths.y <= 0.0f || half_widths.z <= 0.0f) return 0;
	transform.q = b3NormalizeQuat(transform.q);
	return register_box_hull_owned(b3MakeScaledBoxHull(half_widths, transform, b3SafeScale(post_scale)));
}
HullInfo get_hull_info(int64_t hull_handle) {
	HullInfo info;
	const b3HullData *hull = resolve_hull(hull_handle);
	if (!hull) return info;
	info.valid = true;
	info.aabb = hull->aabb;
	info.surface_area = hull->surfaceArea;
	info.volume = hull->volume;
	info.inner_radius = hull->innerRadius;
	info.center = hull->center;
	info.central_inertia = hull->centralInertia;
	info.vertex_count = hull->vertexCount;
	info.edge_count = hull->edgeCount;
	info.face_count = hull->faceCount;
	info.byte_count = hull->byteCount;
	const b3Vec3 *pts = b3GetHullPoints(hull);
	if (pts && hull->vertexCount > 0) info.points.assign(pts, pts + hull->vertexCount);
	const b3Plane *planes = b3GetHullPlanes(hull);
	if (planes && hull->faceCount > 0) info.planes.assign(planes, planes + hull->faceCount);
	return info;
}

// Mesh builders & inspectors
int64_t create_grid_mesh(int x_count, int z_count, float cell_width, int material_count, bool identify_edges) {
	if (x_count <= 0 || z_count <= 0 || cell_width <= 0.0f) return 0;
	return register_mesh_owned(b3CreateGridMesh(x_count, z_count, cell_width, std::clamp(material_count, 0, 255), identify_edges));
}
int64_t create_wave_mesh(int x_count, int z_count, float cell_width, float amplitude, float row_frequency, float column_frequency) {
	if (x_count <= 0 || z_count <= 0 || cell_width <= 0.0f) return 0;
	return register_mesh_owned(b3CreateWaveMesh(x_count, z_count, cell_width, amplitude, row_frequency, column_frequency));
}
int64_t create_torus_mesh(int radial_resolution, int tubular_resolution, float radius, float thickness) {
	if (radial_resolution < 3 || tubular_resolution < 3 || radius <= 0.0f || thickness <= 0.0f) return 0;
	return register_mesh_owned(b3CreateTorusMesh(radial_resolution, tubular_resolution, radius, thickness));
}
int64_t create_box_mesh(b3Vec3 center, b3Vec3 extent, bool identify_edges) {
	if (extent.x <= 0.0f || extent.y <= 0.0f || extent.z <= 0.0f) return 0;
	return register_mesh_owned(b3CreateBoxMesh(center, extent, identify_edges));
}
int64_t create_hollow_box_mesh(b3Vec3 center, b3Vec3 extent) {
	if (extent.x <= 0.0f || extent.y <= 0.0f || extent.z <= 0.0f) return 0;
	return register_mesh_owned(b3CreateHollowBoxMesh(center, extent));
}
int64_t create_platform_mesh(b3Vec3 center, float height, float top_width, float bottom_width) {
	if (height <= 0.0f || top_width <= 0.0f || bottom_width <= 0.0f) return 0;
	return register_mesh_owned(b3CreatePlatformMesh(center, height, top_width, bottom_width));
}
int64_t create_mesh(const std::vector<b3Vec3> &vertices, const std::vector<int32_t> &indices, const std::vector<uint8_t> &material_indices, float weld_tolerance, bool weld_vertices, bool use_median_split, bool identify_edges, bool clockwise_winding, std::vector<int> *out_degenerates) {
	if (vertices.size() < 3 || indices.size() < 3 || (indices.size() % 3) != 0) return 0;
	int tri_count = static_cast<int>(indices.size() / 3);
	std::vector<b3Vec3> verts = vertices;
	std::vector<int32_t> idx = indices;
	std::vector<uint8_t> mats;
	b3MeshDef def = {};
	def.vertices = verts.data();
	def.indices = idx.data();
	if (static_cast<int>(material_indices.size()) == tri_count) {
		mats = material_indices;
		def.materialIndices = mats.data();
	}
	def.weldTolerance = weld_tolerance;
	def.vertexCount = static_cast<int>(verts.size());
	def.triangleCount = tri_count;
	def.weldVertices = weld_vertices;
	def.useMedianSplit = use_median_split;
	def.identifyEdges = identify_edges;
	def.clockWiseWinding = clockwise_winding;

	std::vector<int> degen_buf;
	int *degen_ptr = nullptr;
	int degen_cap = 0;
	if (out_degenerates) {
		degen_buf.resize(static_cast<size_t>(tri_count), -1);
		degen_ptr = degen_buf.data();
		degen_cap = tri_count;
	}
	b3MeshData *mesh = b3CreateMesh(&def, degen_ptr, degen_cap);
	if (mesh && out_degenerates) {
		int dc = std::min(mesh->degenerateCount, degen_cap);
		out_degenerates->assign(degen_buf.begin(), degen_buf.begin() + dc);
	}
	return register_mesh_owned(mesh);
}
int mesh_get_height(int64_t mesh_handle) {
	const b3MeshData *mesh = resolve_mesh(mesh_handle);
	return mesh ? b3GetHeight(mesh) : 0;
}
MeshInfo get_mesh_info(int64_t mesh_handle) {
	MeshInfo info;
	const b3MeshData *mesh = resolve_mesh(mesh_handle);
	if (!mesh) return info;
	info.valid = true;
	info.bounds = mesh->bounds;
	info.surface_area = mesh->surfaceArea;
	info.tree_height = mesh->treeHeight;
	info.degenerate_count = mesh->degenerateCount;
	info.node_count = mesh->nodeCount;
	info.vertex_count = mesh->vertexCount;
	info.triangle_count = mesh->triangleCount;
	info.material_count = mesh->materialCount;
	info.byte_count = mesh->byteCount;
	const b3Vec3 *verts = b3GetMeshVertices(mesh);
	if (verts && mesh->vertexCount > 0) info.vertices.assign(verts, verts + mesh->vertexCount);
	const b3MeshTriangle *tris = b3GetMeshTriangles(mesh);
	if (tris && mesh->triangleCount > 0) {
		info.indices.reserve(static_cast<size_t>(mesh->triangleCount) * 3);
		for (int i = 0; i < mesh->triangleCount; ++i) {
			info.indices.push_back(tris[i].index1);
			info.indices.push_back(tris[i].index2);
			info.indices.push_back(tris[i].index3);
		}
	}
	const uint8_t *mats = b3GetMeshMaterialIndices(mesh);
	if (mats && mesh->triangleCount > 0) info.material_indices.assign(mats, mats + mesh->triangleCount);
	return info;
}

// HeightField builders & inspectors
int64_t create_height_field(const std::vector<float> &heights, const std::vector<uint8_t> &material_indices, b3Vec3 scale, int count_x, int count_z, float global_min_height, float global_max_height, bool clockwise_winding) {
	if (count_x < 2 || count_z < 2 || scale.x <= 0.0f || scale.y <= 0.0f || scale.z <= 0.0f) return 0;
	if (static_cast<int>(heights.size()) < count_x * count_z) return 0;
	std::vector<float> h_copy = heights;
	int cell_count = (count_x - 1) * (count_z - 1);
	std::vector<uint8_t> m_copy(static_cast<size_t>(cell_count), 0);
	if (static_cast<int>(material_indices.size()) >= cell_count) {
		std::copy_n(material_indices.begin(), cell_count, m_copy.begin());
	}
	b3HeightFieldDef def = {};
	def.heights = h_copy.data();
	def.materialIndices = m_copy.data();
	def.scale = scale;
	def.countX = count_x;
	def.countZ = count_z;
	def.globalMinimumHeight = global_min_height;
	def.globalMaximumHeight = global_max_height;
	def.clockwiseWinding = clockwise_winding;
	return register_height_field_owned(b3CreateHeightField(&def));
}
int64_t create_grid_height_field(int row_count, int column_count, b3Vec3 scale, bool make_holes) {
	if (row_count < 2 || column_count < 2 || scale.x <= 0.0f || scale.y <= 0.0f || scale.z <= 0.0f) return 0;
	return register_height_field_owned(b3CreateGrid(row_count, column_count, scale, make_holes));
}
int64_t create_wave_height_field(int row_count, int column_count, b3Vec3 scale, float row_frequency, float column_frequency, bool make_holes) {
	if (row_count < 2 || column_count < 2 || scale.x <= 0.0f || scale.y <= 0.0f || scale.z <= 0.0f) return 0;
	return register_height_field_owned(b3CreateWave(row_count, column_count, scale, row_frequency, column_frequency, make_holes));
}
bool dump_height_data(const std::vector<float> &heights, const std::vector<uint8_t> &material_indices, b3Vec3 scale, int count_x, int count_z, float global_min_height, float global_max_height, bool clockwise_winding, const std::string &file_name) {
	if (file_name.empty() || count_x < 2 || count_z < 2 || scale.x <= 0.0f || scale.y <= 0.0f || scale.z <= 0.0f) return false;
	if (static_cast<int>(heights.size()) < count_x * count_z) return false;
	std::vector<float> h_copy = heights;
	int cell_count = (count_x - 1) * (count_z - 1);
	std::vector<uint8_t> m_copy(static_cast<size_t>(cell_count), 0);
	if (static_cast<int>(material_indices.size()) >= cell_count) {
		std::copy_n(material_indices.begin(), cell_count, m_copy.begin());
	}
	b3HeightFieldDef def = {};
	def.heights = h_copy.data();
	def.materialIndices = m_copy.data();
	def.scale = scale;
	def.countX = count_x;
	def.countZ = count_z;
	def.globalMinimumHeight = global_min_height;
	def.globalMaximumHeight = global_max_height;
	def.clockwiseWinding = clockwise_winding;
	b3DumpHeightData(&def, file_name.c_str());
	return true;
}
int64_t load_height_field(const std::string &file_name) {
	if (file_name.empty()) return 0;
	return register_height_field_owned(b3LoadHeightField(file_name.c_str()));
}
HeightFieldInfo get_height_field_info(int64_t height_field_handle) {
	HeightFieldInfo info;
	const b3HeightFieldData *hf = resolve_height_field(height_field_handle);
	if (!hf) return info;
	info.valid = true;
	info.aabb = hf->aabb;
	info.min_height = hf->minHeight;
	info.max_height = hf->maxHeight;
	info.height_scale = hf->heightScale;
	info.scale = hf->scale;
	info.column_count = hf->columnCount;
	info.row_count = hf->rowCount;
	info.clockwise = hf->clockwise != 0;
	info.byte_count = hf->byteCount;
	const uint16_t *ch = b3GetHeightFieldCompressedHeights(hf);
	if (ch && hf->columnCount > 0 && hf->rowCount > 0) {
		size_t n = static_cast<size_t>(hf->columnCount) * static_cast<size_t>(hf->rowCount);
		info.compressed_heights.assign(ch, ch + n);
	}
	const uint8_t *mi = b3GetHeightFieldMaterialIndices(hf);
	if (mi && hf->columnCount > 1 && hf->rowCount > 1) {
		size_t cells = static_cast<size_t>(hf->columnCount - 1) * static_cast<size_t>(hf->rowCount - 1);
		info.material_indices.assign(mi, mi + cells);
	}
	return info;
}

// Compound builders & inspectors
int64_t create_compound(const CompoundDefInput &def) {
	std::vector<b3CompoundCapsuleDef> capsules = def.capsules;
	std::vector<b3CompoundSphereDef> spheres = def.spheres;
	std::vector<b3CompoundHullDef> hulls;
	hulls.reserve(def.hulls.size());
	for (const auto &h : def.hulls) {
		const b3HullData *ptr = resolve_hull(h.hull_handle);
		if (!ptr) continue;
		b3CompoundHullDef hd = {};
		hd.hull = ptr;
		hd.transform = h.transform;
		hd.transform.q = b3NormalizeQuat(hd.transform.q);
		hd.material = h.material;
		hd.material.padding = 0;
		hulls.push_back(hd);
	}
	std::vector<b3CompoundMeshDef> meshes;
	meshes.reserve(def.meshes.size());
	std::vector<std::vector<b3SurfaceMaterial>> mesh_mats;
	mesh_mats.reserve(def.meshes.size());
	for (const auto &m : def.meshes) {
		const b3MeshData *ptr = resolve_mesh(m.mesh_handle);
		if (!ptr) continue;
		mesh_mats.push_back(m.materials);
		if (mesh_mats.back().empty()) mesh_mats.back().push_back(b3DefaultSurfaceMaterial());
		for (auto &mat : mesh_mats.back()) mat.padding = 0;
		b3CompoundMeshDef md = {};
		md.meshData = ptr;
		md.transform = m.transform;
		md.transform.q = b3NormalizeQuat(md.transform.q);
		md.scale = b3SafeScale(m.scale);
		md.materials = mesh_mats.back().data();
		md.materialCount = static_cast<int>(mesh_mats.back().size());
		meshes.push_back(md);
	}
	if (capsules.empty() && hulls.empty() && meshes.empty() && spheres.empty()) return 0;
	b3CompoundDef cdef = {};
	cdef.capsules = capsules.empty() ? nullptr : capsules.data();
	cdef.capsuleCount = static_cast<int>(capsules.size());
	cdef.hulls = hulls.empty() ? nullptr : hulls.data();
	cdef.hullCount = static_cast<int>(hulls.size());
	cdef.meshes = meshes.empty() ? nullptr : meshes.data();
	cdef.meshCount = static_cast<int>(meshes.size());
	cdef.spheres = spheres.empty() ? nullptr : spheres.data();
	cdef.sphereCount = static_cast<int>(spheres.size());
	return register_compound_owned(b3CreateCompound(&cdef));
}
int64_t validate_compound(const uint8_t *bytes, int byte_count) {
	return register_compound_from_bytes(bytes, byte_count);
}
std::vector<uint8_t> serialize_compound(int64_t compound_handle) {
	const b3CompoundData *c = resolve_compound(compound_handle);
	if (!c || c->byteCount <= 0) return {};
	const uint8_t *raw = reinterpret_cast<const uint8_t *>(c);
	return std::vector<uint8_t>(raw, raw + c->byteCount);
}
CompoundInfo get_compound_info(int64_t compound_handle) {
	CompoundInfo info;
	const b3CompoundData *c = resolve_compound(compound_handle);
	if (!c) return info;
	info.valid = true;
	info.bounds = c->bounds;
	info.byte_count = c->byteCount;
	info.tree_height = c->treeHeight;
	info.node_count = c->nodeCount;
	info.material_count = c->materialCount;
	info.capsule_count = c->capsuleCount;
	info.hull_count = c->hullCount;
	info.shared_hull_count = c->sharedHullCount;
	info.mesh_count = c->meshCount;
	info.shared_mesh_count = c->sharedMeshCount;
	info.sphere_count = c->sphereCount;
	return info;
}
CompoundChildInfo get_compound_child(int64_t compound_handle, int child_index) {
	CompoundChildInfo out;
	const b3CompoundData *c = resolve_compound(compound_handle);
	if (!c) return out;
	int total = c->capsuleCount + c->hullCount + c->meshCount + c->sphereCount;
	if (child_index < 0 || child_index >= total) return out;
	b3ChildShape child = b3GetCompoundChild(c, child_index);
	out.valid = true;
	out.type = child.type;
	out.transform = child.transform;
	if (child.materialIndices && child.materialCount > 0) {
		out.material_indices.assign(child.materialIndices, child.materialIndices + child.materialCount);
	}
	switch (child.type) {
		case b3_capsuleShape: out.capsule = child.capsule; break;
		case b3_sphereShape: out.sphere = child.sphere; break;
		case b3_hullShape: out.hull_handle = register_hull_borrowed(child.hull); break;
		case b3_meshShape:
			out.mesh_handle = register_mesh_borrowed(child.mesh.data);
			out.mesh_scale = child.mesh.scale;
			break;
		default: break;
	}
	return out;
}
b3CompoundCapsule get_compound_capsule(int64_t compound_handle, int index, bool *out_valid) {
	if (out_valid) *out_valid = false;
	const b3CompoundData *c = resolve_compound(compound_handle);
	if (!c || index < 0 || index >= c->capsuleCount || c->capsuleOffset <= 0) return b3CompoundCapsule{};
	if (out_valid) *out_valid = true;
	return b3GetCompoundCapsule(c, index);
}
CompoundHullEntry get_compound_hull(int64_t compound_handle, int index) {
	CompoundHullEntry out;
	const b3CompoundData *c = resolve_compound(compound_handle);
	if (!c || index < 0 || index >= c->hullCount || c->hullOffset <= 0) return out;
	b3CompoundHull h = b3GetCompoundHull(c, index);
	out.valid = h.hull != nullptr;
	out.hull_handle = register_hull_borrowed(h.hull);
	out.transform = h.transform;
	out.material_index = h.materialIndex;
	return out;
}
CompoundMeshEntry get_compound_mesh(int64_t compound_handle, int index) {
	CompoundMeshEntry out;
	const b3CompoundData *c = resolve_compound(compound_handle);
	if (!c || index < 0 || index >= c->meshCount || c->meshOffset <= 0) return out;
	b3CompoundMesh m = b3GetCompoundMesh(c, index);
	out.valid = m.meshData != nullptr;
	out.mesh_handle = register_mesh_borrowed(m.meshData);
	out.transform = m.transform;
	out.scale = m.scale;
	if (m.materialIndices && m.materialCount > 0) {
		out.material_indices.assign(m.materialIndices, m.materialIndices + m.materialCount);
	}
	return out;
}
b3CompoundSphere get_compound_sphere(int64_t compound_handle, int index, bool *out_valid) {
	if (out_valid) *out_valid = false;
	const b3CompoundData *c = resolve_compound(compound_handle);
	if (!c || index < 0 || index >= c->sphereCount || c->sphereOffset <= 0) return b3CompoundSphere{};
	if (out_valid) *out_valid = true;
	return b3GetCompoundSphere(c, index);
}
std::vector<b3SurfaceMaterial> get_compound_materials(int64_t compound_handle) {
	const b3CompoundData *c = resolve_compound(compound_handle);
	if (!c || c->materialCount <= 0) return {};
	const b3SurfaceMaterial *mats = b3GetCompoundMaterials(c);
	return mats ? std::vector<b3SurfaceMaterial>(mats, mats + c->materialCount) : std::vector<b3SurfaceMaterial>{};
}

// Mass & AABB helpers
b3MassData compute_sphere_mass(const b3Sphere &sphere, float density) {
	return (sphere.radius > 0.0f && density >= 0.0f) ? b3ComputeSphereMass(&sphere, density) : b3MassData{};
}
b3MassData compute_capsule_mass(const b3Capsule &capsule, float density) {
	return (capsule.radius > 0.0f && density >= 0.0f) ? b3ComputeCapsuleMass(&capsule, density) : b3MassData{};
}
b3MassData compute_hull_mass(int64_t hull_handle, float density) {
	const b3HullData *hull = resolve_hull(hull_handle);
	return (hull && density >= 0.0f) ? b3ComputeHullMass(hull, density) : b3MassData{};
}
b3AABB compute_sphere_aabb(const b3Sphere &sphere, b3Transform transform) {
	if (sphere.radius <= 0.0f) return b3AABB{ b3Vec3_zero, b3Vec3_zero };
	transform.q = b3NormalizeQuat(transform.q);
	return b3ComputeSphereAABB(&sphere, transform);
}
b3AABB compute_capsule_aabb(const b3Capsule &capsule, b3Transform transform) {
	if (capsule.radius <= 0.0f) return b3AABB{ b3Vec3_zero, b3Vec3_zero };
	transform.q = b3NormalizeQuat(transform.q);
	return b3ComputeCapsuleAABB(&capsule, transform);
}
b3AABB compute_hull_aabb(int64_t hull_handle, b3Transform transform) {
	const b3HullData *hull = resolve_hull(hull_handle);
	if (!hull) return b3AABB{ b3Vec3_zero, b3Vec3_zero };
	transform.q = b3NormalizeQuat(transform.q);
	return b3ComputeHullAABB(hull, transform);
}
b3AABB compute_mesh_aabb(int64_t mesh_handle, b3Transform transform, b3Vec3 scale) {
	const b3MeshData *mesh = resolve_mesh(mesh_handle);
	if (!mesh) return b3AABB{ b3Vec3_zero, b3Vec3_zero };
	transform.q = b3NormalizeQuat(transform.q);
	return b3ComputeMeshAABB(mesh, transform, b3SafeScale(scale));
}
b3AABB compute_height_field_aabb(int64_t height_field_handle, b3Transform transform) {
	const b3HeightFieldData *hf = resolve_height_field(height_field_handle);
	if (!hf) return b3AABB{ b3Vec3_zero, b3Vec3_zero };
	transform.q = b3NormalizeQuat(transform.q);
	return b3ComputeHeightFieldAABB(hf, transform);
}
b3AABB compute_compound_aabb(int64_t compound_handle, b3Transform transform) {
	const b3CompoundData *c = resolve_compound(compound_handle);
	if (!c) return b3AABB{ b3Vec3_zero, b3Vec3_zero };
	transform.q = b3NormalizeQuat(transform.q);
	return b3ComputeCompoundAABB(c, transform);
}

// -----------------------------------------------------------------------------
// Casts, Queries, Collisions, Contacts & Mover API
// -----------------------------------------------------------------------------

WorldOverlapResults world_overlap_aabb(int64_t world_id, b3AABB aabb, b3QueryFilter filter, int max_results) {
	WorldOverlapResults out;
	b3WorldId id = unpack_world_id(world_id);
	if (!b3World_IsValid(id) || max_results <= 0) return out;
	OverlapCollectCtx ctx{ &out.shape_ids, max_results };
	out.stats = b3World_OverlapAABB(id, aabb, filter, overlap_collect_cb, &ctx);
	return out;
}
WorldOverlapResults world_overlap_shape(int64_t world_id, b3Pos origin, const std::vector<b3Vec3> &proxy_points, float proxy_radius, b3QueryFilter filter, int max_results) {
	WorldOverlapResults out;
	b3WorldId id = unpack_world_id(world_id);
	if (!b3World_IsValid(id) || proxy_points.empty() || max_results <= 0) return out;
	b3ShapeProxy proxy = make_clamped_proxy(proxy_points, proxy_radius);
	OverlapCollectCtx ctx{ &out.shape_ids, max_results };
	out.stats = b3World_OverlapShape(id, origin, &proxy, filter, overlap_collect_cb, &ctx);
	return out;
}
WorldCastResults world_cast_ray(int64_t world_id, b3Pos origin, b3Vec3 translation, b3QueryFilter filter, int max_results, bool closest_only) {
	WorldCastResults out;
	b3WorldId id = unpack_world_id(world_id);
	if (!b3World_IsValid(id) || max_results <= 0) return out;
	CastCollectCtx ctx{ &out.hits, max_results, closest_only };
	out.stats = b3World_CastRay(id, origin, translation, filter, cast_collect_cb, &ctx);
	return out;
}
b3RayResult world_cast_ray_closest(int64_t world_id, b3Pos origin, b3Vec3 translation, b3QueryFilter filter) {
	b3WorldId id = unpack_world_id(world_id);
	return b3World_IsValid(id) ? b3World_CastRayClosest(id, origin, translation, filter) : b3RayResult{};
}
WorldCastResults world_cast_shape(int64_t world_id, b3Pos origin, const std::vector<b3Vec3> &proxy_points, float proxy_radius, b3Vec3 translation, b3QueryFilter filter, int max_results, bool closest_only) {
	WorldCastResults out;
	b3WorldId id = unpack_world_id(world_id);
	if (!b3World_IsValid(id) || proxy_points.empty() || max_results <= 0) return out;
	b3ShapeProxy proxy = make_clamped_proxy(proxy_points, proxy_radius);
	CastCollectCtx ctx{ &out.hits, max_results, closest_only };
	out.stats = b3World_CastShape(id, origin, &proxy, translation, filter, cast_collect_cb, &ctx);
	return out;
}
WorldOverlapResults world_overlap_aabb_static(int64_t world_id, b3AABB aabb, b3QueryFilter filter, int max_results) {
	WorldOverlapResults out;
	b3WorldId id = unpack_world_id(world_id);
	if (!b3World_IsValid(id) || max_results <= 0) return out;
	OverlapCollectCtx ctx{ &out.shape_ids, max_results };
	out.stats = b3World_OverlapAABB_Static(id, aabb, filter, overlap_collect_cb, &ctx);
	return out;
}
WorldOverlapResults world_overlap_shape_static(int64_t world_id, b3Pos origin, const std::vector<b3Vec3> &proxy_points, float proxy_radius, b3QueryFilter filter, int max_results) {
	WorldOverlapResults out;
	b3WorldId id = unpack_world_id(world_id);
	if (!b3World_IsValid(id) || proxy_points.empty() || max_results <= 0) return out;
	b3ShapeProxy proxy = make_clamped_proxy(proxy_points, proxy_radius);
	OverlapCollectCtx ctx{ &out.shape_ids, max_results };
	out.stats = b3World_OverlapShape_Static(id, origin, &proxy, filter, overlap_collect_cb, &ctx);
	return out;
}
WorldCastResults world_cast_ray_static(int64_t world_id, b3Pos origin, b3Vec3 translation, b3QueryFilter filter, int max_results, bool closest_only) {
	WorldCastResults out;
	b3WorldId id = unpack_world_id(world_id);
	if (!b3World_IsValid(id) || max_results <= 0) return out;
	CastCollectCtx ctx{ &out.hits, max_results, closest_only };
	out.stats = b3World_CastRay_Static(id, origin, translation, filter, cast_collect_cb, &ctx);
	return out;
}
WorldCastResults world_cast_shape_static(int64_t world_id, b3Pos origin, const std::vector<b3Vec3> &proxy_points, float proxy_radius, b3Vec3 translation, b3QueryFilter filter, int max_results, bool closest_only) {
	WorldCastResults out;
	b3WorldId id = unpack_world_id(world_id);
	if (!b3World_IsValid(id) || proxy_points.empty() || max_results <= 0) return out;
	b3ShapeProxy proxy = make_clamped_proxy(proxy_points, proxy_radius);
	CastCollectCtx ctx{ &out.hits, max_results, closest_only };
	out.stats = b3World_CastShape_Static(id, origin, &proxy, translation, filter, cast_collect_cb, &ctx);
	return out;
}
float world_cast_mover(int64_t world_id, b3Pos origin, b3Capsule mover, b3Vec3 translation, b3QueryFilter filter, const std::vector<int64_t> &exclude_shapes) {
	b3WorldId id = unpack_world_id(world_id);
	if (!b3World_IsValid(id) || mover.radius <= 0.0f) return 1.0f;
	if (exclude_shapes.empty()) return b3World_CastMover(id, origin, &mover, translation, filter, nullptr, nullptr);
	MoverFilterCtx ctx{ &exclude_shapes };
	return b3World_CastMover(id, origin, &mover, translation, filter, mover_filter_cb, &ctx);
}
std::vector<WorldMoverPlane> world_collide_mover(int64_t world_id, b3Pos origin, b3Capsule mover, b3QueryFilter filter, int max_planes) {
	std::vector<WorldMoverPlane> out;
	b3WorldId id = unpack_world_id(world_id);
	if (!b3World_IsValid(id) || mover.radius <= 0.0f || max_planes <= 0) return out;
	MoverPlaneCollectCtx ctx{ &out, max_planes };
	b3World_CollideMover(id, origin, &mover, filter, mover_plane_cb, &ctx);
	return out;
}

bool overlap_sphere(const b3Sphere &shape, b3Transform shape_transform, const std::vector<b3Vec3> &proxy_points, float proxy_radius) {
	if (shape.radius <= 0.0f || proxy_points.empty()) return false;
	shape_transform.q = b3NormalizeQuat(shape_transform.q);
	b3ShapeProxy proxy = make_clamped_proxy(proxy_points, proxy_radius);
	return b3OverlapSphere(&shape, shape_transform, &proxy);
}
bool overlap_capsule(const b3Capsule &shape, b3Transform shape_transform, const std::vector<b3Vec3> &proxy_points, float proxy_radius) {
	if (shape.radius <= 0.0f || proxy_points.empty()) return false;
	shape_transform.q = b3NormalizeQuat(shape_transform.q);
	b3ShapeProxy proxy = make_clamped_proxy(proxy_points, proxy_radius);
	return b3OverlapCapsule(&shape, shape_transform, &proxy);
}
bool overlap_hull(int64_t hull_handle, b3Transform shape_transform, const std::vector<b3Vec3> &proxy_points, float proxy_radius) {
	const b3HullData *hull = resolve_hull(hull_handle);
	if (!hull || proxy_points.empty()) return false;
	shape_transform.q = b3NormalizeQuat(shape_transform.q);
	b3ShapeProxy proxy = make_clamped_proxy(proxy_points, proxy_radius);
	return b3OverlapHull(hull, shape_transform, &proxy);
}
bool overlap_mesh(int64_t mesh_handle, b3Vec3 scale, b3Transform shape_transform, const std::vector<b3Vec3> &proxy_points, float proxy_radius) {
	const b3MeshData *mesh_data = resolve_mesh(mesh_handle);
	if (!mesh_data || proxy_points.empty()) return false;
	b3Mesh mesh{ mesh_data, b3SafeScale(scale) };
	shape_transform.q = b3NormalizeQuat(shape_transform.q);
	b3ShapeProxy proxy = make_clamped_proxy(proxy_points, proxy_radius);
	return b3OverlapMesh(&mesh, shape_transform, &proxy);
}
bool overlap_height_field(int64_t height_field_handle, b3Transform shape_transform, const std::vector<b3Vec3> &proxy_points, float proxy_radius) {
	const b3HeightFieldData *hf = resolve_height_field(height_field_handle);
	if (!hf || proxy_points.empty()) return false;
	shape_transform.q = b3NormalizeQuat(shape_transform.q);
	b3ShapeProxy proxy = make_clamped_proxy(proxy_points, proxy_radius);
	return b3OverlapHeightField(hf, shape_transform, &proxy);
}
bool overlap_compound(int64_t compound_handle, b3Transform shape_transform, const std::vector<b3Vec3> &proxy_points, float proxy_radius) {
	const b3CompoundData *c = resolve_compound(compound_handle);
	if (!c || proxy_points.empty()) return false;
	shape_transform.q = b3NormalizeQuat(shape_transform.q);
	b3ShapeProxy proxy = make_clamped_proxy(proxy_points, proxy_radius);
	return b3OverlapCompound(c, shape_transform, &proxy);
}

b3CastOutput ray_cast_sphere(const b3Sphere &shape, const b3RayCastInput &input) { return shape.radius > 0.0f ? b3RayCastSphere(&shape, &input) : b3CastOutput{}; }
b3CastOutput ray_cast_hollow_sphere(const b3Sphere &shape, const b3RayCastInput &input) { return shape.radius > 0.0f ? b3RayCastHollowSphere(&shape, &input) : b3CastOutput{}; }
b3CastOutput ray_cast_capsule(const b3Capsule &shape, const b3RayCastInput &input) { return shape.radius > 0.0f ? b3RayCastCapsule(&shape, &input) : b3CastOutput{}; }
b3CastOutput ray_cast_hull(int64_t hull_handle, const b3RayCastInput &input) {
	const b3HullData *hull = resolve_hull(hull_handle);
	return hull ? b3RayCastHull(hull, &input) : b3CastOutput{};
}
b3CastOutput ray_cast_mesh(int64_t mesh_handle, b3Vec3 scale, const b3RayCastInput &input) {
	const b3MeshData *mesh_data = resolve_mesh(mesh_handle);
	if (!mesh_data) return b3CastOutput{};
	b3Mesh mesh{ mesh_data, b3SafeScale(scale) };
	return b3RayCastMesh(&mesh, &input);
}
b3CastOutput ray_cast_height_field(int64_t height_field_handle, const b3RayCastInput &input) {
	const b3HeightFieldData *hf = resolve_height_field(height_field_handle);
	return hf ? b3RayCastHeightField(hf, &input) : b3CastOutput{};
}
b3CastOutput ray_cast_compound(int64_t compound_handle, const b3RayCastInput &input) {
	const b3CompoundData *c = resolve_compound(compound_handle);
	return c ? b3RayCastCompound(c, &input) : b3CastOutput{};
}

b3CastOutput shape_cast_sphere(const b3Sphere &shape, const std::vector<b3Vec3> &proxy_points, float proxy_radius, b3Vec3 translation, float max_fraction, bool can_encroach) {
	if (shape.radius <= 0.0f || proxy_points.empty()) return b3CastOutput{};
	b3ShapeCastInput input = { make_clamped_proxy(proxy_points, proxy_radius), translation, max_fraction, can_encroach };
	return b3ShapeCastSphere(&shape, &input);
}
b3CastOutput shape_cast_capsule(const b3Capsule &shape, const std::vector<b3Vec3> &proxy_points, float proxy_radius, b3Vec3 translation, float max_fraction, bool can_encroach) {
	if (shape.radius <= 0.0f || proxy_points.empty()) return b3CastOutput{};
	b3ShapeCastInput input = { make_clamped_proxy(proxy_points, proxy_radius), translation, max_fraction, can_encroach };
	return b3ShapeCastCapsule(&shape, &input);
}
b3CastOutput shape_cast_hull(int64_t hull_handle, const std::vector<b3Vec3> &proxy_points, float proxy_radius, b3Vec3 translation, float max_fraction, bool can_encroach) {
	const b3HullData *hull = resolve_hull(hull_handle);
	if (!hull || proxy_points.empty()) return b3CastOutput{};
	b3ShapeCastInput input = { make_clamped_proxy(proxy_points, proxy_radius), translation, max_fraction, can_encroach };
	return b3ShapeCastHull(hull, &input);
}
b3CastOutput shape_cast_mesh(int64_t mesh_handle, b3Vec3 scale, const std::vector<b3Vec3> &proxy_points, float proxy_radius, b3Vec3 translation, float max_fraction, bool can_encroach) {
	const b3MeshData *mesh_data = resolve_mesh(mesh_handle);
	if (!mesh_data || proxy_points.empty()) return b3CastOutput{};
	b3Mesh mesh{ mesh_data, b3SafeScale(scale) };
	b3ShapeCastInput input = { make_clamped_proxy(proxy_points, proxy_radius), translation, max_fraction, can_encroach };
	return b3ShapeCastMesh(&mesh, &input);
}
b3CastOutput shape_cast_height_field(int64_t height_field_handle, const std::vector<b3Vec3> &proxy_points, float proxy_radius, b3Vec3 translation, float max_fraction, bool can_encroach) {
	const b3HeightFieldData *hf = resolve_height_field(height_field_handle);
	if (!hf || proxy_points.empty()) return b3CastOutput{};
	b3ShapeCastInput input = { make_clamped_proxy(proxy_points, proxy_radius), translation, max_fraction, can_encroach };
	return b3ShapeCastHeightField(hf, &input);
}
b3CastOutput shape_cast_compound(int64_t compound_handle, const std::vector<b3Vec3> &proxy_points, float proxy_radius, b3Vec3 translation, float max_fraction, bool can_encroach) {
	const b3CompoundData *c = resolve_compound(compound_handle);
	if (!c || proxy_points.empty()) return b3CastOutput{};
	b3ShapeCastInput input = { make_clamped_proxy(proxy_points, proxy_radius), translation, max_fraction, can_encroach };
	return b3ShapeCastCompound(c, &input);
}

std::vector<QueryTriangle> query_mesh(int64_t mesh_handle, b3Vec3 scale, b3AABB bounds, int max_triangles) {
	std::vector<QueryTriangle> out;
	const b3MeshData *mesh_data = resolve_mesh(mesh_handle);
	if (!mesh_data || max_triangles <= 0) return out;
	b3Mesh mesh{ mesh_data, b3SafeScale(scale) };
	MeshTriCollectCtx ctx{ &out, max_triangles };
	b3QueryMesh(&mesh, bounds, mesh_tri_cb, &ctx);
	return out;
}
std::vector<QueryTriangle> query_height_field(int64_t height_field_handle, b3AABB bounds, int max_triangles) {
	std::vector<QueryTriangle> out;
	const b3HeightFieldData *hf = resolve_height_field(height_field_handle);
	if (!hf || max_triangles <= 0) return out;
	MeshTriCollectCtx ctx{ &out, max_triangles };
	b3QueryHeightField(hf, bounds, mesh_tri_cb, &ctx);
	return out;
}
std::vector<int> query_compound(int64_t compound_handle, b3AABB aabb, int max_results) {
	std::vector<int> out;
	const b3CompoundData *c = resolve_compound(compound_handle);
	if (!c || max_results <= 0) return out;
	CompoundQueryCtx ctx{ &out, max_results };
	b3QueryCompound(c, aabb, compound_query_cb, &ctx);
	return out;
}

ShapeDistanceResult shape_distance(const std::vector<b3Vec3> &points_a, float radius_a, const std::vector<b3Vec3> &points_b, float radius_b, b3Transform transform, bool use_radii, bool collect_simplexes) {
	ShapeDistanceResult res;
	if (points_a.empty() || points_b.empty()) return res;
	b3DistanceInput input = {};
	input.proxyA = make_clamped_proxy(points_a, radius_a);
	input.proxyB = make_clamped_proxy(points_b, radius_b);
	input.transform = transform;
	input.transform.q = b3NormalizeQuat(input.transform.q);
	input.useRadii = use_radii;
	res.cache = b3_emptyDistanceCache;
	if (collect_simplexes) {
		res.simplexes.resize(64);
		res.output = b3ShapeDistance(&input, &res.cache, res.simplexes.data(), static_cast<int>(res.simplexes.size()));
		res.simplexes.resize(static_cast<size_t>(std::clamp(res.output.simplexCount, 0, static_cast<int>(res.simplexes.size()))));
	} else {
		res.output = b3ShapeDistance(&input, &res.cache, nullptr, 0);
	}
	return res;
}
b3CastOutput shape_cast_pair(const std::vector<b3Vec3> &points_a, float radius_a, const std::vector<b3Vec3> &points_b, float radius_b, b3Transform transform, b3Vec3 translation_b, float max_fraction, bool can_encroach) {
	if (points_a.empty() || points_b.empty()) return b3CastOutput{};
	b3ShapeCastPairInput input = {};
	input.proxyA = make_clamped_proxy(points_a, radius_a);
	input.proxyB = make_clamped_proxy(points_b, radius_b);
	input.transform = transform;
	input.transform.q = b3NormalizeQuat(input.transform.q);
	input.translationB = translation_b;
	input.maxFraction = max_fraction;
	input.canEncroach = can_encroach;
	return b3ShapeCast(&input);
}
b3Transform get_sweep_transform(const b3Sweep &sweep, float time) {
	b3Sweep s = sweep;
	s.q1 = b3NormalizeQuat(s.q1);
	s.q2 = b3NormalizeQuat(s.q2);
	return b3GetSweepTransform(&s, time);
}
b3TOIOutput time_of_impact(const std::vector<b3Vec3> &points_a, float radius_a, const std::vector<b3Vec3> &points_b, float radius_b, const b3Sweep &sweep_a, const b3Sweep &sweep_b, float max_fraction) {
	if (points_a.empty() || points_b.empty()) return b3TOIOutput{};
	b3TOIInput input = {};
	input.proxyA = make_clamped_proxy(points_a, radius_a);
	input.proxyB = make_clamped_proxy(points_b, radius_b);
	input.sweepA = sweep_a;
	input.sweepA.q1 = b3NormalizeQuat(input.sweepA.q1);
	input.sweepA.q2 = b3NormalizeQuat(input.sweepA.q2);
	input.sweepB = sweep_b;
	input.sweepB.q1 = b3NormalizeQuat(input.sweepB.q1);
	input.sweepB.q2 = b3NormalizeQuat(input.sweepB.q2);
	input.maxFraction = max_fraction;
	return b3TimeOfImpact(&input);
}

OwnedLocalManifold collide_spheres(const b3Sphere &a, const b3Sphere &b, b3Transform transform_b_to_a) {
	if (a.radius <= 0.0f || b.radius <= 0.0f) return {};
	transform_b_to_a.q = b3NormalizeQuat(transform_b_to_a.q);
	b3LocalManifoldPoint pts[16] = {};
	b3LocalManifold m = {};
	m.points = pts;
	b3CollideSpheres(&m, 16, &a, &b, transform_b_to_a);
	return copy_local_manifold(m);
}
OwnedLocalManifold collide_capsule_and_sphere(const b3Capsule &a, const b3Sphere &b, b3Transform transform_b_to_a) {
	if (a.radius <= 0.0f || b.radius <= 0.0f) return {};
	transform_b_to_a.q = b3NormalizeQuat(transform_b_to_a.q);
	b3LocalManifoldPoint pts[16] = {};
	b3LocalManifold m = {};
	m.points = pts;
	b3CollideCapsuleAndSphere(&m, 16, &a, &b, transform_b_to_a);
	return copy_local_manifold(m);
}
OwnedLocalManifold collide_hull_and_sphere(int64_t hull_a, const b3Sphere &b, b3Transform transform_b_to_a) {
	const b3HullData *hull = resolve_hull(hull_a);
	if (!hull || b.radius <= 0.0f) return {};
	transform_b_to_a.q = b3NormalizeQuat(transform_b_to_a.q);
	b3LocalManifoldPoint pts[16] = {};
	b3LocalManifold m = {};
	m.points = pts;
	b3SimplexCache cache = b3_emptyDistanceCache;
	b3CollideHullAndSphere(&m, 16, hull, &b, transform_b_to_a, &cache);
	return copy_local_manifold(m);
}
OwnedLocalManifold collide_capsules(const b3Capsule &a, const b3Capsule &b, b3Transform transform_b_to_a) {
	if (a.radius <= 0.0f || b.radius <= 0.0f) return {};
	transform_b_to_a.q = b3NormalizeQuat(transform_b_to_a.q);
	b3LocalManifoldPoint pts[16] = {};
	b3LocalManifold m = {};
	m.points = pts;
	b3CollideCapsules(&m, 16, &a, &b, transform_b_to_a);
	return copy_local_manifold(m);
}
OwnedLocalManifold collide_hull_and_capsule(int64_t hull_a, const b3Capsule &b, b3Transform transform_b_to_a) {
	const b3HullData *hull = resolve_hull(hull_a);
	if (!hull || b.radius <= 0.0f) return {};
	transform_b_to_a.q = b3NormalizeQuat(transform_b_to_a.q);
	b3LocalManifoldPoint pts[16] = {};
	b3LocalManifold m = {};
	m.points = pts;
	b3SimplexCache cache = b3_emptyDistanceCache;
	b3CollideHullAndCapsule(&m, 16, hull, &b, transform_b_to_a, &cache);
	return copy_local_manifold(m);
}
OwnedLocalManifold collide_hulls(int64_t hull_a, int64_t hull_b, b3Transform transform_b_to_a) {
	const b3HullData *ha = resolve_hull(hull_a);
	const b3HullData *hb = resolve_hull(hull_b);
	if (!ha || !hb) return {};
	transform_b_to_a.q = b3NormalizeQuat(transform_b_to_a.q);
	b3LocalManifoldPoint pts[32] = {};
	b3LocalManifold m = {};
	m.points = pts;
	b3SATCache cache = {};
	b3CollideHulls(&m, 32, ha, hb, transform_b_to_a, &cache);
	return copy_local_manifold(m);
}
OwnedLocalManifold collide_triangle_and_capsule(b3Vec3 v1, b3Vec3 v2, b3Vec3 v3, const b3Capsule &b) {
	if (b.radius <= 0.0f) return {};
	b3Vec3 tri[3] = { v1, v2, v3 };
	b3LocalManifoldPoint pts[16] = {};
	b3LocalManifold m = {};
	m.points = pts;
	b3SimplexCache cache = b3_emptyDistanceCache;
	b3CollideTriangleAndCapsule(&m, 16, tri, &b, &cache);
	return copy_local_manifold(m);
}
OwnedLocalManifold collide_triangle_and_hull(b3Vec3 v1, b3Vec3 v2, b3Vec3 v3, int64_t hull_b, bool enable_speculative) {
	const b3HullData *hb = resolve_hull(hull_b);
	if (!hb) return {};
	b3LocalManifoldPoint pts[32] = {};
	b3LocalManifold m = {};
	m.points = pts;
	b3SATCache cache = {};
	b3CollideTriangleAndHull(&m, 32, v1, v2, v3, hb, &cache, enable_speculative);
	return copy_local_manifold(m);
}
OwnedLocalManifold collide_triangle_and_sphere(b3Vec3 v1, b3Vec3 v2, b3Vec3 v3, const b3Sphere &b) {
	if (b.radius <= 0.0f) return {};
	b3Vec3 tri[3] = { v1, v2, v3 };
	b3LocalManifoldPoint pts[16] = {};
	b3LocalManifold m = {};
	m.points = pts;
	b3CollideTriangleAndSphere(&m, 16, tri, &b);
	return copy_local_manifold(m);
}
std::vector<b3Manifold> collide_mesh_and_hull(int64_t mesh_handle, b3Vec3 scale, int64_t hull_handle, b3Transform transform_b_to_a, bool enable_speculative, bool handle_ghosts, int capacity) {
	const b3MeshData *mesh_data = resolve_mesh(mesh_handle);
	const b3HullData *hull = resolve_hull(hull_handle);
	if (!mesh_data || !hull || capacity <= 0) return {};
	b3Mesh mesh{ mesh_data, b3SafeScale(scale) };
	transform_b_to_a.q = b3NormalizeQuat(transform_b_to_a.q);
	std::vector<b3Manifold> manifolds(static_cast<size_t>(capacity));
	int count = b3CollideMeshAndHull(manifolds.data(), capacity, &mesh, hull, transform_b_to_a, enable_speculative, handle_ghosts);
	manifolds.resize(static_cast<size_t>(std::max(0, count)));
	return manifolds;
}
std::vector<b3Manifold> collide_mesh_and_sphere(int64_t mesh_handle, b3Vec3 scale, const b3Sphere &sphere, b3Transform transform_b_to_a, bool enable_speculative, bool handle_ghosts, int capacity) {
	const b3MeshData *mesh_data = resolve_mesh(mesh_handle);
	if (!mesh_data || sphere.radius <= 0.0f || capacity <= 0) return {};
	b3Mesh mesh{ mesh_data, b3SafeScale(scale) };
	transform_b_to_a.q = b3NormalizeQuat(transform_b_to_a.q);
	std::vector<b3Manifold> manifolds(static_cast<size_t>(capacity));
	int count = b3CollideMeshAndSphere(manifolds.data(), capacity, &mesh, &sphere, transform_b_to_a, enable_speculative, handle_ghosts);
	manifolds.resize(static_cast<size_t>(std::max(0, count)));
	return manifolds;
}

b3PlaneSolverResult solve_planes(b3Vec3 target_delta, std::vector<b3CollisionPlane> &planes) {
	if (planes.empty()) return b3PlaneSolverResult{ target_delta, 0 };
	return b3SolvePlanes(target_delta, planes.data(), static_cast<int>(planes.size()));
}
b3Vec3 clip_vector(b3Vec3 vector, const std::vector<b3CollisionPlane> &planes) {
	if (planes.empty()) return vector;
	return b3ClipVector(vector, planes.data(), static_cast<int>(planes.size()));
}
bool contact_is_valid(PackedContactId contact_id) {
	return b3Contact_IsValid(unpack_contact_id(contact_id));
}
OwnedContactData contact_get_data(PackedContactId contact_id) {
	b3ContactId id = unpack_contact_id(contact_id);
	if (!b3Contact_IsValid(id)) return {};
	return copy_contact_data(b3Contact_GetData(id));
}

} // namespace b3n
