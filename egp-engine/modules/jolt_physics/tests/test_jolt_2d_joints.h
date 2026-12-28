/**************************************************************************/
/*  test_jolt_2d_joints.h                                                 */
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

#include "../2d/joints/jolt_damped_spring_constraint_2d.h"
#include "../2d/joints/jolt_groove_constraint_2d.h"
#include "../2d/joints/jolt_joint_2d.h"
#include "../2d/joints/jolt_pin_constraint_2d.h"
#include "../2d/jolt_physics_server_2d.h"
#include "../2d/objects/jolt_body_2d.h"
#include "test_jolt_2d_helpers.h"

#include "core/templates/list.h"

// T-J1 … T-J11 (PLAN-B 9.1; T-J7 covers pin softness, T-J8 the joint bias, max bias and max force, T-J9 the damped
// spring's per-step numbers, T-J10 anchors following a body's scale and skew, T-J11 refresh_anchors against a
// rebuild): pin, groove and damped spring joints. Owned by WP3.
// Most bodies have no shapes, so mass and inertia are set directly and nothing collides; T-J5b, T-J10 and T-J11 use
// shapes.
namespace TestJolt2DJoints {

using namespace TestJolt2D;

// A joint RID freed before the bodies it connects (it is declared after the ServerScope, so it goes first).
class JointScope {
	PhysicsServer2D *server = nullptr;

public:
	RID rid;

	explicit JointScope(PhysicsServer2D *p_server) :
			server(p_server), rid(p_server != nullptr ? p_server->joint_create() : RID()) {}

	void release() {
		if (rid.is_valid()) {
			server->free_rid(rid);
			rid = RID();
		}
	}

	~JointScope() { release(); }
};

inline RID add_rigid(ServerScope &p_scope, const Transform2D &p_transform, real_t p_mass, real_t p_inertia) {
	const RID body = p_scope.add_body(PS2DE::BODY_MODE_RIGID, p_transform);
	p_scope.server->body_set_param(body, PS2DE::BODY_PARAM_MASS, p_mass);
	p_scope.server->body_set_param(body, PS2DE::BODY_PARAM_INERTIA, p_inertia);
	p_scope.server->body_set_state(body, PS2DE::BODY_STATE_CAN_SLEEP, false);
	return body;
}

inline void set_velocity(ServerScope &p_scope, RID p_body, const Vector2 &p_linear, real_t p_angular) {
	p_scope.server->body_set_state(p_body, PS2DE::BODY_STATE_LINEAR_VELOCITY, p_linear);
	p_scope.server->body_set_state(p_body, PS2DE::BODY_STATE_ANGULAR_VELOCITY, p_angular);
}

inline int count_exceptions(PhysicsServer2D *p_server, RID p_body, RID p_other) {
	List<RID> exceptions;
	p_server->body_get_collision_exceptions(p_body, &exceptions);

	int count = 0;
	for (const RID &exception : exceptions) {
		if (exception == p_other) {
			count++;
		}
	}
	return count;
}

// Records the times at which a sampled value crosses a level, interpolated between steps.
class CrossingRecorder {
	double level = 0.0;
	double previous = 0.0;
	bool has_previous = false;

public:
	LocalVector<double> times;

	explicit CrossingRecorder(double p_level) :
			level(p_level) {}

	void sample(double p_time, double p_value) {
		const double value = p_value - level;
		if (has_previous && (previous > 0.0) != (value > 0.0)) {
			const double step = static_cast<double>(STEP);
			times.push_back(p_time - step + step * previous / (previous - value));
		}
		previous = value;
		has_previous = true;
	}

	// Two crossings per period.
	double get_period() const {
		const uint32_t last = times.size() - 1;
		return 2.0 * (times[last] - times[0]) / static_cast<double>(last);
	}
};

TEST_CASE("[Modules][JoltPhysics2D] T-J1 A pendulum pinned to the world swings with the analytic period") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));

	// A small heavy bob: its own inertia is tiny next to m*L^2, and the period uses both (physical pendulum).
	const double length = 200.0;
	const double mass = 1.0;
	const double inertia = 1.0;
	const double start_angle = 0.1;
	const Vector2 pivot(300, 100);
	const Vector2 start = pivot + Vector2(static_cast<real_t>(Math::sin(start_angle) * length), static_cast<real_t>(Math::cos(start_angle) * length));

	const RID bob = add_rigid(scope, Transform2D(real_t(0.0), start), static_cast<real_t>(mass), static_cast<real_t>(inertia));

	JointScope joint(scope.server);
	scope.server->joint_make_pin(joint.rid, pivot, bob, RID());

	CrossingRecorder recorder(pivot.x);
	double max_length_error = 0.0;

	for (int i = 1; i <= 60 * 10 && recorder.times.size() < 7; i++) {
		scope.step();

		const Vector2 position = scope.get_transform(bob).get_origin();
		recorder.sample(static_cast<double>(i) * static_cast<double>(STEP), position.x);
		max_length_error = MAX(max_length_error, Math::abs(static_cast<double>(position.distance_to(pivot)) - length));
	}

	REQUIRE_OR_RETURN(recorder.times.size() >= 7, "The pendulum crossed its rest point too few times.");

	const double expected_period = Math::TAU * Math::sqrt((inertia + mass * length * length) / (mass * 980.0 * length));
	CHECK(Math::abs(recorder.get_period() / expected_period - 1.0) < 0.02);
	CHECK(max_length_error < 1.0);
}

// A static body A at the origin and a rigid body B (mass 1, inertia 50) pinned at its own origin `p_b_origin`, with
// angular limits [`p_lower`, `p_upper`]. The pin holds B in place and leaves its rotation free, so the line from A's
// origin to B's, the angle GodotPinJoint2D limits, never turns, whatever B's rotation.
struct PinLimitScene {
	ServerScope scope;
	RID body_a;
	RID body_b;
	JointScope joint;

	PinLimitScene(const Vector2 &p_b_origin, real_t p_lower, real_t p_upper) :
			joint(scope.server) {
		if (scope.server == nullptr) {
			return; // The test checks scope.server.
		}
		body_a = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D());
		body_b = add_rigid(scope, Transform2D(real_t(0.0), p_b_origin), real_t(1.0), real_t(50.0));

		scope.server->joint_make_pin(joint.rid, p_b_origin, body_a, body_b);
		scope.server->pin_joint_set_param(joint.rid, PS2DE::PIN_JOINT_LIMIT_LOWER, p_lower);
		scope.server->pin_joint_set_param(joint.rid, PS2DE::PIN_JOINT_LIMIT_UPPER, p_upper);
		scope.server->pin_joint_set_flag(joint.rid, PS2DE::PIN_JOINT_FLAG_ANGULAR_LIMIT_ENABLED, true);
	}

	real_t get_angular_velocity_b() const { return scope.get_angular_velocity(body_b); }
};

// The limit's bias velocity for an angle `p_pdist` past a limit: Chipmunk's (1 - pow(error bias, dt)) / dt times it, with
// GodotPinJoint2D's error bias (upstream 1cf49f46f has -1 - pow(...), an EGP fix).
inline real_t pin_limit_bias_velocity(real_t p_pdist, real_t p_max_bias = real_t(3.40282e38)) {
	const real_t error_bias = static_cast<real_t>(Math::pow(1.0 - 0.15, 60.0));
	const real_t bias_coefficient = real_t(1.0) - Math::pow(error_bias, STEP);
	return CLAMP(bias_coefficient * p_pdist / STEP, -p_max_bias, p_max_bias);
}

