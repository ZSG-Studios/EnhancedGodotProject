/**************************************************************************/
/*  test_jolt_3d_joints_lifecycle.h                                       */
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

#include "core/config/engine.h"
#include "core/templates/list.h"
#include "servers/rendering/rendering_server.h"

// Joints, collision exceptions and object lifetimes of the Jolt Physics 3D server: the 3D side of the 2D tests T-J1 to
// T-J6 (test_jolt_2d_joints.h) and of test_jolt_2d_lifecycle.h. Line numbers cite the upstream sources at 858acc2f0^:
// modules/jolt_physics/... ("upstream Jolt") and modules/godot_physics_3d/... ("Godot Physics 3D").
// Rigid bodies are spheres of mass 1 (Godot's default mass): JoltBody3D::_calculate_mass_properties
// (jolt_body_3d.cpp:223-263) scales the sphere's mass properties to that mass, so a sphere of radius r has the inertia
// 2/5 r^2 about every axis. Gravity and damping are zero unless a test sets them.
namespace TestJolt3DJointsLifecycle {

using namespace TestJolt3DEgp;

// A joint RID freed before the bodies it connects (it is declared after the ServerScope, so it goes first).
class JointScope {
	PhysicsServer3D *server = nullptr;

public:
	RID rid;

	explicit JointScope(PhysicsServer3D *p_server) :
			server(p_server), rid(p_server != nullptr ? p_server->joint_create() : RID()) {}

	void release() {
		if (rid.is_valid()) {
			server->free_rid(rid);
			rid = RID();
		}
	}

	~JointScope() { release(); }
};

// A rigid sphere that stays awake.
inline RID add_ball(ServerScope &p_scope, const Vector3 &p_origin, real_t p_radius) {
	const RID body = p_scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(Basis(), p_origin), p_scope.sphere(p_radius));
	p_scope.server->body_set_state(body, PS3DE::BODY_STATE_CAN_SLEEP, false);
	return body;
}

inline void set_velocity(ServerScope &p_scope, RID p_body, const Vector3 &p_linear, const Vector3 &p_angular) {
	p_scope.server->body_set_state(p_body, PS3DE::BODY_STATE_LINEAR_VELOCITY, p_linear);
	p_scope.server->body_set_state(p_body, PS3DE::BODY_STATE_ANGULAR_VELOCITY, p_angular);
}

inline int count_exceptions(PhysicsServer3D *p_server, RID p_body, RID p_other) {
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

// The angle a basis has turned about the Z axis, read from where its X axis points.
inline real_t angle_about_z(const Basis &p_basis) {
	const Vector3 x = p_basis.get_column(Vector3::AXIS_X);
	return Math::atan2(x.y, x.x);
}

// The angle a basis has turned about the X axis, read from where its Y axis points.
inline real_t angle_about_x(const Basis &p_basis) {
	const Vector3 y = p_basis.get_column(Vector3::AXIS_Y);
	return Math::atan2(y.z, y.y);
}

// The angle between a basis's X axis and the world's.
inline real_t tilt_of_x(const Basis &p_basis) {
	const Vector3 x = p_basis.get_column(Vector3::AXIS_X).normalized();
	return Math::acos(CLAMP(x.x, real_t(-1.0), real_t(1.0)));
}

// A static body A, a small sphere at (0, 5, 0) out of B's way, and a rigid sphere B (radius 0.5, inertia 0.1) at the
// origin. A joint made with `frame_a()` and an identity frame for B has its pivot at B's centre of mass, so a joint
// that only turns B never pushes it, and the joint's axes are the world's.
struct JointScene {
	ServerScope scope;
	RID body_a;
	RID body_b;
	JointScope joint;

	JointScene() :
			joint(scope.server) {
		if (scope.server == nullptr) {
			return; // The test checks scope.server.
		}
		body_a = scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(Basis(), Vector3(0, 5, 0)), scope.sphere(real_t(0.1)));
		body_b = add_ball(scope, Vector3(), real_t(0.5));
	}

	// The world origin in A's frame.
	static Transform3D frame_a() { return Transform3D(Basis(), Vector3(0, -5, 0)); }

	Basis basis_b() const { return scope.get_transform(body_b).basis; }
};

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

TEST_CASE("[Modules][JoltPhysics] T-J1 3D: a pendulum pinned to the world keeps its length and swings with the analytic period") {
	// Upstream Jolt: joint_make_pin (jolt_physics_server_3d.cpp:1275-1291) makes a JoltPinJoint3D, a JPH::PointConstraint
	// between the bob's anchor and a world point (jolt_pin_joint_3d.cpp:47-60, 137-159); with one body missing the
	// world takes its place, whichever side the world_node setting puts it on (jolt_joint_3d.cpp:128-136). A point
	// constraint holds the anchors together and leaves the rotation free, so the bob is a physical pendulum:
	// T = 2 pi sqrt((I + m L^2) / (m g L)), I = 2/5 m r^2. The start angle of 0.1 rad changes the period by
	// theta^2 / 16 = 0.06%, and Jolt's symplectic Euler at omega dt = 0.05 by about (omega dt)^2 / 24 = 0.01%: both are
	// far inside the 2% tolerance, which covers the interpolated crossing times. The anchor error is the drift of a step,
	// v^2 dt^2 / (2 L), about 1e-5 m, which the position solve corrects; 1 cm is a wide bound.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	scope.set_default_area(Vector3(0, -1, 0), real_t(9.8), real_t(0.0), real_t(0.0));

	const double length = 1.0;
	const double radius = 0.1;
	const double mass = 1.0;
	const double start_angle = 0.1;
	const Vector3 pivot(0, 2, 0);
	const Vector3 start = pivot + Vector3(static_cast<real_t>(Math::sin(start_angle) * length), static_cast<real_t>(-Math::cos(start_angle) * length), real_t(0.0));

	const RID bob = add_ball(scope, start, static_cast<real_t>(radius));

	JointScope joint(scope.server);
	scope.server->joint_make_pin(joint.rid, bob, pivot - start, RID(), pivot);
	CHECK(scope.server->joint_get_type(joint.rid) == PS3DE::JOINT_TYPE_PIN);

	CrossingRecorder recorder(static_cast<double>(pivot.x));
	double max_length_error = 0.0;
	double max_off_plane = 0.0;

	for (int i = 1; i <= 60 * 10 && recorder.times.size() < 7; i++) {
		scope.step();

		const Vector3 position = scope.get_transform(bob).origin;
		recorder.sample(static_cast<double>(i) * static_cast<double>(STEP), static_cast<double>(position.x));
		max_length_error = MAX(max_length_error, Math::abs(static_cast<double>(position.distance_to(pivot)) - length));
		max_off_plane = MAX(max_off_plane, Math::abs(static_cast<double>(position.z)));
	}

	REQUIRE_OR_RETURN(recorder.times.size() >= 7, "The pendulum crossed its rest point too few times.");

	const double inertia = 0.4 * mass * radius * radius;
	const double expected_period = Math::TAU * Math::sqrt((inertia + mass * length * length) / (mass * 9.8 * length));
	const double period = recorder.get_period();
	CAPTURE(period);
	CAPTURE(expected_period);
	CAPTURE(max_length_error);
	CHECK(Math::abs(period / expected_period - 1.0) < 0.02);
	CHECK(max_length_error < 0.01);
	CHECK(max_off_plane < 1.0e-4);
}

