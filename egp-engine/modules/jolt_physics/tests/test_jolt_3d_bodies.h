/**************************************************************************/
/*  test_jolt_3d_bodies.h                                                 */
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

#include "servers/physics_3d/physics_server_3d.h"
#include "tests/test_macros.h"

// Bodies, sleep and wake, contacts and transforms set on a body, for the Jolt Physics 3D server: the 3D side of the 2D
// tests T-B1 to T-B12 and of the 2D contact tests. The contact tests have no 2D ID, so they are numbered T-C1 to T-C3.
// Each test asserts upstream Godot's behaviour at 858acc2f0^. Line numbers cite that revision: "jolt_body_3d.cpp" is
// modules/jolt_physics/objects/jolt_body_3d.cpp, "godot_body_3d.cpp" is modules/godot_physics_3d/godot_body_3d.cpp, and
// Jolt's own files are under thirdparty/jolt_physics/Jolt/Physics.
// Gravity and damping start at zero (ServerScope); each test sets what it needs. Every rigid body has a shape, so that
// Jolt computes its mass properties from something, and may not sleep unless sleep is the subject.
namespace TestJolt3DBodies {

using namespace TestJolt3DEgp;

inline RID add_rigid(ServerScope &p_scope, const Transform3D &p_transform, RID p_shape, real_t p_mass = real_t(1.0)) {
	const RID body = p_scope.add_body(PS3DE::BODY_MODE_RIGID, p_transform, p_shape);
	p_scope.server->body_set_param(body, PS3DE::BODY_PARAM_MASS, p_mass);
	p_scope.server->body_set_state(body, PS3DE::BODY_STATE_CAN_SLEEP, false);
	return body;
}

inline void set_velocity(ServerScope &p_scope, RID p_body, const Vector3 &p_linear, const Vector3 &p_angular = Vector3()) {
	p_scope.server->body_set_state(p_body, PS3DE::BODY_STATE_LINEAR_VELOCITY, p_linear);
	p_scope.server->body_set_state(p_body, PS3DE::BODY_STATE_ANGULAR_VELOCITY, p_angular);
}

inline Vector3 get_position(const ServerScope &p_scope, RID p_body) {
	return p_scope.get_transform(p_body).origin;
}

inline bool is_sleeping(const ServerScope &p_scope, RID p_body) {
	return p_scope.server->body_get_state(p_body, PS3DE::BODY_STATE_SLEEPING);
}

// The distance a body falls from rest in p_steps steps of semi-implicit Euler (v += g dt, then x += v dt), as both
// Jolt and Godot Physics integrate: g dt^2 (1 + 2 + ... + n) = g dt^2 n (n + 1) / 2.
inline real_t discrete_fall(real_t p_gravity, int p_steps) {
	return p_gravity * STEP * STEP * real_t(p_steps * (p_steps + 1)) / real_t(2.0);
}

TEST_CASE("[Modules][JoltPhysics] T-B1 3D: a body falls by the semi-implicit Euler sum under the default area's gravity") {
	// jolt_body_3d.cpp:166 adds the gravity each step as the force g / (1 / m), and Jolt integrates the velocity before
	// the position; jolt_body_3d.cpp:343 multiplies the gravity by the gravity scale. godot_body_3d.cpp:633 and :651 do
	// the same (force = g m, v += F / m dt). Both servers agree.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	scope.set_default_area(Vector3(0, -1, 0), real_t(9.8), real_t(0.0), real_t(0.0));

	const RID sphere = scope.sphere(real_t(0.5));
	const RID body = add_rigid(scope, Transform3D(), sphere);

	constexpr int steps = 120;
	scope.step(steps);

	// 120 steps of 1/60 s: 9.8 * 7260 / 3600 = 19.763 m, against g t^2 / 2 = 19.6 m for the continuous fall.
	const real_t time = real_t(steps) * STEP;
	const Vector3 position = get_position(scope, body);
	CAPTURE(position);
	CHECK(is_near(position, Vector3(real_t(0.0), -discrete_fall(real_t(9.8), steps), real_t(0.0)), real_t(0.01)));
	CHECK(is_near(scope.get_linear_velocity(body), Vector3(real_t(0.0), real_t(-9.8) * time, real_t(0.0)), real_t(0.01)));

	SUBCASE("The gravity scale multiplies it") {
		const RID scaled = add_rigid(scope, Transform3D(Basis(), Vector3(5, 0, 0)), sphere);
		scope.server->body_set_param(scaled, PS3DE::BODY_PARAM_GRAVITY_SCALE, real_t(0.5));
		scope.step(steps);
		CHECK(is_near(get_position(scope, scaled).y, real_t(-0.5) * discrete_fall(real_t(9.8), steps), real_t(0.01)));
	}
}

TEST_CASE("[Modules][JoltPhysics] T-B4 3D: a kinematic body moved by its transform reports the velocity of the move") {
	// jolt_body_3d.cpp:535-536 keeps the set transform as the kinematic target, and _move_kinematic
	// (jolt_body_3d.cpp:170-185) zeroes the velocities, then lets MoveKinematic give the body the velocity that reaches
	// the target in one step; with no new target it returns at :180 with the velocities zero. godot_body_3d.cpp:615-628
	// derives the same velocities from the move. Both servers agree.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	const RID body = scope.add_body(PS3DE::BODY_MODE_KINEMATIC, Transform3D(), scope.box(Vector3(real_t(0.5), real_t(0.5), real_t(0.5))));

	// A move of 2 m in one step of 1/60 s is 120 m/s.
	scope.server->body_set_state(body, PS3DE::BODY_STATE_TRANSFORM, Transform3D(Basis(), Vector3(2, 0, 0)));
	scope.step();

	CHECK(is_near(get_position(scope, body), Vector3(2, 0, 0)));
	CHECK(is_near(scope.get_linear_velocity(body), Vector3(real_t(2.0) / STEP, real_t(0.0), real_t(0.0)), real_t(0.1)));
	PhysicsDirectBodyState3D *state = scope.server->body_get_direct_state(body);
	REQUIRE_OR_RETURN(state != nullptr, "The body has no direct state.");
	CHECK(is_near(state->get_linear_velocity(), Vector3(real_t(2.0) / STEP, real_t(0.0), real_t(0.0)), real_t(0.1)));

	// No new target: it stays and stops.
	scope.step();
	CHECK(is_near(get_position(scope, body), Vector3(2, 0, 0)));
	CHECK(is_near(scope.get_linear_velocity(body), Vector3(), real_t(0.01)));

	SUBCASE("A turn of 0.1 rad about Y in one step is 6 rad/s") {
		scope.server->body_set_state(body, PS3DE::BODY_STATE_TRANSFORM, Transform3D(Basis(Vector3(0, 1, 0), real_t(0.1)), Vector3(2, 0, 0)));
		scope.step();
		CHECK(is_near(scope.get_angular_velocity(body), Vector3(real_t(0.0), real_t(0.1) / STEP, real_t(0.0)), real_t(0.01)));
		CHECK(is_near(get_position(scope, body), Vector3(2, 0, 0)));
	}
}

TEST_CASE("[Modules][JoltPhysics] T-B6 3D: constant forces last, applied forces last one step") {
	// jolt_body_3d.cpp:166-167 adds the constant force and torque at every step; apply_central_force and apply_torque
	// (jolt_body_3d.cpp:901-911, :937-947) add them to Jolt's accumulators, which Jolt clears after the step.
	// godot_body_3d.cpp:633-634 and :661-662 do the same. Both servers agree.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	const RID sphere = scope.sphere(real_t(0.5));
	const Vector3 inertia(10, 10, 10);

	const RID constant = add_rigid(scope, Transform3D(), sphere, real_t(2.0));
	scope.server->body_set_param(constant, PS3DE::BODY_PARAM_INERTIA, inertia);
	scope.server->body_add_constant_central_force(constant, Vector3(20, 0, 0));
	scope.server->body_add_constant_torque(constant, Vector3(0, 0, 5));
	CHECK(scope.server->body_get_constant_force(constant) == Vector3(20, 0, 0));
	CHECK(scope.server->body_get_constant_torque(constant) == Vector3(0, 0, 5));

	const RID once = add_rigid(scope, Transform3D(Basis(), Vector3(0, 10, 0)), sphere, real_t(2.0));
	scope.server->body_set_param(once, PS3DE::BODY_PARAM_INERTIA, inertia);
	scope.server->body_apply_central_force(once, Vector3(20, 0, 0));
	scope.server->body_apply_torque(once, Vector3(0, 0, 5));

	scope.step(60);

	// a = F / m = 10 m/s^2 for 1 s; alpha = torque / I = 0.5 rad/s^2 for 1 s.
	CHECK(is_near(scope.get_linear_velocity(constant), Vector3(10, 0, 0), real_t(0.01)));
	CHECK(is_near(scope.get_angular_velocity(constant), Vector3(real_t(0.0), real_t(0.0), real_t(0.5)), real_t(1.0e-4)));

	// One step only.
	CHECK(is_near(scope.get_linear_velocity(once), Vector3(real_t(10.0) * STEP, real_t(0.0), real_t(0.0)), real_t(1.0e-4)));
	CHECK(is_near(scope.get_angular_velocity(once), Vector3(real_t(0.0), real_t(0.0), real_t(0.5) * STEP), real_t(1.0e-4)));

	SUBCASE("Setting it to zero stops the push, and the body keeps the velocity it has") {
		scope.server->body_set_constant_force(constant, Vector3());
		scope.server->body_set_constant_torque(constant, Vector3());
		scope.step(30);
		CHECK(is_near(scope.get_linear_velocity(constant), Vector3(10, 0, 0), real_t(0.01)));
		CHECK(is_near(scope.get_angular_velocity(constant), Vector3(real_t(0.0), real_t(0.0), real_t(0.5)), real_t(1.0e-4)));
	}
}

TEST_CASE("[Modules][JoltPhysics] T-B7 3D: damping combines with or replaces the default area's, as v (1 - d dt) per step") {
	// jolt_body_3d.cpp:335-361 adds the default area's damping to the body's, or replaces it; jolt_body_3d.cpp:158-164
	// multiplies the velocities by max(1 - d dt, 0) before the forces, as godot_body_3d.cpp:636-649 does (the Jolt module
	// does it itself, not through Jolt's damping, which it sets to zero at jolt_body_3d.cpp:108-109). Both servers agree.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	scope.set_default_area(Vector3(0, -1, 0), real_t(0.0), real_t(1.0), real_t(1.0));

	const RID sphere = scope.sphere(real_t(0.5));

	const RID combined = add_rigid(scope, Transform3D(), sphere);
	scope.server->body_set_param(combined, PS3DE::BODY_PARAM_LINEAR_DAMP, real_t(2.0));
	scope.server->body_set_param(combined, PS3DE::BODY_PARAM_ANGULAR_DAMP, real_t(2.0));

	const RID replaced = add_rigid(scope, Transform3D(Basis(), Vector3(0, 10, 0)), sphere);
	scope.server->body_set_param(replaced, PS3DE::BODY_PARAM_LINEAR_DAMP, real_t(2.0));
	scope.server->body_set_param(replaced, PS3DE::BODY_PARAM_ANGULAR_DAMP, real_t(2.0));
	scope.server->body_set_param(replaced, PS3DE::BODY_PARAM_LINEAR_DAMP_MODE, PS3DE::BODY_DAMP_MODE_REPLACE);
	scope.server->body_set_param(replaced, PS3DE::BODY_PARAM_ANGULAR_DAMP_MODE, PS3DE::BODY_DAMP_MODE_REPLACE);

	set_velocity(scope, combined, Vector3(5, 0, 0), Vector3(0, 0, 10));
	set_velocity(scope, replaced, Vector3(5, 0, 0), Vector3(0, 0, 10));

	constexpr int steps = 30;
	scope.step(steps);

	// Combined: 1 + 2 = 3 per second; replaced: 2 per second.
	const real_t combined_factor = Math::pow(real_t(1.0) - real_t(3.0) * STEP, real_t(steps));
	const real_t replaced_factor = Math::pow(real_t(1.0) - real_t(2.0) * STEP, real_t(steps));

	CHECK(scope.get_linear_velocity(combined).x == doctest::Approx(5.0 * combined_factor).epsilon(1e-3));
	CHECK(scope.get_angular_velocity(combined).z == doctest::Approx(10.0 * combined_factor).epsilon(1e-3));
	CHECK(scope.get_linear_velocity(replaced).x == doctest::Approx(5.0 * replaced_factor).epsilon(1e-3));
	CHECK(scope.get_angular_velocity(replaced).z == doctest::Approx(10.0 * replaced_factor).epsilon(1e-3));
}

TEST_CASE("[Modules][JoltPhysics] T-B8 3D: a body at rest sleeps after the sleep time unless it may not, and wakes when told") {
	// The space gives Jolt the project's sleep time, 0.5 s by default (jolt_space_3d.cpp:132-135,
	// jolt_project_settings.cpp:46-48), and Jolt puts a body to sleep once its sleep timer reaches it
	// (MotionProperties.inl:169-173). CAN_SLEEP false clears Jolt's AllowSleeping and wakes the body
	// (jolt_body_3d.cpp:388-396, :503-506, :701-709), as godot_body_3d.cpp:409-413 does. SLEEPING sets the Jolt body
	// active or not (jolt_body_3d.cpp:693-699, jolt_space_3d.cpp:465-483); Jolt's deactivation zeroes the velocities
	// (BodyManager.cpp:559-561), as godot_body_3d.cpp:398-404 does. Both servers agree.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	const RID sphere = scope.sphere(real_t(0.5));
	const RID sleeper = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(), sphere);
	const RID insomniac = add_rigid(scope, Transform3D(Basis(), Vector3(5, 0, 0)), sphere);

