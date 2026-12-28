/**************************************************************************/
/*  test_jolt_3d_areas_queries.h                                          */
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

#include "test_jolt_3d_egp.h"

#include "core/object/callable_mp.h"
#include "servers/physics_3d/direct_states/physics_direct_body_state_3d.h"
#include "servers/physics_3d/direct_states/physics_direct_space_state_3d.h"
#include "servers/physics_3d/physics_server_3d_types.h"

// T-AR1 ... T-AR6 and T-Q1 ... T-Q7 in 3D: area overlap events, gravity and damping overrides, and the direct space
// state's queries and body_test_motion, with upstream Godot's 3D behaviour (revision 858acc2f0^). The line numbers cited
// are of that revision: modules/jolt_physics/... for upstream Jolt and modules/godot_physics_3d/... for Godot Physics 3D.
// cast_shape and cast_shape_all are EGP extras, covered by T-EGP5 in test_jolt_3d_egp.h.
namespace TestJolt3DAreasQueries {

using namespace TestJolt3DEgp;

// One call of an area monitor callback: (status, rid, instance_id, other_shape_index, self_shape_index).
struct MonitorEvent3D {
	int status = -1;
	RID rid;
	ObjectID instance_id;
	int other_shape = -1;
	int self_shape = -1;
};

inline LocalVector<MonitorEvent3D> body_events_3d;
inline LocalVector<MonitorEvent3D> area_events_3d;
inline LocalVector<MonitorEvent3D> other_area_events_3d;

inline MonitorEvent3D make_event_3d(const Variant &p_status, const Variant &p_rid, const Variant &p_instance_id, const Variant &p_other_shape, const Variant &p_self_shape) {
	MonitorEvent3D event;
	event.status = p_status;
	event.rid = p_rid;
	event.instance_id = ObjectID(static_cast<uint64_t>(p_instance_id));
	event.other_shape = p_other_shape;
	event.self_shape = p_self_shape;
	return event;
}

inline void record_body_event_3d(const Variant &p_status, const Variant &p_rid, const Variant &p_instance_id, const Variant &p_other_shape, const Variant &p_self_shape) {
	body_events_3d.push_back(make_event_3d(p_status, p_rid, p_instance_id, p_other_shape, p_self_shape));
}

inline void record_area_event_3d(const Variant &p_status, const Variant &p_rid, const Variant &p_instance_id, const Variant &p_other_shape, const Variant &p_self_shape) {
	area_events_3d.push_back(make_event_3d(p_status, p_rid, p_instance_id, p_other_shape, p_self_shape));
}

inline void record_other_area_event_3d(const Variant &p_status, const Variant &p_rid, const Variant &p_instance_id, const Variant &p_other_shape, const Variant &p_self_shape) {
	other_area_events_3d.push_back(make_event_3d(p_status, p_rid, p_instance_id, p_other_shape, p_self_shape));
}

// Enable body monitoring when the test does not need to record the reported events.
inline void ignore_monitor_event_3d(const Variant &, const Variant &, const Variant &, const Variant &, const Variant &) {}

inline void clear_events_3d() {
	body_events_3d.clear();
	area_events_3d.clear();
	other_area_events_3d.clear();
}

inline bool is_event_3d(const MonitorEvent3D &p_event, PS3DE::AreaBodyStatus p_status, const RID &p_rid, int p_other_shape, int p_self_shape) {
	return p_event.status == static_cast<int>(p_status) && p_event.rid == p_rid && p_event.other_shape == p_other_shape && p_event.self_shape == p_self_shape;
}

// An area made through the scope, freed with it before the shapes. Shapes and callbacks are set by the test before it
// joins the space, as Area3D does.
inline RID make_area_3d(ServerScope &p_scope, const Transform3D &p_transform) {
	const RID area = p_scope.server->area_create();
	p_scope.server->area_set_transform(area, p_transform);
	p_scope.bodies.push_back(area);
	return area;
}

inline Vector3 total_gravity_3d(ServerScope &p_scope, RID p_body) {
	const PhysicsDirectBodyState3D *state = p_scope.server->body_get_direct_state(p_body);
	REQUIRE_OR_RETURN_VALUE(state != nullptr, "The body has no direct state.", Vector3());
	return state->get_total_gravity();
}

inline PhysicsDirectSpaceState3D *direct_state_3d(ServerScope &p_scope) {
	PhysicsDirectSpaceState3D *state = p_scope.server->space_get_direct_state(p_scope.space);
	REQUIRE_OR_RETURN_VALUE(state != nullptr, "The space has no direct state.", nullptr);
	return state;
}

TEST_CASE("[Modules][JoltPhysics] T-AR1 3D: body enter and exit callbacks carry the right shape indices") {
	// Upstream: JoltArea3D::body_shape_entered/_add_shape_pair (objects/jolt_area_3d.cpp:586-594, 100-121) map the sub
	// shape IDs to (other, self) shape indices, and JoltArea3D::_flush_events (objects/jolt_area_3d.cpp:137-171) reports
	// them at flush_queries. The contact listener dispatches exits before enters
	// (spaces/jolt_contact_listener_3d.cpp:450-477), but _flush_events reports, per overlapped object, its pending enters
	// first (lines 142-147) and then its pending exits (lines 149-156). So a body moved from one area shape to another in
	// one step is reported entering the new shape before it leaves the old one; the 2D adapter's T-AR1 asserts the
	// opposite order for its own server.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	clear_events_3d();

	// Two boxes of half extent 1 at x = -3 and x = 3; between them, from x = -2 to 2, the area is empty.
	const RID area = make_area_3d(scope, Transform3D());
	const RID area_shape = scope.box(Vector3(1, 1, 1));
	scope.server->area_add_shape(area, area_shape, Transform3D(Basis(), Vector3(-3, 0, 0)));
	scope.server->area_add_shape(area, area_shape, Transform3D(Basis(), Vector3(3, 0, 0)));
	scope.server->area_set_monitor_callback(area, callable_mp_static(&record_body_event_3d));
	scope.server->area_set_space(area, scope.space);

	SUBCASE("A body crossing both shapes enters and leaves each in order") {
		// No gravity or damping: 12 m/s is 0.2 m a step. In 75 steps the sphere (radius 0.25) goes from x = -8 to x = 7,
		// through both boxes and out of the second, which it leaves at x = 4.25.
		const RID body = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(Basis(), Vector3(-8, 0, 0)), scope.sphere(real_t(0.25)));
		scope.server->body_attach_object_instance_id(body, ObjectID(static_cast<uint64_t>(1001)));
		scope.server->body_set_state(body, PS3DE::BODY_STATE_CAN_SLEEP, false);
		scope.server->body_set_state(body, PS3DE::BODY_STATE_LINEAR_VELOCITY, Vector3(12, 0, 0));

		scope.step(75);

		REQUIRE_OR_RETURN(body_events_3d.size() == 4, "The wrong number of events was reported.");
		CHECK(is_event_3d(body_events_3d[0], PS3DE::AREA_BODY_ADDED, body, 0, 0));
		CHECK(is_event_3d(body_events_3d[1], PS3DE::AREA_BODY_REMOVED, body, 0, 0));
		CHECK(is_event_3d(body_events_3d[2], PS3DE::AREA_BODY_ADDED, body, 0, 1));
		CHECK(is_event_3d(body_events_3d[3], PS3DE::AREA_BODY_REMOVED, body, 0, 1));

		for (const MonitorEvent3D &event : body_events_3d) {
			CHECK(event.instance_id == ObjectID(static_cast<uint64_t>(1001)));
		}
	}

