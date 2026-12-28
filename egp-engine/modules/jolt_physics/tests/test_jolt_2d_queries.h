/**************************************************************************/
/*  test_jolt_2d_queries.h                                                */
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

#include "core/variant/dictionary.h"

// T-Q1 ... T-Q12 (PLAN-B 9, WP5): the PhysicsDirectSpaceState2D queries and body_test_motion with Godot 2D semantics.
namespace TestJolt2DQueries {

using namespace TestJolt2D;

inline constexpr real_t NORMAL_TOLERANCE = real_t(0.001);
inline constexpr real_t CAST_TOLERANCE = real_t(0.5);

class QueryScope : public ServerScope {
public:
	PhysicsDirectSpaceState2D *get_state() {
		PhysicsDirectSpaceState2D *state = server->space_get_direct_state(space);
		REQUIRE_OR_RETURN_VALUE(state != nullptr, "The Jolt Physics 2D space has no direct state.", nullptr);
		return state;
	}

	RID capsule(real_t p_radius, real_t p_height) {
		const RID shape = server->capsule_shape_create();
		server->shape_set_data(shape, Vector2(p_radius, p_height));
		shapes.push_back(shape);
		return shape;
	}

	RID convex_polygon(const PackedVector2Array &p_points) {
		const RID shape = server->convex_polygon_shape_create();
		server->shape_set_data(shape, p_points);
		shapes.push_back(shape);
		return shape;
	}

	// Pairs of points, one segment per pair.
	RID concave_polygon(const PackedVector2Array &p_segments) {
		const RID shape = server->concave_polygon_shape_create();
		server->shape_set_data(shape, p_segments);
		shapes.push_back(shape);
		return shape;
	}

	RID segment(const Vector2 &p_a, const Vector2 &p_b) {
		const RID shape = server->segment_shape_create();
		server->shape_set_data(shape, Rect2(p_a, p_b));
		shapes.push_back(shape);
		return shape;
	}

	RID separation_ray(real_t p_length, bool p_slide_on_slope) {
		Dictionary data;
		data["length"] = p_length;
		data["slide_on_slope"] = p_slide_on_slope;

		const RID shape = server->separation_ray_shape_create();
		server->shape_set_data(shape, data);
		shapes.push_back(shape);
		return shape;
	}

