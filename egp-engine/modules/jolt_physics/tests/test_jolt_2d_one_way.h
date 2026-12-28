/**************************************************************************/
/*  test_jolt_2d_one_way.h                                                */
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

// T-OW1 … T-OW4 (PLAN-B 9): one-way collision in the simulation, with GodotBodyPair2D's rules (PLAN-B 5.5): a contact
// with a one-way shape is decided when the shapes start touching (the other shape must be pushed out against the
// one-way direction) and the decision holds while they keep touching. Owned by WP4. The tests move bodies with set
// velocities and no gravity, except T-OW3, which also exercises WP3's gravity integration.
namespace TestJolt2DOneWay {

using namespace TestJolt2D;

// A static platform 200 x 20 px centred on `p_position`, rotated by `p_rotation`, one-way along local (0, 1) (Godot's
// default: bodies land on its top, y down, and pass through from below).
inline RID make_platform(ServerScope &p_scope, const Vector2 &p_position, real_t p_rotation = real_t(0.0), real_t p_margin = real_t(0.0)) {
	const RID platform = p_scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(p_rotation, p_position), p_scope.rectangle(Vector2(100, 10)));
	p_scope.server->body_set_shape_as_one_way_collision(platform, 0, true, p_margin, Vector2(0, 1));
	return platform;
}

inline RID make_ball(ServerScope &p_scope, const Vector2 &p_position, const Vector2 &p_velocity) {
	const RID ball = p_scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), p_position), p_scope.circle(real_t(10.0)));
	p_scope.server->body_set_state(ball, PS2DE::BODY_STATE_CAN_SLEEP, false);
	p_scope.server->body_set_state(ball, PS2DE::BODY_STATE_LINEAR_VELOCITY, p_velocity);
	return ball;
}

TEST_CASE("[Modules][JoltPhysics2D] T-OW1 A body lands on a one-way platform from above and passes through from below") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(0.0), real_t(0.0), real_t(0.0)); // No gravity or damping: velocities stay as set.
	make_platform(scope, Vector2(0, 0));

	// The platform's top is at y = -10, so a ball of radius 10 rests at y = -20.
	const RID falling = make_ball(scope, Vector2(-50, -100), Vector2(0, 300));
	const RID rising = make_ball(scope, Vector2(50, 100), Vector2(0, -300));

	scope.step(60);

	const Vector2 falling_position = scope.get_transform(falling).get_origin();
	CHECK(falling_position.y == doctest::Approx(-20.0).epsilon(0.1));
	CHECK(Math::abs(scope.get_linear_velocity(falling).y) < real_t(5.0));

	// Rising 300 px/s for 1 s from y = 100 ends far above the platform.
	const Vector2 rising_position = scope.get_transform(rising).get_origin();
	CHECK(rising_position.y < real_t(-100.0));
	CHECK(scope.get_linear_velocity(rising).y < real_t(-200.0));
}

// GodotBodyPair2D uses no margin in the simulation (the margin belongs to the motion test, T-Q10), so what decides is
// the side the shapes first touch from. A body that starts in the lower half of the platform is pushed out downwards,
// along the one-way direction, so it is ignored and falls through even with a large margin; one in the upper half is
// pushed up and stays on top.
TEST_CASE("[Modules][JoltPhysics2D] T-OW2 A body deeper than half the platform falls through, whatever the margin") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(0.0), real_t(0.0), real_t(0.0)); // No gravity or damping: velocities stay as set.
	make_platform(scope, Vector2(0, 0), real_t(0.0), real_t(50.0));

	const RID deep = make_ball(scope, Vector2(-50, 3), Vector2(0, 100));
	const RID shallow = make_ball(scope, Vector2(50, -3), Vector2(0, 0));

	scope.step(60);

	CHECK(scope.get_transform(deep).get_origin().y > real_t(50.0));

	const real_t shallow_y = scope.get_transform(shallow).get_origin().y;
	CHECK(shallow_y < real_t(-15.0));
	CHECK(shallow_y > real_t(-25.0));
}

TEST_CASE("[Modules][JoltPhysics2D] T-OW3 A body resting on a one-way platform stays there for 10 s") {
	// The body rests on the platform through WP3's gravity integration. This covers Jolt's body-pair contact
	// cache (PLAN-B R4): the accepted decision must survive steps in which Jolt skips OnContactValidate.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));
	make_platform(scope, Vector2(0, 0));

	const RID ball = make_ball(scope, Vector2(0, -20), Vector2(0, 0));
	scope.server->body_set_state(ball, PS2DE::BODY_STATE_CAN_SLEEP, true);

	for (int second = 0; second < 10; second++) {
		scope.step(60);
		CHECK_MESSAGE(scope.get_transform(ball).get_origin().y == doctest::Approx(-20.0).epsilon(0.1), vformat("After %d s.", second + 1));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-OW4 A rotated one-way platform uses its rotated direction") {
	// 45 degrees as in PLAN-B, and 90 degrees, where the unrotated direction (0, 1) would let both bodies through.
	for (const real_t rotation : { real_t(Math::PI / 4.0), real_t(Math::PI / 2.0) }) {
		ServerScope scope;
		REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
		scope.set_default_area(Vector2(0, 1), real_t(0.0), real_t(0.0), real_t(0.0)); // No gravity or damping: velocities stay as set.
		make_platform(scope, Vector2(0, 0), rotation);

		// The platform's top side faces `top`, the rotated (0, -1); `along` runs along the platform.
		const Vector2 top = Vector2(0, -1).rotated(rotation);
		const Vector2 along = Vector2(1, 0).rotated(rotation);

		// One ball comes at the top side and lands; the other comes from below and passes through.
		const RID landing = make_ball(scope, top * real_t(60.0) - along * real_t(50.0), -top * real_t(200.0));
		const RID passing = make_ball(scope, -top * real_t(60.0) + along * real_t(50.0), top * real_t(200.0));

		scope.step(60);

		// Half thickness 10 plus radius 10: the landed ball stays 20 px above the platform's centre line.
		const real_t landing_height = scope.get_transform(landing).get_origin().dot(top);
		CHECK_MESSAGE(landing_height == doctest::Approx(20.0).epsilon(0.1), vformat("Rotation %f.", rotation));

		const real_t passing_height = scope.get_transform(passing).get_origin().dot(top);
		CHECK_MESSAGE(passing_height > real_t(60.0), vformat("Rotation %f.", rotation));
	}
}

} // namespace TestJolt2DOneWay