	CHECK(static_cast<bool>(scope.server->body_get_state(sleeper, PS3DE::BODY_STATE_CAN_SLEEP)));
	CHECK_FALSE(static_cast<bool>(scope.server->body_get_state(insomniac, PS3DE::BODY_STATE_CAN_SLEEP)));

	// 20 steps are 0.33 s, short of the sleep time; 60 steps are 1 s, well past it.
	scope.step(20);
	CHECK_FALSE(is_sleeping(scope, sleeper));

	scope.step(40);
	REQUIRE_OR_RETURN(is_sleeping(scope, sleeper), "The body at rest did not fall asleep.");
	CHECK_FALSE(is_sleeping(scope, insomniac));

	SUBCASE("CAN_SLEEP false wakes it, and it stays awake") {
		scope.server->body_set_state(sleeper, PS3DE::BODY_STATE_CAN_SLEEP, false);
		CHECK_FALSE(is_sleeping(scope, sleeper));
		scope.step(60);
		CHECK_FALSE(is_sleeping(scope, sleeper));
	}

	SUBCASE("SLEEPING false wakes it, and it sleeps again after the sleep time") {
		scope.server->body_set_state(sleeper, PS3DE::BODY_STATE_SLEEPING, false);
		CHECK_FALSE(is_sleeping(scope, sleeper));
		scope.step(60);
		CHECK(is_sleeping(scope, sleeper));
	}

