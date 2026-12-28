/**************************************************************************/
/*  test_jolt_2d_egp.h                                                    */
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

#include "../2d/jolt_physics_server_2d.h"
#include "../2d/objects/jolt_body_2d.h"
#include "../2d/spaces/jolt_physics_direct_space_state_2d.h"
#include "test_jolt_2d_helpers.h"

#include "core/crypto/crypto_core.h"
#include "core/object/callable_mp.h"
#include "core/os/thread.h"
#include "core/string/print_string.h"
#include "servers/physics_2d/queries/physics_shape_query_parameters_2d.h"

// EGP extras of the Jolt Physics 2D server (PLAN-B 6.9, tests T-EGP1 to T-EGP6 and the T-DET gate). Owned by WP6.
// The EGP methods are called on the server itself: the scope's server is a PhysicsServer2DWrapMT around it.
// T-EGP5 needs real shapes (WP2) and queries (WP5); the collision parts of T-EGP1 need WP2 and WP4.
namespace TestJolt2DEgp {

using namespace TestJolt2D;

inline JoltPhysicsServer2D *jolt_server() {
	JoltPhysicsServer2D *server = JoltPhysicsServer2D::get_singleton();
	REQUIRE_OR_RETURN_VALUE(server != nullptr, "No Jolt Physics 2D server exists.", nullptr);
	return server;
}

// Frees an area when its test ends, also when a requirement ends the test early. Made after the scope, so the area is
// freed before the bodies, shapes and space the scope frees, as the tests did by hand.
struct FreeAreaAtEnd {
	PhysicsServer2D *server = nullptr;
	const RID &area;

	FreeAreaAtEnd(PhysicsServer2D *p_server, const RID &p_area) :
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

// A floor, a stack of boxes, a few circles thrown at it and an area that the circles pass through, with Godot's
// default gravity and damping.
inline LocalVector<RID> build_rollback_scene(ServerScope &p_scope, RID &r_area) {
	p_scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.1), real_t(1.0));

	const RID floor_shape = p_scope.rectangle(Vector2(1000, 20));
	p_scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(0, 400)), floor_shape);

	LocalVector<RID> bodies;

	const RID box_shape = p_scope.rectangle(Vector2(15, 15));
	for (int i = 0; i < 4; i++) {
		bodies.push_back(p_scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(0, real_t(365 - i * 31))), box_shape));
	}

	const RID circle_shape = p_scope.circle(real_t(10.0));
	for (int i = 0; i < 3; i++) {
		const RID circle = p_scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(real_t(-200 - i * 40), real_t(200))), circle_shape);
		p_scope.server->body_set_state(circle, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(real_t(150 + i * 20), real_t(-50)));
		p_scope.server->body_set_constant_force(circle, Vector2(real_t(3.0 + i), real_t(0.0)));
		bodies.push_back(circle);
	}

	r_area = p_scope.server->area_create();
	p_scope.server->area_add_shape(r_area, p_scope.rectangle(Vector2(60, 200)));
	p_scope.server->area_set_transform(r_area, Transform2D(real_t(0.0), Vector2(-60, 200)));
	p_scope.server->area_set_monitor_callback(r_area, callable_mp_static(&count_area_monitor));
	p_scope.server->area_set_space(r_area, p_scope.space);

	return bodies;
}

inline Vector<int> contact_counts(ServerScope &p_scope, const LocalVector<RID> &p_bodies) {
	Vector<int> counts;
	for (const RID &body : p_bodies) {
		PhysicsDirectBodyState2D *state = p_scope.server->body_get_direct_state(body);
		counts.push_back(state != nullptr ? state->get_contact_count() : -1);
	}
	return counts;
}