	SUBCASE("A body moved from one shape to the other reports both changes in the same flush, the enter first") {
		const RID body = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(Basis(), Vector3(-3, 0, 0)), scope.sphere(real_t(0.25)));
		scope.server->body_set_state(body, PS3DE::BODY_STATE_CAN_SLEEP, false);

		scope.step(2);
		REQUIRE_OR_RETURN(body_events_3d.size() == 1, "The wrong number of events was reported.");
		CHECK(is_event_3d(body_events_3d[0], PS3DE::AREA_BODY_ADDED, body, 0, 0));

		clear_events_3d();
		scope.server->body_set_state(body, PS3DE::BODY_STATE_TRANSFORM, Transform3D(Basis(), Vector3(3, 0, 0)));
		scope.step(1);

		REQUIRE_OR_RETURN(body_events_3d.size() == 2, "The wrong number of events was reported.");
		CHECK(is_event_3d(body_events_3d[0], PS3DE::AREA_BODY_ADDED, body, 0, 1));
		CHECK(is_event_3d(body_events_3d[1], PS3DE::AREA_BODY_REMOVED, body, 0, 0));
	}
}

TEST_CASE("[Modules][JoltPhysics] T-AR2 3D: area-area monitoring respects monitorable") {
	// Upstream: JoltArea3D::can_monitor(const JoltArea3D &) needs an area monitor callback on the monitoring area and a
	// monitorable other area (objects/jolt_area_3d.cpp:451-453), checked on every contact
	// (spaces/jolt_contact_listener_3d.cpp:370-386). An area that is not monitorable is on the AREA_UNDETECTABLE broad
	// phase layer (objects/jolt_area_3d.cpp:42-44), which pairs only with AREA_DETECTABLE (spaces/jolt_layers.cpp:68, 72),
	// so two areas that are both not monitorable never meet and the pair ends when the other stops being monitorable.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	clear_events_3d();

	const RID area_shape = scope.box(Vector3(1, 1, 1));

	const RID monitor = make_area_3d(scope, Transform3D());
	scope.server->area_add_shape(monitor, area_shape);
	scope.server->area_set_area_monitor_callback(monitor, callable_mp_static(&record_area_event_3d));
	scope.server->area_set_monitorable(monitor, false);
	scope.server->area_set_space(monitor, scope.space);

	const RID other = make_area_3d(scope, Transform3D(Basis(), Vector3(real_t(0.5), 0, 0)));
	scope.server->area_add_shape(other, area_shape);
	scope.server->area_set_area_monitor_callback(other, callable_mp_static(&record_other_area_event_3d));
	scope.server->area_set_monitorable(other, false);
	scope.server->area_set_space(other, scope.space);

	scope.step(5);
	CHECK(area_events_3d.is_empty());
	CHECK(other_area_events_3d.is_empty());

	scope.server->area_set_monitorable(other, true);
	scope.step(5);

	REQUIRE_OR_RETURN(area_events_3d.size() == 1, "The wrong number of events was reported.");
	CHECK(is_event_3d(area_events_3d[0], PS3DE::AREA_BODY_ADDED, other, 0, 0));
	// The other area monitors areas too, but the monitoring one is not monitorable: it sees nothing.
	CHECK(other_area_events_3d.is_empty());

	clear_events_3d();
	scope.server->area_set_monitorable(other, false);
	scope.step(5);

	REQUIRE_OR_RETURN(area_events_3d.size() == 1, "The wrong number of events was reported.");
	CHECK(is_event_3d(area_events_3d[0], PS3DE::AREA_BODY_REMOVED, other, 0, 0));
	CHECK(other_area_events_3d.is_empty());
}