	SUBCASE("A new velocity wakes it") {
		scope.server->body_set_state(sleeper, PS3DE::BODY_STATE_LINEAR_VELOCITY, Vector3(1, 0, 0));
		CHECK_FALSE(is_sleeping(scope, sleeper));
		scope.step();
		CHECK(is_near(get_position(scope, sleeper), Vector3(STEP, real_t(0.0), real_t(0.0)), real_t(1.0e-4)));
	}

	SUBCASE("SLEEPING true puts a moving body to sleep and stops it") {
		set_velocity(scope, sleeper, Vector3(1, 0, 0), Vector3(0, 1, 0));
		REQUIRE_OR_RETURN(!is_sleeping(scope, sleeper), "Setting the velocity did not wake the body.");
		scope.server->body_set_state(sleeper, PS3DE::BODY_STATE_SLEEPING, true);
		CHECK(is_sleeping(scope, sleeper));
		CHECK(is_near(scope.get_linear_velocity(sleeper), Vector3(), real_t(1.0e-6)));
		CHECK(is_near(scope.get_angular_velocity(sleeper), Vector3(), real_t(1.0e-6)));

		const Vector3 asleep_at = get_position(scope, sleeper);
		scope.step(10);
		CHECK(is_near(get_position(scope, sleeper), asleep_at, real_t(1.0e-6)));
	}
}