TEST_CASE("[Modules][JoltPhysics2D] T-EGP1 A restored snapshot replays exactly, and the restore fires nothing") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	JoltPhysicsServer2D *jolt = jolt_server();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 2D server exists.");

	RID area;
	const FreeAreaAtEnd free_area(scope.server, area);
	const LocalVector<RID> bodies = build_rollback_scene(scope, area);
	for (const RID &body : bodies) {
		scope.server->body_set_state_sync_callback(body, callable_mp_static(&count_state_sync));
		scope.server->body_set_max_contacts_reported(body, 4);
	}

	scope.step(30);

	const PackedByteArray snapshot = jolt->space_snapshot(scope.space);
	REQUIRE_OR_RETURN(!snapshot.is_empty(), "The snapshot was not taken.");
	const uint64_t hash_at_snapshot = jolt->space_get_state_hash(scope.space);

	area_monitor_calls = 0;
	scope.step(120);
	const int area_calls_in_first_run = area_monitor_calls;
	const uint64_t hash_after_first_run = jolt->space_get_state_hash(scope.space);
	const uint32_t bodies_after_first_run = hash_body_states(scope, bodies);
	const PackedByteArray snapshot_after_first_run = jolt->space_snapshot(scope.space);
	const Vector<int> contacts_after_first_run = contact_counts(scope, bodies);

	CHECK(hash_after_first_run != hash_at_snapshot);

	area_monitor_calls = 0;
	state_sync_calls = 0;

	CHECK(jolt->space_restore(scope.space, snapshot));

	CHECK(area_monitor_calls == 0);
	CHECK(state_sync_calls == 0);
	CHECK(jolt->space_get_state_hash(scope.space) == hash_at_snapshot);

	CHECK(jolt->space_snapshot(scope.space) == snapshot);

	scope.step(120);

	CHECK(jolt->space_get_state_hash(scope.space) == hash_after_first_run);
	CHECK(hash_body_states(scope, bodies) == bodies_after_first_run);
	CHECK(jolt->space_snapshot(scope.space) == snapshot_after_first_run);
	CHECK_MESSAGE(area_monitor_calls == area_calls_in_first_run, "The replay reports the same area overlaps.");
	CHECK_MESSAGE(area_calls_in_first_run > 0, "The circles pass through the area.");
	CHECK_MESSAGE(contact_counts(scope, bodies) == contacts_after_first_run, "The replay reports the same contacts.");
}

TEST_CASE("[Modules][JoltPhysics2D] T-EGP1b A restore brings back the server's own body state") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	JoltPhysicsServer2D *jolt = jolt_server();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 2D server exists.");

	RID area;
	const FreeAreaAtEnd free_area(scope.server, area);
	const LocalVector<RID> bodies = build_rollback_scene(scope, area);
	const RID pushed = bodies[bodies.size() - 1];
	scope.step(10);

	const PackedByteArray snapshot = jolt->space_snapshot(scope.space);
	const Vector2 force = scope.server->body_get_constant_force(pushed);
	const real_t torque = scope.server->body_get_constant_torque(pushed);

	scope.server->body_set_constant_force(pushed, Vector2(-40, 0));
	scope.server->body_set_constant_torque(pushed, real_t(2.0));
	scope.step(10);

	CHECK(jolt->space_restore(scope.space, snapshot));
	CHECK(scope.server->body_get_constant_force(pushed) == force);
	CHECK(scope.server->body_get_constant_torque(pushed) == torque);
	CHECK(jolt->space_snapshot(scope.space) == snapshot);
}

TEST_CASE("[Modules][JoltPhysics2D] T-EGP1c A restore across a scale change puts the body back where the snapshot had it") {
	// Jolt restores the centre of mass, computed with the snapshot's shape; the body's shape is rebuilt for the
	// restored scale afterwards, so an off-centre shape shows whether the origin moved with it. The body is kinematic: a
	// rigid body's transform is orthonormalized when set, as in Godot, so setting it cannot change its scale.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	JoltPhysicsServer2D *jolt = jolt_server();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 2D server exists.");

	const RID body = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(real_t(0.3), Vector2(100, 50)), scope.rectangle(Vector2(10, 5)));
	scope.server->body_set_shape_transform(body, 0, Transform2D(real_t(0.0), Vector2(25, 0)));
	scope.step(5);

	const PackedByteArray snapshot = jolt->space_snapshot(scope.space);
	const Transform2D at_snapshot = scope.get_transform(body);

	const Transform2D scaled(at_snapshot.get_rotation(), Size2(2, 2), real_t(0.0), at_snapshot.get_origin());
	scope.server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, scaled);
	scope.step(5);

	REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot), "The snapshot was refused.");

	const Transform2D restored = scope.get_transform(body);
	CHECK_MESSAGE(is_near(restored.get_origin(), at_snapshot.get_origin(), real_t(0.01)), vformat("origin %s, snapshot %s", restored.get_origin(), at_snapshot.get_origin()));
	CHECK(is_near(restored.get_rotation(), at_snapshot.get_rotation(), real_t(0.0001)));
	CHECK(is_near(restored.get_scale(), at_snapshot.get_scale(), real_t(0.0001)));

	// Restoring again and stepping gives the same pose: the rebuild after a restore is deterministic.
	scope.step(1);
	const Transform2D after_restore = scope.get_transform(body);
	CHECK(jolt->space_restore(scope.space, snapshot));
	scope.step(1);
	CHECK(is_near(scope.get_transform(body).get_origin(), after_restore.get_origin(), real_t(0.01)));
}

