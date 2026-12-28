/**************************************************************************/
/*  test_jolt_2d_shapes.h                                                 */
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

#include "../2d/jolt_physics_server_2d.h"
#include "../2d/shapes/jolt_shape_2d.h"

#include "servers/physics_2d/direct_states/physics_direct_body_state_2d.h"

// T-SH1 … T-SH8 (PLAN-B 9): the 2D shapes, their contacts and their mass. Owned by WP2.
namespace TestJolt2DShapes {

using namespace TestJolt2D;

inline RID make_shape(ServerScope &p_scope, PS2DE::ShapeType p_type, const Variant &p_data) {
	RID shape;
	switch (p_type) {
		case PS2DE::SHAPE_WORLD_BOUNDARY:
			shape = p_scope.server->world_boundary_shape_create();
			break;
		case PS2DE::SHAPE_SEPARATION_RAY:
			shape = p_scope.server->separation_ray_shape_create();
			break;
		case PS2DE::SHAPE_SEGMENT:
			shape = p_scope.server->segment_shape_create();
			break;
		case PS2DE::SHAPE_CIRCLE:
			shape = p_scope.server->circle_shape_create();
			break;
		case PS2DE::SHAPE_RECTANGLE:
			shape = p_scope.server->rectangle_shape_create();
			break;
		case PS2DE::SHAPE_CAPSULE:
			shape = p_scope.server->capsule_shape_create();
			break;
		case PS2DE::SHAPE_CONVEX_POLYGON:
			shape = p_scope.server->convex_polygon_shape_create();
			break;
		case PS2DE::SHAPE_CONCAVE_POLYGON:
			shape = p_scope.server->concave_polygon_shape_create();
			break;
		case PS2DE::SHAPE_CUSTOM:
			break;
	}

	REQUIRE_OR_RETURN_VALUE(shape.is_valid(), "The shape was not made.", RID());
	p_scope.server->shape_set_data(shape, p_data);
	p_scope.shapes.push_back(shape);
	return shape;
}

inline RID make_ray(ServerScope &p_scope, real_t p_length, bool p_slide_on_slope) {
	Dictionary data;
	data["length"] = p_length;
	data["slide_on_slope"] = p_slide_on_slope;
	return make_shape(p_scope, PS2DE::SHAPE_SEPARATION_RAY, data);
}

// One contact pair from shape_collide, or none.
struct Contact {
	bool hit = false;
	int count = 0;
	Vector2 point_a;
	Vector2 point_b;
};

inline Contact collide(ServerScope &p_scope, RID p_shape_a, const Transform2D &p_transform_a, RID p_shape_b, const Transform2D &p_transform_b, const Vector2 &p_motion_a = Vector2(), const Vector2 &p_motion_b = Vector2()) {
	Vector2 results[16];
	Contact contact;
	contact.hit = p_scope.server->shape_collide(p_shape_a, p_transform_a, p_motion_a, p_shape_b, p_transform_b, p_motion_b, results, 8, contact.count);
	if (contact.count > 0) {
		contact.point_a = results[0];
		contact.point_b = results[1];
	}
	return contact;
}

inline PackedVector2Array make_points(std::initializer_list<Vector2> p_points) {
	PackedVector2Array points;
	for (const Vector2 &point : p_points) {
		points.push_back(point);
	}
	return points;
}

TEST_CASE("[Modules][JoltPhysics2D] T-SH1 Shape data round-trips exactly") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	Array capsule_array;
	capsule_array.push_back(real_t(30.0));
	capsule_array.push_back(real_t(5.0));

	Array boundary;
	boundary.push_back(Vector2(0, -1));
	boundary.push_back(real_t(-12.5));

	Dictionary ray;
	ray["length"] = real_t(20.0);
	ray["slide_on_slope"] = true;

	const struct {
		PS2DE::ShapeType type;
		Variant data;
	} cases[] = {
		{ PS2DE::SHAPE_CIRCLE, real_t(12.5) },
		{ PS2DE::SHAPE_RECTANGLE, Vector2(real_t(10.25), real_t(20.5)) },
		{ PS2DE::SHAPE_CAPSULE, Vector2(real_t(5.0), real_t(30.0)) },
		{ PS2DE::SHAPE_CAPSULE, capsule_array },
		{ PS2DE::SHAPE_CONVEX_POLYGON, make_points({ Vector2(0, 0), Vector2(20, 0), Vector2(25, 10), Vector2(-3, 12) }) },
		{ PS2DE::SHAPE_CONCAVE_POLYGON, make_points({ Vector2(0, 0), Vector2(20, 0), Vector2(20, 0), Vector2(30, -10) }) },
		{ PS2DE::SHAPE_SEGMENT, Rect2(Vector2(-5, 1), Vector2(7, 9)) },
		{ PS2DE::SHAPE_WORLD_BOUNDARY, boundary },
		{ PS2DE::SHAPE_SEPARATION_RAY, ray },
	};