TEST_CASE("[Modules][JoltPhysics] T-B8e 3D: setting a sleeping body's transform wakes it, also to the transform it reports") {
	// Upstream Jolt differs from Godot Physics here, and this test asserts upstream Jolt. JoltBody3D::set_transform
	// (jolt_body_3d.cpp:520-542) always ends in _transform_changed, which wakes the body (jolt_body_3d.cpp:480-482,
	// :184), whatever the transform. GodotBody3D::set_state (godot_body_3d.cpp:369-375) returns without waking a rigid
	// body set to the transform it already has. (The EGP 2D adapter follows Godot here, see T-B8e in 2D; the 3D server
	// keeps upstream Jolt's behaviour.)
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	const RID body = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(Basis(Vector3(0, 1, 0), real_t(0.3)), Vector3(real_t(1.3), real_t(-0.7), real_t(2.1))), scope.box(Vector3(real_t(0.5), real_t(0.25), real_t(1.0))));

	scope.step(60);
	REQUIRE_OR_RETURN(is_sleeping(scope, body), "The body did not fall asleep.");

	const Transform3D asleep = scope.get_transform(body);
	CAPTURE(asleep);

	SUBCASE("To the transform it reports") {
		scope.server->body_set_state(body, PS3DE::BODY_STATE_TRANSFORM, asleep);
		CHECK_FALSE(is_sleeping(scope, body));
		// Woken, it stays where it is.
		scope.step();
		CHECK(scope.get_transform(body).is_equal_approx(asleep));
	}

	SUBCASE("To a new transform") {
		const Transform3D moved(asleep.basis, asleep.origin + Vector3(1, 0, 0));
		scope.server->body_set_state(body, PS3DE::BODY_STATE_TRANSFORM, moved);
		CHECK_FALSE(is_sleeping(scope, body));
		CHECK(is_near(get_position(scope, body), moved.origin, real_t(1.0e-5)));
	}
}