// Area A: priority 2, (0, -1, 0) * 1, the mode under test. Area B: priority 1, COMBINE, (1, 0, 0) * 0.5. Space: (0, -10, 0).
inline Vector3 gravity_with_mode_3d(PS3DE::AreaSpaceOverrideMode p_mode) {
	ServerScope scope;
	REQUIRE_OR_RETURN_VALUE(scope.server != nullptr, "The Jolt Physics 3D server is not registered.", Vector3());
	scope.set_default_area(Vector3(0, -1, 0), real_t(10.0), real_t(0.0), real_t(0.0));

	const RID area_shape = scope.box(Vector3(20, 20, 20));

	const RID area_a = make_area_3d(scope, Transform3D());
	scope.server->area_add_shape(area_a, area_shape);
	scope.server->area_set_param(area_a, PS3DE::AREA_PARAM_PRIORITY, real_t(2.0));
	scope.server->area_set_param(area_a, PS3DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE, p_mode);
	scope.server->area_set_param(area_a, PS3DE::AREA_PARAM_GRAVITY_VECTOR, Vector3(0, -1, 0));
	scope.server->area_set_param(area_a, PS3DE::AREA_PARAM_GRAVITY, real_t(1.0));
	scope.server->area_set_monitor_callback(area_a, callable_mp_static(&ignore_monitor_event_3d));
	scope.server->area_set_space(area_a, scope.space);

	const RID area_b = make_area_3d(scope, Transform3D());
	scope.server->area_add_shape(area_b, area_shape);
	scope.server->area_set_param(area_b, PS3DE::AREA_PARAM_PRIORITY, real_t(1.0));
	scope.server->area_set_param(area_b, PS3DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE, PS3DE::AREA_SPACE_OVERRIDE_COMBINE);
	scope.server->area_set_param(area_b, PS3DE::AREA_PARAM_GRAVITY_VECTOR, Vector3(1, 0, 0));
	scope.server->area_set_param(area_b, PS3DE::AREA_PARAM_GRAVITY, real_t(0.5));
	scope.server->area_set_monitor_callback(area_b, callable_mp_static(&ignore_monitor_event_3d));
	scope.server->area_set_space(area_b, scope.space);

	const RID body = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(), scope.sphere(real_t(0.5)));
	scope.server->body_set_state(body, PS3DE::BODY_STATE_CAN_SLEEP, false);

	// The areas reach the body at the flush of the first step (JoltBody3D::add_area recomputes its gravity at once).
	scope.step(2);

	return total_gravity_3d(scope, body);
}

TEST_CASE("[Modules][JoltPhysics] T-AR3 3D: gravity override modes and priority give upstream's total gravity") {
	// Upstream Jolt: JoltBody3D::add_area keeps the areas in descending priority (objects/jolt_body_3d.cpp:1036-1046) and
	// _update_environmental_properties (objects/jolt_body_3d.cpp:292-343) applies them with JoltArea3D::apply_override
	// (objects/jolt_area_3d.h:256-282): COMBINE adds, REPLACE sets, *_REPLACE stops, and the space's default gravity is
	// added unless an area stopped. Godot Physics 3D does the same (GodotBody3D::integrate_forces,
	// godot_body_3d.cpp:477-582).
	struct Expected {
		PS3DE::AreaSpaceOverrideMode mode;
		Vector3 gravity;
	};

	const Expected cases[] = {
		{ PS3DE::AREA_SPACE_OVERRIDE_DISABLED, Vector3(real_t(0.5), -10, 0) },
		{ PS3DE::AREA_SPACE_OVERRIDE_COMBINE, Vector3(real_t(0.5), -11, 0) },
		{ PS3DE::AREA_SPACE_OVERRIDE_COMBINE_REPLACE, Vector3(0, -1, 0) },
		{ PS3DE::AREA_SPACE_OVERRIDE_REPLACE, Vector3(0, -1, 0) },
		{ PS3DE::AREA_SPACE_OVERRIDE_REPLACE_COMBINE, Vector3(real_t(0.5), -11, 0) },
	};

	for (const Expected &expected : cases) {
		const Vector3 total = gravity_with_mode_3d(expected.mode);
		CAPTURE(total);
		CHECK_MESSAGE(is_near(total, expected.gravity, real_t(0.001)), vformat("Mode %d.", static_cast<int>(expected.mode)));
	}

	SUBCASE("The higher priority decides, whatever the creation order") {
		ServerScope scope;
		REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
		scope.set_default_area(Vector3(0, -1, 0), real_t(10.0), real_t(0.0), real_t(0.0));

		const RID area_shape = scope.box(Vector3(20, 20, 20));

		// Made first, lower priority: REPLACE with (0, -1, 0).
		const RID low = make_area_3d(scope, Transform3D());
		scope.server->area_add_shape(low, area_shape);
		scope.server->area_set_param(low, PS3DE::AREA_PARAM_PRIORITY, real_t(0.0));
		scope.server->area_set_param(low, PS3DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE, PS3DE::AREA_SPACE_OVERRIDE_REPLACE);
		scope.server->area_set_param(low, PS3DE::AREA_PARAM_GRAVITY_VECTOR, Vector3(0, -1, 0));
		scope.server->area_set_param(low, PS3DE::AREA_PARAM_GRAVITY, real_t(1.0));
		scope.server->area_set_monitor_callback(low, callable_mp_static(&ignore_monitor_event_3d));
		scope.server->area_set_space(low, scope.space);

		// Made second, higher priority: COMBINE_REPLACE with (0.5, 0, 0), which stops before the low one.
		const RID high = make_area_3d(scope, Transform3D());
		scope.server->area_add_shape(high, area_shape);
		scope.server->area_set_param(high, PS3DE::AREA_PARAM_PRIORITY, real_t(5.0));
		scope.server->area_set_param(high, PS3DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE, PS3DE::AREA_SPACE_OVERRIDE_COMBINE_REPLACE);
		scope.server->area_set_param(high, PS3DE::AREA_PARAM_GRAVITY_VECTOR, Vector3(1, 0, 0));
		scope.server->area_set_param(high, PS3DE::AREA_PARAM_GRAVITY, real_t(0.5));
		scope.server->area_set_monitor_callback(high, callable_mp_static(&ignore_monitor_event_3d));
		scope.server->area_set_space(high, scope.space);

		const RID body = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(), scope.sphere(real_t(0.5)));
		scope.server->body_set_state(body, PS3DE::BODY_STATE_CAN_SLEEP, false);

		scope.step(2);
		CHECK(is_near(total_gravity_3d(scope, body), Vector3(real_t(0.5), 0, 0)));

		// Raising the REPLACE area above the other lets it decide (JoltBody3D::update_area re-sorts on a priority change,
		// objects/jolt_body_3d.cpp:1055-1062).
		scope.server->area_set_param(low, PS3DE::AREA_PARAM_PRIORITY, real_t(10.0));
		scope.step(2);
		CHECK(is_near(total_gravity_3d(scope, body), Vector3(0, -1, 0)));
	}
}