	for (const auto &test_case : cases) {
		const RID shape = make_shape(scope, test_case.type, test_case.data);
		CHECK(scope.server->shape_get_type(shape) == test_case.type);
		CHECK_MESSAGE(scope.server->shape_get_data(shape) == test_case.data, vformat("Shape type %d.", static_cast<int>(test_case.type)));
	}

	SUBCASE("The legacy convex polygon form keeps its points") {
		PackedRealArray legacy;
		const real_t values[] = { 0, 0, 0, -1, 10, 0, 1, 0, 0, 10, -1, 0 };
		for (const real_t value : values) {
			legacy.push_back(value);
		}

		const RID shape = make_shape(scope, PS2DE::SHAPE_CONVEX_POLYGON, legacy);
		CHECK(scope.server->shape_get_data(shape) == Variant(make_points({ Vector2(0, 0), Vector2(10, 0), Vector2(0, 10) })));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-SH2 A circle rests on a world boundary") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));

	// The boundary holds the points with (0, -1) · p = -500, that is y = 500; below it (y > 500) is solid.
	Array boundary;
	boundary.push_back(Vector2(0, -1));
	boundary.push_back(real_t(-500.0));
	const RID boundary_shape = make_shape(scope, PS2DE::SHAPE_WORLD_BOUNDARY, boundary);
	scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), boundary_shape);

	const RID circle_shape = scope.circle(real_t(10.0));
	const RID circle = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(0, 400)), circle_shape);

	scope.step(180);

	CHECK(is_near(scope.get_transform(circle).get_origin().y, real_t(490.0), real_t(0.5)));

	SUBCASE("The contact normal is the boundary normal") {
		const Contact contact = collide(scope, circle_shape, Transform2D(real_t(0.0), Vector2(0, 495)), boundary_shape, Transform2D());
		REQUIRE_OR_RETURN(contact.hit, "The shapes reported no collision.");
		REQUIRE_OR_RETURN(contact.count > 0, "The collision reported no contact points.");
		CHECK(is_near(contact.point_a, Vector2(0, 505)));
		CHECK(is_near(contact.point_b, Vector2(0, 500)));
		CHECK(is_near((contact.point_b - contact.point_a).normalized(), Vector2(0, -1), real_t(1e-4)));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-SH3 Rectangle corners are rounded by at most 1 px") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID box = scope.rectangle(Vector2(50, 50));
	const RID probe = scope.circle(real_t(2.0));

	// The probe overlaps the corner (50, 50) along the diagonal. The point it reports on the box is on the rounded
	// corner; its distance from the sharp corner is the rounding.
	const Contact contact = collide(scope, probe, Transform2D(real_t(0.0), Vector2(real_t(50.5), real_t(50.5))), box, Transform2D());
	REQUIRE_OR_RETURN(contact.hit, "The shapes reported no collision.");
	REQUIRE_OR_RETURN(contact.count > 0, "The collision reported no contact points.");
	CHECK(contact.point_b.distance_to(Vector2(50, 50)) <= real_t(1.0));

	// A probe beyond the rounding misses.
	CHECK_FALSE(collide(scope, probe, Transform2D(real_t(0.0), Vector2(real_t(52.5), real_t(52.5))), box, Transform2D()).hit);
}