TEST_CASE("[Modules][JoltPhysics2D] T-J2 Pin angular limits leave the rotation free inside them and push back past them") {
	// B at (100, 0): the line from A's origin to B's is at 0 rad when the joint is made, and stays there.
	const Vector2 b_right(100, 0);

	SUBCASE("The limits read back") {
		PinLimitScene scene(b_right, real_t(-0.3), real_t(0.5));
		REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

		CHECK(scene.scope.server->pin_joint_get_param(scene.joint.rid, PS2DE::PIN_JOINT_LIMIT_LOWER) == doctest::Approx(-0.3));
		CHECK(scene.scope.server->pin_joint_get_param(scene.joint.rid, PS2DE::PIN_JOINT_LIMIT_UPPER) == doctest::Approx(0.5));
		CHECK(scene.scope.server->pin_joint_get_flag(scene.joint.rid, PS2DE::PIN_JOINT_FLAG_ANGULAR_LIMIT_ENABLED));
	}

	SUBCASE("Inside the limits B turns freely") {
		// Upstream GodotPinJoint2D holds the relative rotation at zero here; Chipmunk's rotary limit, and EGP, do not.
		PinLimitScene scene(b_right, real_t(-0.3), real_t(0.5));
		REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
		set_velocity(scene.scope, scene.body_b, Vector2(), real_t(1.0));
		scene.scope.step(30);

		CHECK(is_near(scene.get_angular_velocity_b(), real_t(1.0), real_t(1.0e-3)));
		CHECK(is_near(scene.scope.get_transform(scene.body_b).get_rotation(), real_t(0.5), real_t(0.01)));
	}

	SUBCASE("Without limits B turns freely") {
		PinLimitScene scene(b_right, real_t(-0.3), real_t(0.5));
		REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
		scene.scope.server->pin_joint_set_flag(scene.joint.rid, PS2DE::PIN_JOINT_FLAG_ANGULAR_LIMIT_ENABLED, false);
		set_velocity(scene.scope, scene.body_b, Vector2(), real_t(1.0));
		scene.scope.step(30);

		CHECK(is_near(scene.get_angular_velocity_b(), real_t(1.0), real_t(1.0e-3)));
	}

	SUBCASE("Past the upper limit B is driven back at the bias velocity, whatever its own rotation") {
		// The line is at 0, 0.1 past the upper limit of -0.1. The bias velocity pushes the relative rotation
		// negative, and the impulse may only push that way. B spins, but the line, and so the push, stays; the
		// impulse warm-started from the last step is taken back, so B keeps the bias velocity.
		PinLimitScene scene(b_right, real_t(-0.3), real_t(-0.1));
		REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
		const real_t expected = -pin_limit_bias_velocity(real_t(0.1));
		CHECK(expected < real_t(0.0));

		scene.scope.step();
		CHECK(is_near(scene.get_angular_velocity_b(), expected, real_t(0.01)));

		scene.scope.step(30);
		CHECK(is_near(scene.get_angular_velocity_b(), expected, real_t(0.01)));
	}

	SUBCASE("Below the lower limit B is driven the other way") {
		PinLimitScene scene(b_right, real_t(0.1), real_t(0.3));
		REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
		const real_t expected = -pin_limit_bias_velocity(real_t(-0.1));
		CHECK(expected > real_t(0.0));

		scene.scope.step();
		CHECK(is_near(scene.get_angular_velocity_b(), expected, real_t(0.01)));
	}

	SUBCASE("The angle is measured from the line when the joint was made") {
		// B below A: the line's world angle is pi / 2, but 0 from where it was made, inside [-0.1, 0.1].
		PinLimitScene scene(Vector2(0, 100), real_t(-0.1), real_t(0.1));
		REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
		scene.scope.step(10);

		CHECK(is_near(scene.get_angular_velocity_b(), real_t(0.0), real_t(1.0e-3)));
	}

	SUBCASE("A limit changed live acts from the next step") {
		PinLimitScene scene(b_right, real_t(-0.3), real_t(0.5));
		REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
		scene.scope.step();
		CHECK(is_near(scene.get_angular_velocity_b(), real_t(0.0), real_t(1.0e-3)));

		scene.scope.server->pin_joint_set_param(scene.joint.rid, PS2DE::PIN_JOINT_LIMIT_UPPER, real_t(-0.1));
		scene.scope.step();
		CHECK(is_near(scene.get_angular_velocity_b(), -pin_limit_bias_velocity(real_t(0.1)), real_t(0.01)));
	}

	SUBCASE("The joint's max bias limits the bias velocity") {
		PinLimitScene scene(b_right, real_t(-0.3), real_t(-0.1));
		REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
		scene.scope.server->joint_set_param(scene.joint.rid, PS2DE::JOINT_PARAM_MAX_BIAS, real_t(0.5));
		CHECK(-pin_limit_bias_velocity(real_t(0.1), real_t(0.5)) == doctest::Approx(-0.5));

		scene.scope.step();
		CHECK(is_near(scene.get_angular_velocity_b(), real_t(-0.5), real_t(0.01)));
	}

	SUBCASE("The joint's max force caps the torque") {
		// Max force 300 on inertia 50: at most 6 rad/s^2, 0.1 rad/s per step, until B reaches the bias velocity.
		// Upstream keeps one impulse over the joint's life, so its cap would stop B at 0.1 rad/s for good.
		PinLimitScene scene(b_right, real_t(-0.3), real_t(-0.1));
		REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
		scene.scope.server->joint_set_param(scene.joint.rid, PS2DE::JOINT_PARAM_MAX_FORCE, real_t(300.0));
		const real_t bias_velocity = -pin_limit_bias_velocity(real_t(0.1));
		REQUIRE_OR_RETURN(bias_velocity < real_t(-0.5), "The limit's bias velocity is too small for this test.");

		scene.scope.step();
		CHECK(is_near(scene.get_angular_velocity_b(), real_t(-0.1), real_t(0.005)));

		scene.scope.step(4);
		CHECK(is_near(scene.get_angular_velocity_b(), real_t(-0.5), real_t(0.01)));

		scene.scope.step(30);
		CHECK(is_near(scene.get_angular_velocity_b(), bias_velocity, real_t(0.01)));
	}
}

// How far an anchor sliding at `p_speed` towards a groove end `p_distance` away travels in `p_steps` steps under
// GodotGrooveJoint2D (godot_joints_2d.cpp:385-439 for setup and :453-471 for solve, before 858acc2f0 removed it). The
// groove limits the anchor only from the step after the one that takes it past the end, so it overshoots by up to one
// step's travel. The next step's bias velocity, bias * overshoot / dt, sends it back, and the anchor keeps that speed:
// at an end the groove's impulse can push the anchor back but not pull it, and inside the groove nothing acts along it.
// Returns the furthest and the final distance travelled.
struct GrooveSlide {
	real_t furthest = real_t(0.0);
	real_t end = real_t(0.0);
};

inline GrooveSlide godot_groove_slide(real_t p_distance, real_t p_speed, real_t p_bias, int p_steps) {
	const double per_step = static_cast<double>(p_speed) * static_cast<double>(STEP);
	const int hit_step = static_cast<int>(Math::ceil(static_cast<double>(p_distance) / per_step));
	if (hit_step > p_steps) {
		const real_t travel = static_cast<real_t>(per_step * p_steps);
		return { travel, travel };
	}
	const double furthest = per_step * hit_step;
	const double overshoot = furthest - static_cast<double>(p_distance);
	return { static_cast<real_t>(furthest), static_cast<real_t>(furthest - static_cast<double>(p_bias) * overshoot * (p_steps - hit_step)) };
}