	bool test_motion(RID p_body, const Vector2 &p_motion, PS2DT::MotionResult &r_result, bool p_recovery_as_collision = false, bool p_collide_separation_ray = false) {
		PS2DT::MotionParameters parameters(get_transform(p_body), p_motion);
		parameters.recovery_as_collision = p_recovery_as_collision;
		parameters.collide_separation_ray = p_collide_separation_ray;
		return server->body_test_motion(p_body, parameters, &r_result);
	}
};

inline PackedVector2Array square_points(real_t p_half_extent) {
	PackedVector2Array points;
	points.push_back(Vector2(-p_half_extent, -p_half_extent));
	points.push_back(Vector2(p_half_extent, -p_half_extent));
	points.push_back(Vector2(p_half_extent, p_half_extent));
	points.push_back(Vector2(-p_half_extent, p_half_extent));
	return points;
}

inline PackedVector2Array square_segments(real_t p_half_extent) {
	const PackedVector2Array corners = square_points(p_half_extent);
	PackedVector2Array segments;
	for (int i = 0; i < corners.size(); i++) {
		segments.push_back(corners[i]);
		segments.push_back(corners[(i + 1) % corners.size()]);
	}
	return segments;
}

inline bool cast_ray(PhysicsDirectSpaceState2D *p_state, const Vector2 &p_from, const Vector2 &p_to, PS2DT::RayResult &r_result, bool p_hit_from_inside = false) {
	PS2DT::RayParameters parameters;
	parameters.from = p_from;
	parameters.to = p_to;
	parameters.hit_from_inside = p_hit_from_inside;
	return p_state->intersect_ray(parameters, r_result);
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q1 intersect_ray hits each shape type, and hit_from_inside reports the start") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	// One shape per row, each with its left edge where the ray along the row enters it.
	struct Row {
		const char *name;
		RID shape;
		real_t left_edge;
	};
	const Row rows[] = {
		{ "rectangle", scope.rectangle(Vector2(50, 50)), real_t(-50.0) },
		{ "circle", scope.circle(real_t(30.0)), real_t(-30.0) },
		{ "capsule", scope.capsule(real_t(20.0), real_t(100.0)), real_t(-20.0) },
		{ "convex polygon", scope.convex_polygon(square_points(real_t(40.0))), real_t(-40.0) },
		{ "segment", scope.segment(Vector2(0, -50), Vector2(0, 50)), real_t(0.0) },
		{ "concave polygon", scope.concave_polygon(square_segments(real_t(40.0))), real_t(-40.0) },
	};

	constexpr real_t ROW_SPACING = real_t(200.0);
	int row_index = 0;
	for (const Row &row : rows) {
		scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(0, ROW_SPACING * row_index)), row.shape);
		row_index++;
	}

	PhysicsDirectSpaceState2D *state = scope.get_state();
	REQUIRE_OR_RETURN(state != nullptr, "The Jolt Physics 2D space has no direct state.");

	row_index = 0;
	for (const Row &row : rows) {
		const real_t y = ROW_SPACING * row_index;
		row_index++;

		PS2DT::RayResult result;
		INFO(row.name);
		REQUIRE_OR_RETURN(cast_ray(state, Vector2(-300, y), Vector2(300, y), result), "The ray reported no hit.");
		CHECK(is_near(result.position, Vector2(row.left_edge, y)));
		CHECK(is_near(result.normal, Vector2(-1, 0), NORMAL_TOLERANCE));
		CHECK(result.rid == scope.bodies[row_index - 1]);
		CHECK(result.shape == 0);
	}

	// From inside the rectangle: the start and a zero normal with hit_from_inside, and no hit without it.
	PS2DT::RayResult inside;
	REQUIRE_OR_RETURN(cast_ray(state, Vector2(0, 0), Vector2(150, 0), inside, true), "The ray from inside reported no hit.");
	CHECK(is_near(inside.position, Vector2(0, 0)));
	CHECK(inside.normal == Vector2());
	CHECK(inside.rid == scope.bodies[0]);

	PS2DT::RayResult ignored;
	CHECK_FALSE(cast_ray(state, Vector2(0, 0), Vector2(150, 0), ignored, false));
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q2 intersect_point filters by canvas instance and pickable") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID shape = scope.rectangle(Vector2(20, 20));
	const RID on_canvas = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), shape);
	const RID off_canvas = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), shape);
	scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), scope.segment(Vector2(-20, 0), Vector2(20, 0)));

	const ObjectID canvas_instance = ObjectID(uint64_t(4242));
	scope.server->body_attach_canvas_instance_id(on_canvas, canvas_instance);

	PhysicsDirectSpaceState2D *state = scope.get_state();
	REQUIRE_OR_RETURN(state != nullptr, "The Jolt Physics 2D space has no direct state.");
	PS2DT::ShapeResult results[8];

	// Godot compares the canvas instance ids always, an unset one included; segments contain no points.
	PS2DT::PointParameters parameters;
	parameters.position = Vector2(5, 0);
	REQUIRE_OR_RETURN(state->intersect_point(parameters, results, 8) == 1, "The point query did not find exactly one object.");
	CHECK(results[0].rid == off_canvas);

	parameters.canvas_instance_id = canvas_instance;
	REQUIRE_OR_RETURN(state->intersect_point(parameters, results, 8) == 1, "The point query did not find exactly one object.");
	CHECK(results[0].rid == on_canvas);

	scope.server->body_set_pickable(on_canvas, false);
	parameters.pick_point = true;
	CHECK(state->intersect_point(parameters, results, 8) == 0);

	parameters.pick_point = false;
	CHECK(state->intersect_point(parameters, results, 8) == 1);

	// Outside every shape.
	parameters.position = Vector2(100, 100);
	CHECK(state->intersect_point(parameters, results, 8) == 0);
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q3 intersect_shape uses the margin and the motion") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID box = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), scope.rectangle(Vector2(50, 50)));
	const RID query_shape = scope.circle(real_t(10.0));

	PhysicsDirectSpaceState2D *state = scope.get_state();
	REQUIRE_OR_RETURN(state != nullptr, "The Jolt Physics 2D space has no direct state.");
	PS2DT::ShapeResult results[4];

	// The circle's edge is 40 px from the box.
	PS2DT::ShapeParameters parameters;
	parameters.shape_rid = query_shape;
	parameters.transform = Transform2D(real_t(0.0), Vector2(100, 0));
	CHECK(state->intersect_shape(parameters, results, 4) == 0);

	parameters.margin = real_t(45.0);
	REQUIRE_OR_RETURN(state->intersect_shape(parameters, results, 4) == 1, "The shape query did not find exactly one object.");
	CHECK(results[0].rid == box);

	parameters.margin = real_t(0.0);
	parameters.motion = Vector2(-50, 0);
	REQUIRE_OR_RETURN(state->intersect_shape(parameters, results, 4) == 1, "The shape query did not find exactly one object.");
	CHECK(results[0].rid == box);

	parameters.motion = Vector2(0, 100);
	CHECK(state->intersect_shape(parameters, results, 4) == 0);
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q4 cast_motion finds the safe and unsafe fractions within 0.5 px in Godot's 8 steps") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), scope.rectangle(Vector2(50, 50)));

	PhysicsDirectSpaceState2D *state = scope.get_state();
	REQUIRE_OR_RETURN(state != nullptr, "The Jolt Physics 2D space has no direct state.");

	// The circle touches the box after 40 of its 100 px; 8 steps resolve 100 px to 0.39 px.
	PS2DT::ShapeParameters parameters;
	parameters.shape_rid = scope.circle(real_t(10.0));
	parameters.transform = Transform2D(real_t(0.0), Vector2(100, 0));
	parameters.motion = Vector2(-100, 0);

	real_t safe = real_t(0.0);
	real_t unsafe = real_t(0.0);
	REQUIRE_OR_RETURN(state->cast_motion(parameters, safe, unsafe), "The motion cast failed.");
	CHECK(is_near(safe * real_t(100.0), real_t(40.0), CAST_TOLERANCE));
	CHECK(unsafe >= safe);
	CHECK(is_near(unsafe * real_t(100.0), real_t(40.0), CAST_TOLERANCE));

	// A motion that misses.
	parameters.motion = Vector2(0, -100);
	REQUIRE_OR_RETURN(state->cast_motion(parameters, safe, unsafe), "The motion cast failed.");
	CHECK(safe == real_t(1.0));
	CHECK(unsafe == real_t(1.0));
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q4b cast_motion does not sweep a concave shape and rejects a motion that is not finite") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), scope.rectangle(Vector2(50, 50)));

	PhysicsDirectSpaceState2D *state = scope.get_state();
	REQUIRE_OR_RETURN(state != nullptr, "The Jolt Physics 2D space has no direct state.");

	// A concave square of half extent 20 would touch the box after 30 of its 100 px. Godot does not sweep concave
	// shapes, so the cast goes all the way.
	PS2DT::ShapeParameters parameters;
	parameters.shape_rid = scope.concave_polygon(square_segments(real_t(20.0)));
	parameters.transform = Transform2D(real_t(0.0), Vector2(100, 0));
	parameters.motion = Vector2(-100, 0);

	real_t safe = real_t(0.0);
	real_t unsafe = real_t(0.0);
	REQUIRE_OR_RETURN(state->cast_motion(parameters, safe, unsafe), "The motion cast failed.");
	CHECK(safe == real_t(1.0));
	CHECK(unsafe == real_t(1.0));

	// Starting inside the box (left edge at x = 20) changes nothing: what the shape starts inside is ignored.
	parameters.transform = Transform2D(real_t(0.0), Vector2(40, 0));
	REQUIRE_OR_RETURN(state->cast_motion(parameters, safe, unsafe), "The motion cast failed.");
	CHECK(safe == real_t(1.0));
	CHECK(unsafe == real_t(1.0));

	ERR_PRINT_OFF;
	parameters.motion = Vector2(static_cast<real_t>(Math::INF), real_t(0.0));
	CHECK_FALSE(state->cast_motion(parameters, safe, unsafe));
	ERR_PRINT_ON;
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q4c a moving concave shape collides only where it starts, and a body of one is stuck there") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	// The box's right face is at x = 50; the concave square's left edge moves from x = 80 to x = 20, into it.
	const RID box = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), scope.rectangle(Vector2(50, 50)));
	const RID concave = scope.concave_polygon(square_segments(real_t(20.0)));

	PhysicsDirectSpaceState2D *state = scope.get_state();
	REQUIRE_OR_RETURN(state != nullptr, "The Jolt Physics 2D space has no direct state.");

	PS2DT::ShapeParameters parameters;
	parameters.shape_rid = concave;
	parameters.transform = Transform2D(real_t(0.0), Vector2(100, 0));
	parameters.motion = Vector2(-60, 0);
	parameters.margin = real_t(1.0);

	PS2DT::ShapeRestInfo rest;
	PS2DT::ShapeResult shape_results[4];
	Vector2 points[16];
	int count = 0;
	CHECK_FALSE(state->rest_info(parameters, &rest));
	CHECK_FALSE(state->collide_shape(parameters, points, 8, count));
	CHECK(state->intersect_shape(parameters, shape_results, 4) == 0);

	// Starting with its left edge at x = 40, inside the box, the overlap where it starts is found, as in Godot.
	parameters.transform = Transform2D(real_t(0.0), Vector2(60, 0));
	REQUIRE_OR_RETURN(state->rest_info(parameters, &rest), "The rest query found nothing.");
	CHECK(rest.rid == box);
	CHECK(state->collide_shape(parameters, points, 8, count));
	CHECK(count > 0);
	REQUIRE_OR_RETURN(state->intersect_shape(parameters, shape_results, 4) == 1, "The shape query did not find exactly one object.");
	CHECK(shape_results[0].rid == box);

	// A body made of the concave shape is not stopped either: it travels the whole motion.
	const RID body = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(real_t(0.0), Vector2(100, 0)), concave);
	PS2DT::MotionResult result;
	CHECK_FALSE(scope.test_motion(body, Vector2(-60, 0), result));
	CHECK(is_near(result.travel, Vector2(-60, 0), real_t(0.01)));

	// One that starts 30 px inside the box, checked against Godot's own 2D server: the recovery moves it out, to the
	// right and, on this exact tie, down. The plain motion test then reports no collision.
	const RID stuck_body = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(real_t(0.0), Vector2(40, 0)), concave);
	// What the queries see where it starts, printed with any failure below.
	parameters.transform = Transform2D(real_t(0.0), Vector2(40, 0));
	const bool rest_found = state->rest_info(parameters, &rest);
	const int shapes_found = state->intersect_shape(parameters, shape_results, 4);
	PS2DT::MotionResult recovery_result;
	const bool recovery_hit = scope.test_motion(stuck_body, Vector2(-60, 0), recovery_result, true);
	const Vector2 recovery_travel = recovery_result.travel;
	// The rest query's object, point and normal mean something only when it found one; otherwise they stay empty here.
	const RID rest_rid = rest_found ? rest.rid : RID();
	const Vector2 rest_point = rest_found ? rest.point : Vector2();
	const Vector2 rest_normal = rest_found ? rest.normal : Vector2();
	CAPTURE(rest_found);
	CAPTURE(rest_rid);
	CAPTURE(rest_point);
	CAPTURE(rest_normal);
	CAPTURE(shapes_found);
	CAPTURE(recovery_hit);
	CAPTURE(recovery_travel);
	result = PS2DT::MotionResult();
	const bool hit = scope.test_motion(stuck_body, Vector2(-60, 0), result);
	const Vector2 travel = result.travel;
	CAPTURE(hit);
	CAPTURE(travel);
	CHECK(recovery_hit);
	CHECK_FALSE(hit);
	CHECK(is_near(travel, Vector2(real_t(-29.95), real_t(12.32)), real_t(0.05)));
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q5 collide_shape point pairs and rest_info of a moving kinematic body") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	// The box's top is at y = -50 and it moves right.
	const RID box = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(), scope.rectangle(Vector2(50, 50)));
	scope.server->body_set_state(box, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(30, 0));

	PhysicsDirectSpaceState2D *state = scope.get_state();
	REQUIRE_OR_RETURN(state != nullptr, "The Jolt Physics 2D space has no direct state.");

	// The circle sinks 5 px into the top.
	PS2DT::ShapeParameters parameters;
	parameters.shape_rid = scope.circle(real_t(10.0));
	parameters.transform = Transform2D(real_t(0.0), Vector2(0, -55));

	Vector2 points[16];
	int count = 0;
	REQUIRE_OR_RETURN(state->collide_shape(parameters, points, 8, count), "The shape query reported no collision.");
	REQUIRE_OR_RETURN(count >= 1, "The collision reported no contact points.");
	for (int i = 0; i < count; i++) {
		CHECK(is_near(points[i * 2 + 1].y, real_t(-50.0), CAST_TOLERANCE));
		CHECK(is_near(points[i * 2 + 0].distance_to(points[i * 2 + 1]), real_t(5.0), CAST_TOLERANCE));
	}

	// Half a pixel above the top, inside a 1 px margin.
	parameters.transform = Transform2D(real_t(0.0), Vector2(0, -60.5));
	parameters.margin = real_t(1.0);

	PS2DT::ShapeRestInfo rest;
	REQUIRE_OR_RETURN(state->rest_info(parameters, &rest), "The rest query found nothing.");
	CHECK(rest.rid == box);
	CHECK(rest.shape == 0);
	CHECK(is_near(rest.normal, Vector2(0, -1), NORMAL_TOLERANCE));
	CHECK(is_near(rest.point, Vector2(0, -50), CAST_TOLERANCE));
	CHECK(is_near(rest.linear_velocity, Vector2(30, 0)));

	// Outside the margin.
	parameters.margin = real_t(0.1);
	CHECK_FALSE(state->rest_info(parameters, &rest));
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q6 body_test_motion with nothing in the way travels the whole motion") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID body = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(), scope.circle(real_t(10.0)));

	PS2DT::MotionResult result;
	CHECK_FALSE(scope.test_motion(body, Vector2(100, -40), result, true));
	CHECK(is_near(result.travel, Vector2(100, -40)));
	CHECK(result.remainder == Vector2());
	CHECK(result.collider_id.is_null());
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q7 recovery_as_collision reports a resting floor") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	// The floor's top is at y = 80; the body stands on it.
	const RID floor_body = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(0, 100)), scope.rectangle(Vector2(500, 20)));
	const RID body = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(real_t(0.0), Vector2(0, 70)), scope.rectangle(Vector2(10, 10)));

	PS2DT::MotionResult result;
	REQUIRE_OR_RETURN(scope.test_motion(body, Vector2(10, 0), result, true), "The motion test reported no collision.");
	CHECK(result.collider == floor_body);
	CHECK(is_near(result.collision_normal, Vector2(0, -1), NORMAL_TOLERANCE));
	CHECK(is_near(result.collision_point.y, real_t(80.0), CAST_TOLERANCE));
	CHECK(is_near(result.travel.x, real_t(10.0), CAST_TOLERANCE));

	PS2DT::MotionResult free_result;
	CHECK_FALSE(scope.test_motion(body, Vector2(10, 0), free_result, false));
	CHECK(is_near(free_result.travel.x, real_t(10.0), CAST_TOLERANCE));
	CHECK(free_result.travel.y <= real_t(0.0));
	CHECK(free_result.travel.y > -CAST_TOLERANCE);
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q7b body_test_motion scales the body's shapes once") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	// The floor's top is at y = 80. The body's 10 px box at scale 2 reaches y = 70; scaled twice it would overlap the
	// floor, and unscaled it would travel the whole motion.
	scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(0, 100)), scope.rectangle(Vector2(500, 20)));
	const Transform2D scaled(real_t(0.0), Size2(2, 2), real_t(0.0), Vector2(0, 50));
	const RID body = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, scaled, scope.rectangle(Vector2(10, 10)));

	PS2DT::MotionParameters parameters(scaled, Vector2(0, 20));
	PS2DT::MotionResult result;
	REQUIRE_OR_RETURN(scope.server->body_test_motion(body, parameters, &result), "The motion test reported no collision.");
	CHECK(is_near(result.travel.y, real_t(10.0), CAST_TOLERANCE));
	CHECK(is_near(result.collision_normal, Vector2(0, -1), NORMAL_TOLERANCE));
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q8 collide_separation_ray decides whether a separation ray stops the motion") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	// The floor's top is at y = 80; the ray reaches y = 70.
	const RID floor_body = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(0, 100)), scope.rectangle(Vector2(500, 20)));
	const RID body = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(real_t(0.0), Vector2(0, 50)), scope.separation_ray(real_t(20.0), false));

	PS2DT::MotionResult ignored;
	CHECK_FALSE(scope.test_motion(body, Vector2(0, 20), ignored, false, false));
	CHECK(is_near(ignored.travel, Vector2(0, 20)));

	PS2DT::MotionResult snapped;
	REQUIRE_OR_RETURN(scope.test_motion(body, Vector2(0, 20), snapped, false, true), "The motion test reported no collision.");
	CHECK(snapped.collider == floor_body);
	CHECK(is_near(snapped.travel.y, real_t(10.0), CAST_TOLERANCE));
	CHECK(is_near(snapped.collision_normal, Vector2(0, -1), NORMAL_TOLERANCE));
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q9 sliding over a floor of tiles hits no tile seam") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	// Tiles of 32 px with their tops at y = 84.
	const RID tile = scope.rectangle(Vector2(16, 16));
	for (int i = -10; i <= 10; i++) {
		scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(real_t(32 * i), real_t(100.0))), tile);
	}

	const RID body = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(real_t(0.0), Vector2(-200, 74)), scope.rectangle(Vector2(10, 10)));

	Transform2D transform = scope.get_transform(body);
	for (int i = 0; i < 40; i++) {
		PS2DT::MotionParameters parameters(transform, Vector2(10, 0));
		PS2DT::MotionResult result;
		if (scope.server->body_test_motion(body, parameters, &result)) {
			CAPTURE(i);
			CHECK(Math::abs(result.collision_normal.x) < real_t(0.1));
		}

		CHECK(is_near(result.travel.x, real_t(10.0), CAST_TOLERANCE));
		transform.columns[2] += result.travel;
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q10 one-way platforms in the motion test") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	// The platform's top is at y = 95 and its bottom at y = 105; it collides from above.
	const RID platform = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(real_t(0.0), Vector2(0, 100)), scope.rectangle(Vector2(50, 5)));
	scope.server->body_set_shape_as_one_way_collision(platform, 0, true, real_t(1.0), Vector2(0, 1));

	const RID body = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(real_t(0.0), Vector2(0, 130)), scope.rectangle(Vector2(10, 10)));

	SUBCASE("Moving up through the platform is free") {
		PS2DT::MotionResult result;
		CHECK_FALSE(scope.test_motion(body, Vector2(0, -80), result));
		CHECK(is_near(result.travel, Vector2(0, -80)));
	}

	SUBCASE("Moving down onto the platform collides") {
		scope.server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, Transform2D(real_t(0.0), Vector2(0, 50)));
		// A kinematic body's new transform waits for the next step, as GodotBody2D's new_transform does
		// (godot_body_2d.cpp:304-312 before 858acc2f0).
		scope.step();

		PS2DT::MotionResult result;
		REQUIRE_OR_RETURN(scope.test_motion(body, Vector2(0, 80), result), "The motion test reported no collision.");
		CHECK(result.collider == platform);
		CHECK(is_near(result.travel.y, real_t(35.0), CAST_TOLERANCE));
		CHECK(is_near(result.collision_normal, Vector2(0, -1), NORMAL_TOLERANCE));
	}

	SUBCASE("An overlap deeper than the valid depth passes through") {
		// 3 px into the top, more than the motion margin.
		scope.server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, Transform2D(real_t(0.0), Vector2(0, 88)));
		scope.step(); // The new transform waits for the step, as above.

		PS2DT::MotionResult result;
		CHECK_FALSE(scope.test_motion(body, Vector2(0, 10), result));
		CHECK(is_near(result.travel, Vector2(0, 10)));

		// A one-way margin of 5 px makes the overlap a contact.
		scope.server->body_set_shape_as_one_way_collision(platform, 0, true, real_t(5.0), Vector2(0, 1));
		CHECK(scope.test_motion(body, Vector2(0, 10), result));
		CHECK(result.collider == platform);
	}

	SUBCASE("A platform moving up adds the distance it travelled to the valid depth") {
		// Moving up 6 px per step.
		scope.server->body_set_state(platform, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(0, -360));
		scope.step();

		// 3 px into the top of the platform where it is now.
		const real_t top = scope.get_transform(platform).get_origin().y - real_t(5.0);
		// Tested from there directly: a step to move the body would move the platform on too.
		const PS2DT::MotionParameters parameters(Transform2D(real_t(0.0), Vector2(0, top - real_t(7.0))), Vector2(0, 10));
		PS2DT::MotionResult result;
		REQUIRE_OR_RETURN(scope.server->body_test_motion(body, parameters, &result), "The motion test reported no collision.");
		CHECK(result.collider == platform);
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q11 exclude_bodies, exclude_objects and collision exceptions") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	// Two walls in the same place, 50 px to the right.
	const RID wall_shape = scope.rectangle(Vector2(10, 50));
	const RID wall_a = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(70, 0)), wall_shape);
	const RID wall_b = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(70, 0)), wall_shape);
	const ObjectID wall_b_id = ObjectID(uint64_t(9001));
	scope.server->body_attach_object_instance_id(wall_b, wall_b_id);

	const RID body = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(), scope.rectangle(Vector2(10, 10)));

	PS2DT::MotionParameters parameters(Transform2D(), Vector2(100, 0));
	PS2DT::MotionResult result;

	parameters.exclude_bodies.insert(wall_a);
	REQUIRE_OR_RETURN(scope.server->body_test_motion(body, parameters, &result), "The motion test reported no collision.");
	CHECK(result.collider == wall_b);
	CHECK(result.collider_id == wall_b_id);

	parameters.exclude_objects.insert(wall_b_id);
	CHECK_FALSE(scope.server->body_test_motion(body, parameters, &result));
	CHECK(is_near(result.travel, Vector2(100, 0)));

	// A collision exception excludes a body as well.
	parameters.exclude_objects.clear();
	scope.server->body_add_collision_exception(body, wall_b);
	CHECK_FALSE(scope.server->body_test_motion(body, parameters, &result));
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q12 collider_velocity is a kinematic platform's velocity") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	// The platform's top is at y = 80; the body stands on it.
	const RID platform = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(real_t(0.0), Vector2(0, 100)), scope.rectangle(Vector2(100, 20)));
	scope.server->body_set_state(platform, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(40, 0));

	const RID body = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(real_t(0.0), Vector2(0, 65)), scope.rectangle(Vector2(10, 10)));

	PS2DT::MotionResult result;
	REQUIRE_OR_RETURN(scope.test_motion(body, Vector2(0, 10), result), "The motion test reported no collision.");
	CHECK(result.collider == platform);
	CHECK(is_near(result.collider_velocity, Vector2(40, 0)));
	CHECK(is_near(result.travel.y, real_t(5.0), CAST_TOLERANCE));
}