TEST_CASE("[Modules][JoltPhysics2D] T-SH4 A concave polygon collides from both sides of a segment") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID floor = make_shape(scope, PS2DE::SHAPE_CONCAVE_POLYGON, make_points({ Vector2(-100, 0), Vector2(100, 0), Vector2(100, 0), Vector2(100, 100) }));
	const RID box = scope.rectangle(Vector2(10, 10));

	SUBCASE("From above") {
		const Contact contact = collide(scope, box, Transform2D(real_t(0.0), Vector2(0, -8)), floor, Transform2D());
		REQUIRE_OR_RETURN(contact.hit, "The shapes reported no collision.");
		REQUIRE_OR_RETURN(contact.count > 0, "The collision reported no contact points.");
		CHECK(contact.point_b.y - contact.point_a.y < real_t(0.0));
	}

	SUBCASE("From below") {
		const Contact contact = collide(scope, box, Transform2D(real_t(0.0), Vector2(0, 8)), floor, Transform2D());
		REQUIRE_OR_RETURN(contact.hit, "The shapes reported no collision.");
		REQUIRE_OR_RETURN(contact.count > 0, "The collision reported no contact points.");
		CHECK(contact.point_b.y - contact.point_a.y > real_t(0.0));
	}

	SUBCASE("From either side of the second segment") {
		CHECK(collide(scope, box, Transform2D(real_t(0.0), Vector2(108, 50)), floor, Transform2D()).hit);
		CHECK(collide(scope, box, Transform2D(real_t(0.0), Vector2(92, 50)), floor, Transform2D()).hit);
	}

	SUBCASE("Two concave polygons never collide, as in Godot") {
		CHECK_FALSE(collide(scope, floor, Transform2D(real_t(0.0), Vector2(1, 1)), floor, Transform2D()).hit);
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-SH5 A box slides over collinear segments without bumping") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));

	PackedVector2Array segments;
	for (int i = 0; i < 32; i++) {
		segments.push_back(Vector2(real_t(-320 + i * 20), real_t(0.0)));
		segments.push_back(Vector2(real_t(-300 + i * 20), real_t(0.0)));
	}

	const RID floor_shape = make_shape(scope, PS2DE::SHAPE_CONCAVE_POLYGON, segments);
	const RID floor = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), floor_shape);
	scope.server->body_set_param(floor, PS2DE::BODY_PARAM_FRICTION, real_t(0.0));

	const RID box = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(-280, -10)), scope.rectangle(Vector2(10, 10)));
	scope.server->body_set_param(box, PS2DE::BODY_PARAM_FRICTION, real_t(0.0));

	// Let it settle, then push it along the floor.
	scope.step(30);
	scope.server->body_set_state(box, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(300, 0));

	real_t max_vertical_speed = real_t(0.0);
	for (int i = 0; i < 90; i++) {
		scope.step();
		max_vertical_speed = MAX(max_vertical_speed, Math::abs(scope.get_linear_velocity(box).y));
	}

	CHECK(max_vertical_speed < real_t(1.0));
	CHECK(scope.get_transform(box).get_origin().x > real_t(100.0));
}

