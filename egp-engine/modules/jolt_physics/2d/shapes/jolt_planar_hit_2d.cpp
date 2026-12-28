/**************************************************************************/
/*  jolt_planar_hit_2d.cpp                                                */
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

#include "jolt_planar_hit_2d.h"

#include "../../shapes/jolt_custom_shape_type.h"

#include "core/math/math_funcs.h"
#include "core/templates/local_vector.h"

#include <Jolt/Physics/Collision/Shape/ConvexShape.h>

#include <cfloat>

namespace {

// Convergence tolerance, in metres, and iteration limit of the penetration search in the XY plane.
constexpr float XY_PENETRATION_TOLERANCE = 1.0e-5f;
constexpr int XY_PENETRATION_MAX_ITERATIONS = 32;

// One side of a hit for the penetration search in the XY plane: a convex shape (through its support function) or one
// triangle of a concave polygon, in world space.
class XYSupport {
	JPH::ConvexShape::SupportBuffer buffer;
	const JPH::ConvexShape::Support *support = nullptr;
	JPH::Mat44 transform = JPH::Mat44::sIdentity();
	JPH::Shape::SupportingFace triangle;

public:
	XYSupport() = default;
	// `support` points into `buffer`.
	XYSupport(const XYSupport &) = delete;
	XYSupport &operator=(const XYSupport &) = delete;

	bool init(const JPH::Shape &p_leaf, const JPH::SubShapeID &p_leaf_sub_shape_id, JPH::Mat44Arg p_center_of_mass_transform, JPH::Vec3Arg p_scale) {
		switch (p_leaf.GetType()) {
			case JPH::EShapeType::Convex: {
				if (p_leaf.GetSubType() == JoltCustomShapeSubType::RAY_2D) {
					return false;
				}
				const JPH::ConvexShape &convex = static_cast<const JPH::ConvexShape &>(p_leaf);
				support = convex.GetSupportFunction(JPH::ConvexShape::ESupportMode::IncludeConvexRadius, buffer, p_scale);
				transform = p_center_of_mass_transform;
				return true;
			}
			case JPH::EShapeType::Decorated: {
				// A concave polygon's mesh under JoltCustomConcavePolygonShape2D, which passes its faces through.
				if (p_leaf.GetSubType() != JoltCustomShapeSubType::CONCAVE_POLYGON_2D) {
					return false;
				}
				p_leaf.GetSupportingFace(p_leaf_sub_shape_id, JPH::Vec3::sAxisX(), p_scale, p_center_of_mass_transform, triangle);
				return triangle.size() == 3;
			}
			case JPH::EShapeType::Mesh: {
				p_leaf.GetSupportingFace(p_leaf_sub_shape_id, JPH::Vec3::sAxisX(), p_scale, p_center_of_mass_transform, triangle);
				return triangle.size() == 3;
			}
			default: {
				return false;
			}
		}
	}