// The prisms are 2 m (200 px) thick. Boxes of half extent 500 px that overlap by 300 px along X and 1000 px along Y
// would be pulled apart along Z, through the prism caps, without JoltPlanarHit2D: one contact with no depth in the
// plane. These check that collide_shape, rest_info and body_test_motion get the overlap in the plane.
inline constexpr real_t DEEP_BOX_HALF_EXTENT = real_t(500.0);
inline constexpr real_t DEEP_OVERLAP = real_t(300.0);
inline constexpr real_t DEEP_TOLERANCE = real_t(1.0);

TEST_CASE("[Modules][JoltPhysics2D] T-Q13a collide_shape keeps a deep overlap in the plane") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID box = scope.rectangle(Vector2(DEEP_BOX_HALF_EXTENT, DEEP_BOX_HALF_EXTENT));
	scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), box);

	PS2DT::ShapeParameters parameters;
	parameters.shape_rid = box;
	parameters.transform = Transform2D(real_t(0.0), Vector2(2 * DEEP_BOX_HALF_EXTENT - DEEP_OVERLAP, 0));

	Vector2 points[16];
	int count = 0;
	PhysicsDirectSpaceState2D *collide_state = scope.get_state();
	REQUIRE_OR_RETURN(collide_state != nullptr, "The Jolt Physics 2D space has no direct state.");
	REQUIRE_OR_RETURN(collide_state->collide_shape(parameters, points, 8, count), "The shape query reported no collision.");
	REQUIRE_OR_RETURN(count > 0, "The collision reported no contact points.");
	for (int i = 0; i < count; i++) {
		const Vector2 separation = points[i * 2 + 1] - points[i * 2 + 0];
		CHECK(is_near(Math::abs(separation.x), DEEP_OVERLAP, DEEP_TOLERANCE));
		CHECK(is_near(separation.y, real_t(0.0), DEEP_TOLERANCE));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q13b rest_info keeps a deep overlap in the plane") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID box = scope.rectangle(Vector2(DEEP_BOX_HALF_EXTENT, DEEP_BOX_HALF_EXTENT));
	const RID body = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), box);

	// The query box's left edge is 300 px inside the body's right edge at x = 500.
	PS2DT::ShapeParameters parameters;
	parameters.shape_rid = box;
	parameters.transform = Transform2D(real_t(0.0), Vector2(2 * DEEP_BOX_HALF_EXTENT - DEEP_OVERLAP, 0));
	parameters.margin = real_t(1.0);

	PS2DT::ShapeRestInfo rest;
	PhysicsDirectSpaceState2D *rest_state = scope.get_state();
	REQUIRE_OR_RETURN(rest_state != nullptr, "The Jolt Physics 2D space has no direct state.");
	REQUIRE_OR_RETURN(rest_state->rest_info(parameters, &rest), "The rest query found nothing.");
	CHECK(rest.rid == body);
	CHECK(is_near(rest.normal, Vector2(1, 0), real_t(0.01)));
	CHECK(is_near(rest.point.x, DEEP_BOX_HALF_EXTENT, DEEP_TOLERANCE));
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q13c body_test_motion recovers from a deep overlap in the plane") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID box = scope.rectangle(Vector2(DEEP_BOX_HALF_EXTENT, DEEP_BOX_HALF_EXTENT));
	const RID wall = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), box);
	const RID body = scope.add_body(PS2DE::BODY_MODE_KINEMATIC, Transform2D(real_t(0.0), Vector2(2 * DEEP_BOX_HALF_EXTENT - DEEP_OVERLAP, 0)), box);

	// Four recovery passes push the body out by 0.4 of the remaining depth each, about 261 of the 300 px, along +X; it
	// is still inside, so the motion is stuck and the collision is the wall's face.
	PS2DT::MotionResult result;
	REQUIRE_OR_RETURN(scope.test_motion(body, Vector2(10, 0), result, true), "The motion test reported no collision.");
	CHECK(result.collider == wall);
	CHECK(is_near(result.collision_normal, Vector2(1, 0), real_t(0.01)));
	CHECK(result.travel.x > real_t(200.0));
	CHECK(is_near(result.travel.y, real_t(0.0), DEEP_TOLERANCE));
	CHECK(result.collision_depth > real_t(1.0));
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q14 a skewed query shape is the parallelogram of its full transform") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	// A small box whose top edge is at y = 9.5, between x = 14 and x = 16.
	const RID box = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(15, real_t(10.5))), scope.rectangle(Vector2(1, 1)));

	PhysicsDirectSpaceState2D *state = scope.get_state();
	REQUIRE_OR_RETURN(state != nullptr, "The Jolt Physics 2D space has no direct state.");
	PS2DT::ShapeResult results[4];

	// A rectangle of half extent 10 under a skew of 45 degrees (Y axis (1, 1)) has corners (-20, -10), (0, -10),
	// (20, 10) and (0, 10): at y = 9.5 it spans x = -0.5 to 19.5, over the box. Unskewed it would end at x = 10.
	PS2DT::ShapeParameters parameters;
	parameters.shape_rid = scope.rectangle(Vector2(10, 10));
	parameters.transform = Transform2D(Vector2(1, 0), Vector2(1, 1), Vector2());
	REQUIRE_OR_RETURN(state->intersect_shape(parameters, results, 4) == 1, "The shape query did not find exactly one object.");
	CHECK(results[0].rid == box);

	// Skewed the other way (Y axis (-1, 1)) it spans x = -19.5 to 0.5 there and misses the box.
	parameters.transform = Transform2D(Vector2(1, 0), Vector2(-1, 1), Vector2());
	CHECK(state->intersect_shape(parameters, results, 4) == 0);

	// Cast down from 20 px higher, the skewed shape reaches the box after 19.5 of its 40 px.
	parameters.transform = Transform2D(Vector2(1, 0), Vector2(1, 1), Vector2(0, -20));
	parameters.motion = Vector2(0, 40);
	real_t safe = real_t(0.0);
	real_t unsafe = real_t(0.0);
	REQUIRE_OR_RETURN(state->cast_motion(parameters, safe, unsafe), "The motion cast failed.");
	CHECK(is_near(safe * real_t(40.0), real_t(19.5), CAST_TOLERANCE));
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q15 queries accept every transform Godot accepts") {
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID box = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), scope.rectangle(Vector2(10, 10)));

	PhysicsDirectSpaceState2D *state = scope.get_state();
	REQUIRE_OR_RETURN(state != nullptr, "The Jolt Physics 2D space has no direct state.");
	PS2DT::ShapeResult results[4];

	// A uniform scale of 0.003 (determinant 9e-6, below CMP_EPSILON) turns a rectangle of half extent 1000 into one of
	// half extent 3, inside the box.
	PS2DT::ShapeParameters parameters;
	parameters.shape_rid = scope.rectangle(Vector2(1000, 1000));
	parameters.transform = Transform2D().scaled(Vector2(real_t(0.003), real_t(0.003)));
	REQUIRE_OR_RETURN(state->intersect_shape(parameters, results, 4) == 1, "The shape query did not find exactly one object.");
	CHECK(results[0].rid == box);

	// A separation ray uses only its Y column: with a zero X column, the ray from y = -20, 30 px long, reaches the box.
	parameters.shape_rid = scope.separation_ray(real_t(30.0), false);
	parameters.transform = Transform2D(Vector2(), Vector2(0, 1), Vector2(0, -20));
	REQUIRE_OR_RETURN(state->intersect_shape(parameters, results, 4) == 1, "The shape query did not find exactly one object.");
	CHECK(results[0].rid == box);

	// Only a transform that collapses the shape exactly is refused.
	ERR_PRINT_OFF;
	parameters.shape_rid = scope.rectangle(Vector2(10, 10));
	parameters.transform = Transform2D(Vector2(1, 0), Vector2(2, 0), Vector2());
	CHECK(state->intersect_shape(parameters, results, 4) == 0);
	ERR_PRINT_ON;
}

