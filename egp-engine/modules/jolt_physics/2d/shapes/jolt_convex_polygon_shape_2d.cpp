/**************************************************************************/
/*  jolt_convex_polygon_shape_2d.cpp                                      */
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

#include "jolt_convex_polygon_shape_2d.h"

JPH::ShapeRefC JoltConvexPolygonShape2D::_build() const {
	if (unlikely(points.is_empty())) {
		return nullptr;
	}

	ERR_FAIL_COND_V_MSG(points.size() < 3, nullptr, vformat("Failed to build Jolt Physics 2D convex polygon shape with %d points. It must have at least 3 points. This shape belongs to %s.", points.size(), _owners_to_string()));

	return _build_prism_hull(points, Transform2D(), "convex polygon");
}

JPH::ShapeRefC JoltConvexPolygonShape2D::_build_linear(const JPH::Shape *p_built, const Transform2D &p_linear) const {
	// Jolt scales a hull exactly; a skew is applied to the points, as GodotConvexPolygonShape2D projects them.
	if (_is_scale(p_linear)) {
		return with_scale(p_built, Vector2(p_linear.columns[0].x, p_linear.columns[1].y));
	}

	return _build_prism_hull(points, p_linear, "convex polygon");
}

void JoltConvexPolygonShape2D::set_data(const Variant &p_data) {
#ifdef REAL_T_IS_DOUBLE
	ERR_FAIL_COND(p_data.get_type() != Variant::PACKED_VECTOR2_ARRAY && p_data.get_type() != Variant::PACKED_FLOAT64_ARRAY);
#else
	ERR_FAIL_COND(p_data.get_type() != Variant::PACKED_VECTOR2_ARRAY && p_data.get_type() != Variant::PACKED_FLOAT32_ARRAY);
#endif

	Vector<Vector2> new_points;

	if (p_data.get_type() == Variant::PACKED_VECTOR2_ARRAY) {
		new_points = p_data;
		ERR_FAIL_COND(new_points.is_empty());
	} else {
		// Legacy form: x, y, normal x, normal y per point. The normals follow from the points, so they are dropped.
		const Vector<real_t> legacy = p_data;
		const int64_t point_count = legacy.size() / 4;
		ERR_FAIL_COND(point_count == 0);

		new_points.resize(point_count);
		for (int64_t i = 0; i < point_count; i++) {
			new_points.write[i] = Vector2(legacy[i * 4 + 0], legacy[i * 4 + 1]);
		}
	}

	points = new_points;
	destroy();
}

Rect2 JoltConvexPolygonShape2D::get_rect() const {
	if (points.is_empty()) {
		return Rect2();
	}

	Rect2 rect(points[0], Size2());
	for (const Vector2 &point : points) {
		rect.expand_to(point);
	}

	return rect;
}

real_t JoltConvexPolygonShape2D::get_moment_of_inertia(real_t p_mass, const Size2 &p_scale) const {
	// GodotConvexPolygonShape2D: the rectangle formula over the scaled points' bounds.
	ERR_FAIL_COND_V_MSG(points.is_empty(), real_t(0.0), "Convex polygon shape has no points.");

	Rect2 rect(points[0] * p_scale, Size2());
	for (const Vector2 &point : points) {
		rect.expand_to(point * p_scale);
	}

	return p_mass * rect.size.dot(rect.size) / real_t(12.0);
}
