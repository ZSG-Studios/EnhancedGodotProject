/**************************************************************************/
/*  test_jolt_2d_solver_settings.h                                        */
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
#include "../2d/objects/jolt_area_2d.h"
#include "../2d/objects/jolt_body_2d.h"
#include "test_jolt_2d_helpers.h"

#include "core/config/project_settings.h"

// Godot's own physics/2d solver and sleep settings mean in the Jolt server what they mean in GodotPhysics2D
// (PLAN-B 7). Expected numbers come from Godot's rules: GodotBodyPair2D's bias, GodotBody2D::sleep_test and
// GodotStep2D::_check_suspend. Owned by WP1.
namespace TestJolt2DSolverSettings {

using namespace TestJolt2D;

TEST_CASE("[Modules][JoltPhysics2D] A new space takes Godot's 2D solver and sleep settings") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const struct {
		PS2DE::SpaceParameter param;
		const char *setting;
	} pairs[] = {
		{ PS2DE::SPACE_PARAM_CONTACT_RECYCLE_RADIUS, "physics/2d/solver/contact_recycle_radius" },
		{ PS2DE::SPACE_PARAM_CONTACT_MAX_SEPARATION, "physics/2d/solver/contact_max_separation" },
		{ PS2DE::SPACE_PARAM_CONTACT_MAX_ALLOWED_PENETRATION, "physics/2d/solver/contact_max_allowed_penetration" },
		{ PS2DE::SPACE_PARAM_CONTACT_DEFAULT_BIAS, "physics/2d/solver/default_contact_bias" },
		{ PS2DE::SPACE_PARAM_CONSTRAINT_DEFAULT_BIAS, "physics/2d/solver/default_constraint_bias" },
		{ PS2DE::SPACE_PARAM_BODY_LINEAR_VELOCITY_SLEEP_THRESHOLD, "physics/2d/sleep_threshold_linear" },
		{ PS2DE::SPACE_PARAM_BODY_ANGULAR_VELOCITY_SLEEP_THRESHOLD, "physics/2d/sleep_threshold_angular" },
		{ PS2DE::SPACE_PARAM_BODY_TIME_TO_SLEEP, "physics/2d/time_before_sleep" },
		{ PS2DE::SPACE_PARAM_SOLVER_ITERATIONS, "physics/2d/solver/solver_iterations" },
	};

	for (const auto &pair : pairs) {
		const real_t expected = GLOBAL_GET(pair.setting);
		CHECK_MESSAGE(scope.server->space_get_param(scope.space, pair.param) == doctest::Approx(expected).epsilon(1.0e-4), pair.setting);
	}
}

// A circle 4 px inside a static floor, still and without gravity. Godot's split impulse moves it out by
// bias * (depth - allowed penetration) in one step, whatever the bias.
inline real_t depth_after_one_step(real_t p_bias) {
	ServerScope scope;
	REQUIRE_OR_RETURN_VALUE(scope.server != nullptr, "The Jolt Physics 2D server is not registered.", real_t(0.0));
	scope.server->space_set_param(scope.space, PS2DE::SPACE_PARAM_CONTACT_DEFAULT_BIAS, p_bias);

	// The floor's top edge is y = 0; the circle's bottom is 4 px below it.
	scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(0, 20)), scope.rectangle(Vector2(200, 20)));
	const RID circle = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(0, -6)), scope.circle(real_t(10.0)));

	scope.step();
	return scope.get_transform(circle).get_origin().y + real_t(10.0);
}

TEST_CASE("[Modules][JoltPhysics2D] Contact bias removes the share of penetration Godot does per step") {
	const real_t allowed = GLOBAL_GET("physics/2d/solver/contact_max_allowed_penetration");
	const real_t start_depth = real_t(4.0);
	const real_t default_bias = GLOBAL_GET("physics/2d/solver/default_contact_bias");

	for (const real_t bias : { default_bias, real_t(0.3), real_t(0.5) }) {
		const real_t expected = start_depth - bias * (start_depth - allowed);
		CHECK_MESSAGE(depth_after_one_step(bias) == doctest::Approx(expected).epsilon(0.01), vformat("bias %f", bias));
	}
}

// Steps until Godot's rule puts a body that stays still to sleep: its still time grows by one step each step and must
// be greater than the time before sleep, summed in the same float precision as the server.
inline int godot_steps_to_sleep(real_t p_time_to_sleep) {
	real_t still_time = real_t(0.0);
	int steps = 0;
	do {
		still_time += real_t(static_cast<float>(STEP));
		steps++;
	} while (!(still_time > p_time_to_sleep));
	return steps;
}

inline bool is_sleeping(const ServerScope &p_scope, RID p_body) {
	return p_scope.server->body_get_state(p_body, PS2DE::BODY_STATE_SLEEPING);
}

TEST_CASE("[Modules][JoltPhysics2D] A slow body falls asleep on the step Godot's would") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	SUBCASE("At the default time before sleep") {
	}

	SUBCASE("At a time before sleep of 0.2 s") {
		scope.server->space_set_param(scope.space, PS2DE::SPACE_PARAM_BODY_TIME_TO_SLEEP, real_t(0.2));
	}

	const real_t time_to_sleep = scope.server->space_get_param(scope.space, PS2DE::SPACE_PARAM_BODY_TIME_TO_SLEEP);
	const int steps = godot_steps_to_sleep(time_to_sleep);

	// 1 px/s is below the 2 px/s linear threshold.
	const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(), scope.circle(real_t(10.0)));
	scope.server->body_set_state(body, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(1, 0));

	scope.step(steps - 1);
	CHECK_FALSE(is_sleeping(scope, body));
	scope.step();
	CHECK(is_sleeping(scope, body));
}