TEST_CASE("[Modules][JoltPhysics2D] T-J3 A groove keeps B's anchor on the segment, lets it overshoot an end by a step and slide back, and lets B rotate") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	const real_t bias = scope.server->space_get_param(scope.space, PS2DE::SPACE_PARAM_CONSTRAINT_DEFAULT_BIAS);
	REQUIRE_OR_RETURN(bias > real_t(0.0), "The space has no default constraint bias.");

	const RID body_a = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(0, 0)));

	// The starts are chosen so that no step ends exactly on a groove end, where rounding would decide whether the anchor
	// stops there or overshoots.
	SUBCASE("Horizontal groove") {
		const Vector2 start(52, 0);
		const RID body_b = add_rigid(scope, Transform2D(real_t(0.0), start), real_t(1.0), real_t(1.0));

		JointScope joint(scope.server);
		scope.server->joint_make_groove(joint.rid, Vector2(0, 0), Vector2(200, 0), start, body_a, body_b);

		SUBCASE("Sliding forward is limited at the far end, as in GodotGrooveJoint2D, while B spins freely") {
			set_velocity(scope, body_b, Vector2(300, 0), real_t(2.0));

			real_t max_x = real_t(0.0);
			real_t max_abs_y = real_t(0.0);
			for (int i = 0; i < 60; i++) {
				scope.step();
				const Vector2 position = scope.get_transform(body_b).get_origin();
				max_x = MAX(max_x, position.x);
				max_abs_y = MAX(max_abs_y, Math::abs(position.y));
			}

			// 148 px at 5 px per step: B reaches 202 in step 30, is sent back at bias * 2 px per step and keeps that speed.
			const GrooveSlide slide = godot_groove_slide(real_t(148.0), real_t(300.0), bias, 60);
			CHECK(is_near(max_x, start.x + slide.furthest, real_t(0.05)));
			CHECK(is_near(scope.get_transform(body_b).get_origin().x, start.x + slide.end, real_t(0.05)));
			CHECK(max_abs_y < real_t(0.5));
			CHECK(is_near(scope.get_transform(body_b).get_rotation(), real_t(2.0), real_t(0.05)));
		}

		SUBCASE("Sliding back is limited at the start, as in GodotGrooveJoint2D") {
			set_velocity(scope, body_b, Vector2(-300, 0), real_t(0.0));
			scope.step(60);

			const GrooveSlide slide = godot_groove_slide(start.x, real_t(300.0), bias, 60);
			CHECK(is_near(scope.get_transform(body_b).get_origin(), Vector2(start.x - slide.end, 0), real_t(0.05)));
		}

		SUBCASE("A push across the groove does not move the anchor off it") {
			set_velocity(scope, body_b, Vector2(0, 300), real_t(0.0));
			scope.step(30);

			CHECK(is_near(scope.get_transform(body_b).get_origin(), start, real_t(0.5)));
		}
	}

	SUBCASE("Diagonal groove") {
		const Vector2 start(24, 24);
		const RID body_b = add_rigid(scope, Transform2D(real_t(0.0), start), real_t(1.0), real_t(1.0));

		JointScope joint(scope.server);
		scope.server->joint_make_groove(joint.rid, Vector2(0, 0), Vector2(100, 100), start, body_a, body_b);

		// The groove takes away the velocity across it in the first step, leaving 300 * cos(45°) along it.
		set_velocity(scope, body_b, Vector2(300, 0), real_t(0.0));

		real_t max_off_line = real_t(0.0);
		for (int i = 0; i < 60; i++) {
			scope.step();
			const Vector2 position = scope.get_transform(body_b).get_origin();
			max_off_line = MAX(max_off_line, Math::abs(position.x - position.y) * static_cast<real_t>(Math::SQRT12));
		}

		const real_t sqrt12 = static_cast<real_t>(Math::SQRT12);
		const GrooveSlide slide = godot_groove_slide(real_t(76.0) / sqrt12, real_t(300.0) * sqrt12, bias, 60);
		CHECK(max_off_line < real_t(0.5));
		CHECK(is_near(scope.get_transform(body_b).get_origin(), start + Vector2(sqrt12, sqrt12) * slide.end, real_t(0.1)));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-J4 A damped spring oscillates with the analytic period and decays with damping") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const double mass = 1.0;
	const double stiffness = 20.0;
	const double rest_length = 80.0;

	const RID body_a = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(0, 0)));

	// Runs a spring whose B starts 20 px beyond the rest length; returns the largest displacement in the last second.
	auto run = [&](double p_damping, CrossingRecorder &r_recorder) {
		const RID body_b = add_rigid(scope, Transform2D(real_t(0.0), Vector2(0, 100)), static_cast<real_t>(mass), real_t(1.0));

		JointScope joint(scope.server);
		scope.server->joint_make_damped_spring(joint.rid, Vector2(0, 0), Vector2(0, 100), body_a, body_b);

		// The rest length starts as the distance between the anchors, as in Godot.
		CHECK(scope.server->damped_spring_joint_get_param(joint.rid, PS2DE::DAMPED_SPRING_REST_LENGTH) == doctest::Approx(100.0));

		scope.server->damped_spring_joint_set_param(joint.rid, PS2DE::DAMPED_SPRING_STIFFNESS, static_cast<real_t>(stiffness));
		scope.server->damped_spring_joint_set_param(joint.rid, PS2DE::DAMPED_SPRING_DAMPING, static_cast<real_t>(p_damping));
		scope.server->damped_spring_joint_set_param(joint.rid, PS2DE::DAMPED_SPRING_REST_LENGTH, static_cast<real_t>(rest_length));

		CHECK(scope.server->damped_spring_joint_get_param(joint.rid, PS2DE::DAMPED_SPRING_STIFFNESS) == doctest::Approx(stiffness));
		CHECK(scope.server->damped_spring_joint_get_param(joint.rid, PS2DE::DAMPED_SPRING_DAMPING) == doctest::Approx(p_damping));
		CHECK(scope.server->damped_spring_joint_get_param(joint.rid, PS2DE::DAMPED_SPRING_REST_LENGTH) == doctest::Approx(rest_length));

		const int steps = 60 * 4;
		double late_amplitude = 0.0;
		for (int i = 1; i <= steps; i++) {
			scope.step();
			const double y = scope.get_transform(body_b).get_origin().y;
			r_recorder.sample(static_cast<double>(i) * static_cast<double>(STEP), y);

			if (i > steps - 60) {
				late_amplitude = MAX(late_amplitude, Math::abs(y - rest_length));
			}
		}

		return late_amplitude;
	};

	CrossingRecorder undamped(rest_length);
	const double undamped_amplitude = run(0.0, undamped);

	CrossingRecorder damped(rest_length);
	const double damped_amplitude = run(2.0, damped);

	REQUIRE_OR_RETURN(undamped.times.size() >= 5, "The undamped spring crossed its rest length too few times.");
	const double expected_period = Math::TAU * Math::sqrt(mass / stiffness);
	CHECK(Math::abs(undamped.get_period() / expected_period - 1.0) < 0.03);

	// Damping c = 2 decays the amplitude as exp(-c / (2 m) * t): to about 2% after 4 s. The undamped spring only loses
	// what the solver's integration takes.
	CHECK(undamped_amplitude > 1.0);
	CHECK(damped_amplitude < 0.5 * undamped_amplitude);
}

