/**************************************************************************/
/*  test_jolt_2d_areas.h                                                  */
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
#include "test_jolt_2d_helpers.h"

#include "core/object/callable_mp.h"
#include "servers/physics_2d/direct_states/physics_direct_body_state_2d.h"

// T-AR1 … T-AR8 and T-CT1 … T-CT5, T-CT7 (PLAN-B 9): area overlap events, overrides and point gravity, reported contacts and
// debug contacts. Owned by WP4. Tests that read a body's total gravity, damping or contact impulse also exercise WP3's
// force integration (JoltBody2D::pre_step).
namespace TestJolt2DAreas {

using namespace TestJolt2D;

// One call of an area monitor callback: (status, rid, instance_id, other_shape_index, self_shape_index).
struct MonitorEvent {
	int status = -1;
	RID rid;
	ObjectID instance_id;
	int other_shape = -1;
	int self_shape = -1;
};

inline LocalVector<MonitorEvent> body_events;
inline LocalVector<MonitorEvent> area_events;

inline MonitorEvent make_event(const Variant &p_status, const Variant &p_rid, const Variant &p_instance_id, const Variant &p_other_shape, const Variant &p_self_shape) {
	MonitorEvent event;
	event.status = p_status;
	event.rid = p_rid;
	event.instance_id = ObjectID(static_cast<uint64_t>(p_instance_id));
	event.other_shape = p_other_shape;
	event.self_shape = p_self_shape;
	return event;
}

inline void record_body_event(const Variant &p_status, const Variant &p_rid, const Variant &p_instance_id, const Variant &p_other_shape, const Variant &p_self_shape) {
	body_events.push_back(make_event(p_status, p_rid, p_instance_id, p_other_shape, p_self_shape));
}

inline void record_area_event(const Variant &p_status, const Variant &p_rid, const Variant &p_instance_id, const Variant &p_other_shape, const Variant &p_self_shape) {
	area_events.push_back(make_event(p_status, p_rid, p_instance_id, p_other_shape, p_self_shape));
}

inline void clear_events() {
	body_events.clear();
	area_events.clear();
}

inline bool is_event(const MonitorEvent &p_event, PS2DE::AreaBodyStatus p_status, const RID &p_rid, int p_other_shape, int p_self_shape) {
	return p_event.status == static_cast<int>(p_status) && p_event.rid == p_rid && p_event.other_shape == p_other_shape && p_event.self_shape == p_self_shape;
}

// An area made through the scope (freed with it). Shapes and the callbacks are set by the test before it joins the
// space, as Area2D does.
inline RID make_area(ServerScope &p_scope, const Transform2D &p_transform) {
	const RID area = p_scope.server->area_create();
	p_scope.server->area_set_transform(area, p_transform);
	p_scope.bodies.push_back(area);
	return area;
}

inline Vector2 total_gravity(ServerScope &p_scope, RID p_body) {
	const PhysicsDirectBodyState2D *state = p_scope.server->body_get_direct_state(p_body);
	REQUIRE_OR_RETURN_VALUE(state != nullptr, "The body has no direct state.", Vector2());
	return state->get_total_gravity();
}

TEST_CASE("[Modules][JoltPhysics2D] Area parameters read back and an empty area steps quietly") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	clear_events();

	const RID area = make_area(scope, Transform2D(real_t(0.0), Vector2(10, 20)));
	scope.server->area_set_monitor_callback(area, callable_mp_static(&record_body_event));
	scope.server->area_set_area_monitor_callback(area, callable_mp_static(&record_area_event));

	scope.server->area_set_param(area, PS2DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE, PS2DE::AREA_SPACE_OVERRIDE_REPLACE_COMBINE);
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_GRAVITY, real_t(321.0));
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_GRAVITY_VECTOR, Vector2(1, 0));
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_GRAVITY_IS_POINT, true);
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_GRAVITY_POINT_UNIT_DISTANCE, real_t(64.0));
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_LINEAR_DAMP_OVERRIDE_MODE, PS2DE::AREA_SPACE_OVERRIDE_COMBINE);
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_LINEAR_DAMP, real_t(0.25));
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_ANGULAR_DAMP_OVERRIDE_MODE, PS2DE::AREA_SPACE_OVERRIDE_REPLACE);
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_ANGULAR_DAMP, real_t(0.75));
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_PRIORITY, real_t(3.0));

	scope.server->area_set_space(area, scope.space);
	scope.step(5);

	CHECK(static_cast<int>(scope.server->area_get_param(area, PS2DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE)) == static_cast<int>(PS2DE::AREA_SPACE_OVERRIDE_REPLACE_COMBINE));
	CHECK(real_t(scope.server->area_get_param(area, PS2DE::AREA_PARAM_GRAVITY)) == doctest::Approx(321.0));
	CHECK(Vector2(scope.server->area_get_param(area, PS2DE::AREA_PARAM_GRAVITY_VECTOR)) == Vector2(1, 0));
	CHECK(static_cast<bool>(scope.server->area_get_param(area, PS2DE::AREA_PARAM_GRAVITY_IS_POINT)));
	CHECK(real_t(scope.server->area_get_param(area, PS2DE::AREA_PARAM_GRAVITY_POINT_UNIT_DISTANCE)) == doctest::Approx(64.0));
	CHECK(static_cast<int>(scope.server->area_get_param(area, PS2DE::AREA_PARAM_LINEAR_DAMP_OVERRIDE_MODE)) == static_cast<int>(PS2DE::AREA_SPACE_OVERRIDE_COMBINE));
	CHECK(real_t(scope.server->area_get_param(area, PS2DE::AREA_PARAM_LINEAR_DAMP)) == doctest::Approx(0.25));
	CHECK(static_cast<int>(scope.server->area_get_param(area, PS2DE::AREA_PARAM_ANGULAR_DAMP_OVERRIDE_MODE)) == static_cast<int>(PS2DE::AREA_SPACE_OVERRIDE_REPLACE));
	CHECK(real_t(scope.server->area_get_param(area, PS2DE::AREA_PARAM_ANGULAR_DAMP)) == doctest::Approx(0.75));
	CHECK(real_t(scope.server->area_get_param(area, PS2DE::AREA_PARAM_PRIORITY)) == doctest::Approx(3.0));

	CHECK(body_events.is_empty());
	CHECK(area_events.is_empty());
}