TEST_CASE("[Modules][JoltPhysics] T-B11 3D: overlapping bodies with mutual collision exceptions pass through each other") {
	// A body with exceptions gets the group filter (jolt_body_3d.cpp:413-421), whose CanCollide (jolt_group_filter.cpp:35-39)
	// asks can_interact_with, false when either body excepts the other (jolt_body_3d.cpp:1335-1337). Godot Physics skips
	// such a pair too (godot_body_pair_3d.cpp:266). Both servers agree.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	// Two spheres of radius 0.5, 0.5 m apart: they overlap by 0.5 m.
	const RID sphere = scope.sphere(real_t(0.5));
	const RID a = add_rigid(scope, Transform3D(), sphere);
	const RID b = add_rigid(scope, Transform3D(Basis(), Vector3(real_t(0.5), real_t(0.0), real_t(0.0))), sphere);

	SUBCASE("With the exceptions") {
		scope.server->body_add_collision_exception(a, b);
		scope.server->body_add_collision_exception(b, a);
		set_velocity(scope, a, Vector3(2, 0, 0));
		set_velocity(scope, b, Vector3(-2, 0, 0));
		scope.step(60);

		// Untouched, each moves 2 m in 1 s.
		CHECK(is_near(get_position(scope, a), Vector3(2, 0, 0), real_t(1.0e-3)));
		CHECK(is_near(get_position(scope, b), Vector3(real_t(-1.5), real_t(0.0), real_t(0.0)), real_t(1.0e-3)));
		CHECK(is_near(scope.get_linear_velocity(a), Vector3(2, 0, 0), real_t(1.0e-4)));
		CHECK(is_near(scope.get_linear_velocity(b), Vector3(-2, 0, 0), real_t(1.0e-4)));
	}

	SUBCASE("Without them they collide") {
		set_velocity(scope, a, Vector3(2, 0, 0));
		set_velocity(scope, b, Vector3(-2, 0, 0));
		scope.step(60);

		CHECK(get_position(scope, a).x < get_position(scope, b).x);
	}
}

