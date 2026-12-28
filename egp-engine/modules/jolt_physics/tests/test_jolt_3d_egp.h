/**************************************************************************/
/*  test_jolt_3d_egp.h                                                    */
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

#include "../jolt_physics_server_3d.h"

#include "core/crypto/crypto_core.h"
#include "core/object/callable_mp.h"
#include "core/os/thread.h"
#include "core/string/print_string.h"
#include "core/templates/hashfuncs.h"
#include "core/templates/local_vector.h"
#include "servers/physics_3d/physics_server_3d.h"
#include "servers/physics_3d/physics_server_3d_manager.h"
#include "servers/physics_3d/queries/physics_shape_query_parameters_3d.h"
#include "tests/test_macros.h"

// EGP extras of the Jolt Physics 3D server (PLAN-B 6.9, PLAN-C D4), the 3D side of the 2D tests T-EGP1 to T-EGP6 and
// the T-DET gate. Test headers are compiled into tests/test_main.cpp, which has no Jolt include paths: only the server
// header (which stays Jolt-free) is included, and the space state's shape casts are called through ClassDB.
// The EGP methods are called on the server itself: the scope's server is a PhysicsServer3DWrapMT around it.
namespace TestJolt3DEgp {

inline constexpr real_t STEP = real_t(1.0 / 60.0);

inline bool is_near(real_t p_a, real_t p_b, real_t p_tolerance = real_t(0.001)) {
	return Math::abs(p_a - p_b) <= p_tolerance;
}

inline bool is_near(const Vector3 &p_a, const Vector3 &p_b, real_t p_tolerance = real_t(0.001)) {
	return is_near(p_a.x, p_b.x, p_tolerance) && is_near(p_a.y, p_b.y, p_tolerance) && is_near(p_a.z, p_b.z, p_tolerance);
}

// A fresh Jolt 3D server with one active space. Gravity and damping start at zero so that motion is exactly what a
// test sets; a test that wants other values sets them through `set_default_area`.
class ServerScope {
public:
	PhysicsServer3D *server = nullptr;
	RID space;

	// Everything a test makes through the scope is freed with it, bodies before shapes, so nothing leaks.
	LocalVector<RID> bodies;
	LocalVector<RID> shapes;

	// False when the scope works in a server that is already running and must outlive it.
	bool owns_server = true;

	ServerScope() {
		server = PhysicsServer3DManager::get_singleton()->new_server(PhysicsServer3DManager::JOLT_PHYSICS_NAME);
		REQUIRE_OR_RETURN(server != nullptr, "The Jolt Physics 3D server is not registered.");

		server->init();
		_make_space();
	}

	// For [SceneTree] cases, which already have a server: destroying a second one would clear
	// PhysicsServer3D::get_singleton(), which the SceneTree's World3D needs when it is freed.
	explicit ServerScope(PhysicsServer3D *p_running_server) {
		server = p_running_server;
		owns_server = false;
		REQUIRE_OR_RETURN(server != nullptr, "The [SceneTree] case has no Physics 3D server.");

		_make_space();
	}

	void _make_space() {
		space = server->space_create();
		server->space_set_active(space, true);

		set_default_area(Vector3(0, -1, 0), real_t(0.0), real_t(0.0), real_t(0.0));
	}

	~ServerScope() {
		if (server == nullptr) {
			return;
		}
		for (uint32_t i = bodies.size(); i > 0; i--) {
			server->free_rid(bodies[i - 1]);
		}
		for (uint32_t i = shapes.size(); i > 0; i--) {
			server->free_rid(shapes[i - 1]);
		}
		server->free_rid(space);
		if (owns_server) {
			server->finish();
			memdelete(server);
		}
	}

	void set_default_area(const Vector3 &p_gravity_vector, real_t p_gravity, real_t p_linear_damp, real_t p_angular_damp) {
		server->area_set_param(space, PS3DE::AREA_PARAM_GRAVITY_VECTOR, p_gravity_vector);
		server->area_set_param(space, PS3DE::AREA_PARAM_GRAVITY, p_gravity);
		server->area_set_param(space, PS3DE::AREA_PARAM_LINEAR_DAMP, p_linear_damp);
		server->area_set_param(space, PS3DE::AREA_PARAM_ANGULAR_DAMP, p_angular_damp);
	}

	void step(int p_count = 1, real_t p_step = STEP) {
		for (int i = 0; i < p_count; i++) {
			server->step(p_step);
			server->flush_queries();
		}
	}

	RID add_body(PS3DE::BodyMode p_mode, const Transform3D &p_transform, RID p_shape = RID()) {
		const RID body = server->body_create();
		server->body_set_mode(body, p_mode);

		if (p_shape.is_valid()) {
			server->body_add_shape(body, p_shape);
		}

		server->body_set_state(body, PS3DE::BODY_STATE_TRANSFORM, p_transform);
		server->body_set_space(body, space);
		bodies.push_back(body);
		return body;
	}

