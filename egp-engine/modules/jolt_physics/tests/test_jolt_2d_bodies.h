/**************************************************************************/
/*  test_jolt_2d_bodies.h                                                 */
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

#include "test_jolt_2d_helpers.h"

#include "core/object/callable_mp.h"
#include "core/templates/local_vector.h"

#include <initializer_list>

// T-B1 … T-B14 (PLAN-B 9.1; T-B14 covers body scale): bodies. Owned by WP3.
// Gravity and damping start at zero (ServerScope); each test sets what it needs. Shapeless bodies are used where
// nothing has to collide, with mass and inertia set directly.
namespace TestJolt2DBodies {

using namespace TestJolt2D;

inline RID add_rigid(ServerScope &p_scope, const Transform2D &p_transform, real_t p_mass, real_t p_inertia, RID p_shape = RID()) {
	const RID body = p_scope.add_body(PS2DE::BODY_MODE_RIGID, p_transform, p_shape);
	p_scope.server->body_set_param(body, PS2DE::BODY_PARAM_MASS, p_mass);
	p_scope.server->body_set_param(body, PS2DE::BODY_PARAM_INERTIA, p_inertia);
	p_scope.server->body_set_state(body, PS2DE::BODY_STATE_CAN_SLEEP, false);
	return body;
}

inline void set_velocity(ServerScope &p_scope, RID p_body, const Vector2 &p_linear, real_t p_angular = real_t(0.0)) {
	p_scope.server->body_set_state(p_body, PS2DE::BODY_STATE_LINEAR_VELOCITY, p_linear);
	p_scope.server->body_set_state(p_body, PS2DE::BODY_STATE_ANGULAR_VELOCITY, p_angular);
}

inline Vector2 get_position(const ServerScope &p_scope, RID p_body) {
	return p_scope.get_transform(p_body).get_origin();
}

inline bool is_sleeping(const ServerScope &p_scope, RID p_body) {
	return p_scope.server->body_get_state(p_body, PS2DE::BODY_STATE_SLEEPING);
}

inline RID make_concave(ServerScope &p_scope, std::initializer_list<Vector2> p_segment_points) {
	PackedVector2Array points;
	for (const Vector2 &point : p_segment_points) {
		points.push_back(point);
	}
	const RID shape = p_scope.server->concave_polygon_shape_create();
	p_scope.server->shape_set_data(shape, points);
	p_scope.shapes.push_back(shape);
	return shape;
}

inline RID make_world_boundary(ServerScope &p_scope, const Vector2 &p_normal, real_t p_distance) {
	Array data;
	data.push_back(p_normal);
	data.push_back(p_distance);
	const RID shape = p_scope.server->world_boundary_shape_create();
	p_scope.server->shape_set_data(shape, data);
	p_scope.shapes.push_back(shape);
	return shape;
}

// Callback records: 1 is the force integration callback, 2 the state sync callback.
inline LocalVector<int> callback_order;
inline Variant integration_userdata;

inline void record_integration(const Variant &p_state, const Variant &p_userdata) {
	callback_order.push_back(1);
	integration_userdata = p_userdata;

	PhysicsDirectBodyState2D *state = Object::cast_to<PhysicsDirectBodyState2D>(p_state.get_validated_object());
	REQUIRE_OR_RETURN(state != nullptr, "The callback got no direct body state.");
	// A custom integrator: the callback decides the velocity, gravity is not applied.
	state->set_linear_velocity(Vector2(50, 0));
}

inline void record_state_sync(const Variant &) {
	callback_order.push_back(2);
}

TEST_CASE("[Modules][JoltPhysics2D] T-B1 A body falls ½gt² under the default area's gravity") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));

	const RID body = add_rigid(scope, Transform2D(), real_t(1.0), real_t(1.0));

	constexpr int steps = 120;
	scope.step(steps);

	const real_t time = real_t(steps) * STEP;
	const real_t analytic = real_t(0.5) * real_t(980.0) * time * time;
	// Semi-implicit Euler, as Godot and Jolt integrate: v += g dt, then x += v dt.
	const real_t discrete = real_t(980.0) * STEP * STEP * real_t(steps * (steps + 1)) / real_t(2.0);

	const Vector2 position = get_position(scope, body);
	CHECK(Math::abs(position.y - analytic) <= analytic * real_t(0.01));
	CHECK(is_near(position.y, discrete, real_t(0.5)));
	CHECK(is_near(position.x, real_t(0.0)));
	CHECK(is_near(scope.get_linear_velocity(body), Vector2(0, real_t(980.0) * time), real_t(0.1)));

	SUBCASE("The gravity scale multiplies it") {
		const RID scaled = add_rigid(scope, Transform2D(), real_t(1.0), real_t(1.0));
		scope.server->body_set_param(scaled, PS2DE::BODY_PARAM_GRAVITY_SCALE, real_t(0.5));
		scope.step(steps);
		CHECK(is_near(get_position(scope, scaled).y, discrete * real_t(0.5), real_t(0.5)));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-B2 A pile of 50 boxes settles without drifting") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));

	scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), scope.rectangle(Vector2(400, 10)));

	const RID box = scope.rectangle(Vector2(10, 10));
	LocalVector<RID> boxes;
	LocalVector<Vector2> starts;

	for (int column = 0; column < 10; column++) {
		for (int row = 0; row < 5; row++) {
			const Vector2 start(real_t(-225 + column * 50), real_t(-20 - row * 20));
			boxes.push_back(scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), start), box));
			starts.push_back(start);
		}
	}

	scope.step(300);

	for (uint32_t i = 0; i < boxes.size(); i++) {
		const Transform2D transform = scope.get_transform(boxes[i]);
		CHECK(is_near(transform.get_origin().x, starts[i].x, real_t(1.0)));
		CHECK(is_near(transform.get_origin().y, starts[i].y, real_t(2.0)));
		CHECK(Math::abs(transform.get_rotation()) < real_t(0.02));
		CHECK(scope.get_linear_velocity(boxes[i]).length() < real_t(1.0));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-B3 A rigid-linear body never turns") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID body = add_rigid(scope, Transform2D(), real_t(1.0), real_t(10.0));
	scope.server->body_set_mode(body, PS2DE::BODY_MODE_RIGID_LINEAR);

	scope.server->body_apply_impulse(body, Vector2(0, 100), Vector2(50, 0));
	scope.server->body_apply_torque_impulse(body, real_t(100.0));
	scope.server->body_add_constant_torque(body, real_t(100.0));
	scope.step(30);

	CHECK(scope.get_angular_velocity(body) == real_t(0.0));
	CHECK(is_near(scope.get_transform(body).get_rotation(), real_t(0.0), real_t(1.0e-6)));
	// The impulse still moves it: Δv = J / m.
	CHECK(is_near(scope.get_linear_velocity(body), Vector2(0, 100), real_t(0.01)));
	CHECK(scope.server->body_get_direct_state(body)->get_inverse_inertia() == real_t(0.0));
}