TEST_CASE("[Modules][JoltPhysics2D] T-J5 Only joint_disable_collisions_between_bodies adds or removes a joint's exceptions, as in Godot") {
	// GodotPhysicsServer2D (godot_physics_server_2d.cpp before 858acc2f0): joint_make_* only copies the joint's flag
	// (godot_joints_2d.cpp:58-64), ~GodotJoint2D only removes the constraint (godot_joints_2d.h:65-71), and
	// joint_disable_collisions_between_bodies (:1080-1097) calls body_add or body_remove_collision_exception on both
	// bodies of a two-body joint, every time. A body's exceptions are one set (godot_body_2d.h:100, 199-200), with no
	// memory of who added them. Godot's Joint2D node calls joint_disable_collisions_between_bodies itself.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID body_a = add_rigid(scope, Transform2D(real_t(0.0), Vector2(0, 0)), real_t(1.0), real_t(1.0));
	const RID body_b = add_rigid(scope, Transform2D(real_t(0.0), Vector2(30, 0)), real_t(1.0), real_t(1.0));
	PhysicsServer2D *server = scope.server;

	SUBCASE("Making, re-making and freeing a joint leave the exceptions; the call adds and removes them both ways") {
		JointScope joint(server);
		server->joint_make_pin(joint.rid, Vector2(15, 0), body_a, body_b);

		// The flag defaults to true, but on its own it adds nothing.
		CHECK(server->joint_is_disabled_collisions_between_bodies(joint.rid));
		CHECK(count_exceptions(server, body_a, body_b) == 0);
		CHECK(count_exceptions(server, body_b, body_a) == 0);

		server->joint_disable_collisions_between_bodies(joint.rid, true);
		CHECK(count_exceptions(server, body_a, body_b) == 1);
		CHECK(count_exceptions(server, body_b, body_a) == 1);

		server->joint_disable_collisions_between_bodies(joint.rid, false);
		CHECK_FALSE(server->joint_is_disabled_collisions_between_bodies(joint.rid));
		CHECK(count_exceptions(server, body_a, body_b) == 0);
		CHECK(count_exceptions(server, body_b, body_a) == 0);

		server->joint_disable_collisions_between_bodies(joint.rid, true);

		// Re-making the joint as another type keeps the flag and leaves the exceptions as they are.
		server->joint_make_damped_spring(joint.rid, Vector2(0, 0), Vector2(30, 0), body_a, body_b);
		CHECK(server->joint_is_disabled_collisions_between_bodies(joint.rid));
		CHECK(count_exceptions(server, body_a, body_b) == 1);
		CHECK(count_exceptions(server, body_b, body_a) == 1);

		// Freeing the joint leaves them too.
		joint.release();
		CHECK(count_exceptions(server, body_a, body_b) == 1);
		CHECK(count_exceptions(server, body_b, body_a) == 1);
	}

	SUBCASE("A setting made before the joint has bodies is kept as the flag and adds nothing") {
		JointScope joint(server);
		server->joint_disable_collisions_between_bodies(joint.rid, false);
		server->joint_make_pin(joint.rid, Vector2(15, 0), body_a, body_b);

		CHECK_FALSE(server->joint_is_disabled_collisions_between_bodies(joint.rid));
		CHECK(count_exceptions(server, body_a, body_b) == 0);
		CHECK(count_exceptions(server, body_b, body_a) == 0);
	}

	SUBCASE("An exception the user added is the same exception: the joint's call can remove it") {
		server->body_add_collision_exception(body_a, body_b);

		JointScope joint(server);
		server->joint_make_pin(joint.rid, Vector2(15, 0), body_a, body_b);
		CHECK(count_exceptions(server, body_a, body_b) == 1);
		CHECK(count_exceptions(server, body_b, body_a) == 0);

		joint.release();
		CHECK(count_exceptions(server, body_a, body_b) == 1);

		JointScope other(server);
		server->joint_make_pin(other.rid, Vector2(15, 0), body_a, body_b);
		server->joint_disable_collisions_between_bodies(other.rid, false);
		CHECK(count_exceptions(server, body_a, body_b) == 0);
		CHECK(count_exceptions(server, body_b, body_a) == 0);
	}

	SUBCASE("Two joints between the same bodies share one exception each way") {
		JointScope first(server);
		JointScope second(server);
		server->joint_make_pin(first.rid, Vector2(15, 0), body_a, body_b);
		server->joint_make_damped_spring(second.rid, Vector2(0, 0), Vector2(30, 0), body_a, body_b);
		server->joint_disable_collisions_between_bodies(first.rid, true);
		server->joint_disable_collisions_between_bodies(second.rid, true);
		CHECK(count_exceptions(server, body_a, body_b) == 1);
		CHECK(count_exceptions(server, body_b, body_a) == 1);

		// Either joint's call removes it for both.
		server->joint_disable_collisions_between_bodies(first.rid, false);
		CHECK(count_exceptions(server, body_a, body_b) == 0);
		CHECK(count_exceptions(server, body_b, body_a) == 0);
	}

	SUBCASE("Freeing one body removes the other's exception and leaves an inactive joint") {
		JointScope joint(server);
		server->joint_make_pin(joint.rid, Vector2(15, 0), body_a, body_b);
		server->joint_disable_collisions_between_bodies(joint.rid, true);

		server->free_rid(body_b);
		scope.bodies.erase(body_b);

		// Upstream leaves the freed RID in body_a's exceptions; EGP removes it, an upstream defect fixed (see "Physics 2D:
		// freeing a body removes it from other bodies' collision exceptions" in modules/mono/COMPAT_OVERLOADS.md).
		CHECK(count_exceptions(server, body_a, body_b) == 0);
		CHECK(server->joint_get_type(joint.rid) == PS2DE::JOINT_TYPE_PIN);

		// The joint still answers and can be changed, stepped past and freed without its body.
		server->pin_joint_set_flag(joint.rid, PS2DE::PIN_JOINT_FLAG_ANGULAR_LIMIT_ENABLED, true);
		server->joint_disable_collisions_between_bodies(joint.rid, false);
		scope.step();
		joint.release();
		CHECK(count_exceptions(server, body_a, body_b) == 0);
	}

	SUBCASE("A joint to the world adds no exception") {
		// GodotPinJoint2D has one body when B is null (godot_joints_2d.cpp:317-318), and the call acts only on two.
		JointScope joint(server);
		server->joint_make_pin(joint.rid, Vector2(0, -50), body_a, RID());
		server->joint_disable_collisions_between_bodies(joint.rid, true);

		List<RID> exceptions;
		server->body_get_collision_exceptions(body_a, &exceptions);
		CHECK(exceptions.is_empty());
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-J5a A new joint leaves its bodies colliding until collisions are disabled") {
	// As in GodotPhysicsServer2D: joint_make_damped_spring (godot_physics_server_2d.cpp:1143 before 858acc2f0 removed it)
	// adds no collision exception; only joint_disable_collisions_between_bodies (:1080) adds or removes them. Godot's
	// Joint2D node is what calls it.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	const RID circle = scope.circle(real_t(20.0));

	const RID body_a = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(0, 0)), circle);
	const RID body_b = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(10, 0)), circle);
	scope.server->body_set_state(body_a, PS2DE::BODY_STATE_CAN_SLEEP, false);
	scope.server->body_set_state(body_b, PS2DE::BODY_STATE_CAN_SLEEP, false);

	JointScope joint(scope.server);
	scope.server->joint_make_damped_spring(joint.rid, Vector2(0, 0), Vector2(10, 0), body_a, body_b);
	scope.server->damped_spring_joint_set_param(joint.rid, PS2DE::DAMPED_SPRING_STIFFNESS, real_t(0.0));
	scope.server->damped_spring_joint_set_param(joint.rid, PS2DE::DAMPED_SPRING_DAMPING, real_t(0.0));

	scope.step(60);
	const real_t distance = scope.get_transform(body_a).get_origin().distance_to(scope.get_transform(body_b).get_origin());
	CAPTURE(distance);
	CHECK(distance > real_t(35.0));
}

