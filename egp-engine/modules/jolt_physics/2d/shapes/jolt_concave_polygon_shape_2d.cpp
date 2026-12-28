/**************************************************************************/
/*  jolt_concave_polygon_shape_2d.cpp                                     */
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

#include "jolt_concave_polygon_shape_2d.h"

#include "../../misc/jolt_type_conversions.h"
#include "../jolt_project_settings_2d.h"
#include "../misc/jolt_2d_conversions.h"
#include "jolt_custom_concave_polygon_shape_2d.h"

#include <Jolt/Geometry/Triangle.h>
#include <Jolt/Physics/Collision/Shape/MeshShape.h>

JPH::ShapeRefC JoltConcavePolygonShape2D::_build() const {
	if (unlikely(segments.is_empty())) {
		return nullptr;
	}

	return _build_mesh(Transform2D());
}

JPH::ShapeRefC JoltConcavePolygonShape2D::_build_linear(const JPH::Shape *p_built, const Transform2D &p_linear) const {
	// Jolt scales a mesh exactly; a skew is applied to the points, as GodotConcavePolygonShape2D projects them.
	if (_is_scale(p_linear)) {
		return with_scale(p_built, Vector2(p_linear.columns[0].x, p_linear.columns[1].y));
	}

	return _build_mesh(p_linear);
}

JPH::ShapeRefC JoltConcavePolygonShape2D::_build_mesh(const Transform2D &p_linear) const {
	const float half_depth = _get_half_depth();

	JPH::TriangleList triangles;
	triangles.reserve(static_cast<size_t>(segments.size()) * 2);

	for (int64_t i = 0; i + 1 < segments.size(); i += 2) {
		const JPH::Vec3 a = JoltConv2D::vec_to_jolt(p_linear.basis_xform(segments[i]));
		const JPH::Vec3 b = JoltConv2D::vec_to_jolt(p_linear.basis_xform(segments[i + 1]));

		const JPH::Float3 a_back(a.GetX(), a.GetY(), -half_depth);
		const JPH::Float3 a_front(a.GetX(), a.GetY(), half_depth);
		const JPH::Float3 b_back(b.GetX(), b.GetY(), -half_depth);
		const JPH::Float3 b_front(b.GetX(), b.GetY(), half_depth);

		// One winding, then the other: Jolt ignores back faces in collisions, so a single winding would collide from one
		// side only. Equal points are merged when the mesh is indexed, so neighbouring segments share their edges.
		triangles.emplace_back(a_back, b_back, b_front);
		triangles.emplace_back(a_back, b_front, a_front);
		triangles.emplace_back(a_back, b_front, b_back);
		triangles.emplace_back(a_back, a_front, b_front);
	}

	JPH::MeshShapeSettings shape_settings(triangles);
	shape_settings.mActiveEdgeCosThresholdAngle = JoltProjectSettings2D::active_edge_threshold_cos;
	shape_settings.mPerTriangleUserData = false;

	const JPH::ShapeSettings::ShapeResult shape_result = shape_settings.Create();
	ERR_FAIL_COND_V_MSG(shape_result.HasError(), nullptr, vformat("Failed to build Jolt Physics 2D concave polygon shape with %d segments. It returned the following error: '%s'. This shape belongs to %s.", segments.size() / 2, to_godot(shape_result.GetError()), _owners_to_string()));

	// GodotCollisionSolver2D collides the polygon with a world boundary by its points in Godot's order, which the mesh
	// does not keep (JoltCustomConcavePolygonShape2D).
	JoltCustomConcavePolygonShape2DSettings polygon_settings(shape_result.Get());
	polygon_settings.points = JoltCustomConcavePolygonShape2D::get_godot_points(segments);
	polygon_settings.linear = p_linear;

	const JPH::ShapeSettings::ShapeResult polygon_result = polygon_settings.Create();
	ERR_FAIL_COND_V_MSG(polygon_result.HasError(), nullptr, vformat("Failed to build Jolt Physics 2D concave polygon shape with %d segments. It returned the following error: '%s'. This shape belongs to %s.", segments.size() / 2, to_godot(polygon_result.GetError()), _owners_to_string()));

	return polygon_result.Get();
}

void JoltConcavePolygonShape2D::set_data(const Variant &p_data) {
	ERR_FAIL_COND(p_data.get_type() != Variant::PACKED_VECTOR2_ARRAY);

	const Vector<Vector2> new_segments = p_data;
	ERR_FAIL_COND(new_segments.size() % 2 != 0);

	segments = new_segments;
	destroy();
}

Rect2 JoltConcavePolygonShape2D::get_rect() const {
	if (segments.is_empty()) {
		return Rect2();
	}

	Rect2 rect(segments[0], Size2());
	for (const Vector2 &point : segments) {
		rect.expand_to(point);
	}

	return rect;
}