	RID sphere(real_t p_radius) {
		const RID shape = server->sphere_shape_create();
		server->shape_set_data(shape, p_radius);
		shapes.push_back(shape);
		return shape;
	}

	RID box(const Vector3 &p_half_extents) {
		const RID shape = server->box_shape_create();
		server->shape_set_data(shape, p_half_extents);
		shapes.push_back(shape);
		return shape;
	}

	Transform3D get_transform(RID p_body) const {
		return server->body_get_state(p_body, PS3DE::BODY_STATE_TRANSFORM);
	}

	Vector3 get_linear_velocity(RID p_body) const {
		return server->body_get_state(p_body, PS3DE::BODY_STATE_LINEAR_VELOCITY);
	}

	Vector3 get_angular_velocity(RID p_body) const {
		return server->body_get_state(p_body, PS3DE::BODY_STATE_ANGULAR_VELOCITY);
	}
};

// Hashes the exact bits of each body's transform and velocities, in the order given.
inline uint32_t hash_body_states(const ServerScope &p_scope, const LocalVector<RID> &p_bodies) {
	uint32_t hash = HASH_MURMUR3_SEED;

	for (const RID &body : p_bodies) {
		const Transform3D transform = p_scope.get_transform(body);
		const Vector3 linear_velocity = p_scope.get_linear_velocity(body);
		const Vector3 angular_velocity = p_scope.get_angular_velocity(body);

		const real_t values[] = {
			transform.basis.rows[0].x, transform.basis.rows[0].y, transform.basis.rows[0].z,
			transform.basis.rows[1].x, transform.basis.rows[1].y, transform.basis.rows[1].z,
			transform.basis.rows[2].x, transform.basis.rows[2].y, transform.basis.rows[2].z,
			transform.origin.x, transform.origin.y, transform.origin.z,
			linear_velocity.x, linear_velocity.y, linear_velocity.z,
			angular_velocity.x, angular_velocity.y, angular_velocity.z
		};

		hash = hash_murmur3_buffer(values, static_cast<int64_t>(sizeof(values)), hash);
	}

	return hash;
}

inline JoltPhysicsServer3D *jolt_server() {
	JoltPhysicsServer3D *server = JoltPhysicsServer3D::get_singleton();
	REQUIRE_OR_RETURN_VALUE(server != nullptr, "No Jolt Physics 3D server exists.", nullptr);
	return server;
}

// Frees an area when its test ends, also when a requirement ends the test early. Made after the scope, so the area is
// freed before the bodies, shapes and space the scope frees, as the tests did by hand.
struct FreeAreaAtEnd {
	PhysicsServer3D *server = nullptr;
	const RID &area;

	FreeAreaAtEnd(PhysicsServer3D *p_server, const RID &p_area) :
			server(p_server), area(p_area) {}
	~FreeAreaAtEnd() {
		if (server != nullptr && area.is_valid()) {
			server->free_rid(area);
		}
	}
};

// Counts of callbacks, reset by each test that reads them.
inline int area_monitor_calls = 0;
inline int state_sync_calls = 0;

inline void count_area_monitor(const Variant &, const Variant &, const Variant &, const Variant &, const Variant &) {
	area_monitor_calls++;
}

inline void count_state_sync(const Variant &) {
	state_sync_calls++;
}

// An area with its own gravity, where the spheres of `build_rollback_scene` pass through.
inline RID add_rollback_area(ServerScope &p_scope) {
	const RID area = p_scope.server->area_create();
	p_scope.server->area_add_shape(area, p_scope.box(Vector3(real_t(1.5), real_t(5.0), real_t(2.0))));
	p_scope.server->area_set_transform(area, Transform3D(Basis(), Vector3(real_t(-1.5), real_t(3.0), real_t(0.0))));
	p_scope.server->area_set_param(area, PS3DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE, PS3DE::AREA_SPACE_OVERRIDE_REPLACE);
	p_scope.server->area_set_param(area, PS3DE::AREA_PARAM_GRAVITY, real_t(2.0));
	p_scope.server->area_set_monitor_callback(area, callable_mp_static(&count_area_monitor));
	p_scope.server->area_set_space(area, p_scope.space);
	return area;
}

// A floor, a stack of boxes, a few spheres thrown at it and an area with its own gravity that the spheres pass
// through, with Earth gravity and Godot's default damping. With `p_area_first` the area is made before the bodies, so
// its body ID comes first, while a snapshot holds the bodies first.
inline LocalVector<RID> build_rollback_scene(ServerScope &p_scope, RID &r_area, bool p_area_first = false) {
	p_scope.set_default_area(Vector3(0, -1, 0), real_t(9.8), real_t(0.1), real_t(0.1));

	if (p_area_first) {
		r_area = add_rollback_area(p_scope);
	}

	const RID floor_shape = p_scope.box(Vector3(50, 1, 50));
	p_scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(Basis(), Vector3(0, -1, 0)), floor_shape);

	LocalVector<RID> bodies;