TEST_CASE("[Modules][JoltPhysics2D] T-B4 A kinematic body moves to its target with the velocity of the move") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID body = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(), scope.rectangle(Vector2(10, 10)));

	SUBCASE("Its velocity is the move over the step") {
		scope.server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, Transform2D(real_t(0.0), Vector2(2, 0)));
		scope.step();

		CHECK(is_near(get_position(scope, body), Vector2(2, 0)));
		CHECK(is_near(scope.get_linear_velocity(body), Vector2(real_t(2.0) / STEP, 0), real_t(0.1)));
		CHECK(is_near(scope.server->body_get_direct_state(body)->get_linear_velocity(), Vector2(real_t(2.0) / STEP, 0), real_t(0.1)));

		// No new target: it stops.
		scope.step();
		CHECK(is_near(get_position(scope, body), Vector2(2, 0)));
		CHECK(is_near(scope.get_linear_velocity(body), Vector2(), real_t(0.01)));
	}

	SUBCASE("It pushes a rigid box out of its way") {
		const RID pushed = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(40, 0)), scope.rectangle(Vector2(10, 10)));

		for (int i = 1; i <= 60; i++) {
			scope.server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, Transform2D(real_t(0.0), Vector2(real_t(2 * i), 0)));
			scope.step();
		}

		CHECK(is_near(get_position(scope, body), Vector2(120, 0)));
		CHECK(get_position(scope, pushed).x >= real_t(120.0 + 19.0));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-B5 Impulses at an offset use Godot's origin-relative position and the custom centre of mass") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID body = add_rigid(scope, Transform2D(), real_t(2.0), real_t(50.0), scope.circle(real_t(10.0)));
	scope.server->body_set_param(body, PS2DE::BODY_PARAM_CENTER_OF_MASS, Vector2(5, 0));

	CHECK(Vector2(scope.server->body_get_param(body, PS2DE::BODY_PARAM_CENTER_OF_MASS)) == Vector2(5, 0));
	CHECK(real_t(scope.server->body_get_param(body, PS2DE::BODY_PARAM_INERTIA)) == real_t(50.0));

	// The position is relative to the body origin; the arm runs from the centre of mass: (15, 0) - (5, 0) = (10, 0).
	scope.server->body_apply_impulse(body, Vector2(0, 10), Vector2(15, 0));
	scope.step();

	// Δv = J / m = (0, 5); Δω = (r × J) / I = (10 × 10) / 50 = 2.
	CHECK(is_near(scope.get_linear_velocity(body), Vector2(0, 5), real_t(0.01)));
	CHECK(is_near(scope.get_angular_velocity(body), real_t(2.0), real_t(1.0e-3)));

	const PhysicsDirectBodyState2D *state = scope.server->body_get_direct_state(body);
	REQUIRE_OR_RETURN(state != nullptr, "The body has no direct state.");
	CHECK(state->get_inverse_mass() == doctest::Approx(0.5));
	CHECK(state->get_inverse_inertia() == doctest::Approx(1.0 / 50.0).epsilon(1e-3));

	SUBCASE("A torque impulse turns it by J / I") {
		scope.server->body_apply_torque_impulse(body, real_t(100.0));
		scope.step();
		CHECK(is_near(scope.get_angular_velocity(body), real_t(4.0), real_t(1.0e-3)));
	}

	SUBCASE("Automatic inertia is read back once the set one is cleared") {
		scope.server->body_reset_mass_properties(body);
		// Circle of radius 10 and mass 2 about its centre: m r² / 2 = 100.
		CHECK(real_t(scope.server->body_get_param(body, PS2DE::BODY_PARAM_INERTIA)) == doctest::Approx(100.0).epsilon(1e-3));
		CHECK(Vector2(scope.server->body_get_param(body, PS2DE::BODY_PARAM_CENTER_OF_MASS)) == Vector2());
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-B6 Constant forces last, applied forces last one step") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID constant = add_rigid(scope, Transform2D(), real_t(2.0), real_t(10.0));
	scope.server->body_add_constant_central_force(constant, Vector2(20, 0));
	scope.server->body_add_constant_torque(constant, real_t(5.0));
	CHECK(Vector2(scope.server->body_get_constant_force(constant)) == Vector2(20, 0));
	CHECK(real_t(scope.server->body_get_constant_torque(constant)) == real_t(5.0));

	const RID once = add_rigid(scope, Transform2D(real_t(0.0), Vector2(0, 100)), real_t(2.0), real_t(10.0));
	scope.server->body_apply_central_force(once, Vector2(20, 0));
	scope.server->body_apply_torque(once, real_t(5.0));

	scope.step(60);

	// a = F / m = 10 px/s² for 1 s; α = τ / I = 0.5 rad/s² for 1 s.
	CHECK(is_near(scope.get_linear_velocity(constant), Vector2(10, 0), real_t(0.01)));
	CHECK(is_near(scope.get_angular_velocity(constant), real_t(0.5), real_t(1.0e-4)));

	// One step only.
	CHECK(is_near(scope.get_linear_velocity(once), Vector2(real_t(10.0) * STEP, 0), real_t(0.01)));
	CHECK(is_near(scope.get_angular_velocity(once), real_t(0.5) * STEP, real_t(1.0e-4)));

	SUBCASE("A constant force at an offset adds the torque about the centre of mass") {
		const RID offset = add_rigid(scope, Transform2D(real_t(0.0), Vector2(0, 200)), real_t(2.0), real_t(10.0));
		scope.server->body_add_constant_force(offset, Vector2(0, 2), Vector2(1, 0));
		CHECK(real_t(scope.server->body_get_constant_torque(offset)) == real_t(2.0));
	}

	SUBCASE("Setting it to zero stops it") {
		scope.server->body_set_constant_force(constant, Vector2());
		scope.server->body_set_constant_torque(constant, real_t(0.0));
		scope.step(30);
		CHECK(is_near(scope.get_linear_velocity(constant), Vector2(10, 0), real_t(0.01)));
		CHECK(is_near(scope.get_angular_velocity(constant), real_t(0.5), real_t(1.0e-4)));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-B7 Damping combines with or replaces the area's, as v (1 - d dt) per step") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(0.0), real_t(1.0), real_t(1.0));

	const RID combined = add_rigid(scope, Transform2D(), real_t(1.0), real_t(1.0));
	scope.server->body_set_param(combined, PS2DE::BODY_PARAM_LINEAR_DAMP, real_t(2.0));
	scope.server->body_set_param(combined, PS2DE::BODY_PARAM_ANGULAR_DAMP, real_t(2.0));

	const RID replaced = add_rigid(scope, Transform2D(real_t(0.0), Vector2(0, 100)), real_t(1.0), real_t(1.0));
	scope.server->body_set_param(replaced, PS2DE::BODY_PARAM_LINEAR_DAMP, real_t(2.0));
	scope.server->body_set_param(replaced, PS2DE::BODY_PARAM_ANGULAR_DAMP, real_t(2.0));
	scope.server->body_set_param(replaced, PS2DE::BODY_PARAM_LINEAR_DAMP_MODE, PS2DE::BODY_DAMP_MODE_REPLACE);
	scope.server->body_set_param(replaced, PS2DE::BODY_PARAM_ANGULAR_DAMP_MODE, PS2DE::BODY_DAMP_MODE_REPLACE);

	set_velocity(scope, combined, Vector2(100, 0), real_t(10.0));
	set_velocity(scope, replaced, Vector2(100, 0), real_t(10.0));

	constexpr int steps = 30;
	scope.step(steps);

	const real_t combined_factor = Math::pow(real_t(1.0) - real_t(3.0) * STEP, real_t(steps));
	const real_t replaced_factor = Math::pow(real_t(1.0) - real_t(2.0) * STEP, real_t(steps));

	CHECK(scope.get_linear_velocity(combined).x == doctest::Approx(100.0 * combined_factor).epsilon(1e-3));
	CHECK(scope.get_angular_velocity(combined) == doctest::Approx(10.0 * combined_factor).epsilon(1e-3));
	CHECK(scope.get_linear_velocity(replaced).x == doctest::Approx(100.0 * replaced_factor).epsilon(1e-3));
	CHECK(scope.get_angular_velocity(replaced) == doctest::Approx(10.0 * replaced_factor).epsilon(1e-3));
}

TEST_CASE("[Modules][JoltPhysics2D] T-B8 A body at rest sleeps unless it may not, and wakes when told") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID circle = scope.circle(real_t(10.0));
	const RID sleeper = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(), circle);
	const RID insomniac = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(100, 0)), circle);
	scope.server->body_set_state(insomniac, PS2DE::BODY_STATE_CAN_SLEEP, false);

	CHECK_FALSE(is_sleeping(scope, sleeper));

	scope.step(120);

	CHECK(is_sleeping(scope, sleeper));
	CHECK_FALSE(is_sleeping(scope, insomniac));
	CHECK_FALSE(static_cast<bool>(scope.server->body_get_state(insomniac, PS2DE::BODY_STATE_CAN_SLEEP)));

	SUBCASE("SLEEPING false wakes it") {
		scope.server->body_set_state(sleeper, PS2DE::BODY_STATE_SLEEPING, false);
		CHECK_FALSE(is_sleeping(scope, sleeper));
	}

	SUBCASE("A new velocity wakes it") {
		scope.server->body_set_state(sleeper, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(10, 0));
		CHECK_FALSE(is_sleeping(scope, sleeper));
		scope.step();
		CHECK(get_position(scope, sleeper).x > real_t(0.0));
	}

	SUBCASE("SLEEPING true puts an awake body to sleep and stops it") {
		set_velocity(scope, insomniac, Vector2(10, 0));
		scope.server->body_set_state(insomniac, PS2DE::BODY_STATE_CAN_SLEEP, true);
		scope.server->body_set_state(insomniac, PS2DE::BODY_STATE_SLEEPING, true);
		CHECK(is_sleeping(scope, insomniac));
		CHECK(is_near(scope.get_linear_velocity(insomniac), Vector2()));
	}

	SUBCASE("Static and kinematic bodies ignore SLEEPING") {
		const RID kinematic = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(real_t(0.0), Vector2(0, 100)), circle);
		const bool before = is_sleeping(scope, kinematic);
		scope.server->body_set_state(kinematic, PS2DE::BODY_STATE_SLEEPING, !before);
		CHECK(is_sleeping(scope, kinematic) == before);
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-B8c A kinematic body sleeps once it stops moving, unless it reports contacts") {
	// GodotBody2D::integrate_velocities deactivates a kinematic body with no reported contacts and no velocity; its
	// set_state wakes it when it is moved, and set_max_contacts_reported when it is given a count.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID kinematic = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(), scope.rectangle(Vector2(10, 10)));
	CHECK_FALSE(is_sleeping(scope, kinematic));

	scope.step(2);
	REQUIRE_OR_RETURN(is_sleeping(scope, kinematic), "The still kinematic body did not fall asleep.");

	// Moved: awake, and it moves at the next step.
	scope.server->body_set_state(kinematic, PS2DE::BODY_STATE_TRANSFORM, Transform2D(real_t(0.0), Vector2(10, 0)));
	CHECK_FALSE(is_sleeping(scope, kinematic));
	scope.step();
	CHECK(is_near(get_position(scope, kinematic), Vector2(10, 0)));
	CHECK_FALSE(is_sleeping(scope, kinematic));

	// Still again: asleep within two steps.
	scope.step(2);
	CHECK(is_sleeping(scope, kinematic));

	// Given a contact count: awake, and it stays awake while it reports contacts.
	scope.server->body_set_max_contacts_reported(kinematic, 4);
	CHECK_FALSE(is_sleeping(scope, kinematic));
	scope.step(5);
	CHECK_FALSE(is_sleeping(scope, kinematic));

	// No count: it sleeps again.
	scope.server->body_set_max_contacts_reported(kinematic, 0);
	scope.step(2);
	CHECK(is_sleeping(scope, kinematic));
}

