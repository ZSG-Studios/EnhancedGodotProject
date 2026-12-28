/**************************************************************************/
/*  test_jolt_2d_scale.h                                                  */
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

// Every transform the server returns carries the scale exactly as set, and every scaled placement uses it (PLAN-B 12,
// object transform scale). Owned by WP1.
namespace TestJolt2DScale {

using namespace TestJolt2D;

TEST_CASE("[Modules][JoltPhysics2D] A scaled area keeps its scale in every result; a rigid body's goes, as in Godot") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	JoltPhysicsServer2D *jolt = JoltPhysicsServer2D::get_singleton();
	REQUIRE_OR_RETURN(jolt != nullptr, "No Jolt Physics 2D server exists.");

	const Vector2 scale(2, 2);

	// Rigid bodies set at scale 2: Godot orthonormalizes a rigid body's transform (GodotBody2D::set_state), so they have
	// none. A shapeless one has a custom centre of mass, which is then not scaled either.
	const RID shapeless = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(-300, 0)).scaled_local(scale));
	scope.server->body_set_param(shapeless, PS2DE::BODY_PARAM_CENTER_OF_MASS, Vector2(5, 0));

	// A moving body, for the move events.
	const RID mover = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(300, 0)).scaled_local(scale), scope.circle(real_t(5.0)));
	jolt->body_set_user_data(mover, 1);
	scope.server->body_set_state(mover, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(30, 0));

	// An area at the origin with scale 2 and point gravity whose local centre is (10, 0): its centre is at (20, 0). A body
	// at (15, 0) is pulled towards +X; ignoring the scale would put the centre at (10, 0) and pull it towards -X.
	const RID area_shape = scope.rectangle(Vector2(50, 50));
	const RID area = scope.server->area_create();
	scope.server->area_add_shape(area, area_shape);
	const Transform2D area_transform = Transform2D(real_t(0.0), Vector2(0, 0)).scaled_local(scale);
	scope.server->area_set_transform(area, area_transform);
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_GRAVITY_OVERRIDE_MODE, PS2DE::AREA_SPACE_OVERRIDE_REPLACE);
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_GRAVITY_IS_POINT, true);
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_GRAVITY_POINT_UNIT_DISTANCE, real_t(0.0));
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_GRAVITY_VECTOR, Vector2(10, 0));
	scope.server->area_set_param(area, PS2DE::AREA_PARAM_GRAVITY, real_t(100.0));
	scope.server->area_set_space(area, scope.space);

	const RID pulled = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(15, 0)), scope.circle(real_t(2.0)));

	scope.step(2);

	SUBCASE("The area's transform reads back with its scale") {
		CHECK(scope.server->area_get_transform(area).is_equal_approx(area_transform));
	}

	SUBCASE("Move events carry the rigid body's transform, without the scale it was set with") {
		const Array events = jolt->space_get_body_move_events(scope.space);
		bool found = false;
		for (int i = 0; i + 1 < events.size(); i += 2) {
			if (events[i].get_type() == Variant::INT && int(events[i]) == 1) {
				const Transform2D event_transform = events[i + 1];
				CHECK(is_near(event_transform.get_scale(), Vector2(1, 1), real_t(1.0e-4)));
				CHECK(event_transform.is_equal_approx(Transform2D(scope.server->body_get_state(mover, PS2DE::BODY_STATE_TRANSFORM))));
				found = true;
			}
		}
		CHECK(found);
	}

	SUBCASE("A shapeless rigid body's custom centre of mass is not scaled") {
		PhysicsDirectBodyState2D *state = scope.server->body_get_direct_state(shapeless);
		REQUIRE_OR_RETURN(state != nullptr, "The body has no direct state.");
		CHECK(is_near(state->get_center_of_mass(), Vector2(5, 0), real_t(1.0e-3)));
		CHECK(is_near(state->get_center_of_mass_local(), Vector2(5, 0), real_t(1.0e-3)));
	}

	SUBCASE("Point gravity is centred with the area's scale") {
		PhysicsDirectBodyState2D *state = scope.server->body_get_direct_state(pulled);
		REQUIRE_OR_RETURN(state != nullptr, "The body has no direct state.");
		CHECK(is_near(state->get_total_gravity(), Vector2(100, 0), real_t(1.0e-2)));
	}

	scope.server->free_rid(area);
}