TEST_CASE("[Modules][JoltPhysics2D] T-SH6 A segment collides like Godot's segment") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID segment = make_shape(scope, PS2DE::SHAPE_SEGMENT, Rect2(Vector2(-50, 0), Vector2(50, 0)));

	// The segment is a convex shape with no thickness, so unlike the mesh planned in PLAN-B 5.1 it also meets segments
	// and concave polygons, as GodotPhysics2D's segment does.
	CHECK(collide(scope, scope.circle(real_t(5.0)), Transform2D(real_t(0.0), Vector2(10, 4)), segment, Transform2D()).hit);
	CHECK_FALSE(collide(scope, scope.circle(real_t(5.0)), Transform2D(real_t(0.0), Vector2(10, 6)), segment, Transform2D()).hit);

	const RID crossing = make_shape(scope, PS2DE::SHAPE_SEGMENT, Rect2(Vector2(0, -50), Vector2(0, 50)));
	CHECK(collide(scope, segment, Transform2D(), crossing, Transform2D(real_t(0.0), Vector2(10, 0))).hit);

	const RID concave = make_shape(scope, PS2DE::SHAPE_CONCAVE_POLYGON, make_points({ Vector2(0, -50), Vector2(0, 50) }));
	CHECK(collide(scope, segment, Transform2D(), concave, Transform2D(real_t(0.0), Vector2(10, 0))).hit);

	SUBCASE("A segment on a dynamic body rests on the floor") {
		scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));
		scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(0, 100)), scope.rectangle(Vector2(200, 10)));
		const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(0, 0)), segment);

		scope.step(120);

		CHECK(is_near(scope.get_transform(body).get_origin().y, real_t(90.0), real_t(1.0)));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-SH7 A separation ray stands on a slope") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	// A 30-degree slope: a large box rotated so its top face rises to the right.
	const RID slope_shape = scope.rectangle(Vector2(400, 20));
	const Transform2D slope_transform(real_t(-Math::PI / 6.0), Vector2(0, 100));

	SUBCASE("Without slide_on_slope the contact is along the ray") {
		const RID ray = make_ray(scope, real_t(50.0), false);
		const Contact contact = collide(scope, ray, Transform2D(real_t(0.0), Vector2(0, 40)), slope_shape, slope_transform);
		REQUIRE_OR_RETURN(contact.hit, "The shapes reported no collision.");
		REQUIRE_OR_RETURN(contact.count > 0, "The collision reported no contact points.");
		CHECK(is_near(contact.point_a, Vector2(0, 90)));
		CHECK(is_near(contact.point_b.x, real_t(0.0)));
		CHECK(contact.point_b.y < contact.point_a.y);
	}

	SUBCASE("With slide_on_slope the contact is along the surface normal") {
		const RID ray = make_ray(scope, real_t(50.0), true);
		const Contact contact = collide(scope, ray, Transform2D(real_t(0.0), Vector2(0, 40)), slope_shape, slope_transform);
		REQUIRE_OR_RETURN(contact.hit, "The shapes reported no collision.");
		REQUIRE_OR_RETURN(contact.count > 0, "The collision reported no contact points.");
		const Vector2 surface_normal = slope_transform.basis_xform(Vector2(0, -1)).normalized();
		CHECK(is_near((contact.point_b - contact.point_a).normalized(), surface_normal, real_t(1e-3)));
	}

	SUBCASE("A ray that starts inside a shape has no contact") {
		const RID ray = make_ray(scope, real_t(50.0), false);
		CHECK_FALSE(collide(scope, ray, Transform2D(real_t(0.0), Vector2(0, 100)), slope_shape, slope_transform).hit);
	}

	SUBCASE("A body on the ray does not drift sideways") {
		scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));
		const RID slope = scope.add_body(PS2DE::BODY_MODE_STATIC, slope_transform, slope_shape);
		scope.server->body_set_param(slope, PS2DE::BODY_PARAM_FRICTION, real_t(0.0));

		const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(0, 40)), make_ray(scope, real_t(50.0), false));
		scope.server->body_set_param(body, PS2DE::BODY_PARAM_FRICTION, real_t(0.0));
		scope.server->body_set_mode(body, PS2DE::BODY_MODE_RIGID_LINEAR);

		scope.step(120);

		CHECK(is_near(scope.get_transform(body).get_origin().x, real_t(0.0), real_t(0.5)));
	}

	SUBCASE("A ray inside a slope pushes its body along the slope's normal with slide_on_slope, and back along the ray without") {
		// GodotCollisionSolver2D::solve_separation_ray (godot_collision_solver_2d.cpp:79-136 before 858acc2f0): with
		// slide_on_slope the contact runs along the surface normal, without it along the ray. With no gravity, the body
		// moves out of the slope in that direction. The ray ends 2 px inside the surface, along the ray; with slide_on_slope
		// upstream puts that whole length along the normal (support_A + |B - A| * n, :123-126). Both are past the
		// penetration slop.
		const real_t surface_y = real_t(100.0) - real_t(20.0) / Math::cos(real_t(Math::PI / 6.0));
		const Vector2 start(real_t(0.0), surface_y - real_t(48.0));
		const Vector2 surface_normal = slope_transform.basis_xform(Vector2(0, -1)).normalized();
		scope.add_body(PS2DE::BODY_MODE_STATIC, slope_transform, slope_shape);

		for (int slide = 0; slide < 2; slide++) {
			const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), start), make_ray(scope, real_t(50.0), slide == 1));
			scope.server->body_set_mode(body, PS2DE::BODY_MODE_RIGID_LINEAR);
			scope.step(60);

			const Vector2 moved = scope.get_transform(body).get_origin() - start;
			const Vector2 expected = slide == 1 ? surface_normal : Vector2(0, -1);
			CAPTURE(slide);
			CAPTURE(moved);
			CAPTURE(expected);
			CHECK(moved.length() > real_t(0.25));
			CHECK(is_near(moved.normalized(), expected, real_t(0.05)));

			scope.server->free_rid(body);
			scope.bodies.erase(body); // The scope would free it again.
		}
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-SH8 Automatic inertia uses Godot's 2D formulas") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const auto inertia_of = [&scope](const LocalVector<RID> &p_shapes, const LocalVector<Vector2> &p_offsets) {
		const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D());
		for (uint32_t i = 0; i < p_shapes.size(); i++) {
			scope.server->body_add_shape(body, p_shapes[i], Transform2D(real_t(0.0), p_offsets[i]));
		}
		scope.server->body_set_param(body, PS2DE::BODY_PARAM_MASS, real_t(2.0));
		scope.step();

		const PhysicsDirectBodyState2D *state = scope.server->body_get_direct_state(body);
		REQUIRE_OR_RETURN_VALUE(state != nullptr, "The body has no direct state.", real_t(0.0));
		const real_t inverse_inertia = state->get_inverse_inertia();
		REQUIRE_OR_RETURN_VALUE(inverse_inertia > real_t(0.0), "The body has no inverse inertia.", real_t(0.0));
		return real_t(1.0) / inverse_inertia;
	};

	// Mass 2 in each case.
	CHECK(inertia_of({ scope.circle(real_t(10.0)) }, { Vector2() }) == doctest::Approx(100.0).epsilon(1e-3)); // m (a² + b²) / 4
	CHECK(inertia_of({ scope.rectangle(Vector2(10, 5)) }, { Vector2() }) == doctest::Approx(2.0 * 500.0 / 12.0).epsilon(1e-3)); // m (w² + h²) / 12

	Array capsule;
	capsule.push_back(real_t(30.0));
	capsule.push_back(real_t(5.0));
	CHECK(inertia_of({ make_shape(scope, PS2DE::SHAPE_CAPSULE, capsule) }, { Vector2() }) == doctest::Approx(2.0 * 1000.0 / 12.0).epsilon(1e-3));

	const RID convex = make_shape(scope, PS2DE::SHAPE_CONVEX_POLYGON, make_points({ Vector2(-10, -5), Vector2(10, -5), Vector2(10, 5), Vector2(-10, 5) }));
	CHECK(inertia_of({ convex }, { Vector2() }) == doctest::Approx(2.0 * 500.0 / 12.0).epsilon(1e-3));

	// Two equal circles share the mass and add the parallel-axis term: 2 × (1 × 200 / 4 + 1 × 20²) = 900.
	const RID circle = scope.circle(real_t(10.0));
	CHECK(inertia_of({ circle, circle }, { Vector2(-20, 0), Vector2(20, 0) }) == doctest::Approx(900.0).epsilon(1e-3));
}