TEST_CASE("[Modules][JoltPhysics2D] T-EGP1d A restore reads bodies before areas whatever their IDs") {
	// The area is made first, so its body ID comes before the bodies' IDs; the snapshot holds the bodies first.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	JoltPhysicsServer2D *jolt = jolt_server();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 2D server exists.");

	const RID area = scope.server->area_create();
	const FreeAreaAtEnd free_area(scope.server, area);
	scope.server->area_add_shape(area, scope.rectangle(Vector2(50, 50)));
	scope.server->area_set_monitor_callback(area, callable_mp_static(&count_area_monitor));
	scope.server->area_set_space(area, scope.space);

	scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(0, 0)), scope.circle(real_t(5.0)));
	const RID passing = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(-100, 0)), scope.circle(real_t(5.0)));
	scope.server->body_set_state(passing, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(120, 0));
	scope.step(2);

	const PackedByteArray snapshot = jolt->space_snapshot(scope.space);
	const uint64_t hash_at_snapshot = jolt->space_get_state_hash(scope.space);

	area_monitor_calls = 0;
	scope.step(60);
	const int area_calls_in_first_run = area_monitor_calls;
	const uint64_t hash_after_first_run = jolt->space_get_state_hash(scope.space);

	REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot), "The snapshot was refused.");
	CHECK(jolt->space_get_state_hash(scope.space) == hash_at_snapshot);

	area_monitor_calls = 0;
	scope.step(60);
	CHECK(area_calls_in_first_run > 0);
	CHECK(area_monitor_calls == area_calls_in_first_run);
	CHECK(jolt->space_get_state_hash(scope.space) == hash_after_first_run);
}