TEST_CASE("[Modules][JoltPhysics2D] T-AR1 Body enter and exit callbacks carry the right shape indices, exits first") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(0.0), real_t(0.0), real_t(0.0)); // No gravity or damping: velocities stay as set.
	clear_events();

	const RID area = make_area(scope, Transform2D());
	const RID area_shape = scope.rectangle(Vector2(40, 40));
	scope.server->area_add_shape(area, area_shape, Transform2D(real_t(0.0), Vector2(-100, 0)));
	scope.server->area_add_shape(area, area_shape, Transform2D(real_t(0.0), Vector2(100, 0)));
	scope.server->area_set_monitor_callback(area, callable_mp_static(&record_body_event));
	scope.server->area_set_space(area, scope.space);

	SUBCASE("A body crossing both shapes enters and leaves each in order") {
		const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(-300, 0)), scope.circle(real_t(10.0)));
		scope.server->body_attach_object_instance_id(body, ObjectID(static_cast<uint64_t>(1001)));
		scope.server->body_set_state(body, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(600, 0));

		scope.step(60);

		REQUIRE_OR_RETURN(body_events.size() == 4, "The wrong number of events was reported.");
		CHECK(is_event(body_events[0], PS2DE::AREA_BODY_ADDED, body, 0, 0));
		CHECK(is_event(body_events[1], PS2DE::AREA_BODY_REMOVED, body, 0, 0));
		CHECK(is_event(body_events[2], PS2DE::AREA_BODY_ADDED, body, 0, 1));
		CHECK(is_event(body_events[3], PS2DE::AREA_BODY_REMOVED, body, 0, 1));

		for (const MonitorEvent &event : body_events) {
			CHECK(event.instance_id == ObjectID(static_cast<uint64_t>(1001)));
		}
	}

	SUBCASE("A body moved from one shape to the other reports the exit before the enter in the same flush") {
		const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(-100, 0)), scope.circle(real_t(10.0)));
		scope.server->body_set_state(body, PS2DE::BODY_STATE_CAN_SLEEP, false);

		scope.step(2);
		REQUIRE_OR_RETURN(body_events.size() == 1, "The wrong number of events was reported.");
		CHECK(is_event(body_events[0], PS2DE::AREA_BODY_ADDED, body, 0, 0));

		clear_events();
		scope.server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, Transform2D(real_t(0.0), Vector2(100, 0)));
		scope.step(1);

		REQUIRE_OR_RETURN(body_events.size() == 2, "The wrong number of events was reported.");
		CHECK(is_event(body_events[0], PS2DE::AREA_BODY_REMOVED, body, 0, 0));
		CHECK(is_event(body_events[1], PS2DE::AREA_BODY_ADDED, body, 0, 1));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-AR2 Area-area monitoring respects monitorable") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	clear_events();

	const RID area_shape = scope.rectangle(Vector2(50, 50));

	const RID monitor = make_area(scope, Transform2D());
	scope.server->area_add_shape(monitor, area_shape);
	scope.server->area_set_area_monitor_callback(monitor, callable_mp_static(&record_area_event));
	scope.server->area_set_monitorable(monitor, false);
	scope.server->area_set_space(monitor, scope.space);

	const RID other = make_area(scope, Transform2D(real_t(0.0), Vector2(30, 0)));
	scope.server->area_add_shape(other, area_shape);
	scope.server->area_set_monitorable(other, false);
	scope.server->area_set_space(other, scope.space);

	scope.step(5);
	CHECK(area_events.is_empty());

	scope.server->area_set_monitorable(other, true);
	scope.step(5);

	REQUIRE_OR_RETURN(area_events.size() == 1, "The wrong number of events was reported.");
	CHECK(is_event(area_events[0], PS2DE::AREA_BODY_ADDED, other, 0, 0));

	clear_events();
	scope.server->area_set_monitorable(other, false);
	scope.step(5);

	REQUIRE_OR_RETURN(area_events.size() == 1, "The wrong number of events was reported.");
	CHECK(is_event(area_events[0], PS2DE::AREA_BODY_REMOVED, other, 0, 0));

	SUBCASE("The monitored area does not see the monitoring one, which is not monitorable") {
		clear_events();
		scope.server->area_set_area_monitor_callback(other, callable_mp_static(&record_area_event));
		scope.step(5);

		CHECK(area_events.is_empty());
	}
}