	const RID box_shape = p_scope.box(Vector3(real_t(0.5), real_t(0.5), real_t(0.5)));
	for (int i = 0; i < 4; i++) {
		bodies.push_back(p_scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(Basis(), Vector3(0, real_t(0.5) + real_t(i) * real_t(1.01), 0)), box_shape));
	}

	const RID sphere_shape = p_scope.sphere(real_t(0.3));
	for (int i = 0; i < 3; i++) {
		const RID sphere = p_scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(Basis(), Vector3(real_t(-4.0) - real_t(i) * real_t(0.8), real_t(3.0), real_t(i) * real_t(0.2))), sphere_shape);
		p_scope.server->body_set_state(sphere, PS3DE::BODY_STATE_LINEAR_VELOCITY, Vector3(real_t(4.0) + real_t(i) * real_t(0.5), real_t(2.0), real_t(0.0)));
		p_scope.server->body_set_constant_force(sphere, Vector3(real_t(0.2) + real_t(i) * real_t(0.1), real_t(0.0), real_t(0.0)));
		bodies.push_back(sphere);
	}

	if (!p_area_first) {
		r_area = add_rollback_area(p_scope);
	}

	return bodies;
}

TEST_CASE("[Modules][JoltPhysics] T-EGP1 3D: a restored snapshot replays exactly, and the restore fires nothing") {
	bool area_first = false;
	SUBCASE("The area made after the bodies") {
		area_first = false;
	}
	SUBCASE("The area made before the bodies, so its body ID comes first") {
		area_first = true;
	}

	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	JoltPhysicsServer3D *jolt = jolt_server();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 3D server exists.");

	RID area;
	const FreeAreaAtEnd free_area(scope.server, area);
	const LocalVector<RID> bodies = build_rollback_scene(scope, area, area_first);
	for (const RID &body : bodies) {
		scope.server->body_set_state_sync_callback(body, callable_mp_static(&count_state_sync));
	}

	area_monitor_calls = 0;
	scope.step(30);
	CHECK_MESSAGE(area_monitor_calls > 0, "The spheres are in the area when the snapshot is taken.");

	const PackedByteArray snapshot = jolt->space_snapshot(scope.space);
	REQUIRE_OR_RETURN(!snapshot.is_empty(), "The snapshot was not taken.");
	const uint64_t hash_at_snapshot = jolt->space_get_state_hash(scope.space);

	scope.step(120);
	const uint64_t hash_after_first_run = jolt->space_get_state_hash(scope.space);
	const uint32_t bodies_after_first_run = hash_body_states(scope, bodies);

	CHECK(hash_after_first_run != hash_at_snapshot);

	area_monitor_calls = 0;
	state_sync_calls = 0;

	CHECK(jolt->space_restore(scope.space, snapshot));

	CHECK(area_monitor_calls == 0);
	CHECK(state_sync_calls == 0);
	CHECK(jolt->space_get_state_hash(scope.space) == hash_at_snapshot);

	scope.step(120);

	CHECK(jolt->space_get_state_hash(scope.space) == hash_after_first_run);
	CHECK(hash_body_states(scope, bodies) == bodies_after_first_run);
}