TEST_CASE("[Modules][JoltPhysics2D] T-EGP1e A rotating kinematic follower restores an earlier tick") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	JoltPhysicsServer2D *jolt = jolt_server();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 2D server exists.");

	const RID shape = scope.rectangle(Vector2(10, 5));
	const RID body = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(), shape);
	scope.step();
	const PackedByteArray snapshot = jolt->space_snapshot(scope.space);
	REQUIRE_OR_RETURN(!snapshot.is_empty(), "The snapshot was not taken.");
	const uint64_t initial_hash = jolt->space_get_state_hash(scope.space);

	// Like the follower, feed the simulated scale and skew back into each target.
	for (int tick = 1; tick <= 48; ++tick) {
		PhysicsDirectBodyState2D *state = scope.server->body_get_direct_state(body);
		REQUIRE_OR_RETURN(state != nullptr, "The follower has no direct state.");
		const Transform2D current = state->get_transform();
		const Transform2D target(real_t(tick) * real_t(0.2), current.get_scale(), current.get_skew(), Vector2(tick, 0));
		scope.server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, target);
		scope.step();
		CHECK(scope.get_transform(body).is_equal_approx(target));

		if (tick == 1 || tick % 8 == 0) {
			const PackedByteArray later = jolt->space_snapshot(scope.space);
			REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot), "Rotation changed the follower topology.");
			CHECK(jolt->space_get_state_hash(scope.space) == initial_hash);
			REQUIRE_OR_RETURN(jolt->space_restore(scope.space, later), "The later tick was refused.");
		}
	}

	SUBCASE("A local shape edit still prevents restore") {
		scope.server->body_set_shape_transform(body, 0, Transform2D(real_t(0.2), Vector2(3, 0)));
		scope.step();
		const uint64_t edited_hash = jolt->space_get_state_hash(scope.space);
		CHECK_FALSE(jolt->space_restore(scope.space, snapshot));
		CHECK(jolt->space_get_state_hash(scope.space) == edited_hash);
	}

	SUBCASE("Intentional scale, reflection and skew survive a rotation") {
		const Transform2D target(real_t(0.7), Size2(2, -3), real_t(0.15), Vector2(50, 0));
		scope.server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, target);
		scope.step();
		CHECK(scope.get_transform(body).is_equal_approx(target));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-EGP2 Restore refuses a snapshot of another topology and leaves the space as it is") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	JoltPhysicsServer2D *jolt = jolt_server();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 2D server exists.");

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
		scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(500, 0)), scope.circle(real_t(5.0)));
		scope.step(1);
		const uint64_t hash_with_body = jolt->space_get_state_hash(scope.space);
		CHECK_FALSE(jolt->space_restore(scope.space, snapshot));
		CHECK(jolt->space_get_state_hash(scope.space) == hash_with_body);
	}

	SUBCASE("A shape changed") {
		scope.server->shape_set_data(scope.shapes[1], Vector2(16, 15));
		CHECK_FALSE(jolt->space_restore(scope.space, snapshot));
	}

	SUBCASE("A body mode changed") {
		scope.server->body_set_mode(bodies[0], PS2DE::BODY_MODE_KINEMATIC);
		CHECK_FALSE(jolt->space_restore(scope.space, snapshot));
	}

	SUBCASE("A collision layer changed") {
		scope.server->body_set_collision_layer(bodies[1], 2);
		CHECK_FALSE(jolt->space_restore(scope.space, snapshot));
	}

	SUBCASE("Damaged bytes") {
		// A snapshot of format 9, from before BVH child node ids took 32 bits (bytes 8 to 11 hold the version, little-endian).
		// Its checksum (the first 8 bytes of a SHA-256 of all that precedes it) is made again, so only the version check
		// can refuse it.
		PackedByteArray older = snapshot;
		uint8_t *older_data = older.ptrw();
		const uint32_t older_version = 9;
		memcpy(older_data + 8, &older_version, sizeof(older_version));
		const int64_t older_checksum_at = older.size() - CHECKSUM_SIZE;
		unsigned char older_digest[32];
		REQUIRE_OR_RETURN(CryptoCore::sha256(older_data, static_cast<size_t>(older_checksum_at), older_digest) == OK, "The checksum could not be made again.");
		memcpy(older_data + older_checksum_at, older_digest, CHECKSUM_SIZE);

		// Error printing is off only around the refused restores, so a failed requirement above cannot leave it off.
		ERR_PRINT_OFF;

		PackedByteArray flipped = snapshot;
		flipped.set(flipped.size() / 2, static_cast<uint8_t>(flipped[flipped.size() / 2] ^ 0x5a));
		CHECK_FALSE(jolt->space_restore(scope.space, flipped));

		PackedByteArray truncated = snapshot;
		truncated.resize(truncated.size() - 9);
		CHECK_FALSE(jolt->space_restore(scope.space, truncated));

		CHECK_FALSE(jolt->space_restore(scope.space, PackedByteArray()));

		// The format-9 snapshot made above.
		CHECK_FALSE(jolt->space_restore(scope.space, older));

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
		// The adapter section starts with one broad-phase rect (x, y, width, height) for every shape in the space; the
		// first object's body ID follows them.
		int64_t shape_count = scope.server->area_get_shape_count(area);
		for (const RID &body : scope.bodies) {
			shape_count += scope.server->body_get_shape_count(body);
		}
		const int64_t id_at = HEADER_SIZE + static_cast<int64_t>(jolt_size) + shape_count * static_cast<int64_t>(4 * sizeof(real_t));
		REQUIRE_OR_RETURN(id_at + 4 <= tampered.size() - CHECKSUM_SIZE, "The snapshot is too short to hold the object's body ID.");

		// The offset really is that body ID: the floor's, added first.
		const JoltBody2D *first_body = jolt->get_body(scope.bodies[0]);
		REQUIRE_OR_RETURN(first_body != nullptr, "The first body has no Jolt object.");
		uint32_t saved_id = 0;
		memcpy(&saved_id, data + id_at, sizeof(saved_id));
		REQUIRE_OR_RETURN(saved_id == first_body->get_jolt_id().GetIndexAndSequenceNumber(), "The offset does not hold the first body's ID.");
		data[id_at] ^= 0x01;

		const int64_t checksum_at = tampered.size() - CHECKSUM_SIZE;
		unsigned char digest[32];
		REQUIRE_OR_RETURN(CryptoCore::sha256(data, static_cast<size_t>(checksum_at), digest) == OK, "The checksum could not be made again.");
		memcpy(data + checksum_at, digest, CHECKSUM_SIZE);

		ERR_PRINT_OFF;
		CHECK_FALSE(jolt->space_restore(scope.space, tampered));
		ERR_PRINT_ON;

		CHECK(jolt->space_get_state_hash(scope.space) == hash_before);
	}

	SUBCASE("A damaged or cut-off rect section is refused") {
		// Both pass the checksum and the stamp, so Jolt's state is written before the rects are refused.
		PackedByteArray tampered = snapshot;
		uint64_t jolt_size = 0;
		memcpy(&jolt_size, tampered.ptr() + 24, sizeof(jolt_size));
		const int64_t rects_at = HEADER_SIZE + static_cast<int64_t>(jolt_size);
		REQUIRE_OR_RETURN(rects_at + static_cast<int64_t>(4 * sizeof(real_t)) <= tampered.size() - CHECKSUM_SIZE, "The snapshot holds no rect.");

		bool cut_off = false;
		SUBCASE("A rect that is not finite") {
			const real_t bad = static_cast<real_t>(NAN);
			memcpy(tampered.ptrw() + rects_at, &bad, sizeof(bad));
		}
		SUBCASE("The section ends inside the first rect") {
			cut_off = true;
		}
		if (cut_off) {
			const uint64_t adapter_size = 6;
			tampered.resize(rects_at + static_cast<int64_t>(adapter_size) + CHECKSUM_SIZE);
			memcpy(tampered.ptrw() + 32, &adapter_size, sizeof(adapter_size));
		}

		uint8_t *data = tampered.ptrw();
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

inline JoltPhysicsServer2D *nested_step_server = nullptr;
inline RID nested_step_space;
inline int nested_step_attempts = 0;
inline int nested_step_accepted = 0;

inline void try_nested_step(const Variant &) {
	nested_step_attempts++;
	if (nested_step_server->space_step(nested_step_space, STEP)) {
		nested_step_accepted++;
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-EGP3 space_step runs one full tick and refuses nesting and bad steps") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	JoltPhysicsServer2D *jolt = jolt_server();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 2D server exists.");

	// An inactive space: only space_step moves it.
	scope.server->space_set_active(scope.space, false);

	const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(0, 0)), scope.circle(real_t(5.0)));
	scope.server->body_set_state(body, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(60, 0));

	state_sync_calls = 0;
	scope.server->body_set_state_sync_callback(body, callable_mp_static(&count_state_sync));

	CHECK(jolt->space_step(scope.space, STEP));
	CHECK(is_near(scope.get_transform(body).get_origin().x, real_t(1.0)));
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
	CHECK(is_near(scope.get_transform(body).get_origin().x, real_t(2.0)));
}