TEST_CASE("[Modules][JoltPhysics2D] T-Q16 a concave query against a world boundary moves its support by its margin and motion, as Godot does") {
	// GodotCollisionSolver2D::solve_static_world_boundary: the concave polygon's support (here (10, 10), its point
	// furthest down) is moved out by the polygon's margin along itself and by its motion. A world boundary query's
	// margin and motion play no part. The boundary is y = 100, solid below.
	QueryScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	Array boundary_data;
	boundary_data.push_back(Vector2(0, -1));
	boundary_data.push_back(real_t(-100.0));
	const RID boundary = scope.server->world_boundary_shape_create();
	scope.server->shape_set_data(boundary, boundary_data);
	scope.shapes.push_back(boundary);

	PackedVector2Array segments;
	segments.push_back(Vector2(0, 0));
	segments.push_back(Vector2(10, 10));
	const RID concave = scope.concave_polygon(segments);

	PhysicsDirectSpaceState2D *state = scope.get_state();
	REQUIRE_OR_RETURN(state != nullptr, "The Jolt Physics 2D space has no direct state.");
	PS2DT::ShapeResult results[4];
	Vector2 points[8];
	int count = 0;

	SUBCASE("A concave query and a world boundary body") {
		const RID floor = scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(), boundary);

		PS2DT::ShapeParameters parameters;
		parameters.shape_rid = concave;

		// The support is on the boundary, (10, 100): not below it, so no contact.
		parameters.transform = Transform2D(real_t(0.0), Vector2(0, 90));
		CHECK(state->intersect_shape(parameters, results, 4) == 0);

		// A 2 px margin moves it along (10, 10) to (11.414, 101.414), below the boundary.
		parameters.margin = real_t(2.0);
		REQUIRE_OR_RETURN(state->intersect_shape(parameters, results, 4) == 1, "The shape query did not find exactly one object.");
		CHECK(results[0].rid == floor);
		REQUIRE_OR_RETURN(state->collide_shape(parameters, points, 4, count), "The shape query reported no collision.");
		CHECK(count == 1);
		const real_t offset = real_t(2.0) * static_cast<real_t>(Math::SQRT12);
		CHECK(is_near(points[0], Vector2(real_t(10.0) + offset, real_t(100.0) + offset), real_t(0.01)));
		CHECK(is_near(points[1], Vector2(real_t(10.0) + offset, real_t(100.0)), real_t(0.01)));

		// The motion moves the support too: from (10, 95), 10 px down reaches 105; 4 px only reaches 99.
		parameters.margin = real_t(0.0);
		parameters.transform = Transform2D(real_t(0.0), Vector2(0, 85));
		parameters.motion = Vector2(0, 10);
		REQUIRE_OR_RETURN(state->intersect_shape(parameters, results, 4) == 1, "The shape query did not find exactly one object.");
		REQUIRE_OR_RETURN(state->collide_shape(parameters, points, 4, count), "The shape query reported no collision.");
		CHECK(is_near(points[0], Vector2(10, 105), real_t(0.01)));
		parameters.motion = Vector2(0, 4);
		CHECK(state->intersect_shape(parameters, results, 4) == 0);

		// cast_motion: from (10, 90), 20 px down, the support reaches the boundary halfway.
		parameters.transform = Transform2D(real_t(0.0), Vector2(0, 80));
		parameters.motion = Vector2(0, 20);
		real_t safe = real_t(1.0);
		real_t unsafe = real_t(1.0);
		REQUIRE_OR_RETURN(state->cast_motion(parameters, safe, unsafe), "The motion cast failed.");
		CHECK(safe <= real_t(0.5));
		CHECK(unsafe > real_t(0.5));
		CHECK(is_near(safe * real_t(20.0), real_t(10.0), CAST_TOLERANCE));
		CHECK(is_near(unsafe * real_t(20.0), real_t(10.0), CAST_TOLERANCE));

		// Starting below the boundary, cast_motion ignores it, as Godot's does.
		parameters.transform = Transform2D(real_t(0.0), Vector2(0, 95));
		REQUIRE_OR_RETURN(state->cast_motion(parameters, safe, unsafe), "The motion cast failed.");
		CHECK(safe == real_t(1.0));
		CHECK(unsafe == real_t(1.0));
	}

	SUBCASE("A world boundary query and a concave body: the query's margin plays no part") {
		scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(0, 85)), concave);

		PS2DT::ShapeParameters parameters;
		parameters.shape_rid = boundary;
		parameters.margin = real_t(10.0);
		CHECK(state->intersect_shape(parameters, results, 4) == 0);

		// Moved 17 px up, the boundary is y = 83, and the support (10, 95) is 12 px below it. The pair is the point on the
		// boundary, then the support.
		parameters.transform = Transform2D(real_t(0.0), Vector2(0, -17));
		REQUIRE_OR_RETURN(state->collide_shape(parameters, points, 4, count), "The shape query reported no collision.");
		CHECK(count == 1);
		CHECK(is_near(points[0], Vector2(10, 83), real_t(0.01)));
		CHECK(is_near(points[1], Vector2(10, 95), real_t(0.01)));
	}
}

} // namespace TestJolt2DQueries