TEST_CASE("[Modules][JoltPhysics2D] A body above a sleep threshold stays awake") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	const int steps = godot_steps_to_sleep(scope.server->space_get_param(scope.space, PS2DE::SPACE_PARAM_BODY_TIME_TO_SLEEP));
	const real_t angular_threshold = scope.server->space_get_param(scope.space, PS2DE::SPACE_PARAM_BODY_ANGULAR_VELOCITY_SLEEP_THRESHOLD);

	SUBCASE("Turning faster than the angular threshold") {
		const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(), scope.circle(real_t(10.0)));
		scope.server->body_set_state(body, PS2DE::BODY_STATE_ANGULAR_VELOCITY, angular_threshold * real_t(1.5));
		scope.step(steps * 2);
		CHECK_FALSE(is_sleeping(scope, body));
	}

	SUBCASE("Not allowed to sleep") {
		const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(), scope.circle(real_t(10.0)));
		scope.server->body_set_state(body, PS2DE::BODY_STATE_CAN_SLEEP, false);
		scope.step(steps * 2);
		CHECK_FALSE(is_sleeping(scope, body));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] A still body sleeps only with its whole island") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	const int steps = godot_steps_to_sleep(scope.server->space_get_param(scope.space, PS2DE::SPACE_PARAM_BODY_TIME_TO_SLEEP));
	const real_t angular_threshold = scope.server->space_get_param(scope.space, PS2DE::SPACE_PARAM_BODY_ANGULAR_VELOCITY_SLEEP_THRESHOLD);

	// A still box and, 100 px away, a circle that keeps turning about its own centre.
	const RID still = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(), scope.rectangle(Vector2(10, 10)));
	const RID turning = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(100, 0)), scope.circle(real_t(10.0)));
	scope.server->body_set_state(turning, PS2DE::BODY_STATE_ANGULAR_VELOCITY, angular_threshold * real_t(4.0));

	SUBCASE("Apart, the still box sleeps on time") {
		scope.step(steps);
		CHECK(is_sleeping(scope, still));
		CHECK_FALSE(is_sleeping(scope, turning));
	}

	SUBCASE("Joined by a pin at the circle's centre, the still box stays awake") {
		const RID joint = scope.server->joint_create();
		scope.server->joint_make_pin(joint, Vector2(100, 0), still, turning);
		scope.step(steps * 2);
		CHECK_FALSE(is_sleeping(scope, still));
		scope.server->free_rid(joint);
	}
}

TEST_CASE("[Modules][JoltPhysics2D] Bodies share an island when Godot's broad-phase rects overlap") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	const int steps = godot_steps_to_sleep(scope.server->space_get_param(scope.space, PS2DE::SPACE_PARAM_BODY_TIME_TO_SLEEP));
	const real_t angular_threshold = scope.server->space_get_param(scope.space, PS2DE::SPACE_PARAM_BODY_ANGULAR_VELOCITY_SLEEP_THRESHOLD);

	// Godot grows an awake body's rect by 5% of its last size per step (GodotCollisionObject2D::_update_shapes): a
	// 20 px shape settles at 22.2 px, 1.1 px past each side. So shapes 1 px apart pair, and 4 px apart do not, though
	// neither pair touches (a still circle; see the 10 px subcase for a turning one).
	real_t gap = real_t(0.0);
	bool shared_island = false;
	bool separate_layers = false;

	SUBCASE("1 px apart") {
		gap = real_t(1.0);
		shared_island = true;
	}

	// The turning circle's rect is the bounds of its rotated square, up to 14.1 px (15.7 grown) either way, so it takes
	// more than 4 px to keep the pair apart.
	SUBCASE("10 px apart") {
		gap = real_t(10.0);
		shared_island = false;
	}

	SUBCASE("1 px apart on layers that do not interact") {
		gap = real_t(1.0);
		shared_island = false;
		separate_layers = true;
	}

	const RID still = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(), scope.rectangle(Vector2(10, 10)));
	const RID turning = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(real_t(20.0) + gap, 0)), scope.circle(real_t(10.0)));
	scope.server->body_set_state(turning, PS2DE::BODY_STATE_ANGULAR_VELOCITY, angular_threshold * real_t(4.0));
	if (separate_layers) {
		scope.server->body_set_collision_layer(still, 1);
		scope.server->body_set_collision_mask(still, 1);
		scope.server->body_set_collision_layer(turning, 2);
		scope.server->body_set_collision_mask(turning, 2);
	}

	scope.step(steps * 2);
	const bool still_sleeping = is_sleeping(scope, still);
	const bool turning_sleeping = is_sleeping(scope, turning);
	const real_t turning_speed = scope.server->body_get_state(turning, PS2DE::BODY_STATE_ANGULAR_VELOCITY);
	CAPTURE(gap);
	CAPTURE(separate_layers);
	CAPTURE(still_sleeping);
	CAPTURE(turning_sleeping);
	CAPTURE(turning_speed);
	CAPTURE(angular_threshold);
	CHECK(is_sleeping(scope, still) != shared_island);
	CHECK_FALSE(is_sleeping(scope, turning));
}