TEST_CASE("[Modules][JoltPhysics2D] T-EGP4 User data survives a restore, and move events list exactly the bodies that moved") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	JoltPhysicsServer2D *jolt = jolt_server();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 2D server exists.");

	const RID shape = scope.circle(real_t(5.0));
	const RID moving = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(0, 0)), shape);
	const RID turning = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(100, 0)), shape);
	const RID resting = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(200, 0)), shape);
	const RID wall = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(300, 0)), shape);

	scope.server->body_set_state(moving, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(30, 0));
	scope.server->body_set_state(turning, PS2DE::BODY_STATE_ANGULAR_VELOCITY, real_t(1.0));

	jolt->body_set_user_data(moving, 703);
	jolt->body_set_user_data(turning, "turning");
	jolt->body_set_user_data(wall, 9);
	CHECK(jolt->body_get_user_data(resting).get_type() == Variant::NIL);

	const PackedByteArray snapshot = jolt->space_snapshot(scope.space);

	scope.step();

	const Array events = jolt->space_get_body_move_events(scope.space);
	REQUIRE_OR_RETURN(events.size() == 4, "The move events should list two bodies, two entries each.");
	CHECK(int(events[0]) == 703);
	CHECK(Transform2D(events[1]) == scope.get_transform(moving));
	CHECK(String(events[2]) == "turning");
	CHECK(Transform2D(events[3]) == scope.get_transform(turning));

	// Setting a transform is not a move made by the step.
	scope.server->body_set_state(resting, PS2DE::BODY_STATE_TRANSFORM, Transform2D(real_t(0.0), Vector2(250, 0)));
	scope.server->body_set_state(moving, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2());
	scope.server->body_set_state(turning, PS2DE::BODY_STATE_ANGULAR_VELOCITY, real_t(0.0));
	scope.step();
	CHECK(jolt->space_get_body_move_events(scope.space).is_empty());

	jolt->body_set_user_data(moving, 704);
	CHECK(jolt->space_restore(scope.space, snapshot));
	CHECK(int(jolt->body_get_user_data(moving)) == 704);
	CHECK(String(jolt->body_get_user_data(turning)) == "turning");

	jolt->body_set_user_data(moving, Variant());
	CHECK(jolt->body_get_user_data(moving).get_type() == Variant::NIL);
}

