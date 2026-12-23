// Comprehensive native integration tests for gde-box3d's Box3D backend logic.
// Verifies every Box3D feature wired into Box3DPhysicsServer3D against real box3d.lib.

#include "box3d/box3d.h"
#include "box3d/collision.h"
#include "box3d/constants.h"
#include "box3d/math_functions.h"

#include "../src/box3d_pair_filter.h"

#include <cassert>
#include <cfloat>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <vector>

static int g_tests_passed = 0;
static int g_tests_failed = 0;

#define CHECK(cond, msg)                                                                   \
	do {                                                                                   \
		if (!(cond)) {                                                                     \
			std::fprintf(stderr, "FAIL [%s:%d]: %s (%s)\n", __FILE__, __LINE__, msg, #cond); \
			g_tests_failed++;                                                              \
			return;                                                                        \
		}                                                                                  \
	} while (0)

#define RUN_TEST(fn)                                    \
	do {                                                \
		int before = g_tests_failed;                    \
		fn();                                           \
		if (g_tests_failed == before) {                 \
			g_tests_passed++;                           \
			std::printf("PASS: %s\n", #fn);             \
		} else {                                        \
			std::printf("FAIL: %s\n", #fn);             \
		}                                               \
	} while (0)

static void set_godot_mass(b3BodyId body, float target_mass) {
	b3Body_ApplyMassFromShapes(body);
	b3MassData md = b3Body_GetMassData(body);
	if (target_mass > 0.0f && md.mass > 0.0f) {
		md.inertia = b3MulSM(target_mass / md.mass, md.inertia);
	}
	md.mass = target_mass;
	b3Body_SetMassData(body, md);
}

static void diagonalize_inertia(const b3Matrix3 &p_inertia, float r_axes[3][3], float r_diag[3]) {
	double a[3][3] = {
		{ p_inertia.cx.x, p_inertia.cy.x, p_inertia.cz.x },
		{ p_inertia.cx.y, p_inertia.cy.y, p_inertia.cz.y },
		{ p_inertia.cx.z, p_inertia.cy.z, p_inertia.cz.z },
	};
	double v[3][3] = {
		{ 1.0, 0.0, 0.0 },
		{ 0.0, 1.0, 0.0 },
		{ 0.0, 0.0, 1.0 },
	};

	for (int iter = 0; iter < 24; iter++) {
		int p = 0, q = 1;
		double max_off = std::abs(a[0][1]);
		if (std::abs(a[0][2]) > max_off) {
			p = 0;
			q = 2;
			max_off = std::abs(a[0][2]);
		}
		if (std::abs(a[1][2]) > max_off) {
			p = 1;
			q = 2;
			max_off = std::abs(a[1][2]);
		}
		if (max_off < 1e-10) {
			break;
		}
		double app = a[p][p], aqq = a[q][q], apq = a[p][q];
		double tau = (aqq - app) / (2.0 * apq);
		double t = (tau >= 0.0) ? (1.0 / (tau + std::sqrt(1.0 + tau * tau)))
								: (-1.0 / (-tau + std::sqrt(1.0 + tau * tau)));
		double c = 1.0 / std::sqrt(1.0 + t * t);
		double s = t * c;

		a[p][p] = app - t * apq;
		a[q][q] = aqq + t * apq;
		a[p][q] = a[q][p] = 0.0;
		int r = 3 - p - q;
		double arp = a[r][p], arq = a[r][q];
		a[r][p] = a[p][r] = c * arp - s * arq;
		a[r][q] = a[q][r] = s * arp + c * arq;
		for (int i = 0; i < 3; i++) {
			double vip = v[i][p], viq = v[i][q];
			v[i][p] = c * vip - s * viq;
			v[i][q] = s * vip + c * viq;
		}
	}
	for (int i = 0; i < 3; i++) {
		r_diag[i] = (float)a[i][i];
		for (int j = 0; j < 3; j++) {
			r_axes[i][j] = (float)v[i][j];
		}
	}
}

static b3WorldId create_test_world() {
	b3WorldDef def = b3DefaultWorldDef();
	def.gravity = { 0.0f, -9.8f, 0.0f };
	def.workerCount = 2;
	return b3CreateWorld(&def);
}

static void step_world(b3WorldId world, int steps = 60) {
	for (int i = 0; i < steps; i++) {
		b3World_Step(world, 1.0f / 60.0f, 4);
	}
}

static void test_all_shapes_and_resting() {
	b3WorldId world = create_test_world();

	b3BodyDef ground_def = b3DefaultBodyDef();
	b3BodyId ground = b3CreateBody(world, &ground_def);
	b3Quat rot = b3ComputeQuatBetweenUnitVectors(b3Vec3_axisY, b3Vec3_axisY);
	b3Transform slab_xf = { { 0.0f, -1000.0f, 0.0f }, rot };
	b3BoxHull slab = b3MakeTransformedBoxHull(1000.0f, 1000.0f, 1000.0f, slab_xf);
	b3ShapeDef sdef = b3DefaultShapeDef();
	b3CreateHullShape(ground, &sdef, &slab.base);

	b3BodyDef bdef = b3DefaultBodyDef();
	bdef.type = b3_dynamicBody;

	bdef.position = { -6.0f, 2.0f, 0.0f };
	b3BodyId sphere_body = b3CreateBody(world, &bdef);
	b3Sphere sp = { b3Vec3_zero, 0.5f };
	b3CreateSphereShape(sphere_body, &sdef, &sp);
	set_godot_mass(sphere_body, 1.0f);

	bdef.position = { -3.0f, 2.0f, 0.0f };
	b3BodyId box_body = b3CreateBody(world, &bdef);
	b3BoxHull box = b3MakeBoxHull(0.5f, 0.5f, 0.5f);
	b3CreateHullShape(box_body, &sdef, &box.base);
	set_godot_mass(box_body, 1.0f);

	bdef.position = { 0.0f, 2.5f, 0.0f };
	b3BodyId cap_body = b3CreateBody(world, &bdef);
	b3Capsule cap = { { 0.0f, 0.5f, 0.0f }, { 0.0f, -0.5f, 0.0f }, 0.5f };
	b3CreateCapsuleShape(cap_body, &sdef, &cap);
	set_godot_mass(cap_body, 1.0f);

	bdef.position = { 3.0f, 2.0f, 0.0f };
	b3BodyId cyl_body = b3CreateBody(world, &bdef);
	b3HullData *cyl = b3CreateCylinder(1.0f, 0.5f, -0.5f, 16);
	CHECK(cyl != nullptr, "cylinder hull created");
	CHECK(std::abs(cyl->center.y) < 1e-4f, "cylinder is centered at y=0");
	b3CreateHullShape(cyl_body, &sdef, cyl);
	b3DestroyHull(cyl);
	set_godot_mass(cyl_body, 1.0f);

	bdef.position = { 6.0f, 2.0f, 0.0f };
	b3BodyId hull_body = b3CreateBody(world, &bdef);
	b3Vec3 pts[6] = {
		{ -0.5f, -0.5f, -0.5f }, { 0.5f, -0.5f, -0.5f }, { 0.0f, -0.5f, 0.5f },
		{ -0.5f, 0.5f, -0.5f }, { 0.5f, 0.5f, -0.5f }, { 0.0f, 0.5f, 0.5f },
	};
	b3HullData *hull = b3CreateHull(pts, 6, B3_MAX_HULL_VERTICES);
	CHECK(hull != nullptr, "convex hull created");
	b3CreateHullShape(hull_body, &sdef, hull);
	b3DestroyHull(hull);
	set_godot_mass(hull_body, 1.0f);

	step_world(world, 120);

	CHECK(std::abs(b3Body_GetPosition(sphere_body).y - 0.5f) < 0.05f, "sphere rests on boundary at y=0.5");
	CHECK(std::abs(b3Body_GetPosition(box_body).y - 0.5f) < 0.05f, "box rests on boundary at y=0.5");
	CHECK(std::abs(b3Body_GetPosition(cap_body).y - 1.0f) < 0.1f, "capsule rests on boundary at y=1.0");
	CHECK(std::abs(b3Body_GetPosition(cyl_body).y - 0.5f) < 0.05f, "centered cylinder rests on boundary at y=0.5");
	CHECK(std::abs(b3Body_GetPosition(hull_body).y - 0.5f) < 0.05f, "convex hull rests on boundary at y=0.5");

	b3DestroyWorld(world);
}

static void test_concave_mesh_and_heightfield() {
	b3WorldId world = create_test_world();

	b3Vec3 verts[4] = {
		{ -10.0f, 0.0f, -10.0f },
		{ 10.0f, 0.0f, -10.0f },
		{ 10.0f, 0.0f, 10.0f },
		{ -10.0f, 0.0f, 10.0f },
	};
	int32_t indices[6] = { 0, 1, 2, 0, 2, 3 };
	b3MeshDef mdef = {};
	mdef.vertices = verts;
	mdef.indices = indices;
	mdef.vertexCount = 4;
	mdef.triangleCount = 2;
	mdef.weldVertices = true;
	mdef.identifyEdges = true;
	mdef.clockWiseWinding = true;
	b3MeshData *mesh = b3CreateMesh(&mdef, nullptr, 0);
	CHECK(mesh != nullptr, "concave mesh created");

	b3BodyDef gdef = b3DefaultBodyDef();
	b3BodyId mesh_body = b3CreateBody(world, &gdef);
	b3ShapeDef sdef = b3DefaultShapeDef();
	b3CreateMeshShape(mesh_body, &sdef, mesh, b3Vec3_one);

	b3BodyDef bdef = b3DefaultBodyDef();
	bdef.type = b3_dynamicBody;
	bdef.position = { 0.0f, 2.0f, 0.0f };
	b3BodyId ball = b3CreateBody(world, &bdef);
	b3Sphere sp = { b3Vec3_zero, 0.5f };
	b3CreateSphereShape(ball, &sdef, &sp);
	set_godot_mass(ball, 1.0f);

	step_world(world, 90);
	CHECK(std::abs(b3Body_GetPosition(ball).y - 0.5f) < 0.05f, "sphere rests on CW concave mesh");

	b3RayResult ray_mesh = b3World_CastRayClosest(world, { 4.0f, 5.0f, 4.0f }, { 0.0f, -10.0f, 0.0f }, b3DefaultQueryFilter());
	CHECK(ray_mesh.hit && ray_mesh.triangleIndex >= 0, "ray hits mesh directly with triangleIndex");
	CHECK(ray_mesh.normal.y > 0.99f, "CW mesh normal points +Y");

	float heights[16] = {};
	uint8_t mats[9] = {};
	mats[4] = B3_HEIGHT_FIELD_HOLE;
	b3HeightFieldDef hf_def = {};
	hf_def.heights = heights;
	hf_def.materialIndices = mats;
	hf_def.scale = { 2.0f, 1.0f, 2.0f };
	hf_def.countX = 4;
	hf_def.countZ = 4;
	hf_def.globalMinimumHeight = -1.0f;
	hf_def.globalMaximumHeight = 1.0f;
	b3HeightFieldData *hf = b3CreateHeightField(&hf_def);
	CHECK(hf != nullptr, "native heightfield created");

	b3BodyDef hf_bdef = b3DefaultBodyDef();
	hf_bdef.position = { 20.0f, 0.0f, 0.0f };
	b3BodyId hf_body = b3CreateBody(world, &hf_bdef);
	b3CreateHeightFieldShape(hf_body, &sdef, hf);

	b3RayResult hit_solid = b3World_CastRayClosest(world, { 21.0f, 5.0f, 1.0f }, { 0.0f, -10.0f, 0.0f }, b3DefaultQueryFilter());
	b3RayResult hit_hole = b3World_CastRayClosest(world, { 23.0f, 5.0f, 3.0f }, { 0.0f, -10.0f, 0.0f }, b3DefaultQueryFilter());
	CHECK(hit_solid.hit, "ray hits solid heightfield cell");
	CHECK(!hit_hole.hit, "ray passes through B3_HEIGHT_FIELD_HOLE");

	b3DestroyWorld(world);
	b3DestroyMesh(mesh);
	b3DestroyHeightField(hf);
}

static void test_areas_wind_explosions_conveyor_kinematic() {
	b3WorldId world = create_test_world();

	b3BodyDef gdef = b3DefaultBodyDef();
	b3BodyId ground = b3CreateBody(world, &gdef);
	b3BoxHull floor = b3MakeOffsetBoxHull(50.0f, 0.5f, 50.0f, { 0.0f, -0.5f, 0.0f });
	b3ShapeDef floor_sdef = b3DefaultShapeDef();
	floor_sdef.baseMaterial.friction = 1.0f;
	floor_sdef.baseMaterial.tangentVelocity = { 5.0f, 0.0f, 0.0f };
	b3CreateHullShape(ground, &floor_sdef, &floor.base);

	b3BodyDef adef = b3DefaultBodyDef();
	adef.type = b3_kinematicBody;
	adef.position = { 0.0f, 1.0f, 0.0f };
	b3BodyId area_body = b3CreateBody(world, &adef);
	b3ShapeDef sensor_def = b3DefaultShapeDef();
	sensor_def.isSensor = true;
	sensor_def.enableSensorEvents = true;
	b3BoxHull sensor_box = b3MakeBoxHull(2.0f, 2.0f, 2.0f);
	b3CreateHullShape(area_body, &sensor_def, &sensor_box.base);

	b3BodyDef bdef = b3DefaultBodyDef();
	bdef.type = b3_dynamicBody;
	bdef.position = { 0.0f, 1.5f, 0.0f };
	b3BodyId box_body = b3CreateBody(world, &bdef);
	b3ShapeDef box_sdef = b3DefaultShapeDef();
	box_sdef.enableSensorEvents = true;
	box_sdef.enableHitEvents = true;
	b3BoxHull unit_box = b3MakeBoxHull(0.5f, 0.5f, 0.5f);
	b3CreateHullShape(box_body, &box_sdef, &unit_box.base);
	set_godot_mass(box_body, 1.0f);

	b3World_Step(world, 1.0f / 60.0f, 4);
	b3SensorEvents sev = b3World_GetSensorEvents(world);
	CHECK(sev.beginCount >= 1, "sensor begin touch event fired");

	bool saw_hit_event = false;
	for (int i = 0; i < 90; i++) {
		b3World_Step(world, 1.0f / 60.0f, 4);
		b3ContactEvents cev = b3World_GetContactEvents(world);
		if (cev.hitCount > 0) {
			saw_hit_event = true;
		}
	}
	CHECK(saw_hit_event, "b3ContactHitEvent fired on impact");
	CHECK(b3Body_GetPosition(box_body).x > 1.0f, "conveyor tangentVelocity moved box along +X");

	b3BodyDef kdef = b3DefaultBodyDef();
	kdef.type = b3_kinematicBody;
	kdef.position = { 0.0f, 20.0f, 0.0f };
	b3BodyId kin = b3CreateBody(world, &kdef);
	b3ShapeDef ksdef = b3DefaultShapeDef();
	b3CreateHullShape(kin, &ksdef, &unit_box.base);
	b3WorldTransform target = { { 1.0f, 20.0f, 0.0f }, b3Quat_identity };
	b3Body_SetTargetTransform(kin, target, 1.0f / 60.0f, true);
	b3World_Step(world, 1.0f / 60.0f, 4);
	CHECK(std::abs(b3Body_GetPosition(kin).x - 1.0f) < 0.05f, "b3Body_SetTargetTransform moved kinematic body to target");

	b3World_SetGravity(world, b3Vec3_zero);
	b3BodyDef wdef = b3DefaultBodyDef();
	wdef.type = b3_dynamicBody;
	wdef.position = { 0.0f, 10.0f, 0.0f };
	b3BodyId wind_body = b3CreateBody(world, &wdef);
	b3ShapeDef wsdef = b3DefaultShapeDef();
	b3ShapeId wind_shape = b3CreateHullShape(wind_body, &wsdef, &unit_box.base);
	set_godot_mass(wind_body, 1.0f);
	for (int i = 0; i < 30; i++) {
		b3Shape_ApplyWind(wind_shape, { 0.0f, 0.0f, 10.0f }, 1.0f, 0.0f, true);
		b3World_Step(world, 1.0f / 60.0f, 4);
	}
	CHECK(b3Body_GetLinearVelocity(wind_body).z > 1.0f, "b3Shape_ApplyWind accelerated 1kg body in +Z");

	b3ExplosionDef exp_def = b3DefaultExplosionDef();
	exp_def.position = { 0.0f, 10.0f, -2.0f };
	exp_def.radius = 5.0f;
	exp_def.falloff = 5.0f;
	exp_def.impulsePerArea = 20.0f;
	float vz_before = b3Body_GetLinearVelocity(wind_body).z;
	b3World_Explode(world, &exp_def);
	CHECK(b3Body_GetLinearVelocity(wind_body).z > vz_before + 1.0f, "b3World_Explode pushed body away");

	b3DestroyWorld(world);
}

static void test_joints_and_axis_locks() {
	b3WorldId world = create_test_world();

	b3BodyDef anchor_def = b3DefaultBodyDef();
	b3BodyId anchor = b3CreateBody(world, &anchor_def);

	b3ShapeDef sdef = b3DefaultShapeDef();
	b3BoxHull box = b3MakeBoxHull(0.5f, 0.5f, 0.5f);

	b3BodyDef bdef = b3DefaultBodyDef();
	bdef.type = b3_dynamicBody;
	bdef.position = { 0.0f, 5.0f, 0.0f };
	b3BodyId hinge_body = b3CreateBody(world, &bdef);
	b3CreateHullShape(hinge_body, &sdef, &box.base);
	set_godot_mass(hinge_body, 1.0f);

	b3RevoluteJointDef rdef = b3DefaultRevoluteJointDef();
	rdef.base.bodyIdA = anchor;
	rdef.base.bodyIdB = hinge_body;
	rdef.base.localFrameA.p = { 0.0f, 5.0f, 0.0f };
	rdef.enableMotor = true;
	rdef.motorSpeed = 2.0f;
	rdef.maxMotorTorque = 50.0f;
	b3JointId hinge = b3CreateRevoluteJoint(world, &rdef);

	bdef.position = { 5.0f, 5.0f, 0.0f };
	b3BodyId slider_body = b3CreateBody(world, &bdef);
	b3CreateHullShape(slider_body, &sdef, &box.base);
	set_godot_mass(slider_body, 1.0f);

	b3PrismaticJointDef pdef = b3DefaultPrismaticJointDef();
	pdef.base.bodyIdA = anchor;
	pdef.base.bodyIdB = slider_body;
	pdef.base.localFrameA.p = { 5.0f, 5.0f, 0.0f };
	pdef.enableLimit = true;
	pdef.lowerTranslation = -1.0f;
	pdef.upperTranslation = 1.0f;
	b3JointId slider = b3CreatePrismaticJoint(world, &pdef);
	b3Body_SetLinearVelocity(slider_body, { 20.0f, 0.0f, 0.0f });

	bdef.position = { 10.0f, 5.0f, 0.0f };
	b3BodyId ct_body = b3CreateBody(world, &bdef);
	b3CreateHullShape(ct_body, &sdef, &box.base);
	set_godot_mass(ct_body, 1.0f);
	b3SphericalJointDef spdef = b3DefaultSphericalJointDef();
	spdef.base.bodyIdA = anchor;
	spdef.base.bodyIdB = ct_body;
	spdef.base.localFrameA = { { 10.0f, 5.0f, 0.0f }, b3MakeQuatFromAxisAngle(b3Vec3_axisY, 0.5f * B3_PI) };
	spdef.base.localFrameB = { { 0.0f, 0.0f, 0.0f }, b3MakeQuatFromAxisAngle(b3Vec3_axisY, 0.5f * B3_PI) };
	spdef.enableConeLimit = true;
	spdef.coneAngle = 0.5f;
	spdef.enableTwistLimit = true;
	spdef.lowerTwistAngle = -0.3f;
	spdef.upperTwistAngle = 0.3f;
	b3JointId cone_twist = b3CreateSphericalJoint(world, &spdef);

	bdef.position = { 15.0f, 5.0f, 0.0f };
	b3BodyId locked_body = b3CreateBody(world, &bdef);
	b3CreateHullShape(locked_body, &sdef, &box.base);
	set_godot_mass(locked_body, 1.0f);
	b3MotionLockJointDef mldef = b3DefaultMotionLockJointDef();
	mldef.base.bodyIdA = anchor;
	mldef.base.bodyIdB = locked_body;
	mldef.base.localFrameA.p = { 15.0f, 5.0f, 0.0f };
	mldef.lockLinearY = true;
	mldef.lockLinearZ = true;
	mldef.lockAngularXY = true;
	b3JointId lock_j = b3CreateMotionLockJoint(world, &mldef);

	bdef.position = { 20.0f, 5.0f, 0.0f };
	b3BodyId dist_body = b3CreateBody(world, &bdef);
	b3CreateHullShape(dist_body, &sdef, &box.base);
	set_godot_mass(dist_body, 1.0f);
	b3DistanceJointDef ddef = b3DefaultDistanceJointDef();
	ddef.base.bodyIdA = anchor;
	ddef.base.bodyIdB = dist_body;
	ddef.base.localFrameA.p = { 20.0f, 7.0f, 0.0f };
	ddef.length = 2.0f;
	ddef.enableSpring = true;
	ddef.hertz = 4.0f;
	ddef.dampingRatio = 0.7f;
	b3JointId dist_j = b3CreateDistanceJoint(world, &ddef);

	bdef.position = { 25.0f, 5.0f, 0.0f };
	b3BodyId wheel_body = b3CreateBody(world, &bdef);
	b3Sphere wsp = { b3Vec3_zero, 0.5f };
	b3CreateSphereShape(wheel_body, &sdef, &wsp);
	set_godot_mass(wheel_body, 1.0f);
	b3WheelJointDef whdef = b3DefaultWheelJointDef();
	whdef.base.bodyIdA = anchor;
	whdef.base.bodyIdB = wheel_body;
	whdef.base.localFrameA.p = { 25.0f, 5.0f, 0.0f };
	whdef.enableSuspensionSpring = true;
	whdef.suspensionHertz = 5.0f;
	whdef.suspensionDampingRatio = 0.7f;
	whdef.enableSpinMotor = true;
	whdef.spinSpeed = 4.0f;
	whdef.maxSpinTorque = 20.0f;
	whdef.enableSteering = true;
	whdef.targetSteeringAngle = 0.3f;
	whdef.steeringHertz = 5.0f;
	whdef.steeringDampingRatio = 1.0f;
	whdef.maxSteeringTorque = 20.0f;
	b3JointId wheel_j = b3CreateWheelJoint(world, &whdef);

	bdef.position = { 30.0f, 5.0f, 0.0f };
	b3BodyId exc_a = b3CreateBody(world, &bdef);
	b3CreateHullShape(exc_a, &sdef, &box.base);
	set_godot_mass(exc_a, 1.0f);
	bdef.position = { 30.0f, 5.2f, 0.0f };
	b3BodyId exc_b = b3CreateBody(world, &bdef);
	b3CreateHullShape(exc_b, &sdef, &box.base);
	set_godot_mass(exc_b, 1.0f);
	b3FilterJointDef fdef = b3DefaultFilterJointDef();
	fdef.base.bodyIdA = exc_a;
	fdef.base.bodyIdB = exc_b;
	b3JointId filter_j = b3CreateFilterJoint(world, &fdef);

	step_world(world, 60);

	CHECK(std::abs(b3RevoluteJoint_GetAngle(hinge)) > 1.0f, "hinge motor rotated 1kg body");
	CHECK(b3PrismaticJoint_GetTranslation(slider) <= 1.05f, "slider upper limit held");
	CHECK(b3SphericalJoint_GetConeAngle(cone_twist) <= 0.65f, "cone twist limit held");
	CHECK(std::abs(b3Body_GetPosition(locked_body).y - 5.0f) < 0.05f, "motion lock held linear Y against gravity");
	CHECK(b3Joint_IsValid(lock_j) && b3Joint_IsValid(dist_j) && b3Joint_IsValid(wheel_j) && b3Joint_IsValid(filter_j), "all native joints valid");
	CHECK(std::abs(b3WheelJoint_GetSpinSpeed(wheel_j) - 4.0f) < 0.5f, "wheel joint spin motor reached target speed");
	CHECK(std::abs(b3Body_GetPosition(exc_b).y - b3Body_GetPosition(exc_a).y - 0.2f) < 0.05f, "filter joint prevented collision between overlapping bodies");

	b3DestroyWorld(world);
}

static void test_queries_mover_and_inertia() {
	b3WorldId world = create_test_world();

	b3BodyDef gdef = b3DefaultBodyDef();
	b3BodyId ground = b3CreateBody(world, &gdef);
	b3ShapeDef sdef = b3DefaultShapeDef();
	b3BoxHull floor = b3MakeOffsetBoxHull(20.0f, 0.5f, 20.0f, { 0.0f, -0.5f, 0.0f });
	b3CreateHullShape(ground, &sdef, &floor.base);

	b3Capsule mover = { { 0.0f, 0.5f, 0.0f }, { 0.0f, 1.5f, 0.0f }, 0.4f };
	float frac = b3World_CastMover(world, { 0.0f, 2.0f, 0.0f }, &mover, { 0.0f, -4.0f, 0.0f }, b3DefaultQueryFilter(), nullptr, nullptr);
	CHECK(frac > 0.3f && frac < 0.7f, "b3World_CastMover hits floor at expected fraction");

	b3Vec3 closest = b3Vec3_zero;
	float dist = b3Body_GetClosestPoint(ground, &closest, { 0.0f, 3.0f, 0.0f });
	CHECK(std::abs(dist - 3.0f) < 0.05f && std::abs(closest.y) < 0.05f, "b3Body_GetClosestPoint returns exact surface point");

	b3World_Step(world, 1.0f / 60.0f, 4);
	b3Counters counters = b3World_GetCounters(world);
	b3AABB bounds = b3World_GetBounds(world);
	CHECK(counters.bodyCount >= 1 && counters.shapeCount >= 1, "world counters populated");
	CHECK(bounds.upperBound.x >= 19.0f, "world bounds encompass floor");

	b3BodyDef bdef = b3DefaultBodyDef();
	bdef.type = b3_dynamicBody;
	b3BodyId body = b3CreateBody(world, &bdef);
	b3Transform rot_box_xf = { b3Vec3_zero, b3MakeQuatFromAxisAngle(b3Normalize({ 1.0f, 2.0f, 3.0f }), 0.7f) };
	b3BoxHull box = b3MakeTransformedBoxHull(1.0f, 2.0f, 3.0f, rot_box_xf);
	b3CreateHullShape(body, &sdef, &box.base);
	set_godot_mass(body, 6.0f);
	b3MassData md = b3Body_GetMassData(body);

	float axes[3][3];
	float diag[3];
	diagonalize_inertia(md.inertia, axes, diag);
	CHECK(diag[0] > 0.0f && diag[1] > 0.0f && diag[2] > 0.0f, "principal inertia eigenvalues positive");
	float trace = md.inertia.cx.x + md.inertia.cy.y + md.inertia.cz.z;
	float eig_sum = diag[0] + diag[1] + diag[2];
	CHECK(std::abs(trace - eig_sum) < 1e-3f * trace, "Jacobi eigendecomposition preserves trace");

	b3DestroyWorld(world);
}

static void test_recording_replay_and_churn() {
	b3WorldDef wdef = b3DefaultWorldDef();
	wdef.gravity = { 0.0f, -9.8f, 0.0f };
	wdef.workerCount = 1;
	b3WorldId world = b3CreateWorld(&wdef);

	b3Recording *rec = b3CreateRecording(0);
	CHECK(rec != nullptr, "recording created");
	b3World_StartRecording(world, rec);

	b3BodyDef gdef = b3DefaultBodyDef();
	b3BodyId ground = b3CreateBody(world, &gdef);
	b3ShapeDef sdef = b3DefaultShapeDef();
	b3BoxHull floor = b3MakeOffsetBoxHull(10.0f, 0.5f, 10.0f, { 0.0f, -0.5f, 0.0f });
	b3CreateHullShape(ground, &sdef, &floor.base);

	b3BodyDef bdef = b3DefaultBodyDef();
	bdef.type = b3_dynamicBody;
	b3BoxHull box = b3MakeBoxHull(0.5f, 0.5f, 0.5f);

	std::vector<b3BodyId> churn_bodies;
	for (int wave = 0; wave < 5; wave++) {
		for (int i = 0; i < 20; i++) {
			bdef.position = { (float)(i % 5) * 1.2f - 2.4f, 3.0f + (float)(i / 5) * 1.2f, (float)wave * 0.5f };
			b3BodyId b = b3CreateBody(world, &bdef);
			b3CreateHullShape(b, &sdef, &box.base);
			set_godot_mass(b, 1.0f);
			churn_bodies.push_back(b);
		}
		step_world(world, 10);
		for (b3BodyId b : churn_bodies) {
			b3DestroyBody(b);
		}
		churn_bodies.clear();
	}

	b3World_StopRecording(world);

	int size = b3Recording_GetSize(rec);
	CHECK(size > 0, "recording captured bytes");
	bool valid = b3ValidateReplay(b3Recording_GetData(rec), size, 1);
	CHECK(valid, "deterministic replay validated with matching state hashes");

	b3DestroyRecording(rec);
	b3DestroyWorld(world);
}

// The shape flags every Godot collision object gets: Box3DCollisionObject3D turns sensor events on for all
// shapes (src/bodies/box3d_collision_object_3d.cpp, constructor), and Box3DBody3D and Box3DArea3D turn custom
// filtering on (their constructors). Box3D reports a shape to a sensor only when that shape has sensor events on,
// so a body made without the flag is never reported and every "ignores" check would pass for the wrong reason.
static b3ShapeDef godot_shape_def(b3Filter p_filter, bool p_is_area) {
	b3ShapeDef shape_def = b3DefaultShapeDef();
	shape_def.filter = p_filter;
	shape_def.isSensor = p_is_area;
	shape_def.enableSensorEvents = true;
	shape_def.enableCustomFiltering = true;
	return shape_def;
}

// Filters as Box3DBody3D writes them: the Godot layer and mask plus the body bit on both sides.
static b3Filter godot_body_filter(uint32_t p_layer, uint32_t p_mask) {
	b3Filter filter = b3DefaultFilter();
	filter.categoryBits = box3d_godot_body_category(p_layer);
	filter.maskBits = box3d_godot_body_mask(p_mask);
	return filter;
}

static b3ShapeId create_godot_body_box(b3WorldId p_world, b3BodyType p_type, b3Vec3 p_position, b3Vec3 p_half_extents, uint32_t p_layer, uint32_t p_mask) {
	b3BodyDef body_def = b3DefaultBodyDef();
	body_def.type = p_type;
	body_def.position = { p_position.x, p_position.y, p_position.z };
	b3BodyId body = b3CreateBody(p_world, &body_def);
	b3ShapeDef shape_def = godot_shape_def(godot_body_filter(p_layer, p_mask), false);
	b3BoxHull box = b3MakeBoxHull(p_half_extents.x, p_half_extents.y, p_half_extents.z);
	b3ShapeId shape = b3CreateHullShape(body, &shape_def, &box.base);
	if (p_type == b3_dynamicBody) {
		set_godot_mass(body, 1.0f);
	}
	return shape;
}

static void test_body_layer_and_mask_filtering() {
	// The rule itself: either body's mask contains the other's layer.
	CHECK(box3d_godot_filters_interact(godot_body_filter(1, 1), godot_body_filter(1, 1)), "default bodies interact");
	CHECK(!box3d_godot_filters_interact(godot_body_filter(0, 0), godot_body_filter(1, 1)), "layer 0 and mask 0 interacts with nothing");
	CHECK(box3d_godot_filters_interact(godot_body_filter(2, 1), godot_body_filter(1, 0)), "a mask that contains the other layer is enough");
	CHECK(box3d_godot_filters_interact(godot_body_filter(1, 0), godot_body_filter(2, 1)), "the rule does not depend on the order");
	CHECK(!box3d_godot_filters_interact(godot_body_filter(2, 4), godot_body_filter(1, 8)), "unrelated layers and masks do not interact");
	b3Filter plain = b3DefaultFilter();
	plain.categoryBits = 1;
	CHECK(box3d_godot_filters_interact(plain, godot_body_filter(0, 0)), "a pair with a shape that is neither a body nor an area is left alone");

	// The floor is on layer 1 with an empty mask. "seen" masks layer 1; "unseen" has layer 0 and mask 0.
	for (int with_filter = 1; with_filter >= 0; with_filter--) {
		b3WorldId world = create_test_world();
		if (with_filter) {
			b3World_SetCustomFilterCallback(world, box3d_godot_pair_filter, nullptr);
		}
		create_godot_body_box(world, b3_staticBody, { 0.0f, -0.5f, 0.0f }, { 50.0f, 0.5f, 50.0f }, 1, 0);
		b3ShapeId seen = create_godot_body_box(world, b3_dynamicBody, { -4.0f, 2.0f, 0.0f }, { 0.5f, 0.5f, 0.5f }, 2, 1);
		b3ShapeId unseen = create_godot_body_box(world, b3_dynamicBody, { 4.0f, 2.0f, 0.0f }, { 0.5f, 0.5f, 0.5f }, 0, 0);
		step_world(world, 120);

		CHECK(std::abs(b3Body_GetPosition(b3Shape_GetBody(seen)).y - 0.5f) < 0.05f, "a body whose mask contains the floor layer rests on the floor");
		if (with_filter) {
			CHECK(b3Body_GetPosition(b3Shape_GetBody(unseen)).y < -1.0f, "a body with layer 0 and mask 0 falls through the floor");

			// A filter change on a body that is already in contact takes effect.
			b3Shape_SetFilter(seen, godot_body_filter(0, 0), true);
			step_world(world, 120);
			CHECK(b3Body_GetPosition(b3Shape_GetBody(seen)).y < -1.0f, "clearing layer and mask ends an existing contact");
		} else {
			// Control: the body bit alone lets every body pair through.
			CHECK(std::abs(b3Body_GetPosition(b3Shape_GetBody(unseen)).y - 0.5f) < 0.05f, "without the pair filter layer 0 and mask 0 still collides");
		}
		b3DestroyWorld(world);
	}

	// Motion tests are one-way: only the mover's mask against the other body's layer.
	{
		b3WorldId world = create_test_world();
		create_godot_body_box(world, b3_staticBody, { 0.0f, -0.5f, 0.0f }, { 50.0f, 0.5f, 50.0f }, 1, 0);
		b3RayResult masked = b3World_CastRayClosest(world, { 0.0f, 2.0f, 0.0f }, { 0.0f, -4.0f, 0.0f },
				box3d_godot_motion_query_filter(godot_body_filter(2, 1)));
		CHECK(masked.hit, "a mover whose mask contains the floor layer is stopped, although the floor mask is empty");
		b3RayResult unmasked = b3World_CastRayClosest(world, { 0.0f, 2.0f, 0.0f }, { 0.0f, -4.0f, 0.0f },
				box3d_godot_motion_query_filter(godot_body_filter(1, 4)));
		CHECK(!unmasked.hit, "a mover whose mask lacks the floor layer passes, although it shares the floor's layer");
		b3QueryFilter copied = b3DefaultQueryFilter();
		copied.categoryBits = godot_body_filter(1, 4).categoryBits;
		copied.maskBits = godot_body_filter(1, 4).maskBits;
		b3RayResult control = b3World_CastRayClosest(world, { 0.0f, 2.0f, 0.0f }, { 0.0f, -4.0f, 0.0f }, copied);
		CHECK(control.hit, "control: the copied shape filter matches every body");
		b3DestroyWorld(world);
	}
}

// Filters as Box3DArea3D writes them.
static b3Filter godot_area_filter(uint32_t p_layer, uint32_t p_mask, bool p_monitorable) {
	b3Filter filter = b3DefaultFilter();
	filter.categoryBits = box3d_godot_area_category(p_layer, p_monitorable);
	filter.maskBits = box3d_godot_area_mask(p_mask);
	return filter;
}

static b3ShapeId create_godot_area_box(b3WorldId p_world, b3Vec3 p_position, float p_half_extent, uint32_t p_layer, uint32_t p_mask, bool p_monitorable) {
	b3BodyDef body_def = b3DefaultBodyDef();
	body_def.type = b3_kinematicBody;
	body_def.position = { p_position.x, p_position.y, p_position.z };
	b3BodyId body = b3CreateBody(p_world, &body_def);
	b3ShapeDef shape_def = godot_shape_def(godot_area_filter(p_layer, p_mask, p_monitorable), true);
	b3BoxHull box = b3MakeBoxHull(p_half_extent, p_half_extent, p_half_extent);
	return b3CreateHullShape(body, &shape_def, &box.base);
}

static bool sensor_has_visitor(b3ShapeId p_sensor, b3ShapeId p_visitor) {
	b3ShapeId visitors[16];
	int count = b3Shape_GetSensorData(p_sensor, visitors, 16);
	for (int i = 0; i < count && i < 16; i++) {
		if (B3_ID_EQUALS(visitors[i], p_visitor)) {
			return true;
		}
	}
	return false;
}

static void test_area_layer_and_mask_filtering() {
	// The rule itself: the area's mask against the other object's layer, nothing else.
	CHECK(box3d_godot_filters_interact(godot_area_filter(4, 2, false), godot_body_filter(2, 0)), "an area detects a body whose layer is in the area mask");
	CHECK(!box3d_godot_filters_interact(godot_area_filter(4, 2, false), godot_body_filter(4, 4)), "a body mask that contains the area layer is not enough");
	CHECK(!box3d_godot_filters_interact(godot_body_filter(4, 4), godot_area_filter(4, 2, false)), "the area rule does not depend on the order");
	CHECK(box3d_godot_filters_interact(godot_area_filter(4, 2, false), godot_area_filter(2, 0, true)), "an area detects a monitorable area whose layer is in its mask");
	CHECK(!box3d_godot_filters_interact(godot_area_filter(4, 2, false), godot_area_filter(2, 0, false)), "an area does not detect an area that is not monitorable");
	CHECK(!box3d_godot_filters_interact(godot_area_filter(2, 0, true), godot_area_filter(4, 2, false)), "an area with an empty mask detects nothing");

	// One watching area on layer 4 with mask 2, around two bodies and two smaller areas.
	b3WorldId world = create_test_world();
	b3World_SetGravity(world, b3Vec3_zero);
	b3World_SetCustomFilterCallback(world, box3d_godot_pair_filter, nullptr);
	b3ShapeId watcher = create_godot_area_box(world, { 0.0f, 0.0f, 0.0f }, 2.0f, 4, 2, false);
	b3ShapeId in_mask = create_godot_body_box(world, b3_dynamicBody, { -1.0f, 0.0f, 0.0f }, { 0.25f, 0.25f, 0.25f }, 2, 0);
	b3ShapeId not_in_mask = create_godot_body_box(world, b3_dynamicBody, { 1.0f, 0.0f, 0.0f }, { 0.25f, 0.25f, 0.25f }, 4, 4);
	b3ShapeId monitorable = create_godot_area_box(world, { 0.0f, 0.0f, 1.0f }, 0.25f, 2, 0, true);
	b3ShapeId hidden = create_godot_area_box(world, { 0.0f, 0.0f, -1.0f }, 0.25f, 2, 0, false);
	step_world(world, 4);

	CHECK(sensor_has_visitor(watcher, in_mask), "the area reports the body on a layer in its mask");
	CHECK(!sensor_has_visitor(watcher, not_in_mask), "the area ignores the body on a layer outside its mask");
	CHECK(sensor_has_visitor(watcher, monitorable), "the area reports the monitorable area on a layer in its mask");
	CHECK(!sensor_has_visitor(watcher, hidden), "the area ignores the area that is not monitorable");
	CHECK(!sensor_has_visitor(monitorable, in_mask) && !sensor_has_visitor(monitorable, watcher), "the area with an empty mask reports nothing");

	// Each "ignores" above has a twin that is reported. Show that the ignored shapes can be reported at all:
	// widen the watcher's mask to layer 4 and make the hidden area monitorable.
	b3Shape_SetFilter(watcher, godot_area_filter(4, 2 | 4, false), true);
	b3Shape_SetFilter(hidden, godot_area_filter(2, 0, true), true);
	step_world(world, 4);
	CHECK(sensor_has_visitor(watcher, not_in_mask), "the same body is reported once its layer is in the area mask");
	CHECK(sensor_has_visitor(watcher, hidden), "the same area is reported once it is monitorable");
	CHECK(sensor_has_visitor(watcher, in_mask), "the first body is still reported");
	b3DestroyWorld(world);
}

int main() {
	RUN_TEST(test_all_shapes_and_resting);
	RUN_TEST(test_concave_mesh_and_heightfield);
	RUN_TEST(test_areas_wind_explosions_conveyor_kinematic);
	RUN_TEST(test_joints_and_axis_locks);
	RUN_TEST(test_queries_mover_and_inertia);
	RUN_TEST(test_recording_replay_and_churn);
	RUN_TEST(test_body_layer_and_mask_filtering);
	RUN_TEST(test_area_layer_and_mask_filtering);

	std::printf("\nSummary: %d passed, %d failed\n", g_tests_passed, g_tests_failed);
	return g_tests_failed == 0 ? 0 : 1;
}