TEST_CASE("[Modules][JoltPhysics2D] T-B8d A kinematic body with a constant velocity stays awake, and sleeps when it stops") {
	// GodotBody2D::integrate_velocities deactivates a kinematic body only when both velocities are zero, and
	// GodotBody2D::set_state wakes it when either velocity is set. The velocity does not move the body itself: it carries
	// what touches the body, as a conveyor does (JoltBody2D keeps it as the surface velocity).
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID kinematic = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(), scope.rectangle(Vector2(10, 10)));
	scope.step(2);
	REQUIRE_OR_RETURN(is_sleeping(scope, kinematic), "The still kinematic body did not fall asleep.");

	PS2DE::BodyState state = PS2DE::BODY_STATE_LINEAR_VELOCITY;
	Variant moving = Vector2(50, 0);
	Variant still = Vector2();
	SUBCASE("Linear velocity") {
		state = PS2DE::BODY_STATE_LINEAR_VELOCITY;
		moving = Vector2(50, 0);
		still = Vector2();
	}
	SUBCASE("Angular velocity") {
		state = PS2DE::BODY_STATE_ANGULAR_VELOCITY;
		moving = real_t(1.0);
		still = real_t(0.0);
	}

	// Setting a velocity wakes it at once, and it stays awake while it has one, though nothing moves it.
	scope.server->body_set_state(kinematic, state, moving);
	CHECK_FALSE(is_sleeping(scope, kinematic));
	scope.step(5);
	CHECK_FALSE(is_sleeping(scope, kinematic));
	CHECK(scope.get_transform(kinematic).is_equal_approx(Transform2D()));

	// The velocity set back to zero: asleep within two steps.
	scope.server->body_set_state(kinematic, state, still);
	scope.step(2);
	CHECK(is_sleeping(scope, kinematic));
}