TEST_CASE("[Modules][JoltPhysics2D] T-J5b Bodies joined with collisions disabled pass through each other") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	const RID circle = scope.circle(real_t(20.0));

	// Two overlapping circles joined by a spring with no stiffness, so the joint itself exerts no force.
	const RID body_a = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(0, 0)), circle);
	const RID body_b = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(10, 0)), circle);

	// The bodies stay still for the first 30 steps, which is Godot's default time before sleep. As in
	// GodotBody2D::sleep_test (godot_body_2d.cpp:703-719 before 858acc2f0), the still time is not reset when a body
	// wakes, so a body that could sleep would be pushed for one step after collisions return and then sleep again. This
	// test is about the collisions, so the bodies stay awake.
	scope.server->body_set_state(body_a, PS2DE::BODY_STATE_CAN_SLEEP, false);
	scope.server->body_set_state(body_b, PS2DE::BODY_STATE_CAN_SLEEP, false);

	JointScope joint(scope.server);
	scope.server->joint_make_damped_spring(joint.rid, Vector2(0, 0), Vector2(10, 0), body_a, body_b);
	scope.server->damped_spring_joint_set_param(joint.rid, PS2DE::DAMPED_SPRING_STIFFNESS, real_t(0.0));
	scope.server->damped_spring_joint_set_param(joint.rid, PS2DE::DAMPED_SPRING_DAMPING, real_t(0.0));
	// Collisions are disabled explicitly, as Godot's Joint2D node does: the server adds the two collision exceptions.
	scope.server->joint_disable_collisions_between_bodies(joint.rid, true);

	auto distance = [&]() {
		return scope.get_transform(body_a).get_origin().distance_to(scope.get_transform(body_b).get_origin());
	};

	scope.step(30);
	CHECK(distance() == doctest::Approx(10.0).epsilon(0.01));

	SUBCASE("Enabling collisions pushes them apart") {
		scope.server->joint_disable_collisions_between_bodies(joint.rid, false);
		scope.step(60);
		CHECK(distance() > real_t(35.0));
	}

	SUBCASE("Freeing the joint leaves the collision exceptions, as in Godot") {
		// ~GodotJoint2D (godot_joints_2d.h:65 before 858acc2f0) only removes the constraint from its bodies; the exceptions
		// joint_disable_collisions_between_bodies added stay until body_remove_collision_exception. Godot's Joint2D node
		// removes them itself when it frees its joint.
		joint.release();
		scope.step(60);
		CHECK(distance() == doctest::Approx(10.0).epsilon(0.01));

		scope.server->body_remove_collision_exception(body_a, body_b);
		scope.server->body_remove_collision_exception(body_b, body_a);
		scope.step(60);
		CHECK(distance() > real_t(35.0));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-J6 The pin motor drives B's angular velocity relative to A to its target") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID body_a = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(0, 0)));

	SUBCASE("It reaches the target in a step, and follows a live change") {
		// Upstream scales the motor's torque impulse by the inverse inertia twice, so at this inertia it would close
		// a thousandth of the gap per iteration; Chipmunk's motor, and EGP, scale it once.
		const RID body_b = add_rigid(scope, Transform2D(real_t(0.0), Vector2(0, 0)), real_t(1.0), real_t(1000.0));

		JointScope joint(scope.server);
		scope.server->joint_make_pin(joint.rid, Vector2(0, 0), body_a, body_b);
		scope.server->pin_joint_set_param(joint.rid, PS2DE::PIN_JOINT_MOTOR_TARGET_VELOCITY, real_t(4.0));
		scope.server->pin_joint_set_flag(joint.rid, PS2DE::PIN_JOINT_FLAG_MOTOR_ENABLED, true);

		CHECK(scope.server->pin_joint_get_flag(joint.rid, PS2DE::PIN_JOINT_FLAG_MOTOR_ENABLED));
		CHECK(scope.server->pin_joint_get_param(joint.rid, PS2DE::PIN_JOINT_MOTOR_TARGET_VELOCITY) == doctest::Approx(4.0));

		scope.step();
		CHECK(is_near(scope.get_angular_velocity(body_b), real_t(4.0), real_t(0.01)));

		// A live change of the target, the other way round.
		scope.server->pin_joint_set_param(joint.rid, PS2DE::PIN_JOINT_MOTOR_TARGET_VELOCITY, real_t(-2.0));
		scope.step();
		CHECK(is_near(scope.get_angular_velocity(body_b), real_t(-2.0), real_t(0.01)));

		// Without the motor nothing drives B any more and nothing slows it (no damping).
		scope.server->pin_joint_set_flag(joint.rid, PS2DE::PIN_JOINT_FLAG_MOTOR_ENABLED, false);
		scope.step(30);
		CHECK(is_near(scope.get_angular_velocity(body_b), real_t(-2.0), real_t(0.01)));
	}

	SUBCASE("The joint's max force caps the motor's torque") {
		// Max force 6000 on inertia 1000: at most 6 rad/s^2, so B is at 3 rad/s after half a second and reaches the
		// target of 4 after two thirds. Upstream keeps one impulse over the joint's life, so it would stop at 0.1 rad/s.
		const RID body_b = add_rigid(scope, Transform2D(real_t(0.0), Vector2(0, 0)), real_t(1.0), real_t(1000.0));

		JointScope joint(scope.server);
		scope.server->joint_make_pin(joint.rid, Vector2(0, 0), body_a, body_b);
		scope.server->joint_set_param(joint.rid, PS2DE::JOINT_PARAM_MAX_FORCE, real_t(6000.0));
		scope.server->pin_joint_set_param(joint.rid, PS2DE::PIN_JOINT_MOTOR_TARGET_VELOCITY, real_t(4.0));
		scope.server->pin_joint_set_flag(joint.rid, PS2DE::PIN_JOINT_FLAG_MOTOR_ENABLED, true);

		scope.step(30);
		CHECK(is_near(scope.get_angular_velocity(body_b), real_t(3.0), real_t(0.02)));

		scope.step(15);
		CHECK(is_near(scope.get_angular_velocity(body_b), real_t(4.0), real_t(0.02)));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-J6b As in GodotPinJoint2D, a pin to the world has no motor") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID body = add_rigid(scope, Transform2D(real_t(0.0), Vector2(0, 0)), real_t(1.0), real_t(100.0));

	JointScope joint(scope.server);
	scope.server->joint_make_pin(joint.rid, Vector2(0, 0), body, RID());
	scope.server->pin_joint_set_param(joint.rid, PS2DE::PIN_JOINT_MOTOR_TARGET_VELOCITY, real_t(4.0));
	scope.server->pin_joint_set_flag(joint.rid, PS2DE::PIN_JOINT_FLAG_MOTOR_ENABLED, true);

	scope.step(30);
	CHECK(scope.get_angular_velocity(body) == doctest::Approx(0.0));
}

TEST_CASE("[Modules][JoltPhysics2D] T-J7 Pin softness lets the anchor give under load, as in GodotPinJoint2D") {
	// A body (mass 1) pinned to the world at its origin hangs under gravity. GodotPinJoint2D's impulse is
	// M (bias - relative velocity - softness P), with P the impulse so far, which at rest is the weight's impulse per
	// step, m g dt. At rest the bracket is zero, so the bias velocity bias / dt times the sag equals softness m g dt:
	// the sag is softness m g dt^2 / bias. A hard pin (softness 0) does not sag.
	// Returns false, the failure reported, when the server is missing.
	const auto settle = [](real_t p_softness, Vector2 &r_origin) {
		ServerScope scope;
		REQUIRE_OR_RETURN_VALUE(scope.server != nullptr, "The Jolt Physics 2D server is not registered.", false);
		scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));
		const RID body = add_rigid(scope, Transform2D(), real_t(1.0), real_t(1.0));

		JointScope joint(scope.server);
		scope.server->joint_make_pin(joint.rid, Vector2(), body, RID());
		scope.server->pin_joint_set_param(joint.rid, PS2DE::PIN_JOINT_SOFTNESS, p_softness);
		CHECK(scope.server->pin_joint_get_param(joint.rid, PS2DE::PIN_JOINT_SOFTNESS) == doctest::Approx(p_softness));

		scope.step(240);
		r_origin = scope.get_transform(body).get_origin();
		return true;
	};

	ServerScope defaults;
	REQUIRE_OR_RETURN(defaults.server != nullptr, "The Jolt Physics 2D server is not registered.");
	const real_t bias = defaults.server->space_get_param(defaults.space, PS2DE::SPACE_PARAM_CONSTRAINT_DEFAULT_BIAS);
	REQUIRE_OR_RETURN(bias > real_t(0.0), "The space has no default constraint bias.");

	Vector2 hard;
	Vector2 soft;
	REQUIRE_OR_RETURN(settle(real_t(0.0), hard), "The hard pin did not settle.");
	REQUIRE_OR_RETURN(settle(real_t(2.0), soft), "The soft pin did not settle.");
	const real_t expected_sag = real_t(2.0) * real_t(980.0) * STEP * STEP / bias;

	CHECK(is_near(hard, Vector2(), real_t(0.1)));
	CHECK(is_near(soft.y, expected_sag, real_t(0.1) * expected_sag));
	CHECK(is_near(soft.x, real_t(0.0), real_t(0.1)));
}