	// The point of this side furthest along `p_direction`, both in world space.
	JPH::Vec3 get(JPH::Vec3Arg p_direction) const {
		if (support != nullptr) {
			return transform * support->GetSupport(transform.Multiply3x3Transposed(p_direction));
		}

		JPH::Vec3 best = triangle[0];
		for (JPH::uint i = 1; i < triangle.size(); i++) {
			if (triangle[i].Dot(p_direction) > best.Dot(p_direction)) {
				best = triangle[i];
			}
		}
		return best;
	}
};

// A vertex of the Minkowski difference A - B, with the points of A and B that make it.
struct DifferenceVertex {
	JPH::Vec3 difference;
	JPH::Vec3 on_a;
	JPH::Vec3 on_b;
};

DifferenceVertex get_difference_vertex(const XYSupport &p_a, const XYSupport &p_b, JPH::Vec3Arg p_direction) {
	DifferenceVertex vertex;
	vertex.on_a = p_a.get(p_direction);
	vertex.on_b = p_b.get(-p_direction);
	vertex.on_a.SetZ(0.0f);
	vertex.on_b.SetZ(0.0f);
	vertex.difference = vertex.on_a - vertex.on_b;
	return vertex;
}

// The shortest way out of an overlap of two 2D shapes, searched only in the XY plane: the expanding polygon algorithm
// (EPA) in 2D on the Minkowski difference A - B, whose XY section is the difference of the shapes' 2D outlines: every
// shape is symmetric about z = 0, so its support along a direction in the plane lies on its outline at z = 0. Returns
// false when the outlines do not overlap. On success `r_axis` is the direction to move B out (Jolt's penetration axis)
// and the contact points satisfy on_a - on_b = depth * axis, as Jolt's do.
bool find_penetration_xy(const XYSupport &p_a, const XYSupport &p_b, JPH::Vec3 &r_axis, JPH::Vec3 &r_on_a, JPH::Vec3 &r_on_b) {
	// Start from eight directions around the plane; their supports form a convex polygon, counter-clockwise.
	LocalVector<DifferenceVertex> polygon;
	for (int i = 0; i < 8; i++) {
		const float angle = static_cast<float>(i) * (JPH::JPH_PI / 4.0f);
		const DifferenceVertex vertex = get_difference_vertex(p_a, p_b, JPH::Vec3(JPH::Cos(angle), JPH::Sin(angle), 0.0f));
		if (polygon.is_empty() || ((vertex.difference - polygon[polygon.size() - 1].difference).LengthSq() > XY_PENETRATION_TOLERANCE * XY_PENETRATION_TOLERANCE && (vertex.difference - polygon[0].difference).LengthSq() > XY_PENETRATION_TOLERANCE * XY_PENETRATION_TOLERANCE)) {
			polygon.push_back(vertex);
		}
	}

	if (polygon.size() < 3) {
		return false;
	}

	for (int iteration = 0; iteration < XY_PENETRATION_MAX_ITERATIONS; iteration++) {
		// The edge closest to the origin, by signed distance (negative when the origin lies outside that edge).
		uint32_t closest_edge = 0;
		float closest_distance = FLT_MAX;
		JPH::Vec3 closest_normal = JPH::Vec3::sZero();
		for (uint32_t i = 0; i < polygon.size(); i++) {
			const JPH::Vec3 edge = polygon[(i + 1) % polygon.size()].difference - polygon[i].difference;
			const JPH::Vec3 normal = JPH::Vec3(edge.GetY(), -edge.GetX(), 0.0f).NormalizedOr(JPH::Vec3::sZero());
			if (normal == JPH::Vec3::sZero()) {
				continue;
			}
			const float distance = normal.Dot(polygon[i].difference);
			if (distance < closest_distance) {
				closest_distance = distance;
				closest_normal = normal;
				closest_edge = i;
			}
		}

		if (closest_normal == JPH::Vec3::sZero()) {
			return false;
		}

		const DifferenceVertex vertex = get_difference_vertex(p_a, p_b, closest_normal);
		const bool converged = vertex.difference.Dot(closest_normal) - closest_distance < XY_PENETRATION_TOLERANCE;

		if (converged || iteration == XY_PENETRATION_MAX_ITERATIONS - 1) {
			if (closest_distance <= 0.0f) {
				return false;
			}

			// The contact points: where the closest point of the edge to the origin lies between its two vertices.
			const DifferenceVertex &start = polygon[closest_edge];
			const DifferenceVertex &end = polygon[(closest_edge + 1) % polygon.size()];
			const JPH::Vec3 edge = end.difference - start.difference;
			const float fraction = JPH::Clamp((closest_normal * closest_distance - start.difference).Dot(edge) / edge.LengthSq(), 0.0f, 1.0f);
			r_axis = closest_normal;
			r_on_a = start.on_a + (end.on_a - start.on_a) * fraction;
			r_on_b = start.on_b + (end.on_b - start.on_b) * fraction;
			return true;
		}

		polygon.insert(closest_edge + 1, vertex);
	}

	return false;
}

} // namespace

bool JoltPlanarHit2D::make_planar(const JPH::Shape &p_leaf1, const JPH::SubShapeID &p_leaf_sub_shape_id1, JPH::Mat44Arg p_com_transform1, JPH::Vec3Arg p_scale1, const JPH::Shape &p_leaf2, const JPH::SubShapeID &p_leaf_sub_shape_id2, JPH::Mat44Arg p_com_transform2, JPH::Vec3Arg p_scale2, JPH::CollideShapeResult &r_hit) {
	// A zero axis (a touching hit) counts as planar, as in shape_collide before this helper.
	if (Math::abs(r_hit.mPenetrationAxis.NormalizedOr(JPH::Vec3::sZero()).GetZ()) <= JoltPlanarHit2D::MAX_AXIS_Z) {
		r_hit.mPenetrationAxis.SetZ(0.0f);
		return true;
	}

	XYSupport support1;
	XYSupport support2;
	if (!support1.init(p_leaf1, p_leaf_sub_shape_id1, p_com_transform1, p_scale1) || !support2.init(p_leaf2, p_leaf_sub_shape_id2, p_com_transform2, p_scale2)) {
		return true;
	}

	JPH::Vec3 axis_xy;
	JPH::Vec3 on1;
	JPH::Vec3 on2;
	if (!find_penetration_xy(support1, support2, axis_xy, on1, on2)) {
		return false;
	}

	r_hit.mPenetrationAxis = axis_xy;
	r_hit.mPenetrationDepth = (on1 - on2).Dot(axis_xy);
	r_hit.mContactPointOn1 = on1;
	r_hit.mContactPointOn2 = on2;

	// The faces facing each other along the new axis, with the directions Jolt's convex collision uses.
	r_hit.mShape1Face.clear();
	r_hit.mShape2Face.clear();
	p_leaf1.GetSupportingFace(p_leaf_sub_shape_id1, p_com_transform1.Multiply3x3Transposed(-axis_xy), p_scale1, p_com_transform1, r_hit.mShape1Face);
	p_leaf2.GetSupportingFace(p_leaf_sub_shape_id2, p_com_transform2.Multiply3x3Transposed(axis_xy), p_scale2, p_com_transform2, r_hit.mShape2Face);

	return true;
}