TEST_CASE("[Modules][JoltPhysics2D] T-B8e A sleeping body set to the transform it reports stays asleep where it is") {
	// GodotBody2D::set_state(TRANSFORM) wakes a rigid body only for a transform other than its own. A script that writes
	// back the transform it read must not wake it. The rotated case is the one 22dc7633e fixed: its rotation does not
	// round-trip exactly through Jolt's quaternion. The offset centre of mass is coverage only; it passed before that fix,
	// since the old comparison never converted through the centre of mass (EGP-Review r104). T-AR8 covers a different
	// transform waking it. Godot also woke the body at about one angle in five, an upstream defect EGP fixes (see "Physics
	// 2D: setting a sleeping body to its own pose does not wake it" in modules/mono/COMPAT_OVERLOADS.md).
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	// No gravity; damping brings the spinning body to rest, so it falls asleep at an angle the simulation chose.
	scope.set_default_area(Vector2(0, 1), real_t(0.0), real_t(5.0), real_t(5.0));

	RID body;
	SUBCASE("An offset centre of mass") {
		body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(real_t(10.3), real_t(-7.1))), scope.rectangle(Vector2(10, 10)));
		scope.server->body_set_param(body, PS2DE::BODY_PARAM_CENTER_OF_MASS, Vector2(30, 0));
	}
	SUBCASE("Rotated by the simulation before it slept") {
		body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(real_t(10.3), real_t(-7.1))), scope.rectangle(Vector2(20, 10)));
		scope.server->body_set_state(body, PS2DE::BODY_STATE_ANGULAR_VELOCITY, real_t(2.0));
	}

	scope.step(180);
	REQUIRE_OR_RETURN(is_sleeping(scope, body), "The body did not fall asleep.");

	const Transform2D asleep = scope.get_transform(body);
	CAPTURE(asleep);
	scope.server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, asleep);
	CHECK(is_sleeping(scope, body));
	scope.step();
	CHECK(is_sleeping(scope, body));
	const Transform2D after = scope.get_transform(body);
	CAPTURE(after);
	CHECK(after.is_equal_approx(asleep));

	// Its own pose with a skew and a power-of-two scale added stays asleep: EGP compares the origin, the x axis's angle
	// and the reflection, which neither changes (COMPAT_OVERLOADS.md). Godot orthonormalizes and compares the bits,
	// which this changes at most angles, so it wakes there; another scale, such as 3, can round the angle differently
	// and wake the body.
	// Built from its own axes (doubling is exact, and the skew leans only the y axis), not from get_rotation(), whose
	// cosine and sine need not give back the same x axis bits.
	Transform2D scaled = asleep;
	scaled.columns[0] = asleep.columns[0] * real_t(2.0);
	scaled.columns[1] = asleep.columns[1] * real_t(2.0) + asleep.columns[0] * real_t(0.6);
	CAPTURE(scaled);
	scope.server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, scaled);
	CHECK(is_sleeping(scope, body));

	// A different position wakes it.
	scope.server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, Transform2D(asleep.get_rotation(), asleep.get_origin() + Vector2(1, 0)));
	CHECK_FALSE(is_sleeping(scope, body));
}

TEST_CASE("[Modules][JoltPhysics2D] T-B8f A sleeping body given its own pose with a scale and skew stays exactly where it is; a reflection wakes it") {
	// JoltBody2D::set_transform compares the origin, the x axis's angle (JoltMath2D::get_rotation) and the reflection of
	// the given transform with the body's own, read before orthonormalizing (COMPAT_OVERLOADS.md, "setting a sleeping body
	// to its own pose does not wake it"). A scale or skew added to its own pose is that pose: nothing is rebuilt or moved.
	// Godot compares the orthonormalized bits instead, so it wakes at most angles here. A flipped copy is another pose.
	const real_t angles[] = { real_t(0.0311), real_t(0.3647) };
	for (const real_t angle : angles) {
		CAPTURE(angle);
		ServerScope scope;
		REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
		const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(angle, Vector2(real_t(10.3), real_t(-7.1))), scope.rectangle(Vector2(20, 10)));
		scope.step(180);
		REQUIRE_OR_RETURN(is_sleeping(scope, body), "The body did not fall asleep.");

		const Transform2D asleep = scope.get_transform(body);
		CAPTURE(asleep);

		// Built from its own axes: doubling is exact, and the skew leans only the y axis.
		Transform2D scaled = asleep;
		scaled.columns[0] = asleep.columns[0] * real_t(2.0);
		scaled.columns[1] = asleep.columns[1] * real_t(2.0) + asleep.columns[0] * real_t(0.6);
		CAPTURE(scaled);
		scope.server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, scaled);
		CHECK(is_sleeping(scope, body));
		const Transform2D after = scope.get_transform(body);
		CAPTURE(after);
		CHECK(after == asleep); // Bit for bit: not moved by an ulp.

		Transform2D flipped = asleep;
		flipped.columns[1] = -asleep.columns[1];
		scope.server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, flipped);
		CHECK_FALSE(is_sleeping(scope, body));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-B8g A body holding a scale from before it was rigid drops it when given a transform; a power-of-two scale is the same pose") {
	// JoltBody2D::set_transform (COMPAT_OVERLOADS.md, "setting a sleeping body to its own pose does not wake it"): a body
	// still holding a scale, kept through set_mode from a static pose, drops it and wakes when given any transform, as in
	// Godot, whose rigid bodies hold no scale. A power-of-two scale, here 2^-9, is the same pose: scaling both columns
	// by it is exact, so the angle JoltMath2D::get_rotation takes from the x column (atan2 of its y and x) is unchanged,
	// and only a zero column or parallel columns count as a move. Another scale can round the angle and count as a move.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	// No gravity; damping lets the bodies fall asleep where they are.
	scope.set_default_area(Vector2(0, 1), real_t(0.0), real_t(5.0), real_t(5.0));

	// How many objects in the space contain p_point.
	const auto count_at = [&scope](const Vector2 &p_point) {
		PhysicsDirectSpaceState2D *state = scope.server->space_get_direct_state(scope.space);
		if (state == nullptr) {
			return -1;
		}
		PS2DT::PointParameters parameters;
		parameters.position = p_point;
		PS2DT::ShapeResult results[4];
		return state->intersect_point(parameters, results, 4);
	};

	SUBCASE("A scale held from a static pose: the body wakes, and its shape is 1x again") {
		const Vector2 origin(real_t(10.0), real_t(-7.0));
		const RID body = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), origin), scope.rectangle(Vector2(20, 10)));
		scope.server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, Transform2D(real_t(0.0), Vector2(2, 2), real_t(0.0), origin));
		scope.step(); // Static, so the step keeps its scale.
		// Made rigid, it is awake, and its first step awake would drop the scale; asleep at once, it keeps it.
		scope.server->body_set_mode(body, PS2DE::BODY_MODE_RIGID);
		scope.server->body_set_state(body, PS2DE::BODY_STATE_SLEEPING, true);
		REQUIRE_OR_RETURN(is_sleeping(scope, body), "The body could not be put to sleep.");
		// The rectangle reaches 40 px to the side at scale 2 and 20 px at scale 1.
		REQUIRE_OR_RETURN(count_at(origin + Vector2(30, 0)) == 1, "The held scale does not show in the shape.");

		scope.server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, Transform2D(real_t(0.0), origin));
		CHECK_FALSE(is_sleeping(scope, body));
		scope.step();
		const int beyond = count_at(origin + Vector2(30, 0));
		const int inside = count_at(origin + Vector2(15, 0));
		CAPTURE(beyond);
		CAPTURE(inside);
		CHECK(beyond == 0);
		CHECK(inside == 1);
	}

	SUBCASE("Its own pose times 2^-9: it stays asleep, bit for bit where it was") {
		const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.3647), Vector2(real_t(10.3), real_t(-7.1))), scope.rectangle(Vector2(20, 10)));
		scope.step(180);
		REQUIRE_OR_RETURN(is_sleeping(scope, body), "The body did not fall asleep.");

		const Transform2D asleep = scope.get_transform(body);
		Transform2D small = asleep;
		small.columns[0] = asleep.columns[0] * real_t(0.001953125);
		small.columns[1] = asleep.columns[1] * real_t(0.001953125);
		CAPTURE(asleep);
		CAPTURE(small);
		scope.server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, small);
		CHECK(is_sleeping(scope, body));
		const Transform2D after = scope.get_transform(body);
		CAPTURE(after);
		CHECK(after == asleep);
	}
}