TEST_CASE("[Modules][JoltPhysics2D] T-J8 Joint bias, max bias and max force act as in GodotJoint2D") {
	// A body (mass 1, inertia 1) held at its origin, then moved 10 px off. Godot's bias velocity is -bias / dt times
	// the error, and with the anchor at the centre of mass one solver iteration reaches it exactly, so one step removes
	// the bias's share of the error: 10 (1 - bias) remain. A bias of 0 takes the space's default constraint bias.
	ServerScope defaults;
	REQUIRE_OR_RETURN(defaults.server != nullptr, "The Jolt Physics 2D server is not registered.");
	const real_t default_bias = defaults.server->space_get_param(defaults.space, PS2DE::SPACE_PARAM_CONSTRAINT_DEFAULT_BIAS);
	const real_t biases[] = { real_t(0.0), real_t(0.5), real_t(0.9) };

	SUBCASE("Pin") {
		for (const real_t bias : biases) {
			ServerScope scope;
			REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
			const RID body = add_rigid(scope, Transform2D(), real_t(1.0), real_t(1.0));

			JointScope joint(scope.server);
			scope.server->joint_make_pin(joint.rid, Vector2(), body, RID());
			scope.server->joint_set_param(joint.rid, PS2DE::JOINT_PARAM_BIAS, bias);
			CHECK(scope.server->joint_get_param(joint.rid, PS2DE::JOINT_PARAM_BIAS) == doctest::Approx(bias));

			scope.server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, Transform2D(real_t(0.0), Vector2(10, 0)));
			scope.step();

			const real_t share = bias == real_t(0.0) ? default_bias : bias;
			CHECK(is_near(scope.get_transform(body).get_origin(), Vector2(real_t(10.0) * (real_t(1.0) - share), real_t(0.0)), real_t(0.01)));
		}
	}

	// A static body A with a groove along the X axis from -100 to 100, and body B anchored at its origin, moved 10 px
	// across the groove.
	struct GrooveScene {
		ServerScope scope;
		RID body_a;
		RID body_b;
		JointScope joint;

		GrooveScene() :
				joint(scope.server) {
			if (scope.server == nullptr) {
				return; // The test checks scope.server.
			}
			body_a = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D());
			body_b = add_rigid(scope, Transform2D(), real_t(1.0), real_t(1.0));
			scope.server->joint_make_groove(joint.rid, Vector2(-100, 0), Vector2(100, 0), Vector2(), body_a, body_b);
		}

		real_t step_across() {
			scope.server->body_set_state(body_b, PS2DE::BODY_STATE_TRANSFORM, Transform2D(real_t(0.0), Vector2(0, 10)));
			scope.step();
			return scope.get_transform(body_b).get_origin().y;
		}
	};

	SUBCASE("Groove") {
		for (const real_t bias : biases) {
			GrooveScene scene;
			REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
			scene.scope.server->joint_set_param(scene.joint.rid, PS2DE::JOINT_PARAM_BIAS, bias);

			const real_t share = bias == real_t(0.0) ? default_bias : bias;
			CHECK(is_near(scene.step_across(), real_t(10.0) * (real_t(1.0) - share), real_t(0.01)));
		}
	}

	SUBCASE("Groove max bias limits the bias velocity") {
		// Bias 0.5 asks for 300 px/s; a max bias of 60 px/s moves B 1 px in the step.
		GrooveScene scene;
		REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
		scene.scope.server->joint_set_param(scene.joint.rid, PS2DE::JOINT_PARAM_BIAS, real_t(0.5));
		scene.scope.server->joint_set_param(scene.joint.rid, PS2DE::JOINT_PARAM_MAX_BIAS, real_t(60.0));
		CHECK(scene.scope.server->joint_get_param(scene.joint.rid, PS2DE::JOINT_PARAM_MAX_BIAS) == doctest::Approx(60.0));

		CHECK(is_near(scene.step_across(), real_t(9.0), real_t(0.01)));
	}

	SUBCASE("Groove max force limits the impulse") {
		// Max force 60 at 60 steps per second: an impulse of at most 1, so B (mass 1) moves at 1 px/s.
		GrooveScene scene;
		REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
		scene.scope.server->joint_set_param(scene.joint.rid, PS2DE::JOINT_PARAM_BIAS, real_t(0.5));
		scene.scope.server->joint_set_param(scene.joint.rid, PS2DE::JOINT_PARAM_MAX_FORCE, real_t(60.0));
		CHECK(scene.scope.server->joint_get_param(scene.joint.rid, PS2DE::JOINT_PARAM_MAX_FORCE) == doctest::Approx(60.0));

		CHECK(is_near(scene.step_across(), real_t(10.0) - STEP, real_t(0.01)));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-J9 A damped spring follows GodotDampedSpringJoint2D's per-step numbers") {
	// A static body A at the origin and body B (mass 1, inertia 1) at (100, 0), with the spring between their origins.
	// With B's anchor at its centre of mass, Godot's step is: the spring impulse stiffness (rest - distance) dt, then
	// the damping in each solver iteration, then the position moves by v dt. That is computed here alongside, step by
	// step.
	// The damping (GodotDampedSpringJoint2D::solve, godot_joints_2d.cpp at 858acc2f0^) sets target_vrn = vrn + v_damp:
	// an iteration that damps leaves exp(-damping dt k) of the speed along the spring (k = 1 / m) and sets target_vrn to
	// the new speed; the next one then sees vrn = 0, damps nothing and sets target_vrn back to 0, so the one after damps
	// again. The speed is damped in every odd iteration, ceil(iterations / 2) times a step.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	const RID body_a = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D());
	const RID body_b = add_rigid(scope, Transform2D(real_t(0.0), Vector2(100, 0)), real_t(1.0), real_t(1.0));

	const real_t rest_length = real_t(50.0);
	const real_t stiffness = real_t(20.0);
	const real_t damping = real_t(1.5);
	const int iterations = static_cast<int>(scope.server->space_get_param(scope.space, PS2DE::SPACE_PARAM_SOLVER_ITERATIONS));
	REQUIRE_OR_RETURN(iterations > 0, "The space has no solver iterations.");
	const int damped_iterations = (iterations + 1) / 2;

	JointScope joint(scope.server);
	scope.server->joint_make_damped_spring(joint.rid, Vector2(), Vector2(100, 0), body_a, body_b);
	scope.server->damped_spring_joint_set_param(joint.rid, PS2DE::DAMPED_SPRING_REST_LENGTH, rest_length);
	scope.server->damped_spring_joint_set_param(joint.rid, PS2DE::DAMPED_SPRING_STIFFNESS, stiffness);
	scope.server->damped_spring_joint_set_param(joint.rid, PS2DE::DAMPED_SPRING_DAMPING, damping);

	real_t x = real_t(100.0);
	real_t v = real_t(0.0);
	for (int i = 0; i < 30; i++) {
		v += (rest_length - x) * stiffness * STEP;
		for (int j = 0; j < damped_iterations; j++) {
			v *= Math::exp(-damping * STEP);
		}
		x += v * STEP;

		scope.step();
		const Vector2 position = scope.get_transform(body_b).get_origin();
		const Vector2 velocity = scope.get_linear_velocity(body_b);
		CAPTURE(i);
		CAPTURE(position);
		CAPTURE(velocity);
		CAPTURE(x);
		CAPTURE(v);
		CHECK(is_near(velocity, Vector2(v, real_t(0.0)), real_t(1.0e-3) * MAX(real_t(1.0), Math::abs(v))));
		CHECK(is_near(position, Vector2(x, real_t(0.0)), real_t(1.0e-3) * MAX(real_t(1.0), Math::abs(x))));
	}
}