TEST_CASE("[Modules][JoltPhysics2D] Collision pairs keep Godot's widened broad-phase rects") {
	// Worked from GodotCollisionObject2D::_update_shapes and BVH_Manager (upstream 1cf49f46f). A static box S at the
	// origin and a box M at x, both 10 px half extents. Adding the shapes queues them, so the first step grows both
	// rects by 5% of their first exact rect to 22 px, and widens each kept rect by 0.1 px (no pairs yet): S keeps
	// [-11.1, 11.1] from then on. M has CCD, is awake and still, so each step it moves to its exact rect: the kept 22.2 px
	// rect is then 4 px too large and is rebuilt as the exact rect widened by 0.1 px, or 0.0889 px once M has a pair
	// (the widening scales down by the pair count). After that the exact rect fits the kept one and nothing changes,
	// unless M's transform is set again, which grows the rect and starts over.
	// So M pairs when x - 10 - widening <= 11.1: x <= 21.2 when unpaired, x <= 21.1889 when paired.
	struct Case {
		const char *name;
		real_t x;
		bool set_each_step;
		int pairs[4];
	};

	const Case cases[] = {
		{ "0.005 px inside the edge, left alone, pairs and keeps its widened rect", real_t(21.195), false, { 1, 1, 1, 1 } },
		{ "0.05 px outside the edge never pairs", real_t(21.25), false, { 0, 0, 0, 0 } },
		{ "Set each step at 21.195 px, the pair narrows its own widening and flips", real_t(21.195), true, { 1, 0, 1, 0 } },
		{ "Set each step 0.05 px inside the paired edge, the pair holds", real_t(21.1389), true, { 1, 1, 1, 1 } },
	};

	for (const Case &test_case : cases) {
		CAPTURE(test_case.name);
		ServerScope scope;
		REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

		scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), scope.rectangle(Vector2(10, 10)));
		const RID moving = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(test_case.x, 0)), scope.rectangle(Vector2(10, 10)));
		scope.server->body_set_continuous_collision_detection_mode(moving, PS2DE::CCD_MODE_CAST_RAY);
		scope.server->body_set_state(moving, PS2DE::BODY_STATE_CAN_SLEEP, false);

		for (int step = 0; step < 4; step++) {
			if (test_case.set_each_step) {
				// A transform equal to the body's own changes nothing, in Godot too, so the y alternates by 0.001 px.
				const real_t y = step % 2 == 0 ? real_t(0.001) : real_t(0.0);
				scope.server->body_set_state(moving, PS2DE::BODY_STATE_TRANSFORM, Transform2D(real_t(0.0), Vector2(test_case.x, y)));
			}
			scope.step();
			CHECK_MESSAGE(scope.server->get_process_info(PS2DE::INFO_COLLISION_PAIRS) == test_case.pairs[step], "step ", step + 1);
		}
	}
}

TEST_CASE("[Modules][JoltPhysics2D] A layer or mask change rechecks broad-phase pairs at once") {
	// Intended difference from Godot (COMPAT_OVERLOADS.md): Godot kept a pair whose layers stopped interacting, and made
	// none for layers that started to, until one of the shapes moved. Here the pairs follow the layers at once.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID shape = scope.rectangle(Vector2(10, 10));
	const RID a = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(), shape);
	const RID b = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(5, 0)), shape);
	scope.server->body_set_collision_layer(a, 1);
	scope.server->body_set_collision_mask(a, 0);
	scope.server->body_set_collision_layer(b, 2);
	scope.server->body_set_collision_mask(b, 0);

	scope.step();
	REQUIRE_OR_RETURN(scope.server->get_process_info(PS2DE::INFO_COLLISION_PAIRS) == 0, "The collision pair count is not 0.");

	scope.server->body_set_collision_mask(a, 2);
	CHECK_MESSAGE(scope.server->get_process_info(PS2DE::INFO_COLLISION_PAIRS) == 1, "The new mask pairs the overlapping boxes before any move.");

	scope.server->body_set_collision_mask(a, 0);
	CHECK_MESSAGE(scope.server->get_process_info(PS2DE::INFO_COLLISION_PAIRS) == 0, "The old pair goes with the mask.");

	scope.server->body_set_collision_layer(b, 0);
	scope.server->body_set_collision_mask(b, 1);
	CHECK_MESSAGE(scope.server->get_process_info(PS2DE::INFO_COLLISION_PAIRS) == 1, "Either side's mask pairs them, as in interacts_with.");
}

TEST_CASE("[Modules][JoltPhysics2D] Only a monitorable area is in the broad phase's dynamic set") {
	// GodotArea2D::set_monitorable: a monitorable area is dynamic in the broad phase, any other is static, and two
	// static items never pair. So two overlapping areas pair only while one of them is monitorable.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID shape = scope.rectangle(Vector2(10, 10));
	RID areas[2];
	for (RID &area : areas) {
		area = scope.server->area_create();
		scope.server->area_add_shape(area, shape);
		scope.server->area_set_space(area, scope.space);
	}

	scope.step();
	REQUIRE_OR_RETURN(scope.server->get_process_info(PS2DE::INFO_COLLISION_PAIRS) == 0, "The collision pair count is not 0.");

	scope.server->area_set_monitorable(areas[0], true);
	scope.step();
	CHECK_MESSAGE(scope.server->get_process_info(PS2DE::INFO_COLLISION_PAIRS) == 1, "A monitorable area pairs with the static one.");

	scope.server->area_set_monitorable(areas[0], false);
	scope.step();
	CHECK_MESSAGE(scope.server->get_process_info(PS2DE::INFO_COLLISION_PAIRS) == 0, "Back in the static set, it pairs with nothing static.");

	for (const RID &area : areas) {
		scope.server->free_rid(area);
	}
}

TEST_CASE("[Modules][JoltPhysics2D] An area's broad-phase rect covers its skewed shape") {
	// A skew of 45 degrees maps (x, y) to (x + y, y), so the 10 px half-extent square becomes a parallelogram that
	// reaches x = 18 at y = 8. A 1 px circle there is inside it; the unskewed square, even grown, ends at x = 11.1.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const Transform2D skew(Vector2(1, 0), Vector2(1, 1), Vector2());
	for (int skewed = 0; skewed < 2; skewed++) {
		CAPTURE(skewed);

		const RID area = scope.server->area_create();
		scope.server->area_add_shape(area, scope.rectangle(Vector2(10, 10)));
		scope.server->area_set_transform(area, skewed ? skew : Transform2D());
		scope.server->area_set_space(area, scope.space);
		const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(15, 8)), scope.circle(real_t(1.0)));

		scope.step();
		CHECK(scope.server->area_get_transform(area).is_equal_approx(skewed ? skew : Transform2D()));
		CHECK(scope.server->get_process_info(PS2DE::INFO_COLLISION_PAIRS) == skewed);

		scope.server->free_rid(body);
		scope.bodies.erase(body); // The scope would free it again.
		scope.server->free_rid(area);
	}
}