TEST_CASE("[Modules][JoltPhysics] T-J2 3D: hinge limits leave B free inside them and stop it at them") {
	// Upstream Jolt: with HINGE_JOINT_FLAG_USE_LIMIT and lower < upper, JoltHingeJoint3D::rebuild
	// (jolt_hinge_joint_3d.cpp:380-420, limits at :392-400) turns A's frame to the middle of the limits and gives Jolt's
	// HingeConstraint the symmetric limit (upper - lower) / 2 about the frames' Z axis (:60-85). The limits here are
	// symmetric, [-0.4, 0.4], so the result does not depend on the direction in which Jolt measures the angle. Jolt's
	// hinge limit is hard and inelastic: B turns freely until the angle passes the limit, then the limit stops it within
	// a step (it may pass by one step's turn, 2 / 60 rad) and the position solve brings it back to the limit. Godot
	// Physics 3D's hinge limit has softness, bias and relaxation, which upstream Jolt ignores (:204-233, documented).
	JointScene scene;
	REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	PhysicsServer3D *server = scene.scope.server;

	server->joint_make_hinge(scene.joint.rid, scene.body_a, JointScene::frame_a(), scene.body_b, Transform3D());
	server->hinge_joint_set_param(scene.joint.rid, PS3DE::HINGE_JOINT_LIMIT_LOWER, real_t(-0.4));
	server->hinge_joint_set_param(scene.joint.rid, PS3DE::HINGE_JOINT_LIMIT_UPPER, real_t(0.4));
	server->hinge_joint_set_flag(scene.joint.rid, PS3DE::HINGE_JOINT_FLAG_USE_LIMIT, true);

	CHECK(server->joint_get_type(scene.joint.rid) == PS3DE::JOINT_TYPE_HINGE);
	CHECK(server->hinge_joint_get_param(scene.joint.rid, PS3DE::HINGE_JOINT_LIMIT_LOWER) == doctest::Approx(-0.4));
	CHECK(server->hinge_joint_get_param(scene.joint.rid, PS3DE::HINGE_JOINT_LIMIT_UPPER) == doctest::Approx(0.4));
	CHECK(server->hinge_joint_get_flag(scene.joint.rid, PS3DE::HINGE_JOINT_FLAG_USE_LIMIT));

	// A spin about the hinge axis, and a push and a spin across it that the hinge takes away in the first step.
	set_velocity(scene.scope, scene.body_b, Vector3(1, 2, 0), Vector3(1, -1, 2));

	scene.scope.step(6);
	// 6 steps at 2 rad/s: 0.2 rad, inside the limits.
	CHECK(is_near(angle_about_z(scene.basis_b()), real_t(0.2), real_t(0.005)));
	CHECK(is_near(scene.scope.get_angular_velocity(scene.body_b), Vector3(0, 0, 2), real_t(0.01)));
	CHECK(is_near(scene.scope.get_transform(scene.body_b).origin, Vector3(), real_t(0.01)));

	real_t max_angle = real_t(0.0);
	for (int i = 0; i < 60; i++) {
		scene.scope.step();
		max_angle = MAX(max_angle, angle_about_z(scene.basis_b()));
	}

	CAPTURE(max_angle);
	CHECK(max_angle < real_t(0.4) + real_t(0.05));
	CHECK(is_near(angle_about_z(scene.basis_b()), real_t(0.4), real_t(0.02)));
	CHECK(is_near(scene.scope.get_angular_velocity(scene.body_b), Vector3(), real_t(0.05)));
	// B's Z axis stays on the hinge axis.
	CHECK(is_near(scene.basis_b().get_column(Vector3::AXIS_Z), Vector3(0, 0, 1), real_t(0.01)));
}

TEST_CASE("[Modules][JoltPhysics] T-J3 3D: a slider keeps B on its axis and stops it at its limits") {
	// Upstream Jolt: JoltSliderJoint3D (jolt_slider_joint_3d.cpp:70-96) is Jolt's SliderConstraint along the frames' X
	// axis, which also locks B's rotation. Its rebuild (:493-533, limits at :505-518) moves A's frame to the middle of
	// the limits, so with lower -1 and upper 2, B's anchor may go from x = -1 to x = 2 relative to A's anchor. As in
	// Godot Physics 3D, the slider's position is B's anchor relative to A's along A's X axis. The limit is hard and
	// inelastic, as the hinge's (T-J2). The speed 2.9 m/s is chosen so that no step ends exactly on a limit.
	JointScene scene;
	REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	PhysicsServer3D *server = scene.scope.server;

	server->joint_make_slider(scene.joint.rid, scene.body_a, JointScene::frame_a(), scene.body_b, Transform3D());
	server->slider_joint_set_param(scene.joint.rid, PS3DE::SLIDER_JOINT_LINEAR_LIMIT_UPPER, real_t(2.0));
	server->slider_joint_set_param(scene.joint.rid, PS3DE::SLIDER_JOINT_LINEAR_LIMIT_LOWER, real_t(-1.0));

	CHECK(server->joint_get_type(scene.joint.rid) == PS3DE::JOINT_TYPE_SLIDER);
	CHECK(server->slider_joint_get_param(scene.joint.rid, PS3DE::SLIDER_JOINT_LINEAR_LIMIT_UPPER) == doctest::Approx(2.0));
	CHECK(server->slider_joint_get_param(scene.joint.rid, PS3DE::SLIDER_JOINT_LINEAR_LIMIT_LOWER) == doctest::Approx(-1.0));

	set_velocity(scene.scope, scene.body_b, Vector3(real_t(2.9), 2, -1), Vector3(real_t(0.5), real_t(0.5), real_t(0.5)));

	scene.scope.step();
	// The slider takes away the motion across its axis and all rotation in the first step.
	CHECK(is_near(scene.scope.get_linear_velocity(scene.body_b), Vector3(real_t(2.9), 0, 0), real_t(0.01)));
	CHECK(is_near(scene.scope.get_angular_velocity(scene.body_b), Vector3(), real_t(0.01)));

	real_t max_x = real_t(0.0);
	real_t max_off_axis = real_t(0.0);
	for (int i = 0; i < 90; i++) {
		scene.scope.step();
		const Vector3 position = scene.scope.get_transform(scene.body_b).origin;
		max_x = MAX(max_x, position.x);
		max_off_axis = MAX(max_off_axis, MAX(Math::abs(position.y), Math::abs(position.z)));
	}

	CAPTURE(max_x);
	CAPTURE(max_off_axis);
	CHECK(max_x < real_t(2.0) + real_t(0.06));
	CHECK(max_off_axis < real_t(0.01));
	CHECK(is_near(scene.scope.get_transform(scene.body_b).origin.x, real_t(2.0), real_t(0.02)));
	CHECK(is_near(scene.scope.get_linear_velocity(scene.body_b), Vector3(), real_t(0.05)));

	// Back the other way, to the lower limit.
	set_velocity(scene.scope, scene.body_b, Vector3(real_t(-2.9), 0, 0), Vector3());
	scene.scope.step(120);
	CHECK(is_near(scene.scope.get_transform(scene.body_b).origin, Vector3(-1, 0, 0), real_t(0.02)));
	CHECK(is_near(scene.basis_b().get_column(Vector3::AXIS_X), Vector3(1, 0, 0), real_t(0.01)));
	CHECK(is_near(scene.basis_b().get_column(Vector3::AXIS_Y), Vector3(0, 1, 0), real_t(0.01)));
}