TEST_CASE("[Modules][JoltPhysics2D] Shape scale and motion in shape_collide") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID circle = scope.circle(real_t(10.0));
	const RID probe = scope.circle(real_t(0.5));

	SUBCASE("A scaled rectangle keeps its aspect") {
		const RID box = scope.rectangle(Vector2(10, 10));
		const Transform2D scaled = Transform2D().scaled(Vector2(3, 1));
		CHECK(collide(scope, probe, Transform2D(real_t(0.0), Vector2(real_t(29.8), 0)), box, scaled).hit);
		CHECK_FALSE(collide(scope, probe, Transform2D(real_t(0.0), Vector2(0, 11)), box, scaled).hit);
	}

	SUBCASE("Motion sweeps the shape") {
		const Transform2D start(real_t(0.0), Vector2(-50, 0));
		CHECK_FALSE(collide(scope, circle, start, circle, Transform2D()).hit);
		CHECK(collide(scope, circle, start, circle, Transform2D(), Vector2(100, 0)).hit);
		CHECK_FALSE(collide(scope, circle, start, circle, Transform2D(), Vector2(-100, 0)).hit);
	}

	SUBCASE("Motion along a separation ray lengthens it") {
		const RID ray = make_ray(scope, real_t(10.0), false);
		const RID box = scope.rectangle(Vector2(50, 10));
		const Transform2D box_transform(real_t(0.0), Vector2(0, 40));
		CHECK_FALSE(collide(scope, ray, Transform2D(), box, box_transform).hit);
		CHECK(collide(scope, ray, Transform2D(), box, box_transform, Vector2(0, 25)).hit);
	}

	SUBCASE("A separation ray ignores the other shape's motion") {
		// GodotCollisionSolver2D::solve_separation_ray takes only the ray's motion.
		const RID ray = make_ray(scope, real_t(10.0), false);
		const RID box = scope.rectangle(Vector2(50, 10));
		const Transform2D box_transform(real_t(0.0), Vector2(0, 40));
		CHECK_FALSE(collide(scope, ray, Transform2D(), box, box_transform, Vector2(), Vector2(0, -25)).hit);
		CHECK_FALSE(collide(scope, box, box_transform, ray, Transform2D(), Vector2(0, -25)).hit);
	}
}

TEST_CASE("[Modules][JoltPhysics2D] Contacts stay in the plane when an overlap is deeper than the shapes are thick") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	// The prisms are 2 m (200 px) thick. These boxes overlap by 300 px along X and 1000 px along Y, so the shortest way
	// out of the 3D overlap would be along Z, through the prism caps.
	const RID box = scope.rectangle(Vector2(500, 500));

	Vector2 results[16];
	int count = 0;
	REQUIRE_OR_RETURN(scope.server->shape_collide(box, Transform2D(), Vector2(), box, Transform2D(real_t(0.0), Vector2(700, 0)), Vector2(), results, 8, count), "The shapes reported no collision.");
	REQUIRE_OR_RETURN(count > 0, "The collision reported no contact points.");

	for (int i = 0; i < count; i++) {
		const Vector2 separation = results[i * 2 + 1] - results[i * 2 + 0];
		CHECK(is_near(Math::abs(separation.x), real_t(300.0), real_t(1.0)));
		CHECK(is_near(separation.y, real_t(0.0), real_t(1.0)));
	}
}