// Godot 2D (GodotBody2D::_compute_area_gravity_and_damping): areas in priority order, highest first. COMBINE adds,
// REPLACE sets, *_REPLACE stops; the space's default gravity is added unless an area stopped.
TEST_CASE("[Modules][JoltPhysics2D] T-AR3 Gravity override modes and priority give Godot's total gravity") {
	// The body's total gravity comes from WP3's force integration (JoltBody2D::pre_step).
	struct Expected {
		PS2DE::AreaSpaceOverrideMode mode;
		Vector2 gravity;
	};

	// Area A: priority 2, (0, 100), the mode under test. Area B: priority 1, COMBINE, (50, 0). Space: (0, 980).
	const Expected cases[] = {
		{ PS2DE::AREA_SPACE_OVERRIDE_DISABLED, Vector2(50, 980) },
		{ PS2DE::AREA_SPACE_OVERRIDE_COMBINE, Vector2(50, 1080) },
		{ PS2DE::AREA_SPACE_OVERRIDE_COMBINE_REPLACE, Vector2(0, 100) },
		{ PS2DE::AREA_SPACE_OVERRIDE_REPLACE, Vector2(0, 100) },
		{ PS2DE::AREA_SPACE_OVERRIDE_REPLACE_COMBINE, Vector2(50, 1080) },
	};

	for (const Expected &expected : cases) {
		ServerScope scope;
		REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
		scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));

		const RID area_shape = scope.rectangle(Vector2(200, 200));

		const RID area_a = make_area(scope, Transform2D());
		scope.server->area_add_shape(area_a, area_shape);
		scope.server->area_set_param(area_a, PS2DE::AREA_PARAM_PRIORITY, real_t(2.0));
		scope.server->area_set_param(area_a, PS2DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE, expected.mode);
		scope.server->area_set_param(area_a, PS2DE::AREA_PARAM_GRAVITY_VECTOR, Vector2(0, 1));
		scope.server->area_set_param(area_a, PS2DE::AREA_PARAM_GRAVITY, real_t(100.0));
		scope.server->area_set_space(area_a, scope.space);

		const RID area_b = make_area(scope, Transform2D());
		scope.server->area_add_shape(area_b, area_shape);
		scope.server->area_set_param(area_b, PS2DE::AREA_PARAM_PRIORITY, real_t(1.0));
		scope.server->area_set_param(area_b, PS2DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE, PS2DE::AREA_SPACE_OVERRIDE_COMBINE);
		scope.server->area_set_param(area_b, PS2DE::AREA_PARAM_GRAVITY_VECTOR, Vector2(1, 0));
		scope.server->area_set_param(area_b, PS2DE::AREA_PARAM_GRAVITY, real_t(50.0));
		scope.server->area_set_space(area_b, scope.space);

		const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(), scope.circle(real_t(10.0)));
		scope.server->body_set_state(body, PS2DE::BODY_STATE_CAN_SLEEP, false);

		scope.step(2);

		CHECK_MESSAGE(is_near(total_gravity(scope, body), expected.gravity, real_t(0.01)), vformat("Mode %d.", static_cast<int>(expected.mode)));
	}

	SUBCASE("The higher priority decides, whatever the creation order") {
		ServerScope scope;
		REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
		scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));

		const RID area_shape = scope.rectangle(Vector2(200, 200));

		// Created first, lower priority: REPLACE with (0, 100).
		const RID low = make_area(scope, Transform2D());
		scope.server->area_add_shape(low, area_shape);
		scope.server->area_set_param(low, PS2DE::AREA_PARAM_PRIORITY, real_t(0.0));
		scope.server->area_set_param(low, PS2DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE, PS2DE::AREA_SPACE_OVERRIDE_REPLACE);
		scope.server->area_set_param(low, PS2DE::AREA_PARAM_GRAVITY_VECTOR, Vector2(0, 1));
		scope.server->area_set_param(low, PS2DE::AREA_PARAM_GRAVITY, real_t(100.0));
		scope.server->area_set_space(low, scope.space);

		// Created second, higher priority: COMBINE_REPLACE with (50, 0), which stops before the low one.
		const RID high = make_area(scope, Transform2D());
		scope.server->area_add_shape(high, area_shape);
		scope.server->area_set_param(high, PS2DE::AREA_PARAM_PRIORITY, real_t(5.0));
		scope.server->area_set_param(high, PS2DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE, PS2DE::AREA_SPACE_OVERRIDE_COMBINE_REPLACE);
		scope.server->area_set_param(high, PS2DE::AREA_PARAM_GRAVITY_VECTOR, Vector2(1, 0));
		scope.server->area_set_param(high, PS2DE::AREA_PARAM_GRAVITY, real_t(50.0));
		scope.server->area_set_space(high, scope.space);

		const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(), scope.circle(real_t(10.0)));
		scope.server->body_set_state(body, PS2DE::BODY_STATE_CAN_SLEEP, false);

		scope.step(2);
		CHECK(is_near(total_gravity(scope, body), Vector2(50, 0), real_t(0.01)));

		// Swapping the priorities lets the REPLACE area decide.
		scope.server->area_set_param(low, PS2DE::AREA_PARAM_PRIORITY, real_t(10.0));
		scope.step(2);
		CHECK(is_near(total_gravity(scope, body), Vector2(0, 100), real_t(0.01)));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-AR4 Point gravity follows GodotArea2D's formula") {
	// The body's total gravity comes from WP3's force integration.
	// GodotArea2D: with a unit distance d, g(r) = gravity * d^2 / r^2 towards the centre; without one, g = gravity.
	const real_t gravity = real_t(500.0);
	const real_t unit_distance = real_t(100.0);
	const Vector2 positions[] = { Vector2(100, 0), Vector2(0, 200), Vector2(-400, 0) };

	for (const bool with_unit_distance : { true, false }) {
		ServerScope scope;
		REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

		const RID area = make_area(scope, Transform2D(real_t(0.0), Vector2(0, 0)));
		scope.server->area_add_shape(area, scope.circle(real_t(1000.0)));
		scope.server->area_set_param(area, PS2DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE, PS2DE::AREA_SPACE_OVERRIDE_REPLACE);
		scope.server->area_set_param(area, PS2DE::AREA_PARAM_GRAVITY_IS_POINT, true);
		scope.server->area_set_param(area, PS2DE::AREA_PARAM_GRAVITY_VECTOR, Vector2(0, 0));
		scope.server->area_set_param(area, PS2DE::AREA_PARAM_GRAVITY, gravity);
		scope.server->area_set_param(area, PS2DE::AREA_PARAM_GRAVITY_POINT_UNIT_DISTANCE, with_unit_distance ? unit_distance : real_t(0.0));
		scope.server->area_set_space(area, scope.space);

		LocalVector<RID> bodies;
		for (const Vector2 &position : positions) {
			const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), position), scope.circle(real_t(5.0)));
			scope.server->body_set_state(body, PS2DE::BODY_STATE_CAN_SLEEP, false);
			bodies.push_back(body);
		}

		// Two steps: the area reaches a body in the step they first overlap and acts from the next one, as in Godot.
		// GodotStep2D::step runs GodotBody2D::integrate_forces, which builds the gravity from the body's areas, before
		// GodotAreaPair2D::pre_solve adds the area with body->add_area. The bodies move about 0.15 px meanwhile.
		scope.step(2);

		for (uint32_t i = 0; i < bodies.size(); i++) {
			const Vector2 position = scope.get_transform(bodies[i]).get_origin();
			const real_t distance = position.length();
			const real_t strength = with_unit_distance ? gravity * unit_distance * unit_distance / (distance * distance) : gravity;
			const Vector2 expected = -position.normalized() * strength;
			const Vector2 total = total_gravity(scope, bodies[i]);

			// Printed with a failed check, so a report shows the values.
			CAPTURE(position);
			CAPTURE(total);
			CAPTURE(expected);
			CHECK_MESSAGE(is_near(total, expected, strength * real_t(0.01)), vformat("Body %d, unit distance %s.", i, with_unit_distance ? "on" : "off"));
		}
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-AR5 Damp overrides combine and replace") {
	// The body's total damping comes from WP3's force integration.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(0.0), real_t(0.5), real_t(0.25));

	const RID area = make_area(scope, Transform2D());
	scope.server->area_add_shape(area, scope.rectangle(Vector2(200, 200)));
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_LINEAR_DAMP_OVERRIDE_MODE, PS2DE::AREA_SPACE_OVERRIDE_COMBINE);
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_LINEAR_DAMP, real_t(2.0));
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_ANGULAR_DAMP_OVERRIDE_MODE, PS2DE::AREA_SPACE_OVERRIDE_COMBINE);
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_ANGULAR_DAMP, real_t(3.0));
	scope.server->area_set_space(area, scope.space);

	const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(), scope.circle(real_t(10.0)));
	scope.server->body_set_state(body, PS2DE::BODY_STATE_CAN_SLEEP, false);

	const auto damping = [&scope, body](real_t &r_linear, real_t &r_angular) {
		const PhysicsDirectBodyState2D *state = scope.server->body_get_direct_state(body);
		REQUIRE_OR_RETURN(state != nullptr, "The body has no direct state.");
		r_linear = state->get_total_linear_damp();
		r_angular = state->get_total_angular_damp();
	};

	real_t linear = real_t(0.0);
	real_t angular = real_t(0.0);

	scope.step(2);
	damping(linear, angular);
	CHECK(linear == doctest::Approx(2.5)); // Area 2 + space 0.5 (+ body 0, COMBINE).
	CHECK(angular == doctest::Approx(3.25));

	scope.server->area_set_param(area, PS2DE::AREA_PARAM_LINEAR_DAMP_OVERRIDE_MODE, PS2DE::AREA_SPACE_OVERRIDE_REPLACE);
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_ANGULAR_DAMP_OVERRIDE_MODE, PS2DE::AREA_SPACE_OVERRIDE_REPLACE);
	scope.step(2);
	damping(linear, angular);
	CHECK(linear == doctest::Approx(2.0));
	CHECK(angular == doctest::Approx(3.0));

	scope.server->body_set_param(body, PS2DE::BODY_PARAM_LINEAR_DAMP_MODE, PS2DE::BODY_DAMP_MODE_REPLACE);
	scope.server->body_set_param(body, PS2DE::BODY_PARAM_LINEAR_DAMP, real_t(1.0));
	scope.server->body_set_param(body, PS2DE::BODY_PARAM_ANGULAR_DAMP_MODE, PS2DE::BODY_DAMP_MODE_COMBINE);
	scope.server->body_set_param(body, PS2DE::BODY_PARAM_ANGULAR_DAMP, real_t(0.5));
	scope.step(2);
	damping(linear, angular);
	CHECK(linear == doctest::Approx(1.0)); // The body's REPLACE wins over every area.
	CHECK(angular == doctest::Approx(3.5));
}

