// Proves Box2D native shape, chain, and contact API coverage: creating and updating all
// 5 shape types, every shape property/event/filter/material setter/getter round-trip,
// point test, ray cast, closest point, bounds, mass data, wind force, chain creation &
// surface materials, contact data validity & retrieval, and null/invalid ID safety.

#include "native/box2d_native_core.h"
#include "test_common.h"

#include <vector>

using namespace box2d_native;

static void test_shape_and_chain_invalid_ids() {
	const int64_t null_id = 0;
	b2ShapeId sout;
	b2ChainId cout;
	CHECK(!valid_shape(null_id, sout), "null shape invalid");
	CHECK(!valid_chain(null_id, cout), "null chain invalid");
	CHECK(safe_shape_get_type(null_id) == -1, "null shape type -1");
	CHECK(safe_shape_get_body(null_id) == 0, "null shape body 0");
	CHECK(safe_shape_get_world(null_id) == 0, "null shape world 0");
	CHECK(!safe_shape_is_sensor(null_id), "null shape sensor false");
	CHECK_NEAR(safe_shape_get_density(null_id), 0.0f, 1e-6f, "null shape density 0");
	CHECK_NEAR(safe_shape_get_friction(null_id), 0.0f, 1e-6f, "null shape friction 0");
	CHECK_NEAR(safe_shape_get_restitution(null_id), 0.0f, 1e-6f, "null shape restitution 0");
	CHECK(safe_shape_get_user_material(null_id) == 0, "null shape user material 0");
	CHECK(safe_shape_get_parent_chain(null_id) == 0, "null shape parent chain 0");
	CHECK(!b2Contact_IsValid(b2_nullContactId), "null contact id invalid");
}