TEST_CASE("[Modules][JoltPhysics2D] A restore puts back an area's scale and skew") {
	// The area's Jolt shape is built from its scale and skew, so a snapshot holds them: restoring one taken before a
	// transform change brings back the old shape, and with it the old pairs.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	JoltPhysicsServer2D *jolt = JoltPhysicsServer2D::get_singleton();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 2D server exists.");

	const Transform2D skew(Vector2(1, 0), Vector2(1, 1), Vector2());
	const RID area = scope.server->area_create();
	scope.server->area_add_shape(area, scope.rectangle(Vector2(10, 10)));
	scope.server->area_set_transform(area, skew);
	scope.server->area_set_space(area, scope.space);
	scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(15, 8)), scope.circle(real_t(1.0)));

	scope.step();
	REQUIRE_OR_RETURN(scope.server->get_process_info(PS2DE::INFO_COLLISION_PAIRS) == 1, "The collision pair count is not 1.");
	const PackedByteArray snapshot = jolt->space_snapshot(scope.space);

	scope.server->area_set_transform(area, Transform2D());
	scope.step();
	REQUIRE_OR_RETURN(scope.server->get_process_info(PS2DE::INFO_COLLISION_PAIRS) == 0, "The collision pair count is not 0.");

	REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot), "The snapshot was refused.");
	CHECK(scope.server->area_get_transform(area).is_equal_approx(skew));
	CHECK(scope.server->get_process_info(PS2DE::INFO_COLLISION_PAIRS) == 1);

	scope.server->free_rid(area);
}

TEST_CASE("[Modules][JoltPhysics2D] A snapshot records a pending drop of an object's cached pairs") {
	// A filter change drops the object's cached Jolt pairs at the next step. Jolt's SaveState does not record that, so a
	// restore must put back a drop pending at the snapshot, and drop one requested after it; otherwise Jolt would replay
	// cached pairs the original run tested again, or the reverse.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	JoltPhysicsServer2D *jolt = JoltPhysicsServer2D::get_singleton();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 2D server exists.");

	const RID floor = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(0, 0)), scope.rectangle(Vector2(200, 20)));
	const RID box = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(0, -40)), scope.rectangle(Vector2(20, 20)));
	const RID area = scope.server->area_create();
	scope.server->area_add_shape(area, scope.rectangle(Vector2(10, 10)));
	scope.server->area_set_transform(area, Transform2D(real_t(0.0), Vector2(0, -40)));
	scope.server->area_set_space(area, scope.space);
	scope.step();

	const JoltBody2D *box_object = jolt->get_body(box);
	const JoltArea2D *area_object = jolt->get_area(area);
	REQUIRE_OR_RETURN(box_object != nullptr, "The box has no Jolt object.");
	REQUIRE_OR_RETURN(area_object != nullptr, "The area has no Jolt object.");
	REQUIRE_OR_RETURN(!box_object->is_contact_cache_invalid(), "The box's contact cache starts invalid.");
	REQUIRE_OR_RETURN(!area_object->is_contact_cache_invalid(), "The area's contact cache starts invalid.");

	SUBCASE("A drop requested before the snapshot is pending again after the restore") {
		scope.server->body_add_collision_exception(box, floor);
		scope.server->area_set_collision_layer(area, 2);
		CHECK(box_object->is_contact_cache_invalid());
		CHECK(area_object->is_contact_cache_invalid());
		const PackedByteArray snapshot = jolt->space_snapshot(scope.space);

		scope.step();
		CHECK_FALSE(box_object->is_contact_cache_invalid());
		CHECK_FALSE(area_object->is_contact_cache_invalid());

		REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot), "The snapshot was refused.");
		CHECK(box_object->is_contact_cache_invalid());
		CHECK(area_object->is_contact_cache_invalid());

		scope.step();
		CHECK_FALSE(box_object->is_contact_cache_invalid());
		CHECK_FALSE(area_object->is_contact_cache_invalid());
	}

	SUBCASE("A drop requested after the snapshot is gone after the restore") {
		const PackedByteArray snapshot = jolt->space_snapshot(scope.space);

		// A collision exception is not part of the snapshot's topology, so the restore is accepted.
		scope.server->body_add_collision_exception(box, floor);
		CHECK(box_object->is_contact_cache_invalid());

		REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot), "The snapshot was refused.");
		CHECK_FALSE(box_object->is_contact_cache_invalid());
	}

	SUBCASE("Only turning contact reporting on or off requests a drop") {
		// Jolt drops the cache only when manifold reduction changes; a script setting the count every frame keeps warm
		// starting.
		scope.server->body_set_max_contacts_reported(box, 4);
		CHECK(box_object->is_contact_cache_invalid());
		scope.step();

		scope.server->body_set_max_contacts_reported(box, 4);
		CHECK_FALSE(box_object->is_contact_cache_invalid());
		scope.server->body_set_max_contacts_reported(box, 5);
		CHECK_FALSE(box_object->is_contact_cache_invalid());
		scope.server->body_set_max_contacts_reported(box, 0);
		CHECK(box_object->is_contact_cache_invalid());
	}

	SUBCASE("A one-way change before the snapshot is pending again after the restore") {
		scope.server->body_set_shape_as_one_way_collision(floor, 0, true, real_t(1.0));
		const JoltBody2D *floor_object = jolt->get_body(floor);
		REQUIRE_OR_RETURN(floor_object != nullptr, "The floor has no Jolt object.");
		CHECK(floor_object->is_contact_cache_invalid());
		const PackedByteArray snapshot = jolt->space_snapshot(scope.space);

		// After a step the contact listener may ask again for the one-way pair, so only the restore is checked.
		scope.step();

		REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot), "The snapshot was refused.");
		CHECK(floor_object->is_contact_cache_invalid());
	}

	SUBCASE("A scale change sets Jolt's own flag, which a restore replaces with the saved request") {
		// Jolt's SetShape sets its contact-cache flag itself. Between steps after a restore, Jolt's flag is clear and the
		// adapter's request is the snapshot's; the next step turns the request into Jolt's flag.
		const RID plank = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(60, -40)), scope.rectangle(Vector2(10, 10)));
		scope.step();
		const JoltBody2D *plank_object = jolt->get_body(plank);
		REQUIRE_OR_RETURN(plank_object != nullptr, "The plank has no Jolt object.");
		const auto jolt_flag = [&]() {
			return plank_object->get_jolt_body()->IsCollisionCacheInvalid();
		};
		REQUIRE_OR_RETURN(!jolt_flag(), "The plank's Jolt collision cache starts invalid.");
		const Transform2D scaled = Transform2D(real_t(0.0), Vector2(60, -40)).scaled_local(Vector2(2, 1));

		SUBCASE("Changed before the snapshot") {
			scope.server->body_set_state(plank, PS2DE::BODY_STATE_TRANSFORM, scaled);
			CHECK(jolt_flag());
			CHECK(plank_object->is_contact_cache_invalid());
			const PackedByteArray snapshot = jolt->space_snapshot(scope.space);

			scope.step();
			CHECK_FALSE(jolt_flag());
			CHECK_FALSE(plank_object->is_contact_cache_invalid());

			REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot), "The snapshot was refused.");
			CHECK_FALSE(jolt_flag());
			CHECK(plank_object->is_contact_cache_invalid());

			// The next step applies the restored request, as the original run's step applied the change's.
			scope.step();
			CHECK_FALSE(jolt_flag());
			CHECK_FALSE(plank_object->is_contact_cache_invalid());
		}

		SUBCASE("Changed after the snapshot, so the restore rebuilds the shape back") {
			const PackedByteArray snapshot = jolt->space_snapshot(scope.space);

			scope.server->body_set_state(plank, PS2DE::BODY_STATE_TRANSFORM, scaled);
			CHECK(jolt_flag());

			REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot), "The snapshot was refused.");
			CHECK_FALSE(jolt_flag());
			CHECK_FALSE(plank_object->is_contact_cache_invalid());
		}
	}

	scope.server->free_rid(area);
}