TEST_CASE("[Modules][JoltPhysics] T-J4 3D: cone twist swing and twist spans limit B's rotation") {
	// Upstream Jolt: JoltConeTwistJoint3D (jolt_cone_twist_joint_3d.cpp:47-80, rebuild :346-374) is Jolt's
	// SwingTwistConstraint with the twist axis on the frames' X axis, a cone of half angle swing_span about it and a twist
	// range of +-twist_span (spans set at :186-193). The spans are symmetric, so the direction in which Jolt measures the
	// angles does not matter. As for the hinge (T-J2), the limits are hard and inelastic; bias, softness and relaxation
	// are ignored (:194-208, documented).
	const real_t swing_span = real_t(0.4);
	const real_t twist_span = real_t(0.2);

	JointScene scene;
	REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	PhysicsServer3D *server = scene.scope.server;

	server->joint_make_cone_twist(scene.joint.rid, scene.body_a, JointScene::frame_a(), scene.body_b, Transform3D());
	server->cone_twist_joint_set_param(scene.joint.rid, PS3DE::CONE_TWIST_JOINT_SWING_SPAN, swing_span);
	server->cone_twist_joint_set_param(scene.joint.rid, PS3DE::CONE_TWIST_JOINT_TWIST_SPAN, twist_span);

	CHECK(server->joint_get_type(scene.joint.rid) == PS3DE::JOINT_TYPE_CONE_TWIST);
	CHECK(server->cone_twist_joint_get_param(scene.joint.rid, PS3DE::CONE_TWIST_JOINT_SWING_SPAN) == doctest::Approx(swing_span));
	CHECK(server->cone_twist_joint_get_param(scene.joint.rid, PS3DE::CONE_TWIST_JOINT_TWIST_SPAN) == doctest::Approx(twist_span));

	SUBCASE("A swing about Y is free inside the cone and stops at its edge") {
		set_velocity(scene.scope, scene.body_b, Vector3(), Vector3(0, 2, 0));

		scene.scope.step(6);
		CHECK(is_near(tilt_of_x(scene.basis_b()), real_t(0.2), real_t(0.005)));

		real_t max_tilt = real_t(0.0);
		for (int i = 0; i < 60; i++) {
			scene.scope.step();
			max_tilt = MAX(max_tilt, tilt_of_x(scene.basis_b()));
		}

		CAPTURE(max_tilt);
		CHECK(max_tilt < swing_span + real_t(0.05));
		CHECK(is_near(tilt_of_x(scene.basis_b()), swing_span, real_t(0.02)));
		CHECK(is_near(scene.scope.get_angular_velocity(scene.body_b), Vector3(), real_t(0.05)));
		CHECK(is_near(scene.scope.get_transform(scene.body_b).origin, Vector3(), real_t(0.01)));
	}

	SUBCASE("A twist about X stops at the twist span") {
		set_velocity(scene.scope, scene.body_b, Vector3(), Vector3(2, 0, 0));

		real_t max_twist = real_t(0.0);
		for (int i = 0; i < 60; i++) {
			scene.scope.step();
			max_twist = MAX(max_twist, angle_about_x(scene.basis_b()));
		}

		CAPTURE(max_twist);
		CHECK(max_twist < twist_span + real_t(0.05));
		CHECK(is_near(angle_about_x(scene.basis_b()), twist_span, real_t(0.02)));
		// A twist does not swing the X axis.
		CHECK(tilt_of_x(scene.basis_b()) < real_t(0.01));
		CHECK(is_near(scene.scope.get_angular_velocity(scene.body_b), Vector3(), real_t(0.05)));
	}
}

TEST_CASE("[Modules][JoltPhysics] T-J4b 3D: a generic 6DOF joint keeps its locked axes locked and leaves a free axis free") {
	// Upstream Jolt: JoltGeneric6DOFJoint3D::_build_6dof (jolt_generic_6dof_joint_3d.cpp:53-89) makes an axis free when
	// its limit flag is off (the flags start off, jolt_generic_6dof_joint_3d.h:79) and limited to [lower, upper]
	// otherwise, which is locked when both are 0 (angular limits are negated, :60-64, which changes nothing at 0). The
	// flags are set at :510-520. Here every linear axis and the angular X and Y axes are locked, and the angular Z axis is
	// free: B keeps its place and its spin about Z, and loses every other motion in the first step. B's inertia is the
	// same about every axis, so its spin about Z does not couple into the others.
	JointScene scene;
	REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	PhysicsServer3D *server = scene.scope.server;
	const RID joint = scene.joint.rid;

	server->joint_make_generic_6dof(joint, scene.body_a, JointScene::frame_a(), scene.body_b, Transform3D());
	CHECK(server->joint_get_type(joint) == PS3DE::JOINT_TYPE_6DOF);

	for (int i = 0; i < 3; i++) {
		const Vector3::Axis axis = static_cast<Vector3::Axis>(i);
		server->generic_6dof_joint_set_param(joint, axis, PS3DE::G6DOF_JOINT_LINEAR_LOWER_LIMIT, real_t(0.0));
		server->generic_6dof_joint_set_param(joint, axis, PS3DE::G6DOF_JOINT_LINEAR_UPPER_LIMIT, real_t(0.0));
		server->generic_6dof_joint_set_flag(joint, axis, PS3DE::G6DOF_JOINT_FLAG_ENABLE_LINEAR_LIMIT, true);
		server->generic_6dof_joint_set_param(joint, axis, PS3DE::G6DOF_JOINT_ANGULAR_LOWER_LIMIT, real_t(0.0));
		server->generic_6dof_joint_set_param(joint, axis, PS3DE::G6DOF_JOINT_ANGULAR_UPPER_LIMIT, real_t(0.0));
		server->generic_6dof_joint_set_flag(joint, axis, PS3DE::G6DOF_JOINT_FLAG_ENABLE_ANGULAR_LIMIT, axis != Vector3::AXIS_Z);
	}

	CHECK(server->generic_6dof_joint_get_flag(joint, Vector3::AXIS_Y, PS3DE::G6DOF_JOINT_FLAG_ENABLE_LINEAR_LIMIT));
	CHECK(server->generic_6dof_joint_get_flag(joint, Vector3::AXIS_X, PS3DE::G6DOF_JOINT_FLAG_ENABLE_ANGULAR_LIMIT));
	CHECK_FALSE(server->generic_6dof_joint_get_flag(joint, Vector3::AXIS_Z, PS3DE::G6DOF_JOINT_FLAG_ENABLE_ANGULAR_LIMIT));

	set_velocity(scene.scope, scene.body_b, Vector3(1, 2, 3), Vector3(1, -1, 1));

	scene.scope.step();
	CHECK(is_near(scene.scope.get_linear_velocity(scene.body_b), Vector3(), real_t(0.01)));
	CHECK(is_near(scene.scope.get_angular_velocity(scene.body_b), Vector3(0, 0, 1), real_t(0.01)));

	scene.scope.step(59);
	// One second at 1 rad/s about Z.
	CHECK(is_near(scene.scope.get_transform(scene.body_b).origin, Vector3(), real_t(0.01)));
	CHECK(is_near(scene.basis_b().get_column(Vector3::AXIS_Z), Vector3(0, 0, 1), real_t(0.01)));
	CHECK(is_near(angle_about_z(scene.basis_b()), real_t(1.0), real_t(0.02)));
	CHECK(is_near(scene.scope.get_angular_velocity(scene.body_b), Vector3(0, 0, 1), real_t(0.01)));
}