// The joint kinds T-J10 and T-J11 run.
enum AnchorJointKind {
	ANCHOR_JOINT_PIN,
	ANCHOR_JOINT_GROOVE,
	ANCHOR_JOINT_SPRING,
};

// Their names, in the enum's order, for failure reports.
inline const char *const ANCHOR_JOINT_NAMES[] = { "pin", "groove", "damped spring" };

// T-J10 for one mode of body A, one joint kind and one change of A's transform (0: unchanged; 1: scale change; 2: skew
// change). Returns false only when no server exists, so the caller stops; a failed check of one combination returns
// true.
inline bool check_anchors_follow(PS2DE::BodyMode p_mode, AnchorJointKind p_kind, int p_change) {
	ServerScope scope;
	REQUIRE_OR_RETURN_VALUE(scope.server != nullptr, "The Jolt Physics 2D server is not registered.", false);
	scope.set_default_area(Vector2(0, 1), real_t(0.0), real_t(0.0), real_t(0.0));

	const PS2DE::BodyMode mode = p_mode;
	const AnchorJointKind kind = p_kind;
	const int change = p_change;

	const Vector2 origin_a(100, 100);
	const Transform2D scaled(real_t(0.0), Size2(2, 1), real_t(0.0), origin_a);
	const Transform2D skewed(Vector2(2, 0), Vector2(1, 1), origin_a);

	const Transform2D start = change == 2 ? skewed : scaled;
	const Vector2 anchor = change == 2 ? Vector2(120, 110) : Vector2(120, 100);
	const Vector2 groove_from = change == 2 ? Vector2(120, 90) : Vector2(120, 80);
	const Vector2 groove_to = change == 2 ? Vector2(120, 130) : Vector2(120, 120);

	const RID body_a = scope.add_body(mode, start, scope.rectangle(Vector2(5, 5)));
	scope.server->body_set_collision_layer(body_a, 0);
	scope.server->body_set_collision_mask(body_a, 0);
	const RID body_b = add_rigid(scope, Transform2D(real_t(0.0), anchor), real_t(1.0), real_t(50.0));

	JointScope joint(scope.server);
	switch (kind) {
		case ANCHOR_JOINT_PIN: {
			scope.server->joint_make_pin(joint.rid, anchor, body_a, body_b);
		} break;
		case ANCHOR_JOINT_GROOVE: {
			scope.server->joint_make_groove(joint.rid, groove_from, groove_to, anchor, body_a, body_b);
		} break;
		case ANCHOR_JOINT_SPRING: {
			// Rest length 0: B's origin settles on A's anchor.
			scope.server->joint_make_damped_spring(joint.rid, anchor, anchor, body_a, body_b);
			scope.server->damped_spring_joint_set_param(joint.rid, PS2DE::DAMPED_SPRING_STIFFNESS, real_t(100.0));
		} break;
	}

	if (change == 1) {
		scope.server->body_set_state(body_a, PS2DE::BODY_STATE_TRANSFORM, Transform2D(real_t(0.0), Size2(3, 1), real_t(0.0), origin_a));
	} else if (change == 2) {
		scope.server->body_set_state(body_a, PS2DE::BODY_STATE_TRANSFORM, Transform2D(Vector2(2, 0), Vector2(0, 1), origin_a));
	}
	scope.step(300);

	const Vector2 b = scope.get_transform(body_b).get_origin();
	if (change == 0) {
		CHECK(is_near(b, anchor, real_t(0.5)));
	} else if (change == 1) {
		if (kind == ANCHOR_JOINT_GROOVE) {
			CHECK(Math::abs(b.x - real_t(130.0)) < real_t(0.5));
			CHECK(Math::abs(b.y - real_t(100.0)) < real_t(0.5));
		} else {
			CHECK(is_near(b, Vector2(130, 100), real_t(0.5)));
		}
	} else {
		if (kind == ANCHOR_JOINT_GROOVE) {
			// The distance from the groove's line through (110, 110) along (-1, 1).
			CHECK(Math::abs((b - Vector2(110, 110)).dot(Vector2(1, 1).normalized())) < real_t(0.5));
		} else {
			CHECK(is_near(b, Vector2(110, 110), real_t(0.5)));
		}
	}
	return true;
}

TEST_CASE("[Modules][JoltPhysics2D] T-J10 Joint anchors on a scaled or skewed static or kinematic body follow it, as in GodotJoint2D") {
	// GodotJoint2D keeps its anchors in the body's full local frame (get_inv_transform, scale and skew included) and
	// puts them back with the full transform each step, so they follow a later change of the body's scale or skew.
	// Body A (static or kinematic, at (100, 100)) holds the joint; B is a free rigid body whose own anchor is its origin.
	// - Scale (2, 1) to (3, 1): A's point (120, 100), (10, 0) in A's frame, goes to (130, 100). The groove runs along x =
	//   120 through it, so it goes to x = 130.
	// - x = (2, 0), y = (1, 1) to y = (0, 1): A's point (120, 110), (5, 10) in A's frame, goes to (110, 110). The groove
	//   (120, 90) to (120, 130) goes to (130, 90) to (90, 130), the line through (110, 110) along (-1, 1).
	// Every mode, kind and change runs, each in its own server: sibling SUBCASEs would run only one of them per pass.
	const PS2DE::BodyMode modes[] = { PS2DE::BODY_MODE_STATIC, PS2DE::BODY_MODE_KINEMATIC };
	const char *const mode_names[] = { "static", "kinematic" };
	const AnchorJointKind kinds[] = { ANCHOR_JOINT_PIN, ANCHOR_JOINT_GROOVE, ANCHOR_JOINT_SPRING };
	const char *const change_names[] = { "unchanged", "scale change", "skew change" };
	for (int m = 0; m < 2; m++) {
		for (int k = 0; k < 3; k++) {
			for (int change = 0; change < 3; change++) {
				const char *const mode_name = mode_names[m];
				const char *const kind_name = ANCHOR_JOINT_NAMES[k];
				const char *const change_name = change_names[change];
				CAPTURE(mode_name);
				CAPTURE(kind_name);
				CAPTURE(change_name);
				if (!check_anchors_follow(modes[m], kinds[k], change)) {
					return;
				}
			}
		}
	}
}