TEST_CASE("[Modules][JoltPhysics] T-EGP2 3D: restore refuses a snapshot of another topology and leaves the space as it is") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	JoltPhysicsServer3D *jolt = jolt_server();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 3D server exists.");

	RID area;
	const FreeAreaAtEnd free_area(scope.server, area);
	const LocalVector<RID> bodies = build_rollback_scene(scope, area);
	scope.step(10);

	const PackedByteArray snapshot = jolt->space_snapshot(scope.space);
	// The subcases below read and change its header and checksum (the last 8 bytes).
	constexpr int64_t HEADER_SIZE = 40;
	constexpr int64_t CHECKSUM_SIZE = 8;
	REQUIRE_OR_RETURN(snapshot.size() >= HEADER_SIZE + CHECKSUM_SIZE, "The snapshot is shorter than its header and checksum.");
	const uint64_t hash_at_snapshot = jolt->space_get_state_hash(scope.space);
	scope.step(10);
	const uint64_t hash_before = jolt->space_get_state_hash(scope.space);

	SUBCASE("A snapshot of another space") {
		const RID other_space = scope.server->space_create();
		const PackedByteArray other_snapshot = jolt->space_snapshot(other_space);
		CHECK_FALSE(jolt->space_restore(scope.space, other_snapshot));
		CHECK_FALSE(jolt->space_restore(other_space, snapshot));
		scope.server->free_rid(other_space);
	}

	SUBCASE("A body was added") {
		scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(Basis(), Vector3(20, 5, 0)), scope.sphere(real_t(0.5)));
		scope.step(1);
		const uint64_t hash_with_body = jolt->space_get_state_hash(scope.space);
		CHECK_FALSE(jolt->space_restore(scope.space, snapshot));
		CHECK(jolt->space_get_state_hash(scope.space) == hash_with_body);
	}

	SUBCASE("A shape changed") {
		scope.server->shape_set_data(scope.shapes[1], Vector3(real_t(0.6), real_t(0.5), real_t(0.5)));
		CHECK_FALSE(jolt->space_restore(scope.space, snapshot));
	}

	SUBCASE("A body mode changed") {
		scope.server->body_set_mode(bodies[0], PS3DE::BODY_MODE_KINEMATIC);
		CHECK_FALSE(jolt->space_restore(scope.space, snapshot));
	}

	SUBCASE("A collision layer changed") {
		scope.server->body_set_collision_layer(bodies[1], 2);
		CHECK_FALSE(jolt->space_restore(scope.space, snapshot));
	}

	SUBCASE("Damaged bytes") {
		ERR_PRINT_OFF;

		PackedByteArray flipped = snapshot;
		flipped.set(flipped.size() / 2, static_cast<uint8_t>(flipped[flipped.size() / 2] ^ 0x5a));
		CHECK_FALSE(jolt->space_restore(scope.space, flipped));

		PackedByteArray truncated = snapshot;
		truncated.resize(truncated.size() - 9);
		CHECK_FALSE(jolt->space_restore(scope.space, truncated));

		CHECK_FALSE(jolt->space_restore(scope.space, PackedByteArray()));

		PackedByteArray garbage;
		garbage.resize(snapshot.size());
		garbage.fill(0x11);
		CHECK_FALSE(jolt->space_restore(scope.space, garbage));

		ERR_PRINT_ON;

		CHECK(jolt->space_get_state_hash(scope.space) == hash_before);
	}

	SUBCASE("An object refuses its part after Jolt's part is written") {
		// A snapshot that passes the checksum and the stamp, with the first object's body ID in the object section changed:
		// Jolt's state is written before the object section is read, and must be put back.
		PackedByteArray tampered = snapshot;
		uint8_t *data = tampered.ptrw();

		uint64_t jolt_size = 0;
		memcpy(&jolt_size, data + 24, sizeof(jolt_size));
		// Compared unsigned, so a size past INT64_MAX in a damaged header cannot pass; the snapshot holds at least its header
		// and checksum, so the room is not negative.
		const uint64_t object_room = static_cast<uint64_t>(tampered.size() - HEADER_SIZE - CHECKSUM_SIZE);
		REQUIRE_OR_RETURN(object_room >= 4 && jolt_size <= object_room - 4, "The snapshot is too short to hold an object's part.");
		data[HEADER_SIZE + static_cast<int64_t>(jolt_size)] ^= 0x01;

		const int64_t checksum_at = tampered.size() - CHECKSUM_SIZE;
		unsigned char digest[32];
		REQUIRE_OR_RETURN(CryptoCore::sha256(data, static_cast<size_t>(checksum_at), digest) == OK, "The checksum could not be made again.");
		memcpy(data + checksum_at, digest, CHECKSUM_SIZE);

		ERR_PRINT_OFF;
		CHECK_FALSE(jolt->space_restore(scope.space, tampered));
		ERR_PRINT_ON;

		CHECK(jolt->space_get_state_hash(scope.space) == hash_before);
	}

	SUBCASE("The same topology restores") {
		CHECK(jolt->space_restore(scope.space, snapshot));
		CHECK(jolt->space_get_state_hash(scope.space) == hash_at_snapshot);
	}
}

inline JoltPhysicsServer3D *nested_step_server = nullptr;
inline RID nested_step_space;
inline int nested_step_attempts = 0;
inline int nested_step_accepted = 0;

inline void try_nested_step(const Variant &) {
	nested_step_attempts++;
	if (nested_step_server->space_step(nested_step_space, STEP)) {
		nested_step_accepted++;
	}
}

TEST_CASE("[Modules][JoltPhysics] T-EGP3 3D: space_step runs one full tick and refuses nesting and bad steps") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	JoltPhysicsServer3D *jolt = jolt_server();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 3D server exists.");

	// An inactive space: only space_step moves it.
	scope.server->space_set_active(scope.space, false);

	const RID body = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(), scope.sphere(real_t(0.5)));
	scope.server->body_set_state(body, PS3DE::BODY_STATE_LINEAR_VELOCITY, Vector3(6, 0, 0));

	state_sync_calls = 0;
	scope.server->body_set_state_sync_callback(body, callable_mp_static(&count_state_sync));

	CHECK(jolt->space_step(scope.space, STEP));
	CHECK(is_near(scope.get_transform(body).origin.x, real_t(0.1)));
	CHECK_MESSAGE(state_sync_calls == 1, "space_step runs the body's callbacks once.");

	ERR_PRINT_OFF;
	CHECK_FALSE(jolt->space_step(scope.space, real_t(0.0)));
	CHECK_FALSE(jolt->space_step(scope.space, real_t(-1.0)));
	CHECK_FALSE(jolt->space_step(scope.space, real_t(Math::NaN)));
	CHECK_FALSE(jolt->space_step(scope.space, real_t(Math::INF)));

	nested_step_server = jolt;
	nested_step_space = scope.space;
	nested_step_attempts = 0;
	nested_step_accepted = 0;
	scope.server->body_set_state_sync_callback(body, callable_mp_static(&try_nested_step));

	CHECK(jolt->space_step(scope.space, STEP));
	ERR_PRINT_ON;

	CHECK(nested_step_attempts == 1);
	CHECK(nested_step_accepted == 0);
	CHECK(is_near(scope.get_transform(body).origin.x, real_t(0.2)));
}