TEST_CASE("[Modules][JoltPhysics2D] T-AR6 A disabled area shape stops reporting and re-enters when enabled") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	clear_events();

	const RID area = make_area(scope, Transform2D());
	scope.server->area_add_shape(area, scope.rectangle(Vector2(50, 50)));
	scope.server->area_set_monitor_callback(area, callable_mp_static(&record_body_event));
	scope.server->area_set_space(area, scope.space);

	const RID body = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), scope.circle(real_t(10.0)));

	scope.step(2);
	REQUIRE_OR_RETURN(body_events.size() == 1, "The wrong number of events was reported.");
	CHECK(is_event(body_events[0], PS2DE::AREA_BODY_ADDED, body, 0, 0));

	clear_events();
	scope.server->area_set_shape_disabled(area, 0, true);
	scope.step(2);
	REQUIRE_OR_RETURN(body_events.size() == 1, "The wrong number of events was reported.");
	CHECK(is_event(body_events[0], PS2DE::AREA_BODY_REMOVED, body, 0, 0));

	clear_events();
	scope.step(5);
	CHECK(body_events.is_empty());

	scope.server->area_set_shape_disabled(area, 0, false);
	scope.step(2);
	REQUIRE_OR_RETURN(body_events.size() == 1, "The wrong number of events was reported.");
	CHECK(is_event(body_events[0], PS2DE::AREA_BODY_ADDED, body, 0, 0));
}

// Godot reports the net change of a flush per (body shape, area shape) index pair, so changing an area's shapes
// while a body is inside reports only the index pairs that really changed.
TEST_CASE("[Modules][JoltPhysics2D] T-AR7 Changing an area's shapes with a body inside reports only the changed shapes") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	clear_events();

	const RID area_shape = scope.rectangle(Vector2(40, 40));

	const RID area = make_area(scope, Transform2D());
	scope.server->area_add_shape(area, area_shape, Transform2D(real_t(0.0), Vector2(-60, 0)));
	scope.server->area_add_shape(area, area_shape, Transform2D(real_t(0.0), Vector2(60, 0)));
	scope.server->area_set_monitor_callback(area, callable_mp_static(&record_body_event));
	scope.server->area_set_space(area, scope.space);

	// One body overlapping both area shapes.
	const RID body = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), scope.circle(real_t(150.0)));

	scope.step(2);
	REQUIRE_OR_RETURN(body_events.size() == 2, "The wrong number of events was reported.");
	CHECK(is_event(body_events[0], PS2DE::AREA_BODY_ADDED, body, 0, 0));
	CHECK(is_event(body_events[1], PS2DE::AREA_BODY_ADDED, body, 0, 1));

	clear_events();

	SUBCASE("Moving one shape away exits only that shape") {
		scope.server->area_set_shape_transform(area, 1, Transform2D(real_t(0.0), Vector2(1000, 0)));
		scope.step(2);

		REQUIRE_OR_RETURN(body_events.size() == 1, "The wrong number of events was reported.");
		CHECK(is_event(body_events[0], PS2DE::AREA_BODY_REMOVED, body, 0, 1));
	}

	SUBCASE("Removing the first shape exits the last index; the shape left keeps index 0 without events") {
		scope.server->area_remove_shape(area, 0);
		scope.step(2);

		REQUIRE_OR_RETURN(body_events.size() == 1, "The wrong number of events was reported.");
		CHECK(is_event(body_events[0], PS2DE::AREA_BODY_REMOVED, body, 0, 1));

		// The mapping was refreshed: moving the shape left away now reports it as index 0.
		clear_events();
		scope.server->area_set_shape_transform(area, 0, Transform2D(real_t(0.0), Vector2(1000, 0)));
		scope.step(2);

		REQUIRE_OR_RETURN(body_events.size() == 1, "The wrong number of events was reported.");
		CHECK(is_event(body_events[0], PS2DE::AREA_BODY_REMOVED, body, 0, 0));
	}

	SUBCASE("Replacing a shape by another one that still overlaps reports nothing") {
		scope.server->area_set_shape(area, 1, scope.rectangle(Vector2(30, 30)));
		scope.step(2);

		CHECK(body_events.is_empty());
	}
}