// Counts the warnings JoltShapedObject2D::_decompose gives for a transform with a zero scale.
struct ZeroScaleWarnings {
	int count = 0;

	static void handle(void *p_userdata, const char *, const char *, int, const char *p_error, const char *p_message, bool, ErrorHandlerType p_type) {
		const String text = String::utf8(p_error) + String::utf8(p_message);
		if (p_type == ERR_HANDLER_WARNING && text.contains("zero scale")) {
			static_cast<ZeroScaleWarnings *>(p_userdata)->count++;
		}
	}
};

TEST_CASE("[Modules][JoltPhysics2D] T-B8h A sleeping body given its own pose with a zero or parallel column warns, moves and wakes") {
	// JoltBody2D::set_transform counts a transform that _decompose warns about, one whose determinant is about zero, as
	// a move, so the warning is still given (COMPAT_OVERLOADS.md, "setting a sleeping body to its own pose does not wake
	// it": only a zero column or parallel columns count as a move, and warn). _decompose then uses a scale of (1, 1).
	const int column_cases[] = { 0, 1 }; // 0: the y column is zero; 1: it is the x column, parallel to it.
	for (const int column_case : column_cases) {
		CAPTURE(column_case);
		ServerScope scope;
		REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
		const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.3647), Vector2(real_t(10.3), real_t(-7.1))), scope.rectangle(Vector2(20, 10)));
		scope.step(180);
		REQUIRE_OR_RETURN(is_sleeping(scope, body), "The body did not fall asleep.");

		Transform2D degenerate = scope.get_transform(body);
		degenerate.columns[1] = column_case == 0 ? Vector2() : degenerate.columns[0];
		CAPTURE(degenerate);

		ZeroScaleWarnings warnings;
		ErrorHandlerList handler;
		handler.errfunc = &ZeroScaleWarnings::handle;
		handler.userdata = &warnings;
		add_error_handler(&handler);
		TestScopeExit remove_handler([&] { remove_error_handler(&handler); });
		{
			TestErrorPrintGuard error_print_guard;
			ERR_PRINT_OFF;
			scope.server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, degenerate);
			ERR_PRINT_ON;
		}
		CHECK(warnings.count == 1);
		CHECK_FALSE(is_sleeping(scope, body));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-B8b A body the space puts to sleep keeps its velocity, as GodotBody2D does") {
	// GodotBody2D::set_active(false) leaves the velocities alone; Jolt's deactivation zeroes them, so the body keeps
	// them aside, reports them while asleep and moves on with them when it wakes.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(), scope.circle(real_t(10.0)));
	// Below the default linear sleep threshold (2 px/s), so it falls asleep after the default 0.5 s.
	scope.server->body_set_state(body, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(1, 0));
	scope.server->body_set_state(body, PS2DE::BODY_STATE_ANGULAR_VELOCITY, real_t(0.05));

	scope.step(120);
	REQUIRE_OR_RETURN(is_sleeping(scope, body), "The body did not fall asleep.");
	CHECK(is_near(scope.get_linear_velocity(body), Vector2(1, 0), real_t(1.0e-4)));
	CHECK(is_near(scope.get_angular_velocity(body), real_t(0.05), real_t(1.0e-5)));

	const Vector2 asleep_at = get_position(scope, body);
	scope.step(10);
	CHECK(is_near(get_position(scope, body), asleep_at, real_t(1.0e-4)));

	SUBCASE("Woken, it moves on at the same velocity") {
		scope.server->body_set_state(body, PS2DE::BODY_STATE_SLEEPING, false);
		CHECK(is_near(scope.get_linear_velocity(body), Vector2(1, 0), real_t(1.0e-4)));

		scope.step();
		CHECK(is_near(scope.get_linear_velocity(body), Vector2(1, 0), real_t(1.0e-4)));
		CHECK(is_near(scope.get_angular_velocity(body), real_t(0.05), real_t(1.0e-5)));
		CHECK(is_near(get_position(scope, body), asleep_at + Vector2(STEP, real_t(0.0)), real_t(1.0e-4)));
	}

	SUBCASE("A velocity set while asleep replaces the kept one, and only that one") {
		scope.server->body_set_state(body, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(0, 5));
		scope.step();
		CHECK(is_near(scope.get_linear_velocity(body), Vector2(0, 5), real_t(1.0e-4)));
		CHECK(is_near(scope.get_angular_velocity(body), real_t(0.05), real_t(1.0e-5)));
	}

	SUBCASE("Put to sleep through its state, it stops, as GodotBody2D::set_state does") {
		scope.server->body_set_state(body, PS2DE::BODY_STATE_SLEEPING, false);
		scope.server->body_set_state(body, PS2DE::BODY_STATE_SLEEPING, true);
		CHECK(is_near(scope.get_linear_velocity(body), Vector2(), real_t(1.0e-5)));
		CHECK(is_near(scope.get_angular_velocity(body), real_t(0.0), real_t(1.0e-5)));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-B9 Continuous collision stops a fast body at a thin wall") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(150, 0)), scope.rectangle(Vector2(2, 100)));

	// 6000 px/s moves 100 px per step; the wall is 4 px thick.
	const RID bullet = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(), scope.circle(real_t(2.0)));
	scope.server->body_set_continuous_collision_detection_mode(bullet, PS2DE::CCD_MODE_CAST_SHAPE);
	CHECK(scope.server->body_get_continuous_collision_detection_mode(bullet) == PS2DE::CCD_MODE_CAST_SHAPE);
	set_velocity(scope, bullet, Vector2(6000, 0));

	scope.step(3);

	CHECK(get_position(scope, bullet).x < real_t(150.0));
}