TEST_CASE("[Modules][JoltPhysics] T-EGP4 3D: user data survives a restore, and move events list exactly the bodies that moved") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	JoltPhysicsServer3D *jolt = jolt_server();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 3D server exists.");

	const RID shape = scope.sphere(real_t(0.5));
	const RID moving = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(Basis(), Vector3(0, 0, 0)), shape);
	const RID turning = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(Basis(), Vector3(10, 0, 0)), shape);
	const RID resting = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(Basis(), Vector3(20, 0, 0)), shape);
	const RID wall = scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(Basis(), Vector3(30, 0, 0)), shape);

	scope.server->body_set_state(moving, PS3DE::BODY_STATE_LINEAR_VELOCITY, Vector3(3, 0, 0));
	scope.server->body_set_state(turning, PS3DE::BODY_STATE_ANGULAR_VELOCITY, Vector3(0, 0, 1));

	jolt->body_set_user_data(moving, 703);
	jolt->body_set_user_data(turning, "turning");
	jolt->body_set_user_data(wall, 9);
	CHECK(jolt->body_get_user_data(resting).get_type() == Variant::NIL);

	const PackedByteArray snapshot = jolt->space_snapshot(scope.space);

	scope.step();

	const Array events = jolt->space_get_body_move_events(scope.space);
	REQUIRE_OR_RETURN(events.size() == 4, "The move events should list two bodies, two entries each.");
	CHECK(int(events[0]) == 703);
	CHECK(Transform3D(events[1]) == scope.get_transform(moving));
	CHECK(String(events[2]) == "turning");
	CHECK(Transform3D(events[3]) == scope.get_transform(turning));

	// Setting a transform is not a move made by the step.
	scope.server->body_set_state(resting, PS3DE::BODY_STATE_TRANSFORM, Transform3D(Basis(), Vector3(25, 0, 0)));
	scope.server->body_set_state(moving, PS3DE::BODY_STATE_LINEAR_VELOCITY, Vector3());
	scope.server->body_set_state(turning, PS3DE::BODY_STATE_ANGULAR_VELOCITY, Vector3());
	scope.step();
	CHECK(jolt->space_get_body_move_events(scope.space).is_empty());

	jolt->body_set_user_data(moving, 704);
	CHECK(jolt->space_restore(scope.space, snapshot));
	CHECK(int(jolt->body_get_user_data(moving)) == 704);
	CHECK(String(jolt->body_get_user_data(turning)) == "turning");

	jolt->body_set_user_data(moving, Variant());
	CHECK(jolt->body_get_user_data(moving).get_type() == Variant::NIL);
}

TEST_CASE("[Modules][JoltPhysics] T-EGP5 3D: cast_shape and cast_shape_all report the nearest hits in order and honour exclusion") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	const RID box = scope.box(Vector3(1, 3, 3));
	const RID first = scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(Basis(), Vector3(10, 0, 0)), box);
	const RID second = scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(Basis(), Vector3(20, 0, 0)), box);
	scope.step();

	// The space state's class is not visible here (its header includes Jolt), so the casts go through ClassDB.
	PhysicsDirectSpaceState3D *state = scope.server->space_get_direct_state(scope.space);
	REQUIRE_OR_RETURN(state != nullptr, "The space has no direct state.");
	REQUIRE_OR_RETURN(state->is_class("JoltPhysicsDirectSpaceState3D"), "The direct state is not Jolt's.");

	Ref<PhysicsShapeQueryParameters3D> query;
	query.instantiate();
	query->set_shape_rid(scope.sphere(real_t(0.8)));
	query->set_motion(Vector3(30, 0, 0));

	const Dictionary closest = state->call("cast_shape", query);
	REQUIRE_OR_RETURN(closest.has("rid"), "The cast found no hit.");
	CAPTURE(closest); // Printed with any failed check below, so a report shows the values.
	CHECK(RID(closest["rid"]) == first);
	CHECK(is_near(Vector3(closest["destination"]).x, real_t(8.2), real_t(0.05)));
	CHECK(is_near(Vector3(closest["normal"]), Vector3(-1, 0, 0), real_t(0.01)));

	const Array all = state->call("cast_shape_all", query, 4);
	REQUIRE_OR_RETURN(all.size() == 2, "cast_shape_all returned the wrong number of hits.");
	CHECK(RID(Dictionary(all[0])["rid"]) == first);
	CHECK(RID(Dictionary(all[1])["rid"]) == second);

	TypedArray<RID> exclude;
	exclude.push_back(first);
	query->set_exclude(exclude);

	const Dictionary excluded = state->call("cast_shape", query);
	REQUIRE_OR_RETURN(excluded.has("rid"), "The cast found no hit.");
	CAPTURE(excluded); // Printed with any failed check below, so a report shows the values.
	CHECK(RID(excluded["rid"]) == second);

	const Array filtered = state->call("cast_shape_all", query, 4);
	REQUIRE_OR_RETURN(filtered.size() == 1, "cast_shape_all returned the wrong number of hits.");
	CHECK(RID(Dictionary(filtered[0])["rid"]) == second);

	CHECK(Array(state->call("cast_shape_all", query, 0)).is_empty());

	query->set_motion(Vector3(0, 30, 0));
	CHECK(Dictionary(state->call("cast_shape", query)).is_empty());
}