TEST_CASE("[Modules][JoltPhysics2D] T-EGP5 cast_shape and cast_shape_all report the nearest hits in order and honour exclusion") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID rectangle = scope.rectangle(Vector2(10, 35));
	const RID first = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(100, 0)), rectangle);
	const RID second = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(200, 0)), rectangle);
	scope.step();

	JoltPhysicsDirectSpaceState2D *state = Object::cast_to<JoltPhysicsDirectSpaceState2D>(scope.server->space_get_direct_state(scope.space));
	REQUIRE_OR_RETURN(state != nullptr, "The space has no direct state.");

	Ref<PhysicsShapeQueryParameters2D> query;
	query.instantiate();
	query->set_shape_rid(scope.circle(real_t(8.0)));
	query->set_motion(Vector2(300, 0));

	const Dictionary closest = state->cast_shape(query);
	REQUIRE_OR_RETURN(closest.has("rid"), "The cast found no hit.");
	CAPTURE(closest); // Printed with any failed check below, so a report shows the values.
	CHECK(RID(closest["rid"]) == first);
	CHECK(is_near(Vector2(closest["destination"]).x, real_t(82.0), real_t(0.05)));
	CHECK(is_near(Vector2(closest["normal"]), Vector2(-1, 0), real_t(0.01)));

	const TypedArray<Dictionary> all = state->cast_shape_all(query, 4);
	REQUIRE_OR_RETURN(all.size() == 2, "cast_shape_all returned the wrong number of hits.");
	CHECK(RID(Dictionary(all[0])["rid"]) == first);
	CHECK(RID(Dictionary(all[1])["rid"]) == second);

	TypedArray<RID> exclude;
	exclude.push_back(first);
	query->set_exclude(exclude);

	const Dictionary excluded = state->cast_shape(query);
	REQUIRE_OR_RETURN(excluded.has("rid"), "The cast found no hit.");
	CAPTURE(excluded); // Printed with any failed check below, so a report shows the values.
	CHECK(RID(excluded["rid"]) == second);

	const TypedArray<Dictionary> filtered = state->cast_shape_all(query, 4);
	REQUIRE_OR_RETURN(filtered.size() == 1, "cast_shape_all returned the wrong number of hits.");
	CHECK(RID(Dictionary(filtered[0])["rid"]) == second);

	CHECK(state->cast_shape_all(query, 0).is_empty());

	query->set_motion(Vector2(0, 300));
	CHECK(state->cast_shape(query).is_empty());
}