TEST_CASE("[Modules][JoltPhysics2D] T-B10 A custom integrator replaces the integration, and the callbacks run in Godot's order") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));

	callback_order.clear();
	integration_userdata = Variant();

	const RID body = add_rigid(scope, Transform2D(), real_t(1.0), real_t(1.0));
	scope.server->body_set_omit_force_integration(body, true);
	CHECK(scope.server->body_is_omitting_force_integration(body));
	scope.server->body_set_force_integration_callback(body, callable_mp_static(&record_integration), 42);
	scope.server->body_set_state_sync_callback(body, callable_mp_static(&record_state_sync));
	scope.server->body_add_constant_central_force(body, Vector2(0, 1000));

	constexpr int steps = 10;
	scope.step(steps);

	// Once per step each, the force integration callback first.
	REQUIRE_OR_RETURN(callback_order.size() == static_cast<uint32_t>(2 * steps), "The callbacks did not run once per step each.");
	for (uint32_t i = 0; i < callback_order.size(); i++) {
		CHECK(callback_order[i] == (i % 2 == 0 ? 1 : 2));
	}
	CHECK(static_cast<int>(integration_userdata) == 42);

	// No gravity and no constant force: only the callback's velocity, set after each step.
	const Vector2 position = get_position(scope, body);
	CHECK(is_near(position.y, real_t(0.0)));
	CHECK(is_near(position.x, real_t(50.0) * STEP * real_t(steps - 1), real_t(0.01)));
	CHECK(is_near(scope.get_linear_velocity(body), Vector2(50, 0)));

	scope.server->body_set_force_integration_callback(body, Callable());
	scope.server->body_set_state_sync_callback(body, Callable());
}