TEST_CASE("[Modules][JoltPhysics] T-AR4 3D: point gravity follows upstream's formula") {
	// Upstream Jolt: JoltArea3D::compute_gravity (objects/jolt_area_3d.cpp:567-584) points to the area's transform applied
	// to its gravity vector; with a unit distance d the strength is gravity * d^2 / r^2, without one it is gravity. Godot
	// Physics 3D has the same formula (GodotArea3D::compute_gravity, godot_area_3d.cpp:321-339). A body with point gravity
	// recomputes it in every pre-step from its position (objects/jolt_body_3d.cpp:284-290, 1117-1136).
	const real_t gravity = real_t(5.0);
	const real_t unit_distance = real_t(2.0);
	const Vector3 positions[] = { Vector3(2, 0, 0), Vector3(0, 4, 0), Vector3(0, 0, -8) };

	for (const bool with_unit_distance : { true, false }) {
		ServerScope scope;
		REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

		// The centre is the area's origin moved by its gravity vector: (1, 0, 0) + (-1, 0, 0) = the world origin.
		const RID area = make_area_3d(scope, Transform3D(Basis(), Vector3(1, 0, 0)));
		scope.server->area_add_shape(area, scope.sphere(real_t(20.0)));
		scope.server->area_set_param(area, PS3DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE, PS3DE::AREA_SPACE_OVERRIDE_REPLACE);
		scope.server->area_set_param(area, PS3DE::AREA_PARAM_GRAVITY_IS_POINT, true);
		scope.server->area_set_param(area, PS3DE::AREA_PARAM_GRAVITY_VECTOR, Vector3(-1, 0, 0));
		scope.server->area_set_param(area, PS3DE::AREA_PARAM_GRAVITY, gravity);
		scope.server->area_set_param(area, PS3DE::AREA_PARAM_GRAVITY_POINT_UNIT_DISTANCE, with_unit_distance ? unit_distance : real_t(0.0));
		scope.server->area_set_monitor_callback(area, callable_mp_static(&ignore_monitor_event_3d));
		scope.server->area_set_space(area, scope.space);

		LocalVector<RID> point_bodies;
		for (const Vector3 &position : positions) {
			const RID body = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(Basis(), position), scope.sphere(real_t(0.1)));
			scope.server->body_set_state(body, PS3DE::BODY_STATE_CAN_SLEEP, false);
			point_bodies.push_back(body);
		}

		// The gravity read is the one of the last pre-step, a step before the position read here. At most 5 m/s^2 for
		// two steps the bodies move under 0.01 m, which changes the strength at r = 2 m by under 1 %; 2 % is allowed.
		scope.step(2);

		for (uint32_t i = 0; i < point_bodies.size(); i++) {
			const Vector3 position = scope.get_transform(point_bodies[i]).origin;
			const real_t distance = position.length();
			const real_t strength = with_unit_distance ? gravity * unit_distance * unit_distance / (distance * distance) : gravity;
			const Vector3 expected = -position.normalized() * strength;
			const Vector3 total = total_gravity_3d(scope, point_bodies[i]);

			CAPTURE(position);
			CAPTURE(total);
			CAPTURE(expected);
			CHECK_MESSAGE(is_near(total, expected, strength * real_t(0.02)), vformat("Body %d, unit distance %s.", i, with_unit_distance ? "on" : "off"));
		}
	}
}

TEST_CASE("[Modules][JoltPhysics] T-AR5 3D: damp overrides combine and replace") {
	// Upstream Jolt: JoltBody3D::_update_environmental_properties (objects/jolt_body_3d.cpp:292-361) applies the areas'
	// damping modes like the gravity ones, adds the space's damping unless an area stopped, then the body's own damping
	// (COMBINE adds, REPLACE overrides everything). Godot Physics 3D agrees (godot_body_3d.cpp:477-600).
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	scope.set_default_area(Vector3(0, -1, 0), real_t(0.0), real_t(0.5), real_t(0.25));

	const RID area = make_area_3d(scope, Transform3D());
	scope.server->area_add_shape(area, scope.box(Vector3(20, 20, 20)));
	scope.server->area_set_param(area, PS3DE::AREA_PARAM_LINEAR_DAMP_OVERRIDE_MODE, PS3DE::AREA_SPACE_OVERRIDE_COMBINE);
	scope.server->area_set_param(area, PS3DE::AREA_PARAM_LINEAR_DAMP, real_t(2.0));
	scope.server->area_set_param(area, PS3DE::AREA_PARAM_ANGULAR_DAMP_OVERRIDE_MODE, PS3DE::AREA_SPACE_OVERRIDE_COMBINE);
	scope.server->area_set_param(area, PS3DE::AREA_PARAM_ANGULAR_DAMP, real_t(3.0));
	scope.server->area_set_monitor_callback(area, callable_mp_static(&ignore_monitor_event_3d));
	scope.server->area_set_space(area, scope.space);

	const RID body = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(), scope.sphere(real_t(0.5)));
	scope.server->body_set_state(body, PS3DE::BODY_STATE_CAN_SLEEP, false);

	// Reads the body's total damping; false if it has no direct state, so the test stops instead of checking zeros.
	const auto damping = [&scope, body](real_t &r_linear, real_t &r_angular) -> bool {
		const PhysicsDirectBodyState3D *state = scope.server->body_get_direct_state(body);
		if (state == nullptr) {
			return false;
		}
		r_linear = state->get_total_linear_damp();
		r_angular = state->get_total_angular_damp();
		return true;
	};

	real_t linear = real_t(0.0);
	real_t angular = real_t(0.0);

	scope.step(2);
	REQUIRE_OR_RETURN(damping(linear, angular), "The body has no direct state.");
	CHECK(linear == doctest::Approx(2.5)); // Area 2 + space 0.5 (+ body 0, COMBINE).
	CHECK(angular == doctest::Approx(3.25));

	scope.server->area_set_param(area, PS3DE::AREA_PARAM_LINEAR_DAMP_OVERRIDE_MODE, PS3DE::AREA_SPACE_OVERRIDE_REPLACE);
	scope.server->area_set_param(area, PS3DE::AREA_PARAM_ANGULAR_DAMP_OVERRIDE_MODE, PS3DE::AREA_SPACE_OVERRIDE_REPLACE);
	scope.step(2);
	REQUIRE_OR_RETURN(damping(linear, angular), "The body has no direct state.");
	CHECK(linear == doctest::Approx(2.0));
	CHECK(angular == doctest::Approx(3.0));

	scope.server->body_set_param(body, PS3DE::BODY_PARAM_LINEAR_DAMP_MODE, PS3DE::BODY_DAMP_MODE_REPLACE);
	scope.server->body_set_param(body, PS3DE::BODY_PARAM_LINEAR_DAMP, real_t(1.0));
	scope.server->body_set_param(body, PS3DE::BODY_PARAM_ANGULAR_DAMP_MODE, PS3DE::BODY_DAMP_MODE_COMBINE);
	scope.server->body_set_param(body, PS3DE::BODY_PARAM_ANGULAR_DAMP, real_t(0.5));
	scope.step(2);
	REQUIRE_OR_RETURN(damping(linear, angular), "The body has no direct state.");
	CHECK(linear == doctest::Approx(1.0)); // The body's REPLACE wins over every area.
	CHECK(angular == doctest::Approx(3.5));
}