// The distance between the two points of the first contact pair: the depth for a pair with one contact.
inline real_t contact_depth(const Contact &p_contact) {
	return (p_contact.point_b - p_contact.point_a).length();
}

TEST_CASE("[Modules][JoltPhysics2D] Shapes collide under their full transform as in Godot") {
	// Expected numbers are GodotPhysics2D's: GodotCircleShape2D and GodotCapsuleShape2D project through the whole 2x2
	// part of the transform (an ellipse for a circle), polygons map their points, a segment maps its two points, and a
	// world boundary goes through the mapped point normal * d.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID probe = scope.circle(real_t(0.5));

	SUBCASE("A circle under a non-uniform scale is an ellipse") {
		const RID circle = scope.circle(real_t(10.0));
		const Transform2D scaled = Transform2D().scaled(Vector2(2, 1));

		// Half axes 20 along X and 10 along Y.
		CHECK(collide(scope, probe, Transform2D(real_t(0.0), Vector2(real_t(20.3), 0)), circle, scaled).hit);
		CHECK_FALSE(collide(scope, probe, Transform2D(real_t(0.0), Vector2(21, 0)), circle, scaled).hit);
		CHECK(collide(scope, probe, Transform2D(real_t(0.0), Vector2(0, real_t(10.3))), circle, scaled).hit);
		CHECK_FALSE(collide(scope, probe, Transform2D(real_t(0.0), Vector2(0, 11)), circle, scaled).hit);

		// A wide box 2 px into the top of the ellipse: Godot's half width along Y is r * |A^T n| = 10.
		const RID box = scope.rectangle(Vector2(100, 10));
		const Contact contact = collide(scope, box, Transform2D(real_t(0.0), Vector2(0, 18)), circle, scaled);
		REQUIRE_OR_RETURN(contact.hit, "The shapes reported no collision.");
		CHECK(is_near(contact_depth(contact), real_t(2.0), real_t(0.02)));
	}

	SUBCASE("A capsule under a non-uniform scale is stretched") {
		const RID capsule = make_shape(scope, PS2DE::SHAPE_CAPSULE, Vector2(10, 40));
		const Transform2D scaled = Transform2D().scaled(Vector2(1, 2));

		// Half width 10, half height 40.
		CHECK(collide(scope, probe, Transform2D(real_t(0.0), Vector2(real_t(10.3), 0)), capsule, scaled).hit);
		CHECK_FALSE(collide(scope, probe, Transform2D(real_t(0.0), Vector2(11, 0)), capsule, scaled).hit);
		CHECK(collide(scope, probe, Transform2D(real_t(0.0), Vector2(0, real_t(40.3))), capsule, scaled).hit);
		CHECK_FALSE(collide(scope, probe, Transform2D(real_t(0.0), Vector2(0, 41)), capsule, scaled).hit);
	}

	// A skew of 45 degrees: the Y axis is (1, 1).
	const Transform2D skewed(Vector2(1, 0), Vector2(1, 1), Vector2());

	SUBCASE("A skewed rectangle is a parallelogram") {
		// Corners (-20, -10), (0, -10), (20, 10) and (0, 10): the bottom edge (y = 10) runs from x = 0 to x = 20.
		const RID box = scope.rectangle(Vector2(10, 10));
		const Contact contact = collide(scope, probe, Transform2D(real_t(0.0), Vector2(15, real_t(10.3))), box, skewed);
		REQUIRE_OR_RETURN(contact.hit, "The shapes reported no collision.");
		CHECK(is_near(contact_depth(contact), real_t(0.2), real_t(0.02)));
		CHECK_FALSE(collide(scope, probe, Transform2D(real_t(0.0), Vector2(-15, real_t(10.3))), box, skewed).hit);
	}

	SUBCASE("A skewed convex polygon maps its points") {
		const RID polygon = make_shape(scope, PS2DE::SHAPE_CONVEX_POLYGON, make_points({ Vector2(-10, -10), Vector2(10, -10), Vector2(10, 10), Vector2(-10, 10) }));
		CHECK(collide(scope, probe, Transform2D(real_t(0.0), Vector2(15, real_t(10.3))), polygon, skewed).hit);
		CHECK_FALSE(collide(scope, probe, Transform2D(real_t(0.0), Vector2(-15, real_t(10.3))), polygon, skewed).hit);
	}

	SUBCASE("A skewed circle is an ellipse") {
		// Godot's support along +X is A * r * normalize(A^T (1, 0)) = (2, 1) * 10 / sqrt(2): x = 14.14 at y = 7.07.
		const RID circle = scope.circle(real_t(10.0));
		const real_t support_y = real_t(10.0 / Math::SQRT2);
		CHECK(collide(scope, probe, Transform2D(real_t(0.0), Vector2(real_t(14.4), support_y)), circle, skewed).hit);
		CHECK_FALSE(collide(scope, probe, Transform2D(real_t(0.0), Vector2(15, support_y)), circle, skewed).hit);
	}

	SUBCASE("A segment has no thickness") {
		// Godot reports a circle of radius 5 whose centre is 4 px from the line as 1 px deep.
		const RID segment = make_shape(scope, PS2DE::SHAPE_SEGMENT, Rect2(Vector2(-50, 0), Vector2(50, 0)));
		const Contact contact = collide(scope, scope.circle(real_t(5.0)), Transform2D(real_t(0.0), Vector2(10, 4)), segment, Transform2D());
		REQUIRE_OR_RETURN(contact.hit, "The shapes reported no collision.");
		CHECK(is_near(contact_depth(contact), real_t(1.0), real_t(0.01)));

		// Under the skew the vertical segment (0, -50) to (0, 50) becomes the diagonal from (-50, -50) to (50, 50).
		const RID vertical = make_shape(scope, PS2DE::SHAPE_SEGMENT, Rect2(Vector2(0, -50), Vector2(0, 50)));
		const Contact diagonal = collide(scope, scope.circle(real_t(5.0)), Transform2D(real_t(0.0), Vector2(0, real_t(4.0 * Math::SQRT2))), vertical, skewed);
		REQUIRE_OR_RETURN(diagonal.hit, "The shapes reported no collision.");
		CHECK(is_near(contact_depth(diagonal), real_t(1.0), real_t(0.01)));
	}

	SUBCASE("A world boundary with a normal that is not a unit vector") {
		// Normal (0, -2) and d = 10: Godot's line goes through (0, -20), not 5 px from the origin.
		Array data;
		data.push_back(Vector2(0, -2));
		data.push_back(real_t(10.0));
		const RID boundary = make_shape(scope, PS2DE::SHAPE_WORLD_BOUNDARY, data);
		CHECK(collide(scope, probe, Transform2D(real_t(0.0), Vector2(0, real_t(-20.3))), boundary, Transform2D()).hit);
		CHECK_FALSE(collide(scope, probe, Transform2D(real_t(0.0), Vector2(0, -21)), boundary, Transform2D()).hit);
	}

	SUBCASE("A separation ray reaches along the Y column of its transform") {
		// solve_separation_ray casts from the origin to the origin + Y column * length: 3 * 10 = 30 px here.
		const RID ray = make_ray(scope, real_t(10.0), false);
		const RID box = scope.rectangle(Vector2(50, 10));
		const Transform2D box_transform(real_t(0.0), Vector2(0, 35));
		CHECK_FALSE(collide(scope, ray, Transform2D(), box, box_transform).hit);
		CHECK(collide(scope, ray, Transform2D().scaled(Vector2(1, 3)), box, box_transform).hit);
	}
}