static void test_shape_all_types_and_roundtrips() {
	b2WorldDef wdef = b2DefaultWorldDef();
	wdef.gravity = { 0.0f, 0.0f };
	b2WorldId world = b2CreateWorld(&wdef);

	b2BodyDef bdef = b2DefaultBodyDef();
	bdef.type = b2_dynamicBody;
	b2BodyId body = b2CreateBody(world, &bdef);
	b2ShapeDef sdef = b2DefaultShapeDef();
	sdef.density = 1.5f;

	// Circle
	b2Circle c = { { 0.0f, 0.0f }, 1.0f };
	b2ShapeId sc = b2CreateCircleShape(body, &sdef, &c);
	int64_t sc_id = pack_shape_id(sc);
	CHECK(safe_shape_get_type(sc_id) == b2_circleShape, "circle shape type");
	CHECK(safe_shape_get_body(sc_id) == pack_body_id(body), "shape body matches");
	CHECK(safe_shape_get_world(sc_id) == pack_world_id(world), "shape world matches");

	// Update circle geometry
	b2Circle c2 = { { 0.5f, 0.0f }, 2.0f };
	b2Shape_SetCircle(sc, &c2);
	b2Circle got_c = b2Shape_GetCircle(sc);
	CHECK_NEAR(got_c.radius, 2.0f, 1e-5f, "circle radius updated");
	CHECK_NEAR(got_c.center.x, 0.5f, 1e-5f, "circle center updated");

	// Density, friction, restitution, user material, surface material, filter
	b2Shape_SetDensity(sc, 3.5f, true);
	CHECK_NEAR(safe_shape_get_density(sc_id), 3.5f, 1e-5f, "density round-trip");
	b2Shape_SetFriction(sc, 0.85f);
	CHECK_NEAR(safe_shape_get_friction(sc_id), 0.85f, 1e-5f, "friction round-trip");
	b2Shape_SetRestitution(sc, 0.45f);
	CHECK_NEAR(safe_shape_get_restitution(sc_id), 0.45f, 1e-5f, "restitution round-trip");
	b2Shape_SetUserMaterial(sc, 4242);
	CHECK(safe_shape_get_user_material(sc_id) == 4242, "user material round-trip");

	b2SurfaceMaterial sm = b2DefaultSurfaceMaterial();
	sm.friction = 0.3f;
	sm.restitution = 0.7f;
	sm.rollingResistance = 0.1f;
	sm.tangentSpeed = 2.5f;
	sm.userMaterialId = 99;
	sm.customColor = 0x112233;
	b2Shape_SetSurfaceMaterial(sc, &sm);
	b2SurfaceMaterial got_sm = b2Shape_GetSurfaceMaterial(sc);
	CHECK_NEAR(got_sm.friction, 0.3f, 1e-5f, "surface mat friction");
	CHECK_NEAR(got_sm.restitution, 0.7f, 1e-5f, "surface mat restitution");
	CHECK_NEAR(got_sm.rollingResistance, 0.1f, 1e-5f, "surface mat rolling");
	CHECK_NEAR(got_sm.tangentSpeed, 2.5f, 1e-5f, "surface mat tangentSpeed");
	CHECK(got_sm.userMaterialId == 99, "surface mat userMaterialId");

	b2Filter f = b2DefaultFilter();
	f.categoryBits = 0x4;
	f.maskBits = 0xF;
	f.groupIndex = -3;
	b2Shape_SetFilter(sc, f);
	b2Filter got_f = b2Shape_GetFilter(sc);
	CHECK(got_f.categoryBits == 0x4 && got_f.maskBits == 0xF && got_f.groupIndex == -3, "filter round-trip");

	// Event toggles
	b2Shape_EnableSensorEvents(sc, true);
	CHECK(b2Shape_AreSensorEventsEnabled(sc), "sensor events enabled");
	b2Shape_EnableContactEvents(sc, true);
	CHECK(b2Shape_AreContactEventsEnabled(sc), "contact events enabled");
	b2Shape_EnablePreSolveEvents(sc, true);
	CHECK(b2Shape_ArePreSolveEventsEnabled(sc), "presolve events enabled");
	b2Shape_EnableHitEvents(sc, true);
	CHECK(b2Shape_AreHitEventsEnabled(sc), "hit events enabled");

	// Point test, ray cast, closest point, bounds, mass, wind
	CHECK(b2Shape_TestPoint(sc, { 0.5f, 0.0f }), "point inside circle");
	CHECK(!b2Shape_TestPoint(sc, { 10.0f, 0.0f }), "point outside circle");
	b2WorldCastOutput r = b2Shape_CastRay(sc, { -5.0f, 0.0f }, { 10.0f, 0.0f });
	CHECK(r.hit, "shape ray cast hits circle");
	b2Pos closest = b2Shape_GetClosestPoint(sc, { 10.5f, 0.0f });
	CHECK_NEAR(closest.x, 2.5f, 1e-3f, "closest point on circle perimeter");
	b2AABB sb = b2Shape_GetBounds(sc);
	CHECK(sb.upperBound.x - sb.lowerBound.x >= 3.9f, "shape bounds span diameter");
	b2MassData md = b2Shape_ComputeMassData(sc);
	CHECK(md.mass > 0.0f, "shape mass positive");
	// Box2D ignores wind until the world has been stepped once.
	b2World_Step(world, 1.0f / 60.0f, 4);
	b2Shape_ApplyWind(sc, { 10.0f, 0.0f }, 1.0f, 0.0f, true);
	b2World_Step(world, 1.0f / 60.0f, 4);
	CHECK(b2Body_GetLinearVelocity(body).x > 0.0f, "ApplyWind accelerates body");

	// Capsule, Segment, Polygon updates
	b2Capsule cap = { { 0.0f, -0.5f }, { 0.0f, 0.5f }, 0.3f };
	b2ShapeId scap = b2CreateCapsuleShape(body, &sdef, &cap);
	cap.radius = 0.6f;
	b2Shape_SetCapsule(scap, &cap);
	CHECK_NEAR(b2Shape_GetCapsule(scap).radius, 0.6f, 1e-5f, "capsule updated");

	b2Segment seg = { { -1.0f, 0.0f }, { 1.0f, 0.0f } };
	b2ShapeId sseg = b2CreateSegmentShape(body, &sdef, &seg);
	seg.point2.x = 2.0f;
	b2Shape_SetSegment(sseg, &seg);
	CHECK_NEAR(b2Shape_GetSegment(sseg).point2.x, 2.0f, 1e-5f, "segment updated");

	b2Polygon box = b2MakeBox(1.0f, 1.0f);
	b2ShapeId spoly = b2CreatePolygonShape(body, &sdef, &box);
	b2Polygon box2 = b2MakeBox(2.0f, 1.0f);
	b2Shape_SetPolygon(spoly, &box2);
	CHECK(b2Shape_GetPolygon(spoly).count == 4, "polygon updated");

	b2DestroyShape(spoly, true);
	CHECK(!b2Shape_IsValid(spoly), "destroyed shape invalid");

	// Chain segment standalone & Chain shape on static body
	b2BodyDef static_def = b2DefaultBodyDef();
	static_def.type = b2_staticBody;
	b2BodyId ground = b2CreateBody(world, &static_def);

	b2ChainSegment cs{};
	cs.ghost1 = { -2.0f, 0.0f };
	cs.segment = { { -1.0f, 0.0f }, { 1.0f, 0.0f } };
	cs.ghost2 = { 2.0f, 0.0f };
	cs.chainId = B2_NULL_INDEX;
	b2ShapeId scs = b2CreateChainSegmentShape(ground, &sdef, &cs);
	CHECK(b2Shape_GetType(scs) == b2_chainSegmentShape, "chain segment shape created");
	cs.segment.point2.x = 1.5f;
	b2Shape_SetChainSegment(scs, &cs);
	CHECK_NEAR(b2Shape_GetChainSegment(scs).segment.point2.x, 1.5f, 1e-5f, "chain segment updated");

	b2Vec2 chain_pts[4] = { { -5.0f, -2.0f }, { 5.0f, -2.0f }, { 5.0f, 2.0f }, { -5.0f, 2.0f } };
	b2ChainDef cdef = b2DefaultChainDef();
	cdef.points = chain_pts;
	cdef.pointCount = 4;
	cdef.isLoop = true;
	b2ChainId chain = b2CreateChain(ground, &cdef);
	CHECK(b2Chain_IsValid(chain), "chain valid");
	CHECK(pack_world_id(b2Chain_GetWorld(chain)) == pack_world_id(world), "chain world matches");
	CHECK(b2Chain_GetSegmentCount(chain) == 4, "loop chain has 4 segments");
	b2ShapeId segs[4];
	int got_segs = b2Chain_GetSegments(chain, segs, 4);
	CHECK(got_segs == 4, "chain get segments returns 4");
	CHECK(pack_chain_id(b2Shape_GetParentChain(segs[0])) == pack_chain_id(chain), "segment parent chain matches");

	b2SurfaceMaterial cm = b2DefaultSurfaceMaterial();
	cm.friction = 0.9f;
	b2Chain_SetAllSurfaceMaterials(chain, &cm);
	CHECK_NEAR(b2Chain_GetSurfaceMaterial(chain, 2).friction, 0.9f, 1e-5f, "chain all surface materials");
	cm.friction = 0.15f;
	b2Chain_SetSurfaceMaterial(chain, &cm, 1);
	CHECK_NEAR(b2Chain_GetSurfaceMaterial(chain, 1).friction, 0.15f, 1e-5f, "chain per-segment surface material");

	b2DestroyChain(chain);
	CHECK(!b2Chain_IsValid(chain), "destroyed chain invalid");

	b2DestroyWorld(world);
}