TEST_CASE("[Modules][JoltPhysics] T-EGP5b 3D: cast_shape finds the object a cast stops at: thin walls, multi-shape bodies, crowds") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	PhysicsDirectSpaceState3D *state = scope.server->space_get_direct_state(scope.space);
	REQUIRE_OR_RETURN(state != nullptr, "The space has no direct state.");

	Ref<PhysicsShapeQueryParameters3D> query;
	query.instantiate();

	SUBCASE("A long cast into a thin wall") {
		// The overlap probe is a fixed distance past the stop, not a fraction of the 1000 m motion.
		const RID wall = scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(Basis(), Vector3(500, 0, 0)), scope.box(Vector3(real_t(0.01), 3, 3)));
		scope.step();

		query->set_shape_rid(scope.sphere(real_t(0.5)));
		query->set_motion(Vector3(1000, 0, 0));

		const Dictionary hit = state->call("cast_shape", query);
		REQUIRE_OR_RETURN(hit.has("rid"), "The cast found no hit.");
		CAPTURE(hit); // Printed with any failed check below, so a report shows the values.
		CHECK(RID(hit["rid"]) == wall);
		CHECK(is_near(Vector3(hit["destination"]).x, real_t(499.49), real_t(0.05)));

		const Array all = state->call("cast_shape_all", query, 4);
		REQUIRE_OR_RETURN(all.size() == 1, "cast_shape_all returned the wrong number of hits.");
		CHECK(RID(Dictionary(all[0])["rid"]) == wall);
	}

	SUBCASE("A cast onto the seam between two shapes of one body") {
		// Both shapes are candidates with the same RID; the body must not exclude itself.
		const RID half = scope.box(Vector3(1, 1, 3));
		scope.server->shape_set_margin(half, 0); // Upstream Jolt rounds box edges by the margin; a sharp box keeps the seam flat.
		const RID body = scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(Basis(), Vector3(10, 0, 0)), half);
		scope.server->body_set_shape_transform(body, 0, Transform3D(Basis(), Vector3(0, -1, 0)));
		scope.server->body_add_shape(body, half, Transform3D(Basis(), Vector3(0, 1, 0)));
		scope.step();

		query->set_shape_rid(scope.sphere(real_t(0.5)));
		query->set_motion(Vector3(30, 0, 0));

		const Dictionary hit = state->call("cast_shape", query);
		REQUIRE_OR_RETURN(hit.has("rid"), "The cast found no hit.");
		CAPTURE(hit); // Printed with any failed check below, so a report shows the values.
		CHECK(RID(hit["rid"]) == body);
		CHECK(is_near(Vector3(hit["destination"]).x, real_t(8.5), real_t(0.05)));
		CHECK(is_near(Vector3(hit["normal"]), Vector3(-1, 0, 0), real_t(0.05)));

		const Array all = state->call("cast_shape_all", query, 4);
		REQUIRE_OR_RETURN(all.size() == 1, "cast_shape_all returned the wrong number of hits.");
		CHECK(RID(Dictionary(all[0])["rid"]) == body);
	}

	SUBCASE("A cast onto the seam between two rounded boxes of one body, as in upstream Jolt") {
		// Upstream Godot's Jolt module rounds a box's edges: JoltBoxShape3D::_build (jolt_box_shape_3d.cpp:40) sets the
		// convex radius to MIN(margin, min_half_extent * collision_margin_fraction), 0.04 m with the default Shape3D margin.
		// The two rounded edges leave a notch at the seam. Each is a cylinder of radius 0.04 around (9.04, +-0.04), so the
		// 0.5 sphere first touches one when its centre is 0.54 from that axis, at x = 9.04 - sqrt(0.54^2 - 0.04^2) =
		// 8.501484. The cast does not find that point exactly: _cast_motion_impl bisects the motion in
		// CLAMP(int(log2(1000 * 30)), 4, 16) = 14 steps (jolt_physics_direct_space_state_3d.cpp:115 at 858acc2f0^), a bracket
		// of 30 / 2^14 = 1.83e-3 m. Bisecting in floats gives the safe end 8.499756 as the destination, and the normal is
		// rest_info's at the unsafe end, x = 8.501587: (-0.997252, -+0.074088), from the edge's axis to the centre.
		// Which edge is hit first is a tie broken by rounding, so the sign of y is not checked. A change in upstream's
		// rounding or in the bisection shows here.
		const RID half = scope.box(Vector3(1, 1, 3));
		const RID body = scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(Basis(), Vector3(10, 0, 0)), half);
		scope.server->body_set_shape_transform(body, 0, Transform3D(Basis(), Vector3(0, -1, 0)));
		scope.server->body_add_shape(body, half, Transform3D(Basis(), Vector3(0, 1, 0)));
		scope.step();

		query->set_shape_rid(scope.sphere(real_t(0.5)));
		query->set_motion(Vector3(30, 0, 0));

		const Dictionary hit = state->call("cast_shape", query);
		REQUIRE_OR_RETURN(hit.has("rid"), "The cast found no hit.");
		CAPTURE(hit);
		CHECK(RID(hit["rid"]) == body);
		const real_t destination_x = Vector3(hit["destination"]).x;
		const Vector3 normal = hit["normal"];
		CHECK(is_near(destination_x, real_t(8.499756), real_t(1.0e-5)));
		CHECK(is_near(Vector3(normal.x, Math::abs(normal.y), normal.z), Vector3(real_t(-0.997252), real_t(0.074088), 0), real_t(1.0e-5)));
	}

	SUBCASE("More than one batch of candidates where the cast stops") {
		// The wall and 80 small bodies have their faces flush, so all of them are candidates where the cast stops (more
		// than the 64 one query reports) and the cast cannot tell their stops apart. Equal stops go to the lowest RID, so
		// the wall, made first, is the hit whichever batch the broad phase lists it in.
		const RID wall = scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(Basis(), Vector3(10, 0, 0)), scope.box(Vector3(real_t(0.1), 3, 3)));
		const RID speck = scope.box(Vector3(real_t(0.05), real_t(0.05), real_t(0.05)));
		for (int i = 0; i < 80; i++) {
			const real_t y = real_t(-0.4) + real_t(i % 9) * real_t(0.1);
			const real_t z = real_t(-0.4) + real_t(i / 9) * real_t(0.1);
			scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(Basis(), Vector3(real_t(9.95), y, z)), speck);
		}
		scope.step();

		query->set_shape_rid(scope.box(Vector3(real_t(0.5), real_t(0.5), real_t(0.5))));
		query->set_motion(Vector3(30, 0, 0));

		const Dictionary hit = state->call("cast_shape", query);
		REQUIRE_OR_RETURN(hit.has("rid"), "The cast found no hit.");
		CAPTURE(hit); // Printed with any failed check below, so a report shows the values.
		CHECK(RID(hit["rid"]) == wall);
		CHECK(is_near(Vector3(hit["destination"]).x, real_t(9.4), real_t(0.05)));

		const Array all = state->call("cast_shape_all", query, 1);
		REQUIRE_OR_RETURN(all.size() == 1, "cast_shape_all returned the wrong number of hits.");
		CHECK(RID(Dictionary(all[0])["rid"]) == wall);
	}
}