TEST_CASE("[Modules][JoltPhysics] T-B12 3D: mode changes keep the transform and drop the velocity upstream Jolt drops") {
	// JoltBody3D::set_mode (jolt_body_3d.cpp:1157-1190): to static it puts the body to sleep, which zeroes Jolt's
	// velocities (BodyManager.cpp:559-561), and Jolt's static bodies report no velocity (Body.h:150); to kinematic it
	// zeroes the velocities (:1181-1184); _mode_changed (:423-429) takes the kinematic target from the current transform.
	// godot_body_3d.cpp:303-318 zeroes the velocities for both modes too. To rigid-linear both keep the linear velocity
	// (godot_body_3d.cpp:331-338; Jolt's SetMassProperties leaves it, MotionProperties.cpp:12-). There Jolt differs:
	// an angular velocity set afterwards is locked to zero (jolt_body_3d.cpp:762, MotionProperties.h:66), while
	// GodotBody3D::set_state stores it (godot_body_3d.cpp:388-392); this test asserts upstream Jolt.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	const Transform3D start(Basis(Vector3(0, 0, 1), real_t(0.5)), Vector3(3, 4, 5));
	const RID body = add_rigid(scope, start, scope.sphere(real_t(0.5)));
	set_velocity(scope, body, Vector3(3, 0, 0), Vector3(0, 0, 2));

	SUBCASE("Rigid to kinematic stops it") {
		scope.server->body_set_mode(body, PS3DE::BODY_MODE_KINEMATIC);
		CHECK(scope.server->body_get_mode(body) == PS3DE::BODY_MODE_KINEMATIC);
		CHECK(scope.get_transform(body).is_equal_approx(start));
		CHECK(is_near(scope.get_linear_velocity(body), Vector3()));
		CHECK(is_near(scope.get_angular_velocity(body), Vector3()));
		scope.step(10);
		CHECK(scope.get_transform(body).is_equal_approx(start));
	}

	SUBCASE("Rigid to static and back: it stays, with no velocity") {
		scope.server->body_set_mode(body, PS3DE::BODY_MODE_STATIC);
		CHECK(scope.get_transform(body).is_equal_approx(start));
		CHECK(is_near(scope.get_linear_velocity(body), Vector3()));
		scope.step(10);
		CHECK(scope.get_transform(body).is_equal_approx(start));

		scope.server->body_set_mode(body, PS3DE::BODY_MODE_RIGID);
		CHECK(is_near(scope.get_linear_velocity(body), Vector3()));
		CHECK(is_near(scope.get_angular_velocity(body), Vector3()));
		scope.step(10);
		CHECK(scope.get_transform(body).is_equal_approx(start));
	}

	SUBCASE("Rigid to rigid-linear keeps the linear velocity, and locks a new angular one") {
		scope.server->body_set_mode(body, PS3DE::BODY_MODE_RIGID_LINEAR);
		CHECK(is_near(scope.get_linear_velocity(body), Vector3(3, 0, 0), real_t(1.0e-4)));
		scope.server->body_set_state(body, PS3DE::BODY_STATE_ANGULAR_VELOCITY, Vector3(0, 0, 2));
		CHECK(is_near(scope.get_angular_velocity(body), Vector3(), real_t(1.0e-6)));
	}
}