static void test_contact_data() {
	b2WorldDef wdef = b2DefaultWorldDef();
	wdef.gravity = { 0.0f, -10.0f };
	b2WorldId world = b2CreateWorld(&wdef);

	b2BodyDef gdef = b2DefaultBodyDef();
	gdef.position = { 0.0f, -1.0f };
	b2BodyId ground = b2CreateBody(world, &gdef);
	b2ShapeDef sdef = b2DefaultShapeDef();
	sdef.enableContactEvents = true;
	b2Polygon gbox = b2MakeBox(10.0f, 1.0f);
	b2CreatePolygonShape(ground, &sdef, &gbox);

	b2BodyDef ddef = b2DefaultBodyDef();
	ddef.type = b2_dynamicBody;
	ddef.position = { 0.0f, 0.5f };
	b2BodyId dyn = b2CreateBody(world, &ddef);
	b2Circle c = { { 0.0f, 0.0f }, 0.5f };
	b2ShapeId dshape = b2CreateCircleShape(dyn, &sdef, &c);

	for (int i = 0; i < 15; ++i) {
		b2World_Step(world, 1.0f / 60.0f, 4);
	}

	int cap = b2Shape_GetContactCapacity(dshape);
	CHECK(cap >= 1, "resting circle has contact capacity >= 1");
	std::vector<b2ContactData> contacts(static_cast<size_t>(cap));
	int count = b2Shape_GetContactData(dshape, contacts.data(), cap);
	CHECK(count >= 1, "resting circle has contact data");
	CHECK(b2Contact_IsValid(contacts[0].contactId), "contact id valid");
	b2ContactData fetched = b2Contact_GetData(contacts[0].contactId);
	CHECK(fetched.manifold.pointCount >= 1, "contact manifold has points");

	b2DestroyWorld(world);
}

int main() {
	RUN_TEST(test_shape_and_chain_invalid_ids);
	RUN_TEST(test_shape_all_types_and_roundtrips);
	RUN_TEST(test_contact_data);
	TEST_SUMMARY("native_shape_test");
}