TEST_CASE("[Modules][JoltPhysics2D] Shape bounds are Godot's broad-phase bounds") {
	// GodotCollisionObject2D::_update_shapes maps GodotShape2D::get_aabb() through body * shape transform.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
	// scope.server is the PhysicsServer2DWrapMT around the Jolt server; the C++ singleton is the newest Jolt server, this
	// scope's.
	const JoltPhysicsServer2D *server = JoltPhysicsServer2D::get_singleton();
	REQUIRE_OR_RETURN(server != nullptr, "The Jolt Physics 2D server has no C++ singleton.");

	SUBCASE("A rectangle under a rotation of 45 degrees") {
		const JoltShape2D *box = server->get_shape(scope.rectangle(Vector2(10, 10)));
		REQUIRE_OR_RETURN(box != nullptr, "The rectangle has no Jolt shape.");
		const Rect2 aabb = box->get_godot_aabb(Transform2D(real_t(Math::PI / 4.0), Vector2(100, 50)));
		const real_t half = real_t(10.0 * Math::SQRT2);
		CHECK(is_near(aabb.position, Vector2(100 - half, 50 - half), real_t(1.0e-3)));
		CHECK(is_near(aabb.size, Vector2(2 * half, 2 * half), real_t(1.0e-3)));
	}

	SUBCASE("A capsule has no convex radius around it") {
		const JoltShape2D *capsule = server->get_shape(make_shape(scope, PS2DE::SHAPE_CAPSULE, Vector2(5, 30)));
		REQUIRE_OR_RETURN(capsule != nullptr, "The capsule has no Jolt shape.");
		CHECK(capsule->get_godot_aabb(Transform2D(real_t(0.0), Vector2(1, 2))) == Rect2(-4, -13, 10, 30));
	}

	SUBCASE("A horizontal segment is 0.001 px tall") {
		const JoltShape2D *segment = server->get_shape(make_shape(scope, PS2DE::SHAPE_SEGMENT, Rect2(Vector2(-50, 0), Vector2(50, 0))));
		REQUIRE_OR_RETURN(segment != nullptr, "The segment has no Jolt shape.");
		CHECK(segment->get_godot_aabb(Transform2D()) == Rect2(-50, 0, 100, real_t(0.001)));
	}

	SUBCASE("A scaled separation ray") {
		const JoltShape2D *ray = server->get_shape(make_ray(scope, real_t(10.0), false));
		REQUIRE_OR_RETURN(ray != nullptr, "The separation ray has no Jolt shape.");
		CHECK(ray->get_godot_aabb(Transform2D().scaled(Vector2(1, 3))) == Rect2(0, 0, real_t(0.001), 30));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] Two segments give GodotPhysics2D's answer") {
	// The expected values are what GodotCollisionSolver2D's separating axis test gives in shape_collide (no margin),
	// except for collinear segments. Godot reports any collinear pair as colliding with no points, even when the
	// segments are apart along the line; both are upstream bugs (COMPAT_OVERLOADS). Here collinear segments collide
	// only when they overlap or touch, with a point at each end of the overlap.
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID segment = make_shape(scope, PS2DE::SHAPE_SEGMENT, Rect2(Vector2(-50, 0), Vector2(50, 0)));

	SUBCASE("Collinear segments that overlap") {
		// The overlap runs from x = -20 (B's start) to x = 50 (A's end).
		Vector2 results[16];
		int count = 0;
		REQUIRE_OR_RETURN(scope.server->shape_collide(segment, Transform2D(), Vector2(), segment, Transform2D(real_t(0.0), Vector2(30, 0)), Vector2(), results, 8, count), "The shapes reported no collision.");
		REQUIRE_OR_RETURN(count == 2, "The segments did not report two contact points.");
		CHECK(results[0] == Vector2(-20, 0));
		CHECK(results[1] == Vector2(-20, 0));
		CHECK(results[2] == Vector2(50, 0));
		CHECK(results[3] == Vector2(50, 0));
	}

	SUBCASE("Collinear segments that touch at their ends") {
		const Contact contact = collide(scope, segment, Transform2D(), segment, Transform2D(real_t(0.0), Vector2(100, 0)));
		REQUIRE_OR_RETURN(contact.hit, "The shapes reported no collision.");
		CHECK(contact.count == 1);
		CHECK(contact.point_a == Vector2(50, 0));
		CHECK(contact.point_b == Vector2(50, 0));
	}

	SUBCASE("Collinear segments apart along the line") {
		const Contact contact = collide(scope, segment, Transform2D(), segment, Transform2D(real_t(0.0), Vector2(200, 0)));
		CHECK_FALSE(contact.hit);
		CHECK(contact.count == 0);
	}


	SUBCASE("Parallel segments apart") {
		CHECK_FALSE(collide(scope, segment, Transform2D(), segment, Transform2D(real_t(0.0), Vector2(0, 1))).hit);
	}

	SUBCASE("Crossing segments") {
		// The smaller overlap is along X, 40 px: Godot pairs A's end (50, 0) with its projection onto B, (10, 0).
		const RID vertical = make_shape(scope, PS2DE::SHAPE_SEGMENT, Rect2(Vector2(0, -50), Vector2(0, 50)));
		const Contact contact = collide(scope, segment, Transform2D(), vertical, Transform2D(real_t(0.0), Vector2(10, 0)));
		REQUIRE_OR_RETURN(contact.hit, "The shapes reported no collision.");
		CHECK(contact.count == 1);
		CHECK(is_near(contact.point_a, Vector2(50, 0), real_t(1.0e-4)));
		CHECK(is_near(contact.point_b, Vector2(10, 0), real_t(1.0e-4)));
	}
}

} // namespace TestJolt2DShapes