TEST_CASE("[Modules][JoltPhysics] T-C1 3D: a rigid body whose mask leaves out a static floor falls through it") {
	// JoltLayers::ShouldCollide (jolt_layers.cpp:148-163) makes a contact when either body's mask has the other's layer,
	// as GodotCollisionObject3D::interacts_with (godot_collision_object_3d.h:178-180) does. But only a body whose own
	// mask has the other's layer responds to it: JoltContactListener3D::_try_override_collision_response
	// (jolt_contact_listener_3d.cpp:88-112, can_collide_with at jolt_object_3d.cpp:117-119) gives the other side an
	// inverse mass scale of zero, and GodotBodyPair3D::setup (godot_body_pair_3d.cpp:271-275, :370-374) gives a body
	// that does not collide with the other zero inverse mass and inertia. Against a static floor, which cannot move
	// either, nothing pushes the body. Both servers agree.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	scope.set_default_area(Vector3(0, -1, 0), real_t(9.8), real_t(0.0), real_t(0.0));

	// The floor's top is at y = 0; its layer and mask stay 1. The sphere's radius is 0.5, so it rests at y = 0.5.
	scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(Basis(), Vector3(real_t(0.0), real_t(-0.5), real_t(0.0))), scope.box(Vector3(real_t(10.0), real_t(0.5), real_t(10.0))));
	const RID body = add_rigid(scope, Transform3D(Basis(), Vector3(0, 1, 0)), scope.sphere(real_t(0.5)));

	constexpr int steps = 60;

	SUBCASE("Layer 2, mask 0: it falls through as if the floor were not there") {
		scope.server->body_set_collision_layer(body, 2);
		scope.server->body_set_collision_mask(body, 0);
		scope.step(steps);
		// 1 - 9.8 * 3660 / 7200 = -3.98 m, below the floor's bottom at y = -1.
		CHECK(is_near(get_position(scope, body).y, real_t(1.0) - discrete_fall(real_t(9.8), steps), real_t(0.01)));
	}

	SUBCASE("Layer 1, mask 0: the floor's mask has its layer, but the body does not respond, so it falls through") {
		scope.server->body_set_collision_mask(body, 0);
		scope.step(steps);
		CHECK(is_near(get_position(scope, body).y, real_t(1.0) - discrete_fall(real_t(9.8), steps), real_t(0.01)));
	}

	SUBCASE("Layer 1, mask 1, the floor's mask 0: the body's mask has the floor's layer, so it lands") {
		scope.server->body_set_collision_mask(scope.bodies[0], 0);
		scope.step(steps);
		// It rests at most the penetration slop deep and at most the speculative contact distance apart, 0.02 m each
		// (jolt_space_3d.cpp:124-125, the project settings' defaults), with 0.005 for rounding.
		CHECK(is_near(get_position(scope, body).y, real_t(0.5), real_t(0.025)));
	}
}