inline JoltPhysicsServer3D *free_server = nullptr;
inline RID free_target;
inline RID free_target_shape;

inline void free_from_thread(void *) {
	free_server->free_rid(free_target);
}

inline void free_from_callback(const Variant &) {
	free_server->free_rid(free_target);
	free_server->free_rid(free_target_shape);
}

TEST_CASE("[Modules][JoltPhysics] T-EGP6 3D: free_rid from a worker thread or a callback waits for the next flush") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	JoltPhysicsServer3D *jolt = jolt_server();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 3D server exists.");
	free_server = jolt;

	// Made outside the scope's lists: the test frees them itself.
	const RID shape = scope.server->sphere_shape_create();
	scope.server->shape_set_data(shape, real_t(0.5));

	SUBCASE("From a worker thread") {
		free_target = scope.server->body_create();
		scope.server->body_add_shape(free_target, shape);
		scope.server->body_set_space(free_target, scope.space);
		jolt->body_set_user_data(free_target, 1);

		Thread thread;
		thread.start(&free_from_thread, nullptr);
		thread.wait_to_finish();

		CHECK_MESSAGE(int(jolt->body_get_user_data(free_target)) == 1, "The free waits.");

		scope.step();

		ERR_PRINT_OFF;
		CHECK_MESSAGE(jolt->body_get_user_data(free_target).get_type() == Variant::NIL, "The body is freed at the flush.");
		ERR_PRINT_ON;

		scope.server->free_rid(shape);
	}

	SUBCASE("From the body's own callback, with its shape") {
		free_target = scope.server->body_create();
		free_target_shape = shape;
		scope.server->body_add_shape(free_target, shape);
		scope.server->body_set_space(free_target, scope.space);
		scope.server->body_set_state(free_target, PS3DE::BODY_STATE_LINEAR_VELOCITY, Vector3(1, 0, 0));
		scope.server->body_set_state_sync_callback(free_target, callable_mp_static(&free_from_callback));
		jolt->body_set_user_data(free_target, 2);

		scope.step();

		ERR_PRINT_OFF;
		CHECK(jolt->body_get_user_data(free_target).get_type() == Variant::NIL);
		ERR_PRINT_ON;

		// The space still steps after the frees.
		scope.step(2);
	}
}