// A box (half extents 10) placed 5 px into a static floor whose top is at y = -20, so it touches on the first step.
inline RID make_overlapping_box(ServerScope &p_scope, RID &r_ground) {
	r_ground = p_scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), p_scope.rectangle(Vector2(200, 20)));

	const RID box = p_scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(0, -25)), p_scope.rectangle(Vector2(10, 10)));
	p_scope.server->body_set_state(box, PS2DE::BODY_STATE_CAN_SLEEP, false);
	return box;
}

TEST_CASE("[Modules][JoltPhysics2D] T-CT1 Reported contacts respect max_contacts_reported and carry positions, normals and shapes") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(0.0), real_t(0.0), real_t(0.0)); // No gravity or damping: velocities stay as set.

	RID ground;
	const RID box = make_overlapping_box(scope, ground);
	scope.server->body_set_max_contacts_reported(box, 4);

	scope.step(1);

	const PhysicsDirectBodyState2D *state = scope.server->body_get_direct_state(box);
	REQUIRE_OR_RETURN(state != nullptr, "The body has no direct state.");

	const int count = state->get_contact_count();
	CHECK(count >= 1);
	CHECK(count <= 4);

	for (int i = 0; i < count; i++) {
		// The floor pushes the box up (negative y), and both contact points lie in the overlap, in pixels.
		CHECK(is_near(state->get_contact_local_normal(i), Vector2(0, -1), real_t(0.05)));
		CHECK(state->get_contact_local_position(i).y >= real_t(-21.0));
		CHECK(state->get_contact_local_position(i).y <= real_t(-14.0));
		CHECK(Math::abs(state->get_contact_local_position(i).x) <= real_t(11.0));
		CHECK(state->get_contact_collider_position(i).y >= real_t(-21.0));
		CHECK(state->get_contact_collider_position(i).y <= real_t(-14.0));
		CHECK(state->get_contact_local_shape(i) == 0);
		CHECK(state->get_contact_collider_shape(i) == 0);
		CHECK(state->get_contact_collider(i) == ground);
	}

	scope.server->body_set_max_contacts_reported(box, 1);
	scope.step(1);

	state = scope.server->body_get_direct_state(box);
	REQUIRE_OR_RETURN(state != nullptr, "The body has no direct state.");
	CHECK(state->get_contact_count() <= 1);

	scope.server->body_set_max_contacts_reported(box, 0);
	scope.step(1);

	state = scope.server->body_get_direct_state(box);
	REQUIRE_OR_RETURN(state != nullptr, "The body has no direct state.");
	CHECK(state->get_contact_count() == 0);
}

TEST_CASE("[Modules][JoltPhysics2D] T-CT2 The contact impulse of a resting body is about m g dt") {
	// The box rests on the floor through WP3's gravity integration.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));

	const RID ground = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), scope.rectangle(Vector2(200, 20)));
	const RID box = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(0, -30)), scope.rectangle(Vector2(10, 10)));
	scope.server->body_set_state(box, PS2DE::BODY_STATE_CAN_SLEEP, false);
	scope.server->body_set_param(box, PS2DE::BODY_PARAM_MASS, real_t(2.0));
	scope.server->body_set_max_contacts_reported(box, 4);

	scope.step(60);

	const PhysicsDirectBodyState2D *state = scope.server->body_get_direct_state(box);
	REQUIRE_OR_RETURN(state != nullptr, "The body has no direct state.");
	REQUIRE_OR_RETURN(state->get_contact_count() > 0, "The body should report a contact.");

	Vector2 total_impulse;
	for (int i = 0; i < state->get_contact_count(); i++) {
		CHECK(state->get_contact_collider(i) == ground);
		total_impulse += state->get_contact_impulse(i);
	}

	// m g dt = 2 * 980 / 60. Jolt estimates the impulse (PLAN-B R3), hence 20 %.
	const real_t expected = real_t(2.0) * real_t(980.0) * STEP;
	CHECK(total_impulse.length() == doctest::Approx(expected).epsilon(0.2));
}