TEST_CASE("[Modules][JoltPhysics] T-J5 3D: only joint_disable_collisions_between_bodies adds or removes a joint's exceptions") {
	// Upstream Jolt: a new JoltJoint3D starts with collisions enabled (collision_disabled = false, jolt_joint_3d.h:47),
	// where Godot Physics 3D starts with them disabled (godot_constraint_3d.h:54); in both, making a joint adds no
	// exception. joint_make_* only copies the old joint's flag (jolt_joint_3d.cpp:112-137), ~JoltJoint3D only removes the
	// constraint (:139-149), and joint_disable_collisions_between_bodies (jolt_physics_server_3d.cpp:1590-1595) calls
	// set_collision_disabled (jolt_joint_3d.cpp:214-230), which adds or removes the exception both ways when the joint has
	// two bodies, as Godot Physics 3D does (godot_physics_server_3d.cpp:1430-1448). Godot's Joint3D node calls
	// joint_disable_collisions_between_bodies itself.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	const RID body_a = add_ball(scope, Vector3(0, 0, 0), real_t(0.5));
	const RID body_b = add_ball(scope, Vector3(3, 0, 0), real_t(0.5));
	PhysicsServer3D *server = scope.server;
	const Vector3 half(real_t(1.5), real_t(0.0), real_t(0.0));

	SUBCASE("A new joint collides; the call adds and removes the exceptions; re-making and freeing leave them") {
		JointScope joint(server);
		server->joint_make_pin(joint.rid, body_a, half, body_b, -half);

		// Upstream Jolt's default differs from Godot Physics 3D's (see above).
		CHECK_FALSE(server->joint_is_disabled_collisions_between_bodies(joint.rid));
		CHECK(count_exceptions(server, body_a, body_b) == 0);
		CHECK(count_exceptions(server, body_b, body_a) == 0);

		server->joint_disable_collisions_between_bodies(joint.rid, true);
		CHECK(server->joint_is_disabled_collisions_between_bodies(joint.rid));
		CHECK(count_exceptions(server, body_a, body_b) == 1);
		CHECK(count_exceptions(server, body_b, body_a) == 1);

		server->joint_disable_collisions_between_bodies(joint.rid, false);
		CHECK_FALSE(server->joint_is_disabled_collisions_between_bodies(joint.rid));
		CHECK(count_exceptions(server, body_a, body_b) == 0);
		CHECK(count_exceptions(server, body_b, body_a) == 0);

		server->joint_disable_collisions_between_bodies(joint.rid, true);

		// Re-making the joint as another type keeps the flag and leaves the exceptions as they are.
		server->joint_make_hinge(joint.rid, body_a, Transform3D(Basis(), half), body_b, Transform3D(Basis(), -half));
		CHECK(server->joint_get_type(joint.rid) == PS3DE::JOINT_TYPE_HINGE);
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
		server->joint_disable_collisions_between_bodies(joint.rid, true);
		server->joint_make_pin(joint.rid, body_a, half, body_b, -half);

		CHECK(server->joint_is_disabled_collisions_between_bodies(joint.rid));
		CHECK(count_exceptions(server, body_a, body_b) == 0);
		CHECK(count_exceptions(server, body_b, body_a) == 0);
	}

	SUBCASE("An exception the user added is the same exception: the joint's call can remove it") {
		server->body_add_collision_exception(body_a, body_b);

		JointScope joint(server);
		server->joint_make_pin(joint.rid, body_a, half, body_b, -half);
		CHECK(count_exceptions(server, body_a, body_b) == 1);
		CHECK(count_exceptions(server, body_b, body_a) == 0);

		server->joint_disable_collisions_between_bodies(joint.rid, false);
		CHECK(count_exceptions(server, body_a, body_b) == 0);
		CHECK(count_exceptions(server, body_b, body_a) == 0);
	}

	SUBCASE("A joint to the world adds no exception") {
		// Upstream Jolt has no body for the world, and set_collision_disabled acts only on two bodies
		// (jolt_joint_3d.cpp:217-219). Godot Physics 3D joins to its space's static global body instead
		// (godot_physics_server_3d.cpp:1266-1290) and so would add an exception with it.
		JointScope joint(server);
		server->joint_make_pin(joint.rid, body_a, Vector3(), RID(), Vector3());
		server->joint_disable_collisions_between_bodies(joint.rid, true);

		List<RID> exceptions;
		server->body_get_collision_exceptions(body_a, &exceptions);
		CHECK(exceptions.is_empty());
	}
}

// Two overlapping spheres (radius 0.5, centres 0.2 apart) joined by a generic 6DOF joint with every axis free: upstream
// Jolt leaves every axis of a new 6DOF joint free (jolt_generic_6dof_joint_3d.cpp:66-67, flags off at
// jolt_generic_6dof_joint_3d.h:79), so the joint exerts nothing and only the collision between the spheres moves them.
// Colliding, Jolt's position solve pushes them apart over the following steps (the contacts add no velocity), until
// they touch with at most the penetration slop of overlap, 0.02 m by default: after a second they are about 1 m apart.
struct OverlapScene {
	ServerScope scope;
	RID body_a;
	RID body_b;
	JointScope joint;

	OverlapScene() :
			joint(scope.server) {
		if (scope.server == nullptr) {
			return; // The test checks scope.server.
		}
		body_a = add_ball(scope, Vector3(0, 0, 0), real_t(0.5));
		body_b = add_ball(scope, Vector3(real_t(0.2), 0, 0), real_t(0.5));
		scope.server->joint_make_generic_6dof(joint.rid, body_a, Transform3D(Basis(), Vector3(real_t(0.1), 0, 0)), body_b, Transform3D(Basis(), Vector3(real_t(-0.1), 0, 0)));
	}

	real_t distance() const {
		return scope.get_transform(body_a).origin.distance_to(scope.get_transform(body_b).origin);
	}
};

TEST_CASE("[Modules][JoltPhysics] T-J5a 3D: a new joint leaves its bodies colliding until collisions are disabled") {
	// Upstream Jolt: a new joint adds no collision exception and starts with collisions enabled (jolt_joint_3d.h:47,
	// jolt_physics_server_3d.cpp:1491-1507 for the 6DOF joint); nothing else in JoltJoint3D filters the pair.
	OverlapScene scene;
	REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	scene.scope.step(60);
	const real_t distance = scene.distance();
	CAPTURE(distance);
	CHECK(distance > real_t(0.9));
}

TEST_CASE("[Modules][JoltPhysics] T-J5b 3D: bodies joined with collisions disabled pass through each other") {
	// Upstream Jolt: the exceptions joint_disable_collisions_between_bodies adds (jolt_joint_3d.cpp:214-230) put the bodies
	// in JoltGroupFilter (jolt_body_3d.cpp:413-421), which refuses a pair either of whose bodies lists the other
	// (:1336). Freeing the joint leaves the exceptions (jolt_joint_3d.cpp:139-149), as in Godot Physics 3D
	// (godot_physics_server_3d.cpp:1674-1678); Godot's Joint3D node removes them itself.
	OverlapScene scene;
	REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	scene.scope.server->joint_disable_collisions_between_bodies(scene.joint.rid, true);

	scene.scope.step(30);
	CHECK(scene.distance() == doctest::Approx(0.2).epsilon(0.01));

	SUBCASE("Enabling collisions pushes them apart") {
		scene.scope.server->joint_disable_collisions_between_bodies(scene.joint.rid, false);
		scene.scope.step(60);
		CHECK(scene.distance() > real_t(0.9));
	}

	SUBCASE("Freeing the joint leaves the collision exceptions") {
		scene.joint.release();
		scene.scope.step(60);
		CHECK(scene.distance() == doctest::Approx(0.2).epsilon(0.01));

		scene.scope.server->body_remove_collision_exception(scene.body_a, scene.body_b);
		scene.scope.server->body_remove_collision_exception(scene.body_b, scene.body_a);
		scene.scope.step(60);
		CHECK(scene.distance() > real_t(0.9));
	}
}