TEST_CASE("[Modules][JoltPhysics2D] Rebuilding a shape for its saved scale and skew leaves a restored sleeper asleep") {
	// A box sleeps on a floor, overlapped by a skewed area or a skewed static plank. The snapshot holds it asleep. A later
	// transform change rebuilds the neighbour's shape, which wakes the box; the restore rebuilds the shape back, and must
	// not wake the box it has just put to sleep.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	JoltPhysicsServer2D *jolt = JoltPhysicsServer2D::get_singleton();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 2D server exists.");
	scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));

	scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(0, 0)), scope.rectangle(Vector2(200, 20)));
	const Vector2 box_origin(0, -40);
	const RID box = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), box_origin), scope.rectangle(Vector2(20, 20)));
	const Transform2D skewed(Vector2(1, 0), Vector2(1, 1), box_origin);
	const Transform2D plain(real_t(0.0), box_origin);

	const auto is_sleeping = [&]() {
		return static_cast<bool>(scope.server->body_get_state(box, PS2DE::BODY_STATE_SLEEPING));
	};

	SUBCASE("A skewed area") {
		const RID area = scope.server->area_create();
		scope.server->area_add_shape(area, scope.rectangle(Vector2(10, 10)));
		scope.server->area_set_transform(area, skewed);
		scope.server->area_set_space(area, scope.space);

		scope.step(120);
		REQUIRE_OR_RETURN(is_sleeping(), "The box did not fall asleep.");
		const PackedByteArray snapshot = jolt->space_snapshot(scope.space);

		scope.server->area_set_transform(area, plain);
		REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot), "The snapshot was refused.");
		CHECK(scope.server->area_get_transform(area).is_equal_approx(skewed));
		CHECK(is_sleeping());

		scope.step();
		CHECK(is_sleeping());

		scope.server->free_rid(area);
	}

	SUBCASE("A skewed static plank") {
		// The plank has no collision layer or mask, so it overlaps the box without pushing it.
		const RID plank = scope.add_body(PS2DE::BODY_MODE_STATIC, skewed, scope.rectangle(Vector2(10, 10)));
		scope.server->body_set_collision_layer(plank, 0);
		scope.server->body_set_collision_mask(plank, 0);

		scope.step(120);
		REQUIRE_OR_RETURN(is_sleeping(), "The box did not fall asleep.");
		const PackedByteArray snapshot = jolt->space_snapshot(scope.space);

		scope.server->body_set_state(plank, PS2DE::BODY_STATE_TRANSFORM, plain);
		REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot), "The snapshot was refused.");
		CHECK(scope.server->body_get_state(plank, PS2DE::BODY_STATE_TRANSFORM).operator Transform2D().is_equal_approx(skewed));
		CHECK(is_sleeping());

		scope.step();
		CHECK(is_sleeping());
	}

	SUBCASE("A skewed static plank pinned to the box") {
		// The plank's shape changes keep the pin's constraint, its solver state and the box's sleep: the restore leaves
		// both asleep, and the snapshot (whose topology includes the constraint) can be restored again.
		const RID plank = scope.add_body(PS2DE::BODY_MODE_STATIC, skewed, scope.rectangle(Vector2(10, 10)));
		scope.server->body_set_collision_layer(plank, 0);
		scope.server->body_set_collision_mask(plank, 0);
		const RID joint = scope.server->joint_create();
		scope.server->joint_make_pin(joint, box_origin, box, plank);

		scope.step(120);
		REQUIRE_OR_RETURN(is_sleeping(), "The box did not fall asleep.");
		const PackedByteArray snapshot = jolt->space_snapshot(scope.space);

		scope.server->body_set_state(plank, PS2DE::BODY_STATE_TRANSFORM, plain);
		REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot), "The snapshot was refused.");
		CHECK(is_sleeping());

		scope.step();
		CHECK(is_sleeping());

		scope.server->body_set_state(plank, PS2DE::BODY_STATE_TRANSFORM, plain);
		CHECK(jolt->space_restore(scope.space, snapshot));
		CHECK(is_sleeping());

		scope.server->free_rid(joint);
	}

	SUBCASE("A static plank jointed to the box, with one or two shapes, and woken outside a restore") {
		// Each joint keeps its constraint through a restore, and a two-shape plank comes back as the optimized compound it
		// was, so the next step neither re-commits it nor wakes the box. Outside a restore the plank's shape change wakes
		// the box jointed to it, as GodotBody2D::_shapes_changed (wakeup_neighbours) does. The plank is far from the box,
		// so nothing else wakes it.
		const Vector2 plank_origin(100, -40);
		const Transform2D plank_skewed(Vector2(1, 0), Vector2(1, 1), plank_origin);
		const Transform2D plank_plain(real_t(0.0), plank_origin);

		for (int shape_count = 1; shape_count <= 2; shape_count++) {
			for (int kind = 0; kind < 3; kind++) {
				CAPTURE(shape_count);
				CAPTURE(kind);
				const RID plank = scope.add_body(PS2DE::BODY_MODE_STATIC, plank_skewed, scope.rectangle(Vector2(10, 10)));
				if (shape_count == 2) {
					// A box and a circle: Godot's centre of mass differs from Jolt's, so the compound is wrapped.
					scope.server->body_add_shape(plank, scope.circle(real_t(10.0)), Transform2D(real_t(0.0), Vector2(0, 25)));
				}
				scope.server->body_set_collision_layer(plank, 0);
				scope.server->body_set_collision_mask(plank, 0);

				const RID joint = scope.server->joint_create();
				if (kind == 0) {
					scope.server->joint_make_pin(joint, plank_origin, plank, box);
				} else if (kind == 1) {
					scope.server->joint_make_groove(joint, box_origin + Vector2(-10, 0), box_origin + Vector2(10, 0), box_origin, plank, box);
				} else {
					scope.server->joint_make_damped_spring(joint, plank_origin, box_origin, plank, box);
				}

				scope.step(120);
				REQUIRE_OR_RETURN(is_sleeping(), "The box did not fall asleep.");
				const PackedByteArray snapshot = jolt->space_snapshot(scope.space);

				scope.server->body_set_state(plank, PS2DE::BODY_STATE_TRANSFORM, plank_plain);
				CHECK_FALSE(is_sleeping());

				REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot), "The snapshot was refused.");
				CHECK(is_sleeping());

				scope.step();
				CHECK(is_sleeping());

				scope.server->body_set_state(plank, PS2DE::BODY_STATE_TRANSFORM, plank_plain);
				CHECK(jolt->space_restore(scope.space, snapshot));
				CHECK(is_sleeping());

				scope.server->free_rid(joint);
				// Out of the space, so the planks do not pile up; the scope frees them.
				scope.server->body_set_space(plank, RID());
			}
		}
	}

	CHECK(is_near(scope.get_transform(box).get_origin(), box_origin, real_t(0.5)));
}