TEST_CASE("[Modules][JoltPhysics2D] T-CT3 Debug contacts are returned in pixels") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(0.0), real_t(0.0), real_t(0.0)); // No gravity or damping: velocities stay as set.
	scope.server->space_set_debug_contacts(scope.space, 32);

	RID ground;
	make_overlapping_box(scope, ground);

	scope.step(1);

	const int count = scope.server->space_get_contact_count(scope.space);
	CHECK(count > 0);
	CHECK(count <= 32);
	CHECK(count % 2 == 0); // Both points of each contact, like GodotBodyPair2D.

	const Vector<Vector2> contacts = scope.server->space_get_contacts(scope.space);
	CHECK(contacts.size() == count);

	for (const Vector2 &point : contacts) {
		// In metres these would be about -0.2; in pixels they lie in the 5 px overlap at y = -20 … -15.
		CHECK(point.y >= real_t(-21.0));
		CHECK(point.y <= real_t(-14.0));
		CHECK(Math::abs(point.x) <= real_t(11.0));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-CT4 A rigid body whose mask excludes a static body passes through it, as in GodotBodyPair2D") {
	// The floor's mask holds the box's layer, but a static body never responds (collide_A needs a rigid body), and the
	// box's mask excludes the floor: neither side collides.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(0.0), real_t(0.0), real_t(0.0)); // No gravity or damping: velocities stay as set.
	scope.server->space_set_debug_contacts(scope.space, 32);

	RID ground;
	const RID box = make_overlapping_box(scope, ground);
	scope.server->body_set_collision_layer(ground, 1);
	scope.server->body_set_collision_mask(ground, 1);
	scope.server->body_set_collision_layer(box, 1);
	scope.server->body_set_collision_mask(box, 2);

	const Vector2 velocity(0, 600);
	scope.server->body_set_state(box, PS2DE::BODY_STATE_LINEAR_VELOCITY, velocity);

	SUBCASE("Without contact reporting the pair is ignored: nothing is reported or drawn") {
		scope.step(1);

		CHECK(scope.server->space_get_contact_count(scope.space) == 0);
		// Godot pairs them in the broad phase (the floor's mask holds the box's layer), so the pair counts though nothing collides.
		CHECK(scope.server->get_process_info(PS2DE::INFO_COLLISION_PAIRS) == 1);

		const PhysicsDirectBodyState2D *state = scope.server->body_get_direct_state(box);
		REQUIRE_OR_RETURN(state != nullptr, "The body has no direct state.");
		CHECK(state->get_contact_count() == 0);

		// 30 steps at 10 px per step take the box from y = -25 well past the floor's bottom at y = 20.
		scope.step(29);

		CHECK(is_near(scope.get_linear_velocity(box), velocity));
		CHECK(scope.get_transform(box).get_origin().y > real_t(40.0));
		CHECK(scope.server->space_get_contact_count(scope.space) == 0);
	}

	SUBCASE("With contact reporting the pair only reports: contacts without impulse, drawn, and the box still passes") {
		scope.server->body_set_max_contacts_reported(box, 4);

		scope.step(1);

		const PhysicsDirectBodyState2D *state = scope.server->body_get_direct_state(box);
		REQUIRE_OR_RETURN(state != nullptr, "The body has no direct state.");
		const int count = state->get_contact_count();
		CHECK(count >= 1);

		for (int i = 0; i < count; i++) {
			CHECK(state->get_contact_collider(i) == ground);
			CHECK(state->get_contact_impulse(i) == Vector2());
		}

		CHECK(scope.server->space_get_contact_count(scope.space) > 0);
		CHECK(scope.server->get_process_info(PS2DE::INFO_COLLISION_PAIRS) == 1);

		scope.step(29);

		CHECK(is_near(scope.get_linear_velocity(box), velocity));
		CHECK(scope.get_transform(box).get_origin().y > real_t(40.0));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-CT5 INFO_COLLISION_PAIRS counts broad-phase shape pairs, as GodotSpace2D") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(0.0), real_t(0.0), real_t(0.0)); // No gravity or damping: velocities stay as set.

	// A floor of two shapes that meet under the box, which overlaps both by 5 px. Godot counts one broad-phase pair per
	// overlapping shape pair (GodotSpace2D::_broadphase_pair), so the box makes two pairs with the one floor body.
	const RID floor_shape = scope.rectangle(Vector2(100, 20));
	const RID ground = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), floor_shape, Transform2D(real_t(0.0), Vector2(-100, 0)));
	scope.server->body_add_shape(ground, floor_shape, Transform2D(real_t(0.0), Vector2(100, 0)));

	const RID box = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(0, -25)), scope.rectangle(Vector2(10, 10)));
	scope.server->body_set_state(box, PS2DE::BODY_STATE_CAN_SLEEP, false);
	// Reporting contacts turns Jolt's manifold reduction off, so each sub-shape pair keeps its own manifold.
	scope.server->body_set_max_contacts_reported(box, 8);

	scope.step(1);

	const PhysicsDirectBodyState2D *state = scope.server->body_get_direct_state(box);
	REQUIRE_OR_RETURN(state != nullptr, "The body has no direct state.");
	bool touches_shape0 = false;
	bool touches_shape1 = false;
	for (int i = 0; i < state->get_contact_count(); i++) {
		touches_shape0 = touches_shape0 || state->get_contact_collider_shape(i) == 0;
		touches_shape1 = touches_shape1 || state->get_contact_collider_shape(i) == 1;
	}
	CHECK(touches_shape0);
	CHECK(touches_shape1);

	CHECK(scope.server->get_process_info(PS2DE::INFO_COLLISION_PAIRS) == 2);
}

// Monitor callbacks of the two areas of T-AR8, in call order: "area status rid other_shape self_shape".
inline LocalVector<String> rollback_events;

inline void log_rollback_event(int p_area, const Variant &p_status, const Variant &p_rid, const Variant &p_other_shape, const Variant &p_self_shape) {
	const RID rid = p_rid;
	rollback_events.push_back(vformat("%d %d %d %d %d", p_area, static_cast<int>(p_status), static_cast<int64_t>(rid.get_id()), static_cast<int>(p_other_shape), static_cast<int>(p_self_shape)));
}

inline void log_rollback_area1_event(const Variant &p_status, const Variant &p_rid, const Variant &, const Variant &p_other_shape, const Variant &p_self_shape) {
	log_rollback_event(1, p_status, p_rid, p_other_shape, p_self_shape);
}

inline void log_rollback_area2_event(const Variant &p_status, const Variant &p_rid, const Variant &, const Variant &p_other_shape, const Variant &p_self_shape) {
	log_rollback_event(2, p_status, p_rid, p_other_shape, p_self_shape);
}

inline LocalVector<String> rollback_events_from(uint32_t p_first) {
	LocalVector<String> events;
	for (uint32_t i = p_first; i < rollback_events.size(); i++) {
		events.push_back(rollback_events[i]);
	}
	return events;
}