TEST_CASE("[Modules][JoltPhysics] T-J6 3D: the hinge motor drives B's angular velocity to its target, capped by its max impulse") {
	// Upstream Jolt: the motor is Jolt's hinge velocity motor with the target negated (jolt_hinge_joint_3d.cpp:118-127).
	// Jolt solves a(w1 - w2) = -target (HingeConstraint.cpp:217 and AngleConstraintPart.h:207 in thirdparty/jolt_physics),
	// with a the hinge axis and body 1 = A, so B, with A static, turns at -target about the axis. Godot Physics 3D
	// drives (wA - wB) . a to the target (godot_hinge_joint_3d.cpp:319-341), the same: wB . a = -target. The axis here is
	// the world's Z axis. Upstream Jolt's motor torque is unlimited by default (jolt_hinge_joint_3d.h:53), and a max
	// impulse sets the torque limit to impulse / (the engine's physics step) (jolt_hinge_joint_3d.cpp:49-56, 238-241),
	// which Jolt applies to the motor's total impulse each step. Godot Physics 3D clips each iteration's impulse instead
	// (godot_hinge_joint_3d.cpp:329-332), a documented difference. With B's anchor at its centre of mass, the motor is the
	// only constraint that acts about the axis, and one iteration solves it.
	JointScene scene;
	REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	PhysicsServer3D *server = scene.scope.server;
	const RID joint = scene.joint.rid;

	server->joint_make_hinge(joint, scene.body_a, JointScene::frame_a(), scene.body_b, Transform3D());
	server->hinge_joint_set_param(joint, PS3DE::HINGE_JOINT_MOTOR_TARGET_VELOCITY, real_t(4.0));
	server->hinge_joint_set_flag(joint, PS3DE::HINGE_JOINT_FLAG_ENABLE_MOTOR, true);

	CHECK(server->hinge_joint_get_flag(joint, PS3DE::HINGE_JOINT_FLAG_ENABLE_MOTOR));
	CHECK(server->hinge_joint_get_param(joint, PS3DE::HINGE_JOINT_MOTOR_TARGET_VELOCITY) == doctest::Approx(4.0));

	SUBCASE("It reaches the target in a step, follows a live change, and B keeps its spin without it") {
		scene.scope.step();
		CHECK(is_near(scene.scope.get_angular_velocity(scene.body_b), Vector3(0, 0, -4), real_t(0.01)));

		server->hinge_joint_set_param(joint, PS3DE::HINGE_JOINT_MOTOR_TARGET_VELOCITY, real_t(-2.0));
		scene.scope.step();
		CHECK(is_near(scene.scope.get_angular_velocity(scene.body_b), Vector3(0, 0, 2), real_t(0.01)));

		// Without the motor nothing drives B any more and nothing slows it (no damping, no limits).
		server->hinge_joint_set_flag(joint, PS3DE::HINGE_JOINT_FLAG_ENABLE_MOTOR, false);
		scene.scope.step(30);
		CHECK(is_near(scene.scope.get_angular_velocity(scene.body_b), Vector3(0, 0, 2), real_t(0.01)));
	}

	SUBCASE("The max impulse caps the motor's change per step") {
		// The engine's step, which upstream Jolt divides the max impulse by.
		Engine *engine = Engine::get_singleton();
		const double engine_step = engine->get_effective_time_scale() / static_cast<double>(engine->get_user_physics_ticks_per_second());
		const real_t max_impulse = real_t(0.01);
		server->hinge_joint_set_param(joint, PS3DE::HINGE_JOINT_MOTOR_MAX_IMPULSE, max_impulse);
		CHECK(server->hinge_joint_get_param(joint, PS3DE::HINGE_JOINT_MOTOR_MAX_IMPULSE) == doctest::Approx(max_impulse));

		// The torque limit over this test's step, on B's inertia 2/5 * 0.5^2 = 0.1.
		const double change_per_step = static_cast<double>(max_impulse) / engine_step * static_cast<double>(STEP) / 0.1;
		CAPTURE(change_per_step);
		REQUIRE_OR_RETURN(change_per_step > 0.01 && change_per_step < 0.4, "The engine's physics step makes the cap unusable for this test.");

		scene.scope.step(5);
		CHECK(is_near(scene.scope.get_angular_velocity(scene.body_b).z, static_cast<real_t>(-5.0 * change_per_step), real_t(0.005)));

		scene.scope.step(static_cast<int>(Math::ceil(4.0 / change_per_step)));
		CHECK(is_near(scene.scope.get_angular_velocity(scene.body_b), Vector3(0, 0, -4), real_t(0.01)));
	}
}

TEST_CASE("[Modules][JoltPhysics] T-L1 3D: freeing a body removes it from other bodies' collision exceptions") {
	// Upstream (both servers) leaves the freed RID in the other body's exceptions: upstream Jolt's free_body
	// (jolt_physics_server_3d.cpp:1708-1714) and Godot Physics 3D's free_rid (godot_physics_server_3d.cpp:1631-1641) only
	// delete the body. EGP removes it, as in 2D (modules/mono/COMPAT_OVERLOADS.md, "Physics 2D: freeing a body removes
	// it from other bodies' collision exceptions"): JoltPhysicsServer3D::_release_collision_exceptions. This is an EGP
	// fix, asserted here as the 2D test does.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	const RID keeper = add_ball(scope, Vector3(), real_t(0.5));
	const RID freed = scope.server->body_create();
	scope.server->body_set_space(freed, scope.space);

	scope.server->body_add_collision_exception(keeper, freed);
	scope.server->body_add_collision_exception(freed, keeper);
	CHECK(count_exceptions(scope.server, keeper, freed) == 1);

	scope.server->free_rid(freed);

	List<RID> exceptions;
	scope.server->body_get_collision_exceptions(keeper, &exceptions);
	CHECK(exceptions.is_empty());
	scope.step();
}

TEST_CASE("[Modules][JoltPhysics] T-L2 3D: a collision exception added twice is one exception") {
	// Godot Physics 3D keeps a body's exceptions in a set (godot_body_3d.h:103, 191-192), so adding one twice is one,
	// and removing it once leaves none; the 2D adapter does the same. Upstream Jolt's JoltBody3D::add_collision_exception
	// (jolt_body_3d.cpp:1020-1024 at 858acc2f0^) pushes the RID again, and remove_collision_exception (:1026-1030) erases
	// one copy: an upstream defect EGP fixes (COMPAT_OVERLOADS.md, "a collision exception is stored once"). This test
	// asserts Godot's set.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	const RID keeper = add_ball(scope, Vector3(), real_t(0.5));
	const RID other = scope.server->body_create();
	scope.server->body_set_space(other, scope.space);

	scope.server->body_add_collision_exception(keeper, other);
	scope.server->body_add_collision_exception(keeper, other);

	List<RID> exceptions;
	scope.server->body_get_collision_exceptions(keeper, &exceptions);
	CHECK(exceptions.size() == 1);

	bool other_freed = false;
	SUBCASE("Removing it once leaves none") {
		scope.server->body_remove_collision_exception(keeper, other);
		scope.server->free_rid(other);
		other_freed = true;
	}

	SUBCASE("Freeing the excepted body leaves none") {
		scope.server->free_rid(other);
		other_freed = true;
	}

	exceptions.clear();
	scope.server->body_get_collision_exceptions(keeper, &exceptions);
	CHECK(exceptions.is_empty());

	// A run filtered to neither subcase still frees it.
	if (!other_freed) {
		scope.server->free_rid(other);
	}
}

TEST_CASE("[Modules][JoltPhysics] T-L3 3D: adding or removing a collision exception wakes both sleeping bodies; a call that changes nothing does not") {
	// Godot Physics 3D wakes the body (GodotPhysicsServer3D::body_add_collision_exception and
	// body_remove_collision_exception, godot_physics_server_3d.cpp:861-875 at 858acc2f0^). Upstream Jolt only changes the
	// body's list and group filter (jolt_physics_server_3d.cpp:878-890, jolt_body_3d.cpp:488-490) and wakes nothing, so
	// two overlapping sleeping bodies stay inside each other after their exception is removed: an upstream defect. EGP
	// wakes the body and the excepted body (JoltPhysicsServer3D::_wake_exception_pair; COMPAT_OVERLOADS.md, "changing a
	// collision exception wakes both objects"), only when the call changes the exceptions, as the 2D server does. The
	// bodies sleep after Jolt's default 0.5 s, without gravity.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	const RID body = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(), scope.sphere(real_t(0.5)));
	const RID other = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(Basis(), Vector3(10, 0, 0)), scope.sphere(real_t(0.5)));

	const auto asleep = [&](const RID &p_body) {
		return static_cast<bool>(scope.server->body_get_state(p_body, PS3DE::BODY_STATE_SLEEPING));
	};

	scope.step(60);
	REQUIRE_OR_RETURN(asleep(body) && asleep(other), "The still bodies did not fall asleep.");

	scope.server->body_add_collision_exception(body, other);
	CHECK_FALSE(asleep(body));
	CHECK_FALSE(asleep(other));
	CHECK(count_exceptions(scope.server, body, other) == 1);

	scope.step(60);
	REQUIRE_OR_RETURN(asleep(body) && asleep(other), "The still bodies did not fall asleep again.");

	// The same exception again changes nothing, so it wakes nothing.
	scope.server->body_add_collision_exception(body, other);
	CHECK(asleep(body));
	CHECK(asleep(other));

	scope.server->body_remove_collision_exception(body, other);
	CHECK_FALSE(asleep(body));
	CHECK_FALSE(asleep(other));
	CHECK(count_exceptions(scope.server, body, other) == 0);

	scope.step(60);
	REQUIRE_OR_RETURN(asleep(body) && asleep(other), "The still bodies did not fall asleep a third time.");

	// Removing an exception the body no longer has changes nothing.
	scope.server->body_remove_collision_exception(body, other);
	CHECK(asleep(body));
	CHECK(asleep(other));
}