// The constraint's points relative to each centre of mass, in the order the settings hold them.
inline LocalVector<JPH::Vec3> get_constraint_points(const JPH::Constraint *p_constraint) {
	LocalVector<JPH::Vec3> points;
	REQUIRE_OR_RETURN_VALUE(p_constraint != nullptr, "The joint has no constraint.", LocalVector<JPH::Vec3>());
	const JPH::Ref<JPH::ConstraintSettings> settings = p_constraint->GetConstraintSettings();
	switch (p_constraint->GetSubType()) {
		case JPH::EConstraintSubType::User1: {
			const JoltPinConstraintSettings2D *pin = static_cast<const JoltPinConstraintSettings2D *>(settings.GetPtr());
			points.push_back(pin->point1);
			points.push_back(pin->point2);
		} break;
		case JPH::EConstraintSubType::User2: {
			const JoltGrooveConstraintSettings2D *groove = static_cast<const JoltGrooveConstraintSettings2D *>(settings.GetPtr());
			points.push_back(groove->groove1);
			points.push_back(groove->groove2);
			points.push_back(groove->anchor2);
		} break;
		case JPH::EConstraintSubType::User3: {
			const JoltDampedSpringConstraintSettings2D *spring = static_cast<const JoltDampedSpringConstraintSettings2D *>(settings.GetPtr());
			points.push_back(spring->point1);
			points.push_back(spring->point2);
		} break;
		default: {
			FAIL_CHECK("Not a Jolt 2D joint constraint.");
			return LocalVector<JPH::Vec3>();
		}
	}
	return points;
}

// T-J11 for one joint kind, after a shape change or after a restore. Returns false only when no server exists, so the
// caller stops; a failed check of one combination returns true.
inline bool check_refresh_anchors(AnchorJointKind p_kind, bool p_restore) {
	ServerScope scope;
	REQUIRE_OR_RETURN_VALUE(scope.server != nullptr, "The Jolt Physics 2D server is not registered.", false);
	scope.set_default_area(Vector2(0, 1), real_t(0.0), real_t(0.0), real_t(0.0));
	JoltPhysicsServer2D *jolt = JoltPhysicsServer2D::get_singleton();
	REQUIRE_OR_RETURN_VALUE(jolt != nullptr, "No Jolt Physics 2D server exists.", false);

	const Vector2 origin_a(100, 100);
	const RID body_a = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Size2(2, 1), real_t(0.0), origin_a), scope.rectangle(Vector2(5, 5)), Transform2D(real_t(0.0), Vector2(10, 5)));
	scope.server->body_set_collision_layer(body_a, 0);
	scope.server->body_set_collision_mask(body_a, 0);
	const RID body_b = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.3), Vector2(130, 110)), scope.circle(real_t(5.0)), Transform2D(real_t(0.0), Vector2(4, -2)));
	scope.server->body_set_collision_layer(body_b, 0);
	scope.server->body_set_collision_mask(body_b, 0);
	scope.server->body_set_state(body_b, PS2DE::BODY_STATE_CAN_SLEEP, false);

	JointScope joint(scope.server);
	switch (p_kind) {
		case ANCHOR_JOINT_PIN: {
			scope.server->joint_make_pin(joint.rid, Vector2(125, 105), body_a, body_b);
		} break;
		case ANCHOR_JOINT_GROOVE: {
			scope.server->joint_make_groove(joint.rid, Vector2(110, 100), Vector2(150, 120), Vector2(130, 110), body_a, body_b);
		} break;
		case ANCHOR_JOINT_SPRING: {
			scope.server->joint_make_damped_spring(joint.rid, Vector2(115, 95), Vector2(132, 108), body_a, body_b);
		} break;
	}

	const JoltBody2D *object_a = jolt->get_body(body_a);
	REQUIRE_OR_RETURN_VALUE(object_a != nullptr, "The body has no Jolt object.", true);
	REQUIRE_OR_RETURN_VALUE(object_a->get_joints().size() == 1, "The body does not have exactly one joint.", true);
	JoltJoint2D *jolt_joint = object_a->get_joints()[0];
	const JPH::Constraint *before = jolt_joint->get_jolt_ref();

	const Transform2D rescaled(real_t(0.0), Size2(3, real_t(1.5)), real_t(0.0), origin_a);
	if (!p_restore) {
		scope.server->body_set_state(body_a, PS2DE::BODY_STATE_TRANSFORM, rescaled);
		scope.server->body_set_shape_transform(body_b, 0, Transform2D(real_t(0.0), Vector2(-6, 3)));
		scope.step();
	} else {
		// Snapshot at the new scale, go back to the old one, then restore the snapshot.
		scope.server->body_set_state(body_a, PS2DE::BODY_STATE_TRANSFORM, rescaled);
		scope.step();
		const PackedByteArray snapshot = jolt->space_snapshot(scope.space);
		scope.server->body_set_state(body_a, PS2DE::BODY_STATE_TRANSFORM, Transform2D(real_t(0.0), Size2(2, 1), real_t(0.0), origin_a));
		scope.step();
		REQUIRE_OR_RETURN_VALUE(jolt->space_restore(scope.space, snapshot), "The snapshot was refused.", true);
		CHECK(scope.server->body_get_state(body_a, PS2DE::BODY_STATE_TRANSFORM).operator Transform2D().is_equal_approx(rescaled));
	}

	// The same constraint, its points moved.
	REQUIRE_OR_RETURN_VALUE(jolt_joint->get_jolt_ref() == before, "The joint's constraint was replaced.", true);
	const LocalVector<JPH::Vec3> refreshed = get_constraint_points(jolt_joint->get_jolt_ref());

	jolt_joint->rebuild();
	const LocalVector<JPH::Vec3> rebuilt = get_constraint_points(jolt_joint->get_jolt_ref());

	REQUIRE_OR_RETURN_VALUE(!refreshed.is_empty(), "The constraint has no points to compare.", true);
	REQUIRE_OR_RETURN_VALUE(refreshed.size() == rebuilt.size(), "The refreshed and rebuilt constraints have different point counts.", true);
	for (uint32_t i = 0; i < refreshed.size(); i++) {
		CHECK(refreshed[i] == rebuilt[i]);
	}
	return true;
}

TEST_CASE("[Modules][JoltPhysics2D] T-J11 refresh_anchors puts a constraint's points where a rebuild would") {
	// A shape change moves the constraint's points in place (refresh_anchors) and keeps the constraint. Here they are
	// checked against a constraint made again from the same anchors (rebuild): after a shape change (A's scale and B's
	// shape offset, so both centres of mass move), and after a rollback restore that rebuilds A's shape for its saved
	// scale. Both use the same expression on the same stored anchors and body state, so the points are bit-identical.
	// Every kind runs with both changes, each in its own server: sibling SUBCASEs would run only one of them per pass,
	// leaving the changes without a joint.
	const AnchorJointKind kinds[] = { ANCHOR_JOINT_PIN, ANCHOR_JOINT_GROOVE, ANCHOR_JOINT_SPRING };
	for (int k = 0; k < 3; k++) {
		for (int restore = 0; restore < 2; restore++) {
			const char *const kind_name = ANCHOR_JOINT_NAMES[k];
			const char *const change_name = restore == 1 ? "rollback restore" : "shape change";
			CAPTURE(kind_name);
			CAPTURE(change_name);
			if (!check_refresh_anchors(kinds[k], restore == 1)) {
				return;
			}
		}
	}
}

} // namespace TestJolt2DJoints