inline bool same_events(const LocalVector<String> &p_a, const LocalVector<String> &p_b) {
	if (p_a.size() != p_b.size()) {
		return false;
	}
	for (uint32_t i = 0; i < p_a.size(); i++) {
		if (p_a[i] != p_b[i]) {
			return false;
		}
	}
	return true;
}

TEST_CASE("[Modules][JoltPhysics2D] T-AR8 A rollback restore replays the order of monitor callbacks and of equal-priority areas") {
	// Two bodies move right through two areas of equal priority. Body 2 is made second but enters first, and area 2
	// is made second but is entered first, so first-enter and arrival order are the opposite of Jolt body id order.
	// Area 2 REPLACEs the gravity and area 1 COMBINE_REPLACEs it: in arrival order (area 2 first) the bodies fall; in
	// body id order (area 1 first) they would be pushed right. At step 25 area 2 is moved away, so both bodies leave it
	// in the same flush and its two exits are reported in first-enter order (body 2, then body 1).
	// The body hash of the first subcase relies on JoltBody2D listing equal-priority areas by JoltArea2D::get_body_arrival
	// (the restore re-adds both areas to both bodies).
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	JoltPhysicsServer2D *jolt = JoltPhysicsServer2D::get_singleton();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 2D server exists.");
	rollback_events.clear();

	const RID box_shape = scope.rectangle(Vector2(10, 10));
	LocalVector<RID> bodies;
	bodies.push_back(scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(-200, 0)), box_shape));
	bodies.push_back(scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(-180, 100)), box_shape));
	for (const RID &body : bodies) {
		scope.server->body_set_state(body, PS2DE::BODY_STATE_CAN_SLEEP, false);
		scope.server->body_set_state(body, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(600, 0));
	}

	const RID area_shape = scope.rectangle(Vector2(150, 1000));

	const RID area1 = make_area(scope, Transform2D(real_t(0.0), Vector2(100, 0)));
	scope.server->area_add_shape(area1, area_shape);
	scope.server->area_set_param(area1, PS2DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE, PS2DE::AREA_SPACE_OVERRIDE_COMBINE_REPLACE);
	scope.server->area_set_param(area1, PS2DE::AREA_PARAM_GRAVITY_VECTOR, Vector2(1, 0));
	scope.server->area_set_param(area1, PS2DE::AREA_PARAM_GRAVITY, real_t(300.0));
	scope.server->area_set_monitor_callback(area1, callable_mp_static(&log_rollback_area1_event));
	scope.server->area_set_space(area1, scope.space);

	const RID area2 = make_area(scope, Transform2D(real_t(0.0), Vector2(0, 0)));
	scope.server->area_add_shape(area2, area_shape);
	scope.server->area_set_param(area2, PS2DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE, PS2DE::AREA_SPACE_OVERRIDE_REPLACE);
	scope.server->area_set_param(area2, PS2DE::AREA_PARAM_GRAVITY_VECTOR, Vector2(0, 1));
	scope.server->area_set_param(area2, PS2DE::AREA_PARAM_GRAVITY, real_t(500.0));
	scope.server->area_set_monitor_callback(area2, callable_mp_static(&log_rollback_area2_event));
	scope.server->area_set_space(area2, scope.space);

	constexpr int MOVE_STEP = 25;
	constexpr int LAST_STEP = 60;

	// One step of the script: the same input on every run.
	const auto advance = [&](int p_step) {
		if (p_step == MOVE_STEP) {
			scope.server->area_set_transform(area2, Transform2D(real_t(0.0), Vector2(0, 5000)));
		}
		scope.server->step(STEP);
	};

	const auto run = [&](int p_from, int p_to) {
		for (int i = p_from; i < p_to; i++) {
			advance(i);
			scope.server->flush_queries();
		}
	};

	run(0, 20);

	// Both bodies are in both areas here.
	const PackedByteArray snapshot_inside = jolt->space_snapshot(scope.space);
	REQUIRE_OR_RETURN(!snapshot_inside.is_empty(), "The snapshot was not taken.");

	// First run, with a second snapshot between the step that moves area 2 and its flush: the exits are queued then.
	rollback_events.clear();
	run(20, MOVE_STEP);
	advance(MOVE_STEP);
	const PackedByteArray snapshot_queued = jolt->space_snapshot(scope.space);
	REQUIRE_OR_RETURN(!snapshot_queued.is_empty(), "The snapshot was not taken.");
	const uint32_t events_before_flush = rollback_events.size();
	scope.server->flush_queries();
	run(MOVE_STEP + 1, LAST_STEP);

	const LocalVector<String> first_run = rollback_events_from(0);
	const LocalVector<String> first_run_after_queue = rollback_events_from(events_before_flush);
	const uint32_t first_run_bodies = hash_body_states(scope, bodies);
	const Vector2 first_run_position = scope.get_transform(bodies[0]).get_origin();

	// The queued exits come first after the flush, body 2 (first in) before body 1.
	const String removed = itos(static_cast<int>(PS2DE::AREA_BODY_REMOVED));
	REQUIRE_OR_RETURN(first_run_after_queue.size() >= 2, "The wrong number of events was reported.");
	CHECK(first_run_after_queue[0] == vformat("2 %s %d 0 0", removed, static_cast<int64_t>(bodies[1].get_id())));
	CHECK(first_run_after_queue[1] == vformat("2 %s %d 0 0", removed, static_cast<int64_t>(bodies[0].get_id())));

	// Arrival order: area 2's REPLACE applied, so body 1 fell and was not pushed right beyond its own velocity.
	CHECK(first_run_position.y > real_t(10.0));

	SUBCASE("Restoring a snapshot taken between flushes replays the callbacks in the same order") {
		rollback_events.clear();
		REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot_inside), "The snapshot was refused.");
		CHECK(rollback_events.is_empty());

		run(20, LAST_STEP);

		CHECK(same_events(rollback_events, first_run));
		CHECK(hash_body_states(scope, bodies) == first_run_bodies);
	}

	SUBCASE("Restoring a snapshot taken between a step and flush_queries reports the queued events at the next flush") {
		rollback_events.clear();
		REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot_queued), "The snapshot was refused.");
		CHECK(rollback_events.is_empty());

		scope.server->flush_queries();
		run(MOVE_STEP + 1, LAST_STEP);

		CHECK(same_events(rollback_events, first_run_after_queue));
		CHECK(hash_body_states(scope, bodies) == first_run_bodies);
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-AR8 A rollback restore that re-adds an overriding area leaves a sleeping body asleep") {
	// The snapshot holds a body asleep inside an area that overrides gravity. The body is then moved out, which wakes it
	// and ends the overlap. The restore puts the body back asleep first, then re-adds the area to it; adding an
	// overriding area outside a restore wakes the body (JoltBody2D::add_area), so this checks the restore does not.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	JoltPhysicsServer2D *jolt = JoltPhysicsServer2D::get_singleton();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 2D server exists.");

	const RID area = make_area(scope, Transform2D());
	scope.server->area_add_shape(area, scope.rectangle(Vector2(50, 50)));
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE, PS2DE::AREA_SPACE_OVERRIDE_REPLACE);
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_GRAVITY, real_t(0.0)); // No gravity inside, so the body can sleep.
	scope.server->area_set_space(area, scope.space);

	const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(), scope.rectangle(Vector2(10, 10)));

	scope.step(120);
	REQUIRE_OR_RETURN(static_cast<bool>(scope.server->body_get_state(body, PS2DE::BODY_STATE_SLEEPING)), "The body should be asleep.");

	// And stays asleep: every step is checked, since a body that keeps waking is asleep on some of them.
	for (int i = 0; i < 6; i++) {
		scope.step();
		CHECK(static_cast<bool>(scope.server->body_get_state(body, PS2DE::BODY_STATE_SLEEPING)));
	}

	const PackedByteArray snapshot = jolt->space_snapshot(scope.space);
	REQUIRE_OR_RETURN(!snapshot.is_empty(), "The snapshot was not taken.");
	const Vector2 asleep_position = scope.get_transform(body).get_origin();

	scope.server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, Transform2D(real_t(0.0), Vector2(1000, 0)));
	REQUIRE_OR_RETURN(!static_cast<bool>(scope.server->body_get_state(body, PS2DE::BODY_STATE_SLEEPING)), "The body should be awake.");
	// GodotBody2D::sleep_test keeps still_time on a wake (godot_body_2d.cpp:703-719 before 858acc2f0), so the still body
	// is asleep again by the next step; the restore must still put back its old place.
	scope.step(2);
	CHECK(is_near(scope.get_transform(body).get_origin(), Vector2(1000, 0)));

	REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot), "The snapshot was refused.");
	CHECK(static_cast<bool>(scope.server->body_get_state(body, PS2DE::BODY_STATE_SLEEPING)));

	// Still asleep in place after each step: nothing woke it during the restore.
	for (int i = 0; i < 6; i++) {
		scope.step();
		CHECK(static_cast<bool>(scope.server->body_get_state(body, PS2DE::BODY_STATE_SLEEPING)));
		CHECK(scope.get_transform(body).get_origin() == asleep_position);
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-CT7 Bounce applies at any speed and a resting stack stays at rest, as in GodotBodyPair2D") {
	// GodotBodyPair2D::pre_solve sets c.bounce = combine_bounce(A, B) * dv.n from the bodies' previous velocities with no
	// speed threshold, and combine_bounce is clamp(a + b, 0, 1). The 2D restitution threshold is therefore 0.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	const RID ground = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), scope.rectangle(Vector2(200, 20))); // Top at y = -20.

	SUBCASE("A box hitting the floor at 5 px/s with bounce 0.5 rebounds at 2.5 px/s") {
		scope.set_default_area(Vector2(0, 1), real_t(0.0), real_t(0.0), real_t(0.0)); // No gravity or damping.

		// The box's bottom starts 0.05 px above the floor and reaches it within the first step.
		const RID box = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(0, real_t(-30.05))), scope.rectangle(Vector2(10, 10)));
		scope.server->body_set_state(box, PS2DE::BODY_STATE_CAN_SLEEP, false);
		scope.server->body_set_param(box, PS2DE::BODY_PARAM_BOUNCE, real_t(0.5));
		scope.server->body_set_param(ground, PS2DE::BODY_PARAM_BOUNCE, real_t(0.0));
		scope.server->body_set_param(box, PS2DE::BODY_PARAM_FRICTION, real_t(0.0));
		scope.server->body_set_state(box, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(0, 5));

		scope.step(10);

		const Vector2 velocity = scope.get_linear_velocity(box);
		CHECK(is_near(velocity.y, real_t(-2.5), real_t(0.25)));
		CHECK(is_near(velocity.x, real_t(0.0), real_t(0.01)));
	}

	// Two bouncing boxes add their bounce, as in GodotBodyPair2D: 0.25 each makes 0.5 between boxes. At 0.5 each it is
	// 1.0, and Godot's own 2D server lets this stack fall apart.
	SUBCASE("A resting stack with bounce 0.5 between its boxes stays at rest") {
		scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));

		LocalVector<RID> boxes;
		for (int i = 0; i < 3; i++) {
			// Boxes of half height 10 placed exactly on the floor and on each other.
			const RID box = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(0, static_cast<real_t>(-30 - 20 * i))), scope.rectangle(Vector2(10, 10)));
			scope.server->body_set_state(box, PS2DE::BODY_STATE_CAN_SLEEP, false);
			scope.server->body_set_param(box, PS2DE::BODY_PARAM_BOUNCE, real_t(0.25));
			boxes.push_back(box);
		}

		scope.step(180);

		for (uint32_t i = 0; i < boxes.size(); i++) {
			CHECK(scope.get_linear_velocity(boxes[i]).length() < real_t(2.0));
			CHECK(is_near(scope.get_transform(boxes[i]).get_origin().y, static_cast<real_t>(-30 - 20 * static_cast<int>(i)), real_t(1.0)));
		}
	}
}

} // namespace TestJolt2DAreas