TEST_CASE("[Modules][JoltPhysics] T-AR6 3D: a disabled area shape stops reporting and re-enters when enabled") {
	// Upstream Jolt: a disabled shape leaves the area's compound shape, so the area's contact with the body ends and
	// JoltContactListener3D reports the exit (spaces/jolt_contact_listener_3d.cpp:266-276, 450-477); an area with no
	// enabled shape is on object layer 0 and meets nothing (objects/jolt_area_3d.cpp:46-55). Godot Physics 3D removes a
	// disabled shape from the broad phase, which ends the pair too.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	clear_events_3d();

	const RID area = make_area_3d(scope, Transform3D());
	scope.server->area_add_shape(area, scope.box(Vector3(1, 1, 1)));
	scope.server->area_set_monitor_callback(area, callable_mp_static(&record_body_event_3d));
	scope.server->area_set_space(area, scope.space);

	const RID body = scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(), scope.sphere(real_t(0.25)));

	scope.step(2);
	REQUIRE_OR_RETURN(body_events_3d.size() == 1, "The wrong number of events was reported.");
	CHECK(is_event_3d(body_events_3d[0], PS3DE::AREA_BODY_ADDED, body, 0, 0));

	clear_events_3d();
	scope.server->area_set_shape_disabled(area, 0, true);
	scope.step(2);
	REQUIRE_OR_RETURN(body_events_3d.size() == 1, "The wrong number of events was reported.");
	CHECK(is_event_3d(body_events_3d[0], PS3DE::AREA_BODY_REMOVED, body, 0, 0));

	clear_events_3d();
	scope.step(5);
	CHECK(body_events_3d.is_empty());

	scope.server->area_set_shape_disabled(area, 0, false);
	scope.step(2);
	REQUIRE_OR_RETURN(body_events_3d.size() == 1, "The wrong number of events was reported.");
	CHECK(is_event_3d(body_events_3d[0], PS3DE::AREA_BODY_ADDED, body, 0, 0));
}

TEST_CASE("[Modules][JoltPhysics] T-AR7 3D: gravity and damping overrides apply without body monitoring") {
	for (bool monitoring : { false, true }) {
		CAPTURE(monitoring);
		ServerScope scope;
		REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
		scope.set_default_area(Vector3(0, -1, 0), real_t(1.0), real_t(0.5), real_t(0.25));

		const RID area = make_area_3d(scope, Transform3D());
		scope.server->area_add_shape(area, scope.box(Vector3(20, 20, 20)));
		scope.server->area_set_param(area, PS3DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE, PS3DE::AREA_SPACE_OVERRIDE_REPLACE);
		scope.server->area_set_param(area, PS3DE::AREA_PARAM_GRAVITY_VECTOR, Vector3(1, 0, 0));
		scope.server->area_set_param(area, PS3DE::AREA_PARAM_GRAVITY, real_t(4.0));
		scope.server->area_set_param(area, PS3DE::AREA_PARAM_LINEAR_DAMP_OVERRIDE_MODE, PS3DE::AREA_SPACE_OVERRIDE_REPLACE);
		scope.server->area_set_param(area, PS3DE::AREA_PARAM_LINEAR_DAMP, real_t(2.0));
		scope.server->area_set_param(area, PS3DE::AREA_PARAM_ANGULAR_DAMP_OVERRIDE_MODE, PS3DE::AREA_SPACE_OVERRIDE_REPLACE);
		scope.server->area_set_param(area, PS3DE::AREA_PARAM_ANGULAR_DAMP, real_t(3.0));
		if (monitoring) {
			scope.server->area_set_monitor_callback(area, callable_mp_static(&ignore_monitor_event_3d));
		}
		scope.server->area_set_space(area, scope.space);

		const RID body = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(), scope.sphere(real_t(0.5)));
		scope.server->body_set_state(body, PS3DE::BODY_STATE_CAN_SLEEP, false);
		scope.step(2);

		const PhysicsDirectBodyState3D *state = scope.server->body_get_direct_state(body);
		REQUIRE_OR_RETURN(state != nullptr, "The body has no direct state.");
		CHECK(is_near(state->get_total_gravity(), Vector3(4, 0, 0)));
		CHECK(state->get_total_linear_damp() == doctest::Approx(2.0));
		CHECK(state->get_total_angular_damp() == doctest::Approx(3.0));

		clear_events_3d();
		scope.server->area_set_monitor_callback(area, Callable());
		scope.step(2);
		CHECK(is_near(total_gravity_3d(scope, body), Vector3(4, 0, 0)));
		scope.server->area_set_monitor_callback(area, callable_mp_static(&record_body_event_3d));
		scope.step(2);
		REQUIRE_OR_RETURN(body_events_3d.size() == 1, "Expected one enter when enabling monitoring.");
		CHECK(is_event_3d(body_events_3d[0], PS3DE::AREA_BODY_ADDED, body, 0, 0));
		clear_events_3d();
	}
}

inline bool cast_ray_3d(PhysicsDirectSpaceState3D *p_state, const Vector3 &p_from, const Vector3 &p_to, PS3DT::RayResult &r_result, bool p_hit_from_inside = false, uint32_t p_mask = UINT32_MAX, const RID &p_exclude = RID()) {
	PS3DT::RayParameters parameters;
	parameters.from = p_from;
	parameters.to = p_to;
	parameters.hit_from_inside = p_hit_from_inside;
	parameters.collision_mask = p_mask;
	if (p_exclude.is_valid()) {
		parameters.exclude.insert(p_exclude);
	}
	return p_state->intersect_ray(parameters, r_result);
}