TEST_CASE("[Modules][JoltPhysics] T-L3b 3D: an exception change does not wake a kinematic body") {
	// GodotBody3D::wakeup leaves static and kinematic bodies alone (godot_body_3d.h:287-292 at 858acc2f0^), and so does
	// JoltPhysicsServer3D::_wake_exception_pair: waking a kinematic body would activate it in Jolt. The rigid body on the
	// other side of the exception still wakes.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	const RID mover = scope.add_body(PS3DE::BODY_MODE_KINEMATIC, Transform3D(), scope.sphere(real_t(0.5)));
	const RID other = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(Basis(), Vector3(10, 0, 0)), scope.sphere(real_t(0.5)));
	const auto asleep = [&](const RID &p_body) {
		return static_cast<bool>(scope.server->body_get_state(p_body, PS3DE::BODY_STATE_SLEEPING));
	};

	scope.step(60);
	REQUIRE_OR_RETURN(asleep(mover) && asleep(other), "The still bodies did not fall asleep.");

	scope.server->body_add_collision_exception(mover, other);
	CHECK(asleep(mover));
	CHECK_FALSE(asleep(other));
}

TEST_CASE("[Modules][JoltPhysics] T-L3c 3D: an exception change leaves a body out of a space as it was") {
	// Out of a space, GodotBody3D::wakeup does nothing (godot_body_3d.h:287-292 at 858acc2f0^). EGP keeps such a body's
	// initial sleep state the same way, so it enters a space asleep.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	const RID loose = scope.server->body_create();
	scope.bodies.push_back(loose); // The scope frees it.
	scope.server->body_set_mode(loose, PS3DE::BODY_MODE_RIGID);
	scope.server->body_add_shape(loose, scope.sphere(real_t(0.5)));
	scope.server->body_set_state(loose, PS3DE::BODY_STATE_SLEEPING, true);
	const RID other = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(Basis(), Vector3(10, 0, 0)), scope.sphere(real_t(0.5)));

	scope.server->body_add_collision_exception(loose, other);
	scope.server->body_set_space(loose, scope.space);
	// Until a step adds it to the space, it reads as asleep whatever happened, so the check follows a step.
	scope.step();
	CHECK(static_cast<bool>(scope.server->body_get_state(loose, PS3DE::BODY_STATE_SLEEPING)));
}

TEST_CASE("[Modules][JoltPhysics] T-L3d 3D: a soft body's collision exception is stored once, and only a change wakes the body it names") {
	// Godot Physics 3D's soft-body exception calls change the list and wake nothing (godot_physics_server_3d.cpp:1043-1055
	// at 858acc2f0^), and upstream Jolt stored a repeated one again. EGP's JoltSoftBody3D::add_collision_exception keeps
	// one entry, and JoltPhysicsServer3D::soft_body_add_collision_exception and soft_body_remove_collision_exception
	// return early when nothing changes and otherwise wake both sides through _wake_exception_pair (COMPAT_OVERLOADS.md,
	// "a collision exception is stored once" and "changing a collision exception wakes both objects"). The soft body has
	// no mesh and stays out of a space, where it ignores the wake, so the rigid body it names shows the wake.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	const RID soft = scope.server->soft_body_create();
	REQUIRE_OR_RETURN(soft.is_valid(), "The soft body was not made.");
	scope.bodies.push_back(soft); // The scope frees it.
	const RID other = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(Basis(), Vector3(10, 0, 0)), scope.sphere(real_t(0.5)));

	const auto asleep = [&]() {
		return static_cast<bool>(scope.server->body_get_state(other, PS3DE::BODY_STATE_SLEEPING));
	};
	const auto count = [&]() {
		List<RID> exceptions;
		scope.server->soft_body_get_collision_exceptions(soft, &exceptions);
		int found = 0;
		for (const RID &exception : exceptions) {
			if (exception == other) {
				found++;
			}
		}
		return found;
	};

	scope.step(60);
	REQUIRE_OR_RETURN(asleep(), "The still body did not fall asleep.");

	scope.server->soft_body_add_collision_exception(soft, other);
	CHECK_FALSE(asleep());
	CHECK(count() == 1);

	scope.step(60);
	REQUIRE_OR_RETURN(asleep(), "The still body did not fall asleep again.");

	// The same exception again is not stored twice and wakes nothing.
	scope.server->soft_body_add_collision_exception(soft, other);
	CHECK(asleep());
	CHECK(count() == 1);

	scope.server->soft_body_remove_collision_exception(soft, other);
	CHECK_FALSE(asleep());
	CHECK(count() == 0);

	scope.step(60);
	REQUIRE_OR_RETURN(asleep(), "The still body did not fall asleep a third time.");

	// Removing an exception the soft body no longer has changes nothing.
	scope.server->soft_body_remove_collision_exception(soft, other);
	CHECK(asleep());
	CHECK(count() == 0);
}

TEST_CASE("[SceneTree][Modules][JoltPhysics] Wind without monitoring moves a soft body") {
	RenderingServer *rendering = RenderingServer::get_singleton();
	REQUIRE_OR_RETURN(rendering != nullptr, "The [SceneTree] case has no RenderingServer.");
	const RID mesh = rendering->mesh_create();
	// Declared before the scope, so the mesh is freed after the soft body that uses it.
	TestScopeExit free_mesh([&] { rendering->free_rid(mesh); });
	{
		Array arrays;
		arrays.resize(RSE::ARRAY_MAX);
		arrays[RSE::ARRAY_VERTEX] = PackedVector3Array({ Vector3(0, 0, 0), Vector3(1, 0, 0), Vector3(1, 0, 1), Vector3(0, 0, 1) });
		arrays[RSE::ARRAY_INDEX] = PackedInt32Array({ 0, 1, 2, 0, 2, 3 });
		rendering->mesh_add_surface_from_arrays(mesh, RSE::PRIMITIVE_TRIANGLES, arrays);
	}

	ServerScope scope(PhysicsServer3D::get_singleton());
	REQUIRE_OR_RETURN(scope.server != nullptr, "The [SceneTree] case has no Physics 3D server.");

	const RID soft = scope.server->soft_body_create();
	REQUIRE_OR_RETURN(soft.is_valid(), "The soft body was not made.");
	scope.bodies.push_back(soft); // The scope frees it.
	scope.server->soft_body_set_mesh(soft, mesh);
	scope.server->soft_body_set_space(soft, scope.space);

	const RID area = scope.server->area_create();
	scope.bodies.push_back(area);
	scope.server->area_add_shape(area, scope.box(Vector3(10, 10, 10)));
	scope.server->area_set_param(area, PS3DE::AREA_PARAM_WIND_DIRECTION, Vector3(0, 1, 0));
	scope.server->area_set_space(area, scope.space);
	scope.step(2);
	const real_t before = scope.server->soft_body_get_point_global_position(soft, 0).y;
	scope.server->area_set_param(area, PS3DE::AREA_PARAM_WIND_FORCE_MAGNITUDE, real_t(20));
	scope.step(10);
	CHECK(scope.server->soft_body_get_point_global_position(soft, 0).y > before + real_t(0.001));
}