TEST_CASE("[Modules][JoltPhysics2D] T-EGP5b cast_shape finds the object a cast stops at: thin walls, multi-shape bodies, crowds") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	JoltPhysicsDirectSpaceState2D *state = Object::cast_to<JoltPhysicsDirectSpaceState2D>(scope.server->space_get_direct_state(scope.space));
	REQUIRE_OR_RETURN(state != nullptr, "The space has no direct state.");

	Ref<PhysicsShapeQueryParameters2D> query;
	query.instantiate();

	SUBCASE("A long cast into a thin wall") {
		// The overlap probe is a fixed distance past the stop, not a fraction of the 1000 px motion.
		const RID wall = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(500, 0)), scope.rectangle(Vector2(1, 50)));
		scope.step();

		query->set_shape_rid(scope.circle(real_t(4.0)));
		query->set_motion(Vector2(1000, 0));

		const Dictionary hit = state->cast_shape(query);
		REQUIRE_OR_RETURN(hit.has("rid"), "The cast found no hit.");
		CAPTURE(hit); // Printed with any failed check below, so a report shows the values.
		CHECK(RID(hit["rid"]) == wall);
		CHECK(is_near(Vector2(hit["destination"]).x, real_t(495.0), real_t(0.05)));

		const TypedArray<Dictionary> all = state->cast_shape_all(query, 4);
		REQUIRE_OR_RETURN(all.size() == 1, "cast_shape_all returned the wrong number of hits.");
		CHECK(RID(Dictionary(all[0])["rid"]) == wall);
	}

	SUBCASE("A cast onto the seam between two shapes of one body") {
		// Both shapes are candidates with the same RID; the body must not exclude itself.
		const RID half = scope.rectangle(Vector2(10, 20));
		const RID body = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(100, 0)), half, Transform2D(real_t(0.0), Vector2(0, -20)));
		scope.server->body_add_shape(body, half, Transform2D(real_t(0.0), Vector2(0, 20)));
		scope.step();

		query->set_shape_rid(scope.circle(real_t(4.0)));
		query->set_motion(Vector2(300, 0));

		const Dictionary hit = state->cast_shape(query);
		REQUIRE_OR_RETURN(hit.has("rid"), "The cast found no hit.");
		CAPTURE(hit); // Printed with any failed check below, so a report shows the values.
		CHECK(RID(hit["rid"]) == body);
		CHECK(is_near(Vector2(hit["destination"]).x, real_t(86.0), real_t(0.05)));
		CHECK(is_near(Vector2(hit["normal"]), Vector2(-1, 0), real_t(0.05)));

		const TypedArray<Dictionary> all = state->cast_shape_all(query, 4);
		REQUIRE_OR_RETURN(all.size() == 1, "cast_shape_all returned the wrong number of hits.");
		CHECK(RID(Dictionary(all[0])["rid"]) == body);
	}

	SUBCASE("More than one batch of candidates where the cast stops") {
		// The wall and 80 small bodies have their faces flush, so all of them are candidates where the cast stops (more
		// than the 64 one query reports) and the cast cannot tell their stops apart. Equal stops go to the lowest RID, so
		// the wall, made first, is the hit whichever batch the broad phase lists it in.
		const RID wall = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(100, 0)), scope.rectangle(Vector2(1, 50)));
		const RID speck = scope.rectangle(Vector2(1, 1));
		for (int i = 0; i < 80; i++) {
			scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(real_t(100.0), real_t(-4.0) + real_t(i) * real_t(0.1))), speck);
		}
		scope.step();

		query->set_shape_rid(scope.rectangle(Vector2(5, 5)));
		query->set_motion(Vector2(300, 0));

		const Dictionary hit = state->cast_shape(query);
		REQUIRE_OR_RETURN(hit.has("rid"), "The cast found no hit.");
		CAPTURE(hit); // Printed with any failed check below, so a report shows the values.
		CHECK(RID(hit["rid"]) == wall);
		CHECK(is_near(Vector2(hit["destination"]).x, real_t(94.0), real_t(0.05)));

		const TypedArray<Dictionary> all = state->cast_shape_all(query, 1);
		REQUIRE_OR_RETURN(all.size() == 1, "cast_shape_all returned the wrong number of hits.");
		CHECK(RID(Dictionary(all[0])["rid"]) == wall);
	}
}

inline JoltPhysicsServer2D *free_server = nullptr;
inline RID free_target;
inline RID free_target_shape;

inline void free_from_thread(void *) {
	free_server->free_rid(free_target);
}

inline void free_from_callback(const Variant &) {
	free_server->free_rid(free_target);
	free_server->free_rid(free_target_shape);
}

TEST_CASE("[Modules][JoltPhysics2D] T-EGP6 free_rid from a worker thread or a callback waits for the next flush") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	JoltPhysicsServer2D *jolt = jolt_server();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 2D server exists.");
	free_server = jolt;

	// Made outside the scope's lists: the test frees them itself.
	const RID shape = scope.server->circle_shape_create();
	scope.server->shape_set_data(shape, real_t(5.0));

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
		scope.server->body_set_state(free_target, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(10, 0));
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

TEST_CASE("[Modules][JoltPhysics2D] T-DET gate: the state hash repeats run after run") {
	uint64_t hashes[3] = {};

	for (uint64_t &hash : hashes) {
		ServerScope scope;
		REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
		build_determinism_scene(scope);
		scope.step(300);
		JoltPhysicsServer2D *jolt = jolt_server();
		REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 2D server exists.");
		hash = jolt->space_get_state_hash(scope.space);
	}

	CHECK(hashes[0] == hashes[1]);
	CHECK(hashes[1] == hashes[2]);

	// The gate compares this line between the Windows and Linux runs (PLAN-B D9, PLAN-C D1).
	print_line(vformat("EGP_JOLT2D_TDET_STATE_HASH steps=300 hash=%s", String::num_uint64(hashes[0], 16)));
}

} // namespace TestJolt2DEgp