TEST_CASE("[Modules][JoltPhysics2D] A rotated rigid body set with non-uniform or negative scale keeps only its rotation and origin") {
	const Vector2 scales[] = { Vector2(2, 1), Vector2(-2, 1), Vector2(1, -3) };

	for (const Vector2 &scale : scales) {
		ServerScope scope;
		REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

		// A rectangle 25 px off the origin, so the centre of mass is off it too.
		const Transform2D transform = Transform2D(real_t(0.5), Vector2(40, -30)).scaled_local(scale);
		const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, transform, scope.rectangle(Vector2(10, 5)), Transform2D(real_t(0.0), Vector2(25, 0)));
		// GodotBody2D::set_state orthonormalizes a rigid body's transform: the scale goes, and a negative one stays only as
		// a reflection until the body is integrated, which leaves its rotation and origin.
		const Transform2D orthonormal = transform.orthonormalized();
		CHECK(scope.get_transform(body).is_equal_approx(orthonormal));

		scope.step();

		const Transform2D integrated(orthonormal.get_rotation(), orthonormal.get_origin());
		CHECK(scope.get_transform(body).is_equal_approx(integrated));

		PhysicsDirectBodyState2D *state = scope.server->body_get_direct_state(body);
		REQUIRE_OR_RETURN(state != nullptr, "The body has no direct state.");
		CHECK(is_near(state->get_center_of_mass(), integrated.basis_xform(Vector2(25, 0)), real_t(1.0e-2)));
		CHECK(is_near(state->get_center_of_mass_local(), Vector2(25, 0), real_t(1.0e-2)));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] A skewed body or shape collides as the parallelogram Godot places") {
	// A skew of 45 degrees: Godot maps (x, y) to (x + y, y), so the 10 px half-extent square covers x in [y - 10, y + 10].
	// A ray down at x = 15 enters it through the right edge at y = 5; the unskewed square is never reached.
	const Transform2D skew(Vector2(1, 0), Vector2(1, 1), Vector2());

	for (int skew_on_shape = 0; skew_on_shape < 2; skew_on_shape++) {
		CAPTURE(skew_on_shape);
		ServerScope scope;
		REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

		const Transform2D body_transform = skew_on_shape ? Transform2D() : skew;
		const Transform2D shape_transform = skew_on_shape ? skew : Transform2D();
		const RID body = scope.add_body(PS2DE::BODY_MODE_STATIC, body_transform, scope.rectangle(Vector2(10, 10)), shape_transform);
		scope.step();

		// The skew reads back as set, with no warning or change.
		CHECK(scope.get_transform(body).is_equal_approx(body_transform));
		CHECK(Transform2D(scope.server->body_get_shape_transform(body, 0)).is_equal_approx(shape_transform));

		PhysicsDirectSpaceState2D *state = scope.server->space_get_direct_state(scope.space);
		REQUIRE_OR_RETURN(state != nullptr, "The Jolt Physics 2D space has no direct state.");

		PS2DT::RayParameters parameters;
		parameters.from = Vector2(15, -50);
		parameters.to = Vector2(15, 50);
		PS2DT::RayResult result;
		REQUIRE_OR_RETURN(state->intersect_ray(parameters, result), "The ray reported no hit.");
		CHECK(is_near(result.position, Vector2(15, 5), real_t(1.0e-2)));
		CHECK(is_near(result.normal, Vector2(1, -1).normalized(), real_t(1.0e-3)));

		// At x = 5 the square's top edge would be hit at y = -10; the parallelogram's right edge comes first at y = -5.
		parameters.from = Vector2(5, -50);
		parameters.to = Vector2(5, 50);
		REQUIRE_OR_RETURN(state->intersect_ray(parameters, result), "The ray reported no hit.");
		CHECK(is_near(result.position, Vector2(5, -5), real_t(1.0e-2)));
	}
}

} // namespace TestJolt2DScale