TEST_CASE("[Modules][JoltPhysics] T-C2 3D: a box resting on a floor reports contacts with the floor, with a normal pointing up") {
	// The contact listener gives each body the manifold's normal pointing towards it (jolt_contact_listener_3d.cpp:195,
	// :438-439), so a box on a floor gets a normal pointing up, and the floor as the collider. Godot Physics reports the
	// same normal for the body on top.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	scope.set_default_area(Vector3(0, -1, 0), real_t(9.8), real_t(0.0), real_t(0.0));

	// The floor's top is at y = 0, and the box of half size 0.5 starts on it.
	const RID floor_body = scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(Basis(), Vector3(real_t(0.0), real_t(-0.5), real_t(0.0))), scope.box(Vector3(real_t(10.0), real_t(0.5), real_t(10.0))));
	const RID box = add_rigid(scope, Transform3D(Basis(), Vector3(real_t(0.0), real_t(0.5), real_t(0.0))), scope.box(Vector3(real_t(0.5), real_t(0.5), real_t(0.5))));
	scope.server->body_set_max_contacts_reported(box, 8);
	CHECK(scope.server->body_get_max_contacts_reported(box) == 8);
	scope.step(30);

	PhysicsDirectBodyState3D *state = scope.server->body_get_direct_state(box);
	REQUIRE_OR_RETURN(state != nullptr, "The body has no direct state.");
	const int contact_count = state->get_contact_count();
	CAPTURE(contact_count);
	REQUIRE_OR_RETURN(contact_count > 0 && contact_count <= 8, "The resting box reports no contacts, or more than its maximum.");

	for (int i = 0; i < contact_count; i++) {
		const Vector3 normal = state->get_contact_local_normal(i);
		const Vector3 position = state->get_contact_local_position(i);
		CAPTURE(i);
		CAPTURE(normal);
		CAPTURE(position);
		CHECK(state->get_contact_collider(i) == floor_body);
		CHECK(is_near(normal, Vector3(0, 1, 0), real_t(1.0e-3)));
		// The box rests at most the penetration slop deep and at most the speculative contact distance apart, 0.02 m each
		// (jolt_space_3d.cpp:124-125), so a point on either surface is within 0.02 of y = 0, with 0.005 for rounding.
		CHECK(is_near(position.y, real_t(0.0), real_t(0.025)));
	}
}

TEST_CASE("[Modules][JoltPhysics] T-C3 3D: max_contacts_reported limits the reported contacts, and zero reports none") {
	// JoltBody3D::add_contact (jolt_body_3d.cpp:836-874) fills at most max_contacts_reported slots, and with a maximum of
	// 0 adds none (:839-841). set_max_contacts_reported cuts the count at once to the new maximum (:818-819).
	// A box flat on a floor touches it at its four bottom corners, so a maximum of 2 or 1 is always reached.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	scope.set_default_area(Vector3(0, -1, 0), real_t(9.8), real_t(0.0), real_t(0.0));

	scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(Basis(), Vector3(real_t(0.0), real_t(-0.5), real_t(0.0))), scope.box(Vector3(real_t(10.0), real_t(0.5), real_t(10.0))));
	const RID box = add_rigid(scope, Transform3D(Basis(), Vector3(real_t(0.0), real_t(0.5), real_t(0.0))), scope.box(Vector3(real_t(0.5), real_t(0.5), real_t(0.5))));

	PhysicsDirectBodyState3D *state = nullptr;

	SUBCASE("A maximum of 2 reports exactly 2") {
		scope.server->body_set_max_contacts_reported(box, 2);
		scope.step(30);
		state = scope.server->body_get_direct_state(box);
		REQUIRE_OR_RETURN(state != nullptr, "The body has no direct state.");
		CHECK(state->get_contact_count() == 2);

		// Cut to 1: at once one contact is left, and the next step reports exactly 1.
		scope.server->body_set_max_contacts_reported(box, 1);
		CHECK(state->get_contact_count() == 1);
		scope.step();
		CHECK(state->get_contact_count() == 1);

		// Cut to 0: none at once, and none after a step.
		scope.server->body_set_max_contacts_reported(box, 0);
		CHECK(scope.server->body_get_max_contacts_reported(box) == 0);
		CHECK(state->get_contact_count() == 0);
		scope.step();
		CHECK(state->get_contact_count() == 0);
	}

	SUBCASE("The default maximum of 0 reports none") {
		CHECK(scope.server->body_get_max_contacts_reported(box) == 0);
		scope.step(30);
		state = scope.server->body_get_direct_state(box);
		REQUIRE_OR_RETURN(state != nullptr, "The body has no direct state.");
		CHECK(state->get_contact_count() == 0);
	}
}

} // namespace TestJolt3DBodies