TEST_CASE("[Modules][JoltPhysics] T-Q1 3D: intersect_ray reports position and normal, hit_from_inside, the mask and exclusion") {
	// Upstream Jolt: JoltPhysicsDirectSpaceState3D::intersect_ray (spaces/jolt_physics_direct_space_state_3d.cpp:452-512)
	// casts the closest hit; with hit_from_inside a convex shape is solid (mTreatConvexAsSolid) and a hit at fraction 0
	// has a zero normal, without it a ray starting inside a convex shape does not hit it. JoltQueryFilter3D filters by the
	// mask and the excluded RIDs (spaces/jolt_query_filter_3d.cpp). Godot Physics 3D agrees
	// (GodotPhysicsDirectSpaceState3D::intersect_ray, godot_space_3d.cpp:105-198).
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	// Two unit boxes (half extent 1) at x = 0 and x = 5; their faces towards -x are at x = -1 and x = 4.
	const RID box = scope.box(Vector3(1, 1, 1));
	const RID first = scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(), box);
	const RID second = scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(Basis(), Vector3(5, 0, 0)), box);
	scope.server->body_attach_object_instance_id(first, ObjectID(static_cast<uint64_t>(2002)));

	PhysicsDirectSpaceState3D *state = direct_state_3d(scope);
	REQUIRE_OR_RETURN(state != nullptr, "The space has no direct state.");

	PS3DT::RayResult result;
	REQUIRE_OR_RETURN(cast_ray_3d(state, Vector3(-5, real_t(0.5), 0), Vector3(10, real_t(0.5), 0), result), "The ray reported no hit.");
	CAPTURE(result.position);
	CAPTURE(result.normal);
	CHECK(result.rid == first);
	CHECK(result.collider_id == ObjectID(static_cast<uint64_t>(2002)));
	CHECK(result.shape == 0);
	CHECK(is_near(result.position, Vector3(-1, real_t(0.5), 0)));
	CHECK(is_near(result.normal, Vector3(-1, 0, 0)));

	SUBCASE("hit_from_inside reports the start with a zero normal; without it the box is not hit") {
		PS3DT::RayResult inside;
		REQUIRE_OR_RETURN(cast_ray_3d(state, Vector3(0, 0, 0), Vector3(0, 5, 0), inside, true), "The ray from inside reported no hit.");
		CHECK(inside.rid == first);
		CHECK(is_near(inside.position, Vector3(0, 0, 0)));
		CHECK(inside.normal == Vector3());

		PS3DT::RayResult ignored;
		CHECK_FALSE(cast_ray_3d(state, Vector3(0, 0, 0), Vector3(0, 5, 0), ignored, false));
	}

	SUBCASE("The collision mask") {
		scope.server->body_set_collision_layer(first, 2);

		PS3DT::RayResult masked;
		REQUIRE_OR_RETURN(cast_ray_3d(state, Vector3(-5, 0, 0), Vector3(10, 0, 0), masked, false, 1), "The ray reported no hit.");
		CHECK(masked.rid == second);
		CHECK(is_near(masked.position, Vector3(4, 0, 0)));

		PS3DT::RayResult unmasked;
		REQUIRE_OR_RETURN(cast_ray_3d(state, Vector3(-5, 0, 0), Vector3(10, 0, 0), unmasked, false, 2), "The ray reported no hit.");
		CHECK(unmasked.rid == first);

		PS3DT::RayResult none;
		CHECK_FALSE(cast_ray_3d(state, Vector3(-5, 0, 0), Vector3(10, 0, 0), none, false, 4));
	}

	SUBCASE("Exclusion") {
		PS3DT::RayResult excluded;
		REQUIRE_OR_RETURN(cast_ray_3d(state, Vector3(-5, 0, 0), Vector3(10, 0, 0), excluded, false, UINT32_MAX, first), "The ray reported no hit.");
		CHECK(excluded.rid == second);
		CHECK(is_near(excluded.position, Vector3(4, 0, 0)));
		CHECK(is_near(excluded.normal, Vector3(-1, 0, 0)));
	}
}

TEST_CASE("[Modules][JoltPhysics] T-Q2 3D: intersect_point reports the shape index, and areas only when asked") {
	// Upstream Jolt: JoltPhysicsDirectSpaceState3D::intersect_point (spaces/jolt_physics_direct_space_state_3d.cpp:514-549)
	// reports each object containing the point with the index of the shape hit; JoltQueryFilter3D lets areas through only
	// with collide_with_areas (spaces/jolt_query_filter_3d.cpp:47-64). Godot Physics 3D agrees (godot_space_3d.cpp:63-103).
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	// A body of two boxes (half extent 0.5), at its origin and 2 m above it.
	const RID small_box = scope.box(Vector3(real_t(0.5), real_t(0.5), real_t(0.5)));
	const RID body = scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(), small_box);
	scope.server->body_add_shape(body, small_box, Transform3D(Basis(), Vector3(0, 2, 0)));

	const RID area = make_area_3d(scope, Transform3D(Basis(), Vector3(0, 2, 0)));
	scope.server->area_add_shape(area, small_box);
	scope.server->area_set_space(area, scope.space);

	PhysicsDirectSpaceState3D *state = direct_state_3d(scope);
	REQUIRE_OR_RETURN(state != nullptr, "The space has no direct state.");
	PS3DT::ShapeResult results[8];

	PS3DT::PointParameters parameters;
	parameters.position = Vector3(real_t(0.1), real_t(0.1), real_t(0.1));
	REQUIRE_OR_RETURN(state->intersect_point(parameters, results, 8) == 1, "The point query did not find exactly one object.");
	CHECK(results[0].rid == body);
	CHECK(results[0].shape == 0);

	parameters.position = Vector3(real_t(0.1), real_t(2.1), real_t(0.1));
	REQUIRE_OR_RETURN(state->intersect_point(parameters, results, 8) == 1, "The point query did not find exactly one object.");
	CHECK(results[0].rid == body);
	CHECK(results[0].shape == 1);

	parameters.collide_with_areas = true;
	REQUIRE_OR_RETURN(state->intersect_point(parameters, results, 8) == 2, "The point query did not find the body and the area.");
	CHECK(((results[0].rid == body && results[1].rid == area) || (results[0].rid == area && results[1].rid == body)));

	parameters.exclude.insert(body);
	REQUIRE_OR_RETURN(state->intersect_point(parameters, results, 8) == 1, "The point query did not find exactly one object.");
	CHECK(results[0].rid == area);

	// Outside every shape.
	parameters.position = Vector3(5, 5, 5);
	CHECK(state->intersect_point(parameters, results, 8) == 0);
}