TEST_CASE("[Modules][JoltPhysics2D] A restore rebuilds a two-shape object as the compound kind it had at the snapshot") {
	// A two-shape object is a mutable compound from a shape change until the next step optimizes it. Jolt's contact cache
	// names sub-shapes of that kind, so a restore rebuilds the snapshot's kind, with its optimization queued or not. The
	// plank is a box and a circle: Godot weights its centre of mass by bounding-box area and Jolt by area, so they differ
	// and the plank's compound is wrapped in an OffsetCenterOfMassShape. An area's never is.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	JoltPhysicsServer2D *jolt = JoltPhysicsServer2D::get_singleton();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 2D server exists.");

	const Vector2 plank_origin(real_t(0.1), real_t(7.3));
	const RID plank = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), plank_origin), scope.rectangle(Vector2(10, 10)));
	scope.server->body_add_shape(plank, scope.circle(real_t(10.0)), Transform2D(real_t(0.0), Vector2(0, 25)));
	const RID area = scope.server->area_create();
	scope.server->area_add_shape(area, scope.rectangle(Vector2(10, 10)));
	scope.server->area_add_shape(area, scope.rectangle(Vector2(10, 10)), Transform2D(real_t(0.0), Vector2(0, 30)));
	scope.server->area_set_transform(area, Transform2D(real_t(0.0), Vector2(100, 0)));
	scope.server->area_set_space(area, scope.space);
	// A rotated kinematic box and circle off the origin: its position round trip through its origin is not exact, and it
	// has a velocity and a sleep test, so only Jolt's own saved state brings it back bit for bit.
	const Transform2D mover_transform(real_t(0.3), Vector2(real_t(-40.1), real_t(57.3)));
	const RID mover = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, mover_transform, scope.rectangle(Vector2(10, 10)));
	scope.server->body_add_shape(mover, scope.circle(real_t(10.0)), Transform2D(real_t(0.0), Vector2(0, 25)));
	// No shapes at all: no compound, nothing pending, and its record still restores.
	const RID shapeless = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(-100, 0)));
	scope.step();

	const JoltBody2D *plank_object = jolt->get_body(plank);
	const JoltArea2D *area_object = jolt->get_area(area);
	const JoltBody2D *shapeless_object = jolt->get_body(shapeless);
	const JoltBody2D *mover_object = jolt->get_body(mover);
	REQUIRE_OR_RETURN(mover_object != nullptr, "The mover has no Jolt object.");
	REQUIRE_OR_RETURN(plank_object != nullptr, "The plank has no Jolt object.");
	REQUIRE_OR_RETURN(area_object != nullptr, "The area has no Jolt object.");
	REQUIRE_OR_RETURN(shapeless_object != nullptr, "The shapeless body has no Jolt object.");
	REQUIRE_OR_RETURN(plank_object->get_jolt_shape() != nullptr, "The plank has no Jolt shape.");
	REQUIRE_OR_RETURN(plank_object->get_jolt_shape()->GetSubType() == JPH::EShapeSubType::OffsetCenterOfMass, "The plank's shape is not an offset centre-of-mass shape.");
	REQUIRE_OR_RETURN(!plank_object->is_optimization_pending(), "The plank's shape starts with an optimization pending.");
	REQUIRE_OR_RETURN(!area_object->is_optimization_pending(), "The area's shape starts with an optimization pending.");

	// The plank is off the origin, so putting its position back through its origin would not be exact; the restore must
	// give back Jolt's saved position and rotation bit for bit.
	// A missing body fails the test where it is found; the origin or identity returned instead is never compared as a pass
	// without that failure.
	const auto plank_position = [&]() {
		const JPH::Body *body = plank_object->get_jolt_body();
		REQUIRE_OR_RETURN_VALUE(body != nullptr, "The plank has no Jolt body.", JPH::RVec3::sZero());
		return body->GetCenterOfMassPosition();
	};
	const auto plank_rotation = [&]() {
		const JPH::Body *body = plank_object->get_jolt_body();
		REQUIRE_OR_RETURN_VALUE(body != nullptr, "The plank has no Jolt body.", JPH::Quat::sIdentity());
		return body->GetRotation();
	};
	const auto check_pending = [&](bool p_pending) {
		CHECK(plank_object->is_optimization_pending() == p_pending);
		CHECK(area_object->is_optimization_pending() == p_pending);
		CHECK((plank_object->get_previous_jolt_shape() != nullptr) == p_pending);
		CHECK((area_object->get_previous_jolt_shape() != nullptr) == p_pending);
		CHECK(mover_object->is_optimization_pending() == p_pending);
		CHECK_FALSE(shapeless_object->is_optimization_pending());
	};

	// For failure reports: Jolt vectors as Godot ones, and the first byte where two snapshots differ (-1 if none, the
	// shorter size if one is a prefix of the other).
	const auto to_vector3 = [](const JPH::RVec3 &p_vector) { return Vector3(real_t(p_vector.GetX()), real_t(p_vector.GetY()), real_t(p_vector.GetZ())); };
	const auto to_vector4 = [](const JPH::Quat &p_quat) { return Vector4(real_t(p_quat.GetX()), real_t(p_quat.GetY()), real_t(p_quat.GetZ()), real_t(p_quat.GetW())); };
	const auto first_difference = [](const PackedByteArray &p_a, const PackedByteArray &p_b) -> int64_t {
		const int64_t size = MIN(p_a.size(), p_b.size());
		for (int64_t i = 0; i < size; i++) {
			if (p_a[i] != p_b[i]) {
				return i;
			}
		}
		return p_a.size() == p_b.size() ? -1 : size;
	};

	const Transform2D plank_scaled = Transform2D(real_t(0.0), plank_origin).scaled_local(Vector2(2, 1));
	const Transform2D area_scaled = Transform2D(real_t(0.0), Vector2(100, 0)).scaled_local(Vector2(2, 1));
	const auto change_scale = [&]() {
		scope.server->body_set_state(plank, PS2DE::BODY_STATE_TRANSFORM, plank_scaled);
		scope.server->area_set_transform(area, area_scaled);
		scope.server->body_set_state(mover, PS2DE::BODY_STATE_TRANSFORM, mover_transform.scaled_local(Vector2(2, 1)));
		check_pending(true);
	};

	SUBCASE("Snapshot with the optimization pending, restored after the step that ran it") {
		change_scale();
		const JPH::RVec3 saved_position = plank_position();
		const JPH::Quat saved_rotation = plank_rotation();
		const PackedByteArray snapshot = jolt->space_snapshot(scope.space);

		// Three objects wait for their optimization at once: the step does them in body ID order in both runs.
		scope.step();
		check_pending(false);
		const PackedByteArray stepped = jolt->space_snapshot(scope.space);

		REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot), "The snapshot was refused.");
		check_pending(true);
		const Vector3 restored_position = to_vector3(plank_position());
		const Vector3 expected_position = to_vector3(saved_position);
		const Vector4 restored_rotation = to_vector4(plank_rotation());
		const Vector4 expected_rotation = to_vector4(saved_rotation);
		const Transform2D restored_transform = scope.get_transform(plank);
		const PackedByteArray restored = jolt->space_snapshot(scope.space);
		const int64_t snapshot_size = snapshot.size();
		const int64_t restored_size = restored.size();
		const int64_t differs_at = first_difference(snapshot, restored);
		CAPTURE(restored_position);
		CAPTURE(expected_position);
		CAPTURE(restored_rotation);
		CAPTURE(expected_rotation);
		CAPTURE(restored_transform);
		CAPTURE(snapshot_size);
		CAPTURE(restored_size);
		CAPTURE(differs_at);
		CHECK(plank_position() == saved_position);
		CHECK(plank_rotation() == saved_rotation);
		CHECK(jolt->space_snapshot(scope.space) == snapshot);

		scope.step();
		check_pending(false);
		CHECK(jolt->space_snapshot(scope.space) == stepped);
	}

	SUBCASE("Snapshot optimized, restored after a scale change before any step") {
		const JPH::RVec3 saved_position = plank_position();
		const JPH::Quat saved_rotation = plank_rotation();
		const PackedByteArray snapshot = jolt->space_snapshot(scope.space);
		change_scale();

		REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot), "The snapshot was refused.");
		check_pending(false);
		const Vector3 restored_position = to_vector3(plank_position());
		const Vector3 expected_position = to_vector3(saved_position);
		const Vector4 restored_rotation = to_vector4(plank_rotation());
		const Vector4 expected_rotation = to_vector4(saved_rotation);
		const Transform2D restored_transform = scope.get_transform(plank);
		const PackedByteArray restored = jolt->space_snapshot(scope.space);
		const int64_t differs_at = first_difference(snapshot, restored);
		CAPTURE(restored_position);
		CAPTURE(expected_position);
		CAPTURE(restored_rotation);
		CAPTURE(expected_rotation);
		CAPTURE(restored_transform);
		CAPTURE(differs_at);
		CHECK(plank_position() == saved_position);
		CHECK(plank_rotation() == saved_rotation);
		CHECK(scope.get_transform(plank).is_equal_approx(Transform2D(real_t(0.0), plank_origin)));
		CHECK(scope.server->area_get_transform(area).is_equal_approx(Transform2D(real_t(0.0), Vector2(100, 0))));
		CHECK(jolt->space_snapshot(scope.space) == snapshot);

		scope.step();
		check_pending(false);
		CHECK(plank_position() == saved_position);
	}

	scope.server->free_rid(area);
}