TEST_CASE("[Modules][JoltPhysics] T-EGP7 3D: a restore puts back constant forces and kinematic targets") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	JoltPhysicsServer3D *jolt = jolt_server();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 3D server exists.");

	const RID platform = scope.add_body(PS3DE::BODY_MODE_KINEMATIC, Transform3D(), scope.box(Vector3(1, real_t(0.2), 1)));
	const RID pushed = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(Basis(), Vector3(0, 5, 0)), scope.sphere(real_t(0.5)));

	scope.server->body_set_constant_force(pushed, Vector3(1, 0, 0));
	scope.server->body_set_state(platform, PS3DE::BODY_STATE_TRANSFORM, Transform3D(Basis(), Vector3(1, 0, 0)));

	const LocalVector<RID> bodies = { platform, pushed };

	const PackedByteArray snapshot = jolt->space_snapshot(scope.space);
	const uint64_t hash_at_snapshot = jolt->space_get_state_hash(scope.space);

	scope.step(10);
	const uint32_t reference = hash_body_states(scope, bodies);

	REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot), "The snapshot was refused.");
	CHECK(jolt->space_get_state_hash(scope.space) == hash_at_snapshot);

	scope.server->body_set_constant_force(pushed, Vector3(0, 0, 5));
	scope.server->body_set_state(platform, PS3DE::BODY_STATE_TRANSFORM, Transform3D(Basis(), Vector3(-3, 0, 0)));
	CHECK(jolt->space_get_state_hash(scope.space) != hash_at_snapshot);

	REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot), "The snapshot was refused.");
	CHECK(jolt->space_get_state_hash(scope.space) == hash_at_snapshot);
	CHECK(Vector3(scope.server->body_get_constant_force(pushed)) == Vector3(1, 0, 0));

	scope.step(10);
	CHECK(hash_body_states(scope, bodies) == reference);
}

// The T-DET scene: a static floor and a grid of spheres and boxes thrown at it with fixed, varied velocities.
inline void build_determinism_scene(ServerScope &p_scope) {
	p_scope.set_default_area(Vector3(0, -1, 0), real_t(9.8), real_t(0.1), real_t(0.1));

	p_scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(Basis(), Vector3(0, -1, 0)), p_scope.box(Vector3(50, 1, 50)));

	const RID sphere_shape = p_scope.sphere(real_t(0.4));
	const RID box_shape = p_scope.box(Vector3(real_t(0.3), real_t(0.4), real_t(0.35)));

	for (int row = 0; row < 5; row++) {
		for (int column = 0; column < 6; column++) {
			const int index = row * 6 + column;
			const bool use_sphere = (index % 2) == 0;
			const Vector3 position(real_t(-6 + column * 2) + real_t(row % 2) * real_t(0.5), real_t(2 + row * 2), real_t((index % 3) - 1));
			const Basis rotation(Vector3(0, 1, 0), real_t(index) * real_t(0.13));

			const RID body = p_scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(rotation, position), use_sphere ? sphere_shape : box_shape);
			p_scope.server->body_set_state(body, PS3DE::BODY_STATE_LINEAR_VELOCITY, Vector3(real_t((index * 37) % 20 - 10) * real_t(0.2), real_t((index * 53) % 12 - 6) * real_t(0.2), real_t((index % 5) - 2) * real_t(0.3)));
			p_scope.server->body_set_state(body, PS3DE::BODY_STATE_ANGULAR_VELOCITY, Vector3(real_t((index % 7) - 3) * real_t(0.5), real_t(0.0), real_t((index % 4) - 2) * real_t(0.25)));
		}
	}
}

TEST_CASE("[Modules][JoltPhysics] T-DET 3D gate: the state hash repeats run after run") {
	uint64_t hashes[3] = {};

	for (uint64_t &hash : hashes) {
		ServerScope scope;
		REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
		build_determinism_scene(scope);
		scope.step(300);
		JoltPhysicsServer3D *jolt = jolt_server();
		REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 3D server exists.");
		hash = jolt->space_get_state_hash(scope.space);
	}

	CHECK(hashes[0] == hashes[1]);
	CHECK(hashes[1] == hashes[2]);

	// The gate compares this line between the Windows and Linux runs (PLAN-B D9, PLAN-C D1).
	print_line(vformat("EGP_JOLT3D_TDET_STATE_HASH steps=300 hash=%s", String::num_uint64(hashes[0], 16)));
}

} // namespace TestJolt3DEgp