TEST_CASE("[SceneTree][Modules][JoltPhysics] T-L3e 3D: a soft body in a space wakes with the body it names when its exception changes, and not otherwise") {
	// T-L3d with the soft body in a space, so its own wake shows: JoltPhysicsServer3D::_wake_exception_pair wakes both
	// sides when soft_body_add_collision_exception or soft_body_remove_collision_exception changes the exceptions, and
	// those return early, waking nothing, when they do not (COMPAT_OVERLOADS.md, "changing a collision exception wakes
	// both objects"). Godot Physics 3D's soft-body exception calls wake nothing (godot_physics_server_3d.cpp:1043-1055 at
	// 858acc2f0^). The soft body reads its mesh through RenderingServer::mesh_surface_get_arrays
	// (JoltSoftBody3D::_create_shared_settings), so this case runs with the [SceneTree] servers. Without gravity both
	// bodies come to rest; each wait allows up to 10 s for both to fall asleep.
	RenderingServer *rendering = RenderingServer::get_singleton();
	REQUIRE_OR_RETURN(rendering != nullptr, "The [SceneTree] case has no RenderingServer.");
	const RID mesh = rendering->mesh_create();
	// Declared before the scope, so the mesh is freed after the soft body that uses it.
	TestScopeExit free_mesh([&] { rendering->free_rid(mesh); });
	{
		Array arrays;
		arrays.resize(RSE::ARRAY_MAX);
		arrays[RSE::ARRAY_VERTEX] = PackedVector3Array({ Vector3(0, 0, 0), Vector3(1, 0, 0), Vector3(1, 0, 1), Vector3(0, 0, 1) });
		arrays[RSE::ARRAY_INDEX] = PackedInt32Array({ 0, 1, 2, 0, 2, 3 });
		rendering->mesh_add_surface_from_arrays(mesh, RSE::PRIMITIVE_TRIANGLES, arrays);
	}

	ServerScope scope(PhysicsServer3D::get_singleton());
	REQUIRE_OR_RETURN(scope.server != nullptr, "The [SceneTree] case has no Physics 3D server.");

	const RID soft = scope.server->soft_body_create();
	REQUIRE_OR_RETURN(soft.is_valid(), "The soft body was not made.");
	scope.bodies.push_back(soft); // The scope frees it.
	scope.server->soft_body_set_mesh(soft, mesh);
	scope.server->soft_body_set_space(soft, scope.space);
	const RID other = scope.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(Basis(), Vector3(10, 0, 0)), scope.sphere(real_t(0.5)));

	const auto soft_asleep = [&]() {
		return static_cast<bool>(scope.server->soft_body_get_state(soft, PS3DE::BODY_STATE_SLEEPING));
	};
	const auto other_asleep = [&]() {
		return static_cast<bool>(scope.server->body_get_state(other, PS3DE::BODY_STATE_SLEEPING));
	};
	const auto settle = [&]() {
		for (int i = 0; i < 600 && !(soft_asleep() && other_asleep()); i++) {
			scope.step();
		}
		return soft_asleep() && other_asleep();
	};

	scope.step();
	REQUIRE_OR_RETURN(settle(), "The soft body and the still body did not fall asleep.");

	scope.server->soft_body_add_collision_exception(soft, other);
	CHECK_FALSE(soft_asleep());
	CHECK_FALSE(other_asleep());

	REQUIRE_OR_RETURN(settle(), "The bodies did not fall asleep again.");

	// The same exception again changes nothing, so it wakes nothing.
	scope.server->soft_body_add_collision_exception(soft, other);
	CHECK(soft_asleep());
	CHECK(other_asleep());

	scope.server->soft_body_remove_collision_exception(soft, other);
	CHECK_FALSE(soft_asleep());
	CHECK_FALSE(other_asleep());

	REQUIRE_OR_RETURN(settle(), "The bodies did not fall asleep a third time.");

	// Removing an exception the soft body no longer has changes nothing.
	scope.server->soft_body_remove_collision_exception(soft, other);
	CHECK(soft_asleep());
	CHECK(other_asleep());
}

TEST_CASE("[Modules][JoltPhysics] T-L4 3D: freeing a space before its bodies and joints leaves them usable") {
	// Godot Physics 3D's free_rid takes every object out of a freed space first (godot_physics_server_3d.cpp:1660-1673),
	// so its bodies have no space and can join another. Upstream Jolt's free_space (jolt_physics_server_3d.cpp:1691-1698)
	// does not, and leaves the bodies pointing at the deleted space; EGP takes them out as Godot does
	// (JoltPhysicsServer3D::_detach_space_objects). This test asserts Godot Physics 3D's behaviour.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");

	const RID other_space = scope.server->space_create();
	scope.server->space_set_active(other_space, true);

	const RID body_a = add_ball(scope, Vector3(0, 0, 0), real_t(0.5));
	const RID body_b = add_ball(scope, Vector3(4, 0, 0), real_t(0.5));
	scope.server->body_set_space(body_a, other_space);
	scope.server->body_set_space(body_b, other_space);

	JointScope joint(scope.server);
	scope.server->joint_make_pin(joint.rid, body_a, Vector3(2, 0, 0), body_b, Vector3(-2, 0, 0));
	scope.step(2);

	scope.server->free_rid(other_space);

	CHECK(scope.server->body_get_space(body_a) == RID());
	CHECK(scope.server->body_get_space(body_b) == RID());

	// The joint and the bodies still answer, and joining a live space again works.
	CHECK(scope.server->joint_get_type(joint.rid) == PS3DE::JOINT_TYPE_PIN);
	scope.server->joint_disable_collisions_between_bodies(joint.rid, true);
	scope.server->body_set_space(body_a, scope.space);
	set_velocity(scope, body_a, Vector3(1, 0, 0), Vector3());
	scope.step(30);
	CHECK(scope.server->body_get_space(body_a) == scope.space);
	// Its joint has no space while B has none, so A moves freely: 30 steps at 1 m/s.
	CHECK(is_near(scope.get_transform(body_a).origin, Vector3(real_t(0.5), 0, 0), real_t(0.01)));
}