TEST_CASE("[Modules][JoltPhysics] T-Q3 3D: intersect_shape counts objects within the margin") {
	// Upstream Jolt: JoltPhysicsDirectSpaceState3D::intersect_shape (spaces/jolt_physics_direct_space_state_3d.cpp:551-626)
	// collides with mMaxSeparationDistance = margin, so an object nearer than the margin counts. Godot Physics 3D passes
	// the margin to its solver too (godot_space_3d.cpp:200-248).
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	const RID box = scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(), scope.box(Vector3(1, 1, 1)));

	PhysicsDirectSpaceState3D *state = direct_state_3d(scope);
	REQUIRE_OR_RETURN(state != nullptr, "The space has no direct state.");
	PS3DT::ShapeResult results[4];

	// The sphere's surface is 0.5 m from the box's face at x = 1.
	PS3DT::ShapeParameters parameters;
	parameters.shape_rid = scope.sphere(real_t(0.5));
	parameters.transform = Transform3D(Basis(), Vector3(2, 0, 0));
	CHECK(state->intersect_shape(parameters, results, 4) == 0);

	parameters.margin = real_t(0.4);
	CHECK(state->intersect_shape(parameters, results, 4) == 0);

	parameters.margin = real_t(0.6);
	REQUIRE_OR_RETURN(state->intersect_shape(parameters, results, 4) == 1, "The shape query did not find exactly one object.");
	CHECK(results[0].rid == box);
	CHECK(results[0].shape == 0);

	// Overlapping without a margin.
	parameters.margin = real_t(0.0);
	parameters.transform = Transform3D(Basis(), Vector3(real_t(1.4), 0, 0));
	REQUIRE_OR_RETURN(state->intersect_shape(parameters, results, 4) == 1, "The shape query did not find exactly one object.");
	CHECK(results[0].rid == box);
}

TEST_CASE("[Modules][JoltPhysics] T-Q4 3D: cast_motion finds the safe and unsafe fractions") {
	// Upstream Jolt: JoltPhysicsDirectSpaceState3D::cast_motion (spaces/jolt_physics_direct_space_state_3d.cpp:628-657)
	// uses _cast_motion_impl (lines 59-173): a binary search of clamp(log2(1000 * |motion|), 4, 16) steps, 13 for 10 m,
	// which ends with safe <= the touching fraction <= unsafe and unsafe - safe about 1.2 mm here; shapes it starts in are
	// ignored and a cast that hits nothing returns true with both fractions 1. Godot Physics 3D searches with fewer steps
	// (godot_space_3d.cpp:250-367); the 0.01 m tolerance is upstream Jolt's precision.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(Basis(), Vector3(6, 0, 0)), scope.box(Vector3(1, 1, 1)));

	PhysicsDirectSpaceState3D *state = direct_state_3d(scope);
	REQUIRE_OR_RETURN(state != nullptr, "The space has no direct state.");

	// The sphere (radius 0.5) touches the face at x = 5 after 4.5 of its 10 m: the fraction 0.45.
	PS3DT::ShapeParameters parameters;
	parameters.shape_rid = scope.sphere(real_t(0.5));
	parameters.motion = Vector3(10, 0, 0);

	real_t safe = real_t(0.0);
	real_t unsafe = real_t(0.0);
	REQUIRE_OR_RETURN(state->cast_motion(parameters, safe, unsafe), "The motion cast failed.");
	CAPTURE(safe);
	CAPTURE(unsafe);
	CHECK(is_near(safe * real_t(10.0), real_t(4.5), real_t(0.01)));
	CHECK(is_near(unsafe * real_t(10.0), real_t(4.5), real_t(0.01)));
	CHECK(safe <= unsafe);
	CHECK(safe * real_t(10.0) <= real_t(4.5) + real_t(0.001));
	CHECK(unsafe * real_t(10.0) >= real_t(4.5) - real_t(0.001));

	// A motion that misses.
	parameters.motion = Vector3(0, 10, 0);
	REQUIRE_OR_RETURN(state->cast_motion(parameters, safe, unsafe), "The motion cast failed.");
	CHECK(safe == real_t(1.0));
	CHECK(unsafe == real_t(1.0));

	// Starting inside the box, the box is ignored.
	parameters.transform = Transform3D(Basis(), Vector3(6, 0, 0));
	parameters.motion = Vector3(10, 0, 0);
	REQUIRE_OR_RETURN(state->cast_motion(parameters, safe, unsafe), "The motion cast failed.");
	CHECK(safe == real_t(1.0));
	CHECK(unsafe == real_t(1.0));
}