TEST_CASE("[Modules][JoltPhysics2D] A restored space pairs as the original did") {
	// The broad phase is in the snapshot (tree, leaves, kept rects, pairs, aabb_cache), so a replay makes the same pairs
	// and islands step by step.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	JoltPhysicsServer2D *jolt = JoltPhysicsServer2D::get_singleton();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 2D server exists.");

	scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(0, 40)), scope.rectangle(Vector2(200, 10)));
	const RID circle_shape = scope.circle(real_t(8.0));
	LocalVector<RID> bodies;
	for (int i = 0; i < 6; i++) {
		const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(real_t(-100 + 40 * i), real_t(-20 + 3 * i))), circle_shape);
		scope.server->body_set_state(body, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(real_t(i % 2 == 0 ? 30 : -30), real_t(20)));
		if (i == 2) {
			scope.server->body_set_continuous_collision_detection_mode(body, PS2DE::CCD_MODE_CAST_SHAPE);
		}
		bodies.push_back(body);
	}
	scope.set_default_area(Vector2(0, 1), real_t(98.0), real_t(0.0), real_t(0.0));

	scope.step(20);
	const PackedByteArray snapshot = jolt->space_snapshot(scope.space);
	REQUIRE_OR_RETURN(!snapshot.is_empty(), "The snapshot was not taken.");

	auto run = [&]() {
		Vector<int> record;
		for (int step = 0; step < 90; step++) {
			scope.step();
			record.push_back(scope.server->get_process_info(PS2DE::INFO_COLLISION_PAIRS));
			for (const RID &body : bodies) {
				record.push_back(static_cast<bool>(scope.server->body_get_state(body, PS2DE::BODY_STATE_SLEEPING)) ? 1 : 0);
			}
		}
		return record;
	};

	const Vector<int> first_run = run();
	REQUIRE_OR_RETURN(jolt->space_restore(scope.space, snapshot), "The snapshot was refused.");
	CHECK(jolt->space_snapshot(scope.space) == snapshot);
	CHECK_MESSAGE(run() == first_run, "Pair counts and sleep states match step by step.");

	bool any_pair = false;
	for (int i = 0; i < first_run.size(); i += 7) {
		any_pair = any_pair || first_run[i] > 0;
	}
	CHECK_MESSAGE(any_pair, "The scene makes pairs to compare.");
}

TEST_CASE("[Modules][JoltPhysics2D] Body velocities are not clamped, as in Godot") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	// 1e6 px/s is 10 km/s at 100 px/m and 1000 rad/s is far above any Jolt default limit.
	const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(), scope.circle(real_t(10.0)));
	scope.server->body_set_state(body, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(1.0e6, 0));
	scope.server->body_set_state(body, PS2DE::BODY_STATE_ANGULAR_VELOCITY, real_t(1000.0));
	scope.step(3);

	const Vector2 linear_velocity = scope.server->body_get_state(body, PS2DE::BODY_STATE_LINEAR_VELOCITY);
	const real_t angular_velocity = scope.server->body_get_state(body, PS2DE::BODY_STATE_ANGULAR_VELOCITY);
	CHECK(linear_velocity.x == doctest::Approx(1.0e6).epsilon(1.0e-4));
	CHECK(angular_velocity == doctest::Approx(1000.0).epsilon(1.0e-4));

	const Vector2 origin = scope.get_transform(body).get_origin();
	CHECK(origin.is_finite());
	CHECK(origin.x == doctest::Approx(3.0e6 * STEP).epsilon(1.0e-3));
}

} // namespace TestJolt2DSolverSettings