TEST_CASE("[Modules][JoltPhysics2D] T-B11 Bodies with a collision exception pass through each other") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID circle = scope.circle(real_t(10.0));
	const RID a = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(), circle);
	const RID b = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(50, 0)), circle);

	SUBCASE("With the exception") {
		scope.server->body_add_collision_exception(a, b);
		set_velocity(scope, a, Vector2(100, 0));
		set_velocity(scope, b, Vector2(-100, 0));
		scope.step(60);

		CHECK(get_position(scope, a).x > get_position(scope, b).x);
		CHECK(is_near(scope.get_linear_velocity(a), Vector2(100, 0), real_t(0.01)));
		CHECK(is_near(scope.get_linear_velocity(b), Vector2(-100, 0), real_t(0.01)));
	}

	SUBCASE("Without it they collide") {
		set_velocity(scope, a, Vector2(100, 0));
		set_velocity(scope, b, Vector2(-100, 0));
		scope.step(60);

		CHECK(get_position(scope, a).x < get_position(scope, b).x);
	}

	SUBCASE("Removing the exception makes them collide again") {
		scope.server->body_add_collision_exception(a, b);
		scope.server->body_remove_collision_exception(a, b);
		set_velocity(scope, a, Vector2(100, 0));
		set_velocity(scope, b, Vector2(-100, 0));
		scope.step(60);

		CHECK(get_position(scope, a).x < get_position(scope, b).x);
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-B11b Shape pairs collide as GodotCollisionSolver2D::solve decides") {
	// Godot collides every pair except two world boundaries, two separation rays and two concave shapes.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));

	SUBCASE("A concave shape rests on a world boundary on its deepest vertex") {
		// The boundary is the line y = 100 with its solid side below. The concave shape's lowest vertex is 20 px below
		// its origin, right under it, so it rests with its origin at y = 80.
		scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), make_world_boundary(scope, Vector2(0, -1), real_t(-100.0)));
		const RID concave = make_concave(scope, { Vector2(-20, 0), Vector2(20, 0), Vector2(20, 0), Vector2(0, 20) });
		const RID falling_concave = add_rigid(scope, Transform2D(), real_t(1.0), real_t(100.0), concave);

		scope.step(90);

		CHECK(is_near(get_position(scope, falling_concave).y, real_t(80.0), real_t(2.0)));
	}

	SUBCASE("The boundary and the concave shape collide in either order, at the deepest vertex only") {
		const RID boundary = make_world_boundary(scope, Vector2(0, -1), real_t(-100.0));
		const RID concave = make_concave(scope, { Vector2(-20, 0), Vector2(20, 0), Vector2(20, 0), Vector2(0, 20) });
		const Transform2D sunk(real_t(0.0), Vector2(0, 85));

		Vector2 results[8];
		int count = 0;
		REQUIRE_OR_RETURN(scope.server->shape_collide(concave, sunk, Vector2(), boundary, Transform2D(), Vector2(), results, 4, count), "The shapes reported no collision.");
		CHECK(count == 1);
		CHECK(is_near(results[0], Vector2(0, 105), real_t(0.5)));

		count = 0;
		REQUIRE_OR_RETURN(scope.server->shape_collide(boundary, Transform2D(), Vector2(), concave, sunk, Vector2(), results, 4, count), "The shapes reported no collision.");
		CHECK(count == 1);
		CHECK(is_near(results[1], Vector2(0, 105), real_t(0.5)));

		// Above the boundary, no contact.
		CHECK_FALSE(scope.server->shape_collide(concave, Transform2D(), Vector2(), boundary, Transform2D(), Vector2(), results, 4, count));
	}

	SUBCASE("Equally deep vertices: the contact is the first in Godot's point order") {
		// GodotConcavePolygonShape2D numbers each distinct point where it first appears in the segments, and get_supports
		// keeps the first of equally deep points. Both bottom corners are 5 px below the boundary.
		const RID boundary = make_world_boundary(scope, Vector2(0, -1), real_t(-100.0));
		const RID left_first = make_concave(scope, { Vector2(-20, 20), Vector2(20, 20), Vector2(20, 20), Vector2(0, -10) });
		const RID right_first = make_concave(scope, { Vector2(20, 20), Vector2(-20, 20), Vector2(-20, 20), Vector2(0, -10) });
		const Transform2D sunk(real_t(0.0), Vector2(0, 85));

		Vector2 results[8];
		int count = 0;
		REQUIRE_OR_RETURN(scope.server->shape_collide(left_first, sunk, Vector2(), boundary, Transform2D(), Vector2(), results, 4, count), "The shapes reported no collision.");
		CHECK(count == 1);
		CHECK(is_near(results[0], Vector2(-20, 105)));
		CHECK(is_near(results[1], Vector2(-20, 100)));

		count = 0;
		REQUIRE_OR_RETURN(scope.server->shape_collide(right_first, sunk, Vector2(), boundary, Transform2D(), Vector2(), results, 4, count), "The shapes reported no collision.");
		CHECK(count == 1);
		CHECK(is_near(results[0], Vector2(20, 105)));

		// The same in the step: the body's one contact is at the first corner.
		scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), boundary);
		const RID body = add_rigid(scope, sunk, real_t(1.0), real_t(100.0), right_first);
		scope.server->body_set_max_contacts_reported(body, 4);
		scope.step();

		PhysicsDirectBodyState2D *state = scope.server->body_get_direct_state(body);
		REQUIRE_OR_RETURN(state != nullptr, "The body has no direct state.");
		REQUIRE_OR_RETURN(state->get_contact_count() == 1, "The body does not have exactly one contact.");
		CHECK(is_near(state->get_contact_local_position(0).x, real_t(20.0), real_t(1.0)));
	}

	SUBCASE("Under a skew or a non-uniform scale, the support is Godot's, not the deepest vertex") {
		// solve_static_world_boundary looks for the support along the boundary's normal mapped by the polygon's inverse
		// transform, which under a skew or a non-uniform scale is not the direction in which the polygon is deepest.
		const RID boundary = make_world_boundary(scope, Vector2(0, -1), real_t(-100.0));
		scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), boundary);

		// Skew: x stays, y = (1, 1). (0, 10) goes to (10, 105), 5 px deep; (-5, 8) to (3, 103), 3 px deep. Along the
		// mapped normal (-1, 1), (-5, 8) is further (13 > 10), so Godot's contact is at x = 3.
		const RID skewed = make_concave(scope, { Vector2(0, 10), Vector2(-5, 8) });
		const Transform2D skew(Vector2(1, 0), Vector2(1, 1), Vector2());
		const Transform2D skewed_place(real_t(0.0), Vector2(0, 95));

		Vector2 results[8];
		int count = 0;
		REQUIRE_OR_RETURN(scope.server->shape_collide(skewed, skewed_place * skew, Vector2(), boundary, Transform2D(), Vector2(), results, 4, count), "The shapes reported no collision.");
		CHECK(count == 1);
		CHECK(is_near(results[0], Vector2(3, 103)));
		CHECK(is_near(results[1], Vector2(3, 100)));

		const RID skewed_body = add_rigid(scope, skewed_place, real_t(1.0), real_t(100.0));
		scope.server->body_add_shape(skewed_body, skewed, skew);
		scope.server->body_set_max_contacts_reported(skewed_body, 4);

		// Non-uniform scale (2, 1) under a 30 degree rotation. (10, 0) goes to (17.32, 107), 7 px deep; (0, 5) to
		// (-2.5, 101.33), 1.33 px deep. Along the mapped normal (0.25, 0.866), (0, 5) is further (4.33 > 2.5), so Godot's
		// contact is at x = -2.5.
		const RID scaled = make_concave(scope, { Vector2(10, 0), Vector2(0, 5) });
		const Transform2D scale(Vector2(2, 0), Vector2(0, 1), Vector2());
		const Transform2D scaled_place(real_t(Math::PI / 6.0), Vector2(200, 97));

		count = 0;
		REQUIRE_OR_RETURN(scope.server->shape_collide(scaled, scaled_place * scale, Vector2(), boundary, Transform2D(), Vector2(), results, 4, count), "The shapes reported no collision.");
		CHECK(count == 1);
		CHECK(is_near(results[0], Vector2(real_t(197.5), real_t(97.0) + real_t(5.0) * Math::cos(real_t(Math::PI / 6.0))), real_t(0.01)));

		const RID scaled_body = add_rigid(scope, scaled_place, real_t(1.0), real_t(100.0));
		scope.server->body_add_shape(scaled_body, scaled, scale);
		scope.server->body_set_max_contacts_reported(scaled_body, 4);

		scope.step();

		PhysicsDirectBodyState2D *skewed_state = scope.server->body_get_direct_state(skewed_body);
		REQUIRE_OR_RETURN(skewed_state != nullptr, "The body has no direct state.");
		REQUIRE_OR_RETURN(skewed_state->get_contact_count() == 1, "The body does not have exactly one contact.");
		CHECK(is_near(skewed_state->get_contact_local_position(0).x, real_t(3.0), real_t(1.0)));

		PhysicsDirectBodyState2D *scaled_state = scope.server->body_get_direct_state(scaled_body);
		REQUIRE_OR_RETURN(scaled_state != nullptr, "The body has no direct state.");
		REQUIRE_OR_RETURN(scaled_state->get_contact_count() == 1, "The body does not have exactly one contact.");
		CHECK(is_near(scaled_state->get_contact_local_position(0).x, real_t(197.5), real_t(1.0)));
	}

	SUBCASE("A separation ray stands on a concave shape") {
		scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), make_concave(scope, { Vector2(-200, 100), Vector2(200, 100) }));

		Dictionary ray_data;
		ray_data["length"] = real_t(20.0);
		ray_data["slide_on_slope"] = false;
		const RID ray = scope.server->separation_ray_shape_create();
		scope.server->shape_set_data(ray, ray_data);
		scope.shapes.push_back(ray);

		const RID body = add_rigid(scope, Transform2D(), real_t(1.0), real_t(100.0), ray);
		scope.step(90);

		// The ray points down (+Y) from the body origin, so its end rests on the floor.
		CHECK(is_near(get_position(scope, body).y, real_t(80.0), real_t(2.0)));
	}

	SUBCASE("Two world boundaries and two separation rays never collide") {
		const RID boundary = make_world_boundary(scope, Vector2(0, -1), real_t(-100.0));

		Dictionary ray_data;
		ray_data["length"] = real_t(20.0);
		ray_data["slide_on_slope"] = false;
		const RID ray = scope.server->separation_ray_shape_create();
		scope.server->shape_set_data(ray, ray_data);
		scope.shapes.push_back(ray);

		Vector2 results[8];
		int count = 0;
		CHECK_FALSE(scope.server->shape_collide(boundary, Transform2D(), Vector2(), boundary, Transform2D(real_t(0.5), Vector2(0, 10)), Vector2(), results, 4, count));
		CHECK_FALSE(scope.server->shape_collide(ray, Transform2D(), Vector2(), ray, Transform2D(real_t(0.0), Vector2(0, 10)), Vector2(), results, 4, count));

		// Each still collides with a convex shape.
		CHECK(scope.server->shape_collide(scope.circle(real_t(10.0)), Transform2D(real_t(0.0), Vector2(0, 95)), Vector2(), boundary, Transform2D(), Vector2(), results, 4, count));
		CHECK(scope.server->shape_collide(ray, Transform2D(), Vector2(), scope.circle(real_t(10.0)), Transform2D(real_t(0.0), Vector2(0, 25)), Vector2(), results, 4, count));
	}

	SUBCASE("Two concave shapes never collide") {
		scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), make_concave(scope, { Vector2(-200, 100), Vector2(200, 100) }));
		const RID concave = make_concave(scope, { Vector2(-20, 0), Vector2(20, 0), Vector2(20, 0), Vector2(0, 20) });
		const RID falling_concave = add_rigid(scope, Transform2D(), real_t(1.0), real_t(100.0), concave);

		const RID falling_circle = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(100, 0)), scope.circle(real_t(10.0)));

		scope.step(60);

		CHECK(get_position(scope, falling_concave).y > real_t(150.0));
		// A convex shape still rests on the concave floor.
		CHECK(is_near(get_position(scope, falling_circle).y, real_t(90.0), real_t(2.0)));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-B12 Mode changes keep the transform and drop the velocity Godot drops") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const Transform2D start(real_t(0.5), Vector2(30, 40));
	const RID body = add_rigid(scope, start, real_t(1.0), real_t(10.0), scope.circle(real_t(10.0)));
	set_velocity(scope, body, Vector2(100, 0), real_t(2.0));

	SUBCASE("Rigid to kinematic stops it") {
		scope.server->body_set_mode(body, PS2DE::BODY_MODE_KINEMATIC);
		CHECK(scope.server->body_get_mode(body) == PS2DE::BODY_MODE_KINEMATIC);
		CHECK(scope.get_transform(body).is_equal_approx(start));
		CHECK(is_near(scope.get_linear_velocity(body), Vector2()));
		scope.step(10);
		CHECK(scope.get_transform(body).is_equal_approx(start));
	}

	SUBCASE("Rigid to static and back") {
		scope.server->body_set_mode(body, PS2DE::BODY_MODE_STATIC);
		CHECK(scope.get_transform(body).is_equal_approx(start));
		CHECK(is_near(scope.get_linear_velocity(body), Vector2()));
		scope.step(10);
		CHECK(scope.get_transform(body).is_equal_approx(start));

		scope.server->body_set_mode(body, PS2DE::BODY_MODE_RIGID);
		CHECK(scope.get_transform(body).is_equal_approx(start));
		scope.step(10);
		CHECK(scope.get_transform(body).is_equal_approx(start));
	}

	SUBCASE("Rigid to rigid-linear keeps the linear velocity and drops the angular one") {
		scope.server->body_set_mode(body, PS2DE::BODY_MODE_RIGID_LINEAR);
		CHECK(is_near(scope.get_linear_velocity(body), Vector2(100, 0), real_t(0.01)));
		CHECK(scope.get_angular_velocity(body) == real_t(0.0));
		scope.step(10);
		CHECK(is_near(scope.get_transform(body).get_rotation(), real_t(0.5), real_t(1.0e-5)));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-B13 A static body's constant velocity carries what rests on it") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));

	const RID belt = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), scope.rectangle(Vector2(1000, 10)));
	scope.server->body_set_state(belt, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(100, 0));

	// The belt itself does not move, but reports its constant velocity, as Godot does.
	CHECK(is_near(scope.get_linear_velocity(belt), Vector2(100, 0)));
	CHECK(is_near(scope.server->body_get_direct_state(belt)->get_linear_velocity(), Vector2(100, 0)));
	CHECK(is_near(scope.server->body_get_direct_state(belt)->get_velocity_at_local_position(Vector2(50, 0)), Vector2(100, 0)));

	const RID box = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(0, -20)), scope.rectangle(Vector2(10, 10)));
	scope.server->body_set_param(box, PS2DE::BODY_PARAM_FRICTION, real_t(1.0));

	scope.step(120);

	CHECK(is_near(get_position(scope, belt), Vector2()));
	CHECK(get_position(scope, box).x > real_t(100.0));
	CHECK(scope.get_linear_velocity(box).x == doctest::Approx(100.0).epsilon(0.05));

	SUBCASE("A kinematic body's constant velocity is reported on top of its own") {
		const RID kinematic = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(real_t(0.0), Vector2(0, 500)), scope.rectangle(Vector2(10, 10)));
		scope.server->body_set_state(kinematic, PS2DE::BODY_STATE_ANGULAR_VELOCITY, real_t(1.5));
		CHECK(is_near(scope.get_angular_velocity(kinematic), real_t(1.5)));
		scope.step();
		CHECK(is_near(scope.get_transform(kinematic).get_rotation(), real_t(0.0), real_t(1.0e-6)));
		CHECK(is_near(scope.get_angular_velocity(kinematic), real_t(1.5)));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-B14 A static body at scale (2, 2) keeps it; a rigid body's scale goes, as in Godot") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));

	// The floor's 10 px half height at scale 2 puts its top at y = -20; unscaled it would be at y = -10.
	const Transform2D floor_transform(real_t(0.0), Size2(2, 2), real_t(0.0), Vector2());
	const RID floor = scope.add_body(PS2DE::BODY_MODE_STATIC, floor_transform, scope.rectangle(Vector2(100, 10)));

	// The transform reads back with its scale, through the server and the direct state alike.
	CHECK(is_near(scope.get_transform(floor).get_scale(), Vector2(2, 2), real_t(1.0e-5)));
	CHECK(is_near(scope.server->body_get_direct_state(floor)->get_transform().get_scale(), Vector2(2, 2), real_t(1.0e-5)));
	CHECK(is_near(get_position(scope, floor), Vector2()));

	// A rigid body drops its scale and skew, as GodotBody2D::set_state does, so the 5 px box stays 5 px half high and rests
	// with its origin at y = -25.
	const Transform2D box_transform(real_t(0.0), Size2(2, 2), real_t(0.0), Vector2(0, -60));
	const RID box = scope.add_body(PS2DE::BODY_MODE_RIGID, box_transform, scope.rectangle(Vector2(5, 5)));
	scope.server->body_set_state(box, PS2DE::BODY_STATE_CAN_SLEEP, false);

	scope.step(120);

	CHECK(is_near(get_position(scope, box).y, real_t(-25.0), real_t(0.5)));
	CHECK(is_near(scope.get_transform(box).get_scale(), Vector2(1, 1), real_t(1.0e-5)));

	SUBCASE("A rigid body's scale goes, as in Godot: the centre of mass of a shape 5 px off the origin sits 5 px off it, and a constant force there adds no torque") {
		scope.set_default_area(Vector2(0, 1), real_t(0.0), real_t(0.0), real_t(0.0));

		const Transform2D transform(real_t(0.0), Size2(2, 2), real_t(0.0), Vector2(0, 500));
		const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, transform, scope.circle(real_t(2.0)), Transform2D(real_t(0.0), Vector2(5, 0)));
		scope.server->body_set_state(body, PS2DE::BODY_STATE_CAN_SLEEP, false);
		// One step builds the shape, so the centre of mass is read from it.
		scope.step();

		const PhysicsDirectBodyState2D *state = scope.server->body_get_direct_state(body);
		REQUIRE_OR_RETURN(state != nullptr, "The body has no direct state.");
		CHECK(is_near(state->get_center_of_mass(), Vector2(5, 0), real_t(1.0e-3)));
		CHECK(is_near(state->get_center_of_mass_local(), Vector2(5, 0), real_t(1.0e-3)));

		// The position is relative to the body origin in global axes; (5, 0) is the centre of mass, so the arm is zero.
		scope.server->body_add_constant_force(body, Vector2(0, 10), Vector2(5, 0));
		scope.step(10);

		CHECK(scope.get_linear_velocity(body).y > real_t(0.0));
		CHECK(is_near(scope.get_angular_velocity(body), real_t(0.0), real_t(1.0e-5)));
	}
}

} // namespace TestJolt2DBodies