TEST_CASE("[Modules][JoltPhysics] T-Q5 3D: collide_shape point pairs and rest_info") {
	// Upstream Jolt: JoltPhysicsDirectSpaceState3D::collide_shape (spaces/jolt_physics_direct_space_state_3d.cpp:659-732)
	// returns pairs of points, the query shape's (moved by the margin) then the object's; rest_info (lines 734-789)
	// returns the closest contact within the margin, its normal pointing out of the object and the object's velocity at
	// the point (JoltBody3D::get_velocity_at_position, which includes a static body's surface velocity). Godot Physics
	// 3D agrees (godot_space_3d.cpp:369-557).
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	// The floor's top is at y = 1. It is static and has a surface velocity of 3 m/s along x.
	const RID floor_body = scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(), scope.box(Vector3(5, 1, 5)));
	scope.server->body_set_state(floor_body, PS3DE::BODY_STATE_LINEAR_VELOCITY, Vector3(3, 0, 0));

	PhysicsDirectSpaceState3D *state = direct_state_3d(scope);
	REQUIRE_OR_RETURN(state != nullptr, "The space has no direct state.");

	// The sphere (radius 0.5) sinks 0.1 m into the top.
	PS3DT::ShapeParameters parameters;
	parameters.shape_rid = scope.sphere(real_t(0.5));
	parameters.transform = Transform3D(Basis(), Vector3(0, real_t(1.4), 0));

	Vector3 points[16];
	int count = 0;
	REQUIRE_OR_RETURN(state->collide_shape(parameters, points, 8, count), "The shape query reported no collision.");
	REQUIRE_OR_RETURN(count >= 1, "The collision reported no contact points.");
	for (int i = 0; i < count; i++) {
		CAPTURE(points[i * 2 + 0]);
		CAPTURE(points[i * 2 + 1]);
		CHECK(is_near(points[i * 2 + 1].y, real_t(1.0), real_t(0.01)));
		CHECK(is_near(points[i * 2 + 0].distance_to(points[i * 2 + 1]), real_t(0.1), real_t(0.01)));
	}

	// 5 mm above the top, inside a 1 cm margin.
	parameters.transform = Transform3D(Basis(), Vector3(0, real_t(1.505), 0));
	parameters.margin = real_t(0.01);

	PS3DT::ShapeRestInfo rest;
	REQUIRE_OR_RETURN(state->rest_info(parameters, &rest), "The rest query found nothing.");
	CHECK(rest.rid == floor_body);
	CHECK(rest.shape == 0);
	CHECK(is_near(rest.normal, Vector3(0, 1, 0)));
	CHECK(is_near(rest.point, Vector3(0, 1, 0), real_t(0.01)));
	CHECK(is_near(rest.linear_velocity, Vector3(3, 0, 0)));

	// Outside the margin.
	parameters.margin = real_t(0.001);
	CHECK_FALSE(state->rest_info(parameters, &rest));
}

TEST_CASE("[Modules][JoltPhysics] T-Q6 3D: body_test_motion with nothing in the way travels the whole motion") {
	// Upstream Jolt: JoltPhysicsDirectSpaceState3D::body_test_motion (spaces/jolt_physics_direct_space_state_3d.cpp:871-927)
	// without a collision sets travel to the recovery plus the whole motion, the remainder to zero and both fractions to
	// 1. Godot Physics 3D agrees (GodotSpace3D::test_body_motion, godot_space_3d.cpp:637-...).
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	const RID body = scope.add_body(PS3DE::BODY_MODE_KINEMATIC, Transform3D(), scope.sphere(real_t(0.5)));

	PS3DT::MotionParameters parameters(scope.get_transform(body), Vector3(3, -1, 2));
	parameters.recovery_as_collision = true;
	PS3DT::MotionResult result;
	CHECK_FALSE(scope.server->body_test_motion(body, parameters, &result));
	CHECK(is_near(result.travel, Vector3(3, -1, 2)));
	CHECK(result.remainder == Vector3());
	CHECK(result.collision_count == 0);
	CHECK(result.collision_safe_fraction == real_t(1.0));
	CHECK(result.collision_unsafe_fraction == real_t(1.0));
}

TEST_CASE("[Modules][JoltPhysics] T-Q7 3D: body_test_motion against a floor reports the collision and the fractions") {
	// Upstream Jolt: body_test_motion (spaces/jolt_physics_direct_space_state_3d.cpp:871-927) casts each convex shape with
	// _body_motion_cast/_cast_motion_impl (lines 258-301, 59-173; 12 search steps for 5 m, under 1.3 mm apart), collides
	// at the unsafe position with the margin (_body_motion_collide, lines 303-381), and sets travel = motion * safe,
	// remainder = motion - travel, the collision's normal out of the floor and its depth = penetration + margin.
	// Godot Physics 3D reports the same quantities (godot_space_3d.cpp:637-...).
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	// The floor's top is at y = 0; the body's bottom starts at y = 2.6, so 5 m down it touches after 2.6 m: fraction 0.52.
	const RID floor_body = scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(Basis(), Vector3(0, real_t(-0.5), 0)), scope.box(Vector3(10, real_t(0.5), 10)));
	scope.server->body_attach_object_instance_id(floor_body, ObjectID(static_cast<uint64_t>(3003)));
	const RID body = scope.add_body(PS3DE::BODY_MODE_KINEMATIC, Transform3D(Basis(), Vector3(0, real_t(3.1), 0)), scope.box(Vector3(real_t(0.5), real_t(0.5), real_t(0.5))));

	PS3DT::MotionParameters parameters(scope.get_transform(body), Vector3(0, -5, 0));
	PS3DT::MotionResult result;
	REQUIRE_OR_RETURN(scope.server->body_test_motion(body, parameters, &result), "The motion test reported no collision.");
	REQUIRE_OR_RETURN(result.collision_count == 1, "The motion test should report exactly one collision (max_collisions is 1).");

	CAPTURE(result.travel);
	CAPTURE(result.collision_safe_fraction);
	CAPTURE(result.collision_unsafe_fraction);

	const PS3DT::MotionCollision &collision = result.collisions[0];
	CHECK(collision.collider == floor_body);
	CHECK(collision.collider_id == ObjectID(static_cast<uint64_t>(3003)));
	CHECK(collision.collider_shape == 0);
	CHECK(collision.local_shape == 0);
	CHECK(is_near(collision.normal, Vector3(0, 1, 0), real_t(0.01)));
	CHECK(is_near(collision.position.y, real_t(0.0), real_t(0.01)));
	CHECK(collision.depth > real_t(0.0));
	CHECK(collision.depth < real_t(0.01));
	CHECK(result.collision_depth == collision.depth);

	CHECK(is_near(result.collision_safe_fraction * real_t(5.0), real_t(2.6), real_t(0.01)));
	CHECK(is_near(result.collision_unsafe_fraction * real_t(5.0), real_t(2.6), real_t(0.01)));
	CHECK(result.collision_safe_fraction <= result.collision_unsafe_fraction);
	CHECK(is_near(result.travel, Vector3(0, real_t(-2.6), 0), real_t(0.01)));
	CHECK(is_near(result.travel + result.remainder, Vector3(0, -5, 0), real_t(0.0001)));
}

} // namespace TestJolt3DAreasQueries