TEST_CASE("[Modules][JoltPhysics] T-L5 3D: a joint can be freed before or after its bodies") {
	// A static body A and a rigid sphere B pinned at B's centre. Freeing the joint first is what Godot's Joint3D node does:
	// upstream Jolt's ~JoltJoint3D takes it off both bodies and out of the space (jolt_joint_3d.cpp:139-149, 232-244), as
	// ~GodotJoint3D does (godot_joint_3d.h:90-97), and B moves freely again.
	// Freeing a body first is undefined upstream, in both servers: neither body destructor tells its joints
	// (jolt_body_3d.cpp:513-518; godot_physics_server_3d.cpp:1631-1641), and freeing the joint later reaches the freed
	// body (jolt_joint_3d.cpp:139-146; godot_joint_3d.h:90-97). EGP's ~JoltBody3D leaves each of its joints inactive
	// instead (JoltJoint3D::body_freed); that subcase asserts EGP's behaviour.
	JointScene scene;
	REQUIRE_OR_RETURN(scene.scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
	PhysicsServer3D *server = scene.scope.server;

	server->joint_make_pin(scene.joint.rid, scene.body_a, Vector3(0, -5, 0), scene.body_b, Vector3());

	// The pin holds B in place.
	set_velocity(scene.scope, scene.body_b, Vector3(1, 0, 0), Vector3());
	scene.scope.step();
	CHECK(is_near(scene.scope.get_transform(scene.body_b).origin, Vector3(), real_t(0.01)));

	SUBCASE("The joint first") {
		scene.joint.release();
		set_velocity(scene.scope, scene.body_b, Vector3(1, 0, 0), Vector3());
		scene.scope.step(30);
		CHECK(is_near(scene.scope.get_transform(scene.body_b).origin, Vector3(real_t(0.5), 0, 0), real_t(0.01)));
	}

	SUBCASE("A body first (EGP)") {
		server->free_rid(scene.body_b);
		scene.scope.bodies.erase(scene.body_b);

		CHECK(server->joint_get_type(scene.joint.rid) == PS3DE::JOINT_TYPE_PIN);
		server->pin_joint_set_local_a(scene.joint.rid, Vector3(0, -4, 0));
		server->joint_disable_collisions_between_bodies(scene.joint.rid, true);
		scene.scope.step(2);

		// A is free of the joint: a new body pinned to it works.
		const RID body_c = add_ball(scene.scope, Vector3(), real_t(0.5));
		JointScope other(server);
		server->joint_make_pin(other.rid, scene.body_a, Vector3(0, -5, 0), body_c, Vector3());
		set_velocity(scene.scope, body_c, Vector3(1, 0, 0), Vector3());
		scene.scope.step();
		CHECK(is_near(scene.scope.get_transform(body_c).origin, Vector3(), real_t(0.01)));

		scene.joint.release();
		scene.scope.step();
	}
}

TEST_CASE("[Modules][JoltPhysics] T-L6 3D: servers made one after another each step cleanly") {
	// Each server owns its job system and temporary allocator (jolt_physics_server_3d.cpp:1626-1641) and steps only its
	// own active spaces (:1643-1655). Upstream's job system kept its completed jobs on one list that every job system
	// shared (jolt_job_system.h:45); EGP gives each job system its own, the crash test_jolt_2d_lifecycle.h guards in 2D.
	// Spheres dropped 0.5 m onto a floor rest on it (their centres 0.5 above the floor's top at 0) after a second.
	for (int server_index = 0; server_index < 10; server_index++) {
		ServerScope scope;
		REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 3D server is not registered.");
		scope.set_default_area(Vector3(0, -1, 0), real_t(9.8), real_t(0.0), real_t(0.0));
		scope.add_body(PS3DE::BODY_MODE_STATIC, Transform3D(Basis(), Vector3(0, -1, 0)), scope.box(Vector3(20, 1, 20)));

		LocalVector<RID> balls;
		for (int i = 0; i < 8; i++) {
			balls.push_back(add_ball(scope, Vector3(real_t(i) * real_t(1.5) - real_t(5.0), real_t(1.0), real_t(0.0)), real_t(0.5)));
		}

		scope.step(60);

		for (const RID &ball : balls) {
			const real_t height = scope.get_transform(ball).origin.y;
			CAPTURE(server_index);
			CAPTURE(height);
			CHECK(is_near(height, real_t(0.5), real_t(0.03)));
		}
	}
}

// A ServerScope that a test can end before another one.
struct OwnedScope {
	ServerScope *scope = memnew(ServerScope);

	OwnedScope() = default;
	OwnedScope(const OwnedScope &) = delete;
	OwnedScope &operator=(const OwnedScope &) = delete;

	void end() {
		if (scope != nullptr) {
			memdelete(scope);
			scope = nullptr;
		}
	}
	~OwnedScope() { end(); }
};

// The body a ray along the X axis at height `p_y` and depth `p_z` hits in p_scope's space, or an empty RID.
inline RID ray_along_x(ServerScope &p_scope, real_t p_y, real_t p_z) {
	PhysicsDirectSpaceState3D *state = p_scope.server->space_get_direct_state(p_scope.space);
	REQUIRE_OR_RETURN_VALUE(state != nullptr, "The space has no direct state.", RID());

	PS3DT::RayParameters parameters;
	parameters.from = Vector3(-10, p_y, p_z);
	parameters.to = Vector3(10, p_y, p_z);
	PS3DT::RayResult result;
	return state->intersect_ray(parameters, result) ? result.rid : RID();
}

TEST_CASE("[Modules][JoltPhysics] T-L7 3D: two servers alive at once keep their spaces, queries and shapes apart") {
	// Each upstream Jolt server keeps its own RID owners, job system and spaces (jolt_physics_server_3d.h,
	// jolt_physics_server_3d.cpp:1626-1655), so bodies, rays and shape data stay with the server that made them. Upstream
	// shares two things through the newest server, JoltPhysicsServer3D::get_singleton() (set at
	// jolt_physics_server_3d.cpp:56-59, cleared at :61-65): queries that look up a query shape's RID
	// (jolt_physics_direct_space_state_3d.cpp:560, 634, 670, 739), which look in the newest server's shapes, and a space's
	// body removal after the newest server is gone (jolt_space_3d.cpp:437). EGP's spaces and objects use the server that
	// made them (JoltSpace3D::get_server, JoltObject3D::get_server), so a shape query on A, the older server, finds A's
	// shape. A's body falls down and B's up, so a mix-up shows in where each one goes. A, made first, is ended first,
	// even on an early return.
	OwnedScope owned_a;
	OwnedScope owned_b;
	TestScopeExit end_a_first([&] { owned_a.end(); });
	ServerScope &a = *owned_a.scope;
	ServerScope &b = *owned_b.scope;
	REQUIRE_OR_RETURN(a.server != nullptr && b.server != nullptr, "The Jolt Physics 3D server is not registered.");
	REQUIRE_OR_RETURN(a.server != b.server, "The two scopes share one server.");

	a.set_default_area(Vector3(0, -1, 0), real_t(9.8), real_t(0.0), real_t(0.0));
	b.set_default_area(Vector3(0, 1, 0), real_t(9.8), real_t(0.0), real_t(0.0));
	const RID a_shape = a.sphere(real_t(0.5));
	const RID body_a = a.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(), a_shape);
	const RID body_b = b.add_body(PS3DE::BODY_MODE_RIGID, Transform3D(), b.sphere(real_t(0.5)));
	a.server->body_set_state(body_a, PS3DE::BODY_STATE_CAN_SLEEP, false);
	b.server->body_set_state(body_b, PS3DE::BODY_STATE_CAN_SLEEP, false);

	// Stepped alternately for half a second. Jolt integrates the velocity, then the position, so after n steps a body
	// has fallen g dt^2 n (n + 1) / 2, about 1.266 m.
	const int steps = 30;
	for (int i = 0; i < steps; i++) {
		a.step();
		b.step();
	}
	const real_t fall = real_t(9.8) * STEP * STEP * real_t(steps * (steps + 1) / 2);
	const Vector3 a_position = a.get_transform(body_a).origin;
	const Vector3 b_position = b.get_transform(body_b).origin;
	CAPTURE(a_position);
	CAPTURE(b_position);
	CHECK(is_near(a_position, Vector3(0, -fall, 0), real_t(0.01)));
	CHECK(is_near(b_position, Vector3(0, fall, 0), real_t(0.01)));

	// Each space's rays find its own body only.
	CHECK(ray_along_x(a, a_position.y, real_t(0.0)) == body_a);
	CHECK(ray_along_x(a, b_position.y, real_t(0.0)) == RID());
	CHECK(ray_along_x(b, b_position.y, real_t(0.0)) == body_b);
	CHECK(ray_along_x(b, a_position.y, real_t(0.0)) == RID());

	// A's shape grows from radius 0.5 to 1.5, and only A steps: a ray 1 m beside A's body then hits it.
	CHECK(ray_along_x(a, a_position.y, real_t(1.0)) == RID());
	a.server->shape_set_data(a_shape, real_t(1.5));
	a.step();
	const Vector3 a_grown = a.get_transform(body_a).origin;
	CHECK(ray_along_x(a, a_grown.y, real_t(1.0)) == body_a);

	// A shape query on A, the older server, looks up A's shape RID in A.
	PhysicsDirectSpaceState3D *a_state = a.server->space_get_direct_state(a.space);
	REQUIRE_OR_RETURN(a_state != nullptr, "A's space has no direct state.");
	PS3DT::ShapeParameters a_query;
	a_query.shape_rid = a_shape;
	a_query.transform = Transform3D(Basis(), a_grown);
	PS3DT::ShapeResult a_results[2];
	const int a_found = a_state->intersect_shape(a_query, a_results, 2);
	CAPTURE(a_found);
	REQUIRE_OR_RETURN(a_found == 1, "A shape query on the older server did not find its body.");
	CHECK(a_results[0].rid == body_a);

	// B, stepped now, keeps its own radius 0.5.
	b.step();
	const Vector3 b_after = b.get_transform(body_b).origin;
	CHECK(ray_along_x(b, b_after.y, real_t(1.0)) == RID());
	CHECK(ray_along_x(b, b_after.y, real_t(0.0)) == body_b);

	// A, the older server, ends first; B goes on stepping and rising.
	owned_a.end();
	b.step(5);
	CHECK(b.get_transform(body_b).origin.y > b_after.y);
}

} // namespace TestJolt3DJointsLifecycle
