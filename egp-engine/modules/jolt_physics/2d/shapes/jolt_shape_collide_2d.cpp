/**************************************************************************/
/*  jolt_shape_collide_2d.cpp                                             */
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

#include "jolt_shape_collide_2d.h"

#include "../../shapes/jolt_custom_motion_shape.h"
#include "../misc/jolt_2d_conversions.h"
#include "../misc/jolt_math_2d.h"
#include "jolt_custom_concave_polygon_shape_2d.h"
#include "jolt_custom_ray_shape_2d.h"
#include "jolt_planar_hit_2d.h"
#include "jolt_segment_shape_2d.h"
#include "jolt_shape_2d.h"

#include "core/math/geometry_2d.h"
#include "core/math/math_funcs.h"
#include "core/templates/sort_array.h"

#include <Jolt/Physics/Collision/CollideShape.h>
#include <Jolt/Physics/Collision/CollisionCollectorImpl.h>
#include <Jolt/Physics/Collision/CollisionDispatch.h>
#include <Jolt/Physics/Collision/ManifoldBetweenTwoFaces.h>
#include <Jolt/Physics/Collision/Shape/ScaledShape.h>

namespace {

// Points closer than this, in pixels, are one point: a prism's faces give each contact twice, at z = ±half depth.
constexpr real_t SAME_POINT_DISTANCE = real_t(0.01);

// Jolt's default PhysicsSettings::mManifoldTolerance, in metres.
constexpr float MANIFOLD_TOLERANCE = 1.0e-3f;

// One shape placed for the query: its built Jolt shape (or a stand-in for its motion), scale and centre-of-mass
// transform, all in metres.
struct PlacedShape {
	JPH::ShapeRefC built;
	const JPH::Shape *shape = nullptr;
	JPH::Vec3 scale = JPH::Vec3::sOne();
	JPH::Mat44 center_of_mass_transform = JPH::Mat44::sIdentity();
};

// Places a shape under its full transform, rotation, scale and skew alike, as GodotCollisionSolver2D does.
bool place_shape(const JoltShape2D &p_shape, const Transform2D &p_transform, PlacedShape &r_placed) {
	real_t rotation = real_t(0.0);

	if (p_shape.get_type() == PS2DE::SHAPE_SEPARATION_RAY) {
		// A ray is placed along the Y column of the transform with its length scaled by that column, so that a motion
		// can lengthen the ray itself below (solve_separation_ray).
		r_placed.built = p_shape.try_build();
		const Vector2 axis = p_transform.columns[1];
		rotation = JoltMath2D::atan2(-axis.x, axis.y);
		r_placed.scale = JPH::Vec3(1.0f, static_cast<float>(axis.length()), 1.0f);
	} else {
		r_placed.built = p_shape.try_build_with_basis(Transform2D(p_transform.columns[0], p_transform.columns[1], Vector2()), rotation);
		r_placed.scale = JPH::Vec3::sOne();
	}

	if (r_placed.built == nullptr) {
		return false;
	}

	r_placed.shape = r_placed.built.GetPtr();

	// A scale without a skew comes back as a scaled shape: take the scale out, so that the leaf is convex and can be
	// swept by its motion below.
	if (r_placed.shape->GetSubType() == JPH::EShapeSubType::Scaled) {
		const JPH::ScaledShape *scaled = static_cast<const JPH::ScaledShape *>(r_placed.shape);
		r_placed.scale = scaled->GetScale();
		r_placed.shape = scaled->GetInnerShape();
	}

	const JPH::Quat jolt_rotation = JoltConv2D::rot_to_jolt(rotation);
	const JPH::Vec3 position = JoltConv2D::vec_to_jolt(p_transform.get_origin());
	const JPH::Vec3 center_of_mass = jolt_rotation * (r_placed.scale * r_placed.shape->GetCenterOfMass());
	r_placed.center_of_mass_transform = JPH::Mat44::sRotationTranslation(jolt_rotation, position + center_of_mass);

	return true;
}

// GodotPhysicsServer2D::_shape_col_cbk without one-way filtering: keeps the deepest `p_result_max` point pairs.
void add_result(const Vector2 &p_point_a, const Vector2 &p_point_b, Vector2 *r_results, int p_result_max, int &r_result_count) {
	if (p_result_max <= 0) {
		return;
	}

	for (int i = 0; i < r_result_count; i++) {
		if (r_results[i * 2 + 0].distance_to(p_point_a) < SAME_POINT_DISTANCE && r_results[i * 2 + 1].distance_to(p_point_b) < SAME_POINT_DISTANCE) {
			return;
		}
	}

	if (r_result_count < p_result_max) {
		r_results[r_result_count * 2 + 0] = p_point_a;
		r_results[r_result_count * 2 + 1] = p_point_b;
		r_result_count++;
		return;
	}

	// Full: replace the least deep pair if this one is deeper.
	real_t min_depth = real_t(1e20);
	int min_depth_index = 0;
	for (int i = 0; i < r_result_count; i++) {
		const real_t depth = r_results[i * 2 + 0].distance_squared_to(r_results[i * 2 + 1]);
		if (depth < min_depth) {
			min_depth = depth;
			min_depth_index = i;
		}
	}

	if (p_point_a.distance_squared_to(p_point_b) < min_depth) {
		return;
	}

	r_results[min_depth_index * 2 + 0] = p_point_a;
	r_results[min_depth_index * 2 + 1] = p_point_b;
}


// Two segments meet as GodotCollisionSolver2D meets them in shape_collide, where there is no margin: the separating
// axis test of _collision_segment_segment and its contact generation, ported line for line from
// godot_collision_solver_2d_sat.cpp and GodotSegmentShape2D. A zero-thickness pair has no depth for Jolt to find, and
// Godot's answer for it comes from these exact steps. Only collinear segments differ, where Godot has bugs (see
// _contacts_edge_edge).
class GodotSegmentPair2D {
	// GodotShape2D::segment_is_valid_support_threshold and its _lower.
	static constexpr double SUPPORT_THRESHOLD = 0.99998;

	struct Segment {
		Vector2 a;
		Vector2 b;
		// GodotSegmentShape2D::n: B - A turned, not normalized.
		Vector2 n;
		const Transform2D *transform = nullptr;
		Vector2 motion;
		bool cast = false;
	};

	struct ContactPair {
		bool a = false;
		int idx = 0;
		real_t d = real_t(0.0);

		bool operator<(const ContactPair &p_other) const { return d < p_other.d; }
	};

	Segment segment_a;
	Segment segment_b;
	real_t best_depth = real_t(1e15);
	Vector2 best_axis;

	Vector2 *results = nullptr;
	int result_max = 0;
	int *result_count = nullptr;
	bool swap = false;
	Vector2 normal;

	static double _get_support_threshold_lower() {
		return Math::sqrt(1.0 - SUPPORT_THRESHOLD * SUPPORT_THRESHOLD);
	}

	static void _project_range(const Segment &p_segment, const Vector2 &p_normal, const Transform2D &p_transform, real_t &r_min, real_t &r_max) {
		r_max = p_normal.dot(p_transform.xform(p_segment.a));
		r_min = p_normal.dot(p_transform.xform(p_segment.b));
		if (r_max < r_min) {
			SWAP(r_max, r_min);
		}
	}

	static void _project_range_cast(const Segment &p_segment, const Vector2 &p_normal, real_t &r_min, real_t &r_max) {
		real_t min_a = real_t(0.0), max_a = real_t(0.0), min_b = real_t(0.0), max_b = real_t(0.0);
		Transform2D cast_transform = *p_segment.transform;
		cast_transform.columns[2] += p_segment.motion;
		_project_range(p_segment, p_normal, *p_segment.transform, min_a, max_a);
		_project_range(p_segment, p_normal, cast_transform, min_b, max_b);
		r_min = MIN(min_a, min_b);
		r_max = MAX(max_a, max_b);
	}

	static void _get_supports(const Segment &p_segment, const Vector2 &p_normal, Vector2 *r_supports, int &r_amount) {
		if (Math::abs(p_normal.dot(p_segment.n)) > SUPPORT_THRESHOLD) {
			r_supports[0] = p_segment.a;
			r_supports[1] = p_segment.b;
			r_amount = 2;
			return;
		}

		const real_t dp = p_normal.dot(p_segment.b - p_segment.a);
		r_supports[0] = dp > real_t(0.0) ? p_segment.b : p_segment.a;
		r_amount = 1;
	}

	static void _get_supports_transformed_cast(const Segment &p_segment, const Vector2 &p_normal, Vector2 *r_supports, int &r_amount) {
		const Transform2D &transform = *p_segment.transform;
		const Vector2 &cast = p_segment.motion;
		_get_supports(p_segment, transform.basis_xform_inv(p_normal).normalized(), r_supports, r_amount);
		for (int i = 0; i < r_amount; i++) {
			r_supports[i] = transform.xform(r_supports[i]);
		}

		const bool parallel = Math::abs(p_normal.dot(cast.normalized())) < _get_support_threshold_lower();
		if (r_amount == 1) {
			if (parallel) {
				r_amount = 2;
				r_supports[1] = r_supports[0] + cast;
			} else if (cast.dot(p_normal) > real_t(0.0)) {
				r_supports[0] += cast;
			}
		} else {
			if (parallel) {
				if ((r_supports[1] - r_supports[0]).dot(cast) > real_t(0.0)) {
					r_supports[1] += cast;
				} else {
					r_supports[0] += cast;
				}
			} else if (cast.dot(p_normal) > real_t(0.0)) {
				r_supports[0] += cast;
				r_supports[1] += cast;
			}
		}
	}

	static Vector2 _get_xformed_normal(const Segment &p_segment) {
		return (p_segment.transform->xform(p_segment.b) - p_segment.transform->xform(p_segment.a)).normalized().orthogonal();
	}

	// _CollectorCallback2D::call into GodotPhysicsServer2D::_shape_col_cbk.
	void _call(const Vector2 &p_point_a, const Vector2 &p_point_b) {
		if (swap) {
			add_result(p_point_b, p_point_a, results, result_max, *result_count);
		} else {
			add_result(p_point_a, p_point_b, results, result_max, *result_count);
		}
	}

	bool _test_axis(const Vector2 &p_axis) {
		Vector2 axis = p_axis;
		if (Math::is_zero_approx(axis.x) && Math::is_zero_approx(axis.y)) {
			axis = Vector2(0, 1);
		}

		real_t min_a = real_t(0.0), max_a = real_t(0.0), min_b = real_t(0.0), max_b = real_t(0.0);
		if (segment_a.cast) {
			_project_range_cast(segment_a, axis, min_a, max_a);
		} else {
			_project_range(segment_a, axis, *segment_a.transform, min_a, max_a);
		}
		if (segment_b.cast) {
			_project_range_cast(segment_b, axis, min_b, max_b);
		} else {
			_project_range(segment_b, axis, *segment_b.transform, min_b, max_b);
		}

		min_b -= (max_a - min_a) * real_t(0.5);
		max_b += (max_a - min_a) * real_t(0.5);

		real_t dmin = min_b - (min_a + max_a) * real_t(0.5);
		const real_t dmax = max_b - (min_a + max_a) * real_t(0.5);
		if (dmin > real_t(0.0) || dmax < real_t(0.0)) {
			return false;
		}

		dmin = Math::abs(dmin);
		if (dmax < dmin) {
			if (dmax < best_depth) {
				best_depth = dmax;
				best_axis = axis;
			}
		} else if (dmin < best_depth) {
			best_depth = dmin;
			best_axis = -axis;
		}

		return true;
	}

	bool _test_cast() {
		for (const Segment *segment : { &segment_a, &segment_b }) {
			if (segment->cast) {
				const Vector2 direction = segment->motion.normalized();
				if (!_test_axis(direction) || !_test_axis(direction.orthogonal())) {
					return false;
				}
			}
		}
		return true;
	}

	void _contacts_point_point(const Vector2 *p_points_a, const Vector2 *p_points_b) {
		_call(*p_points_a, *p_points_b);
	}

	void _contacts_point_edge(const Vector2 *p_points_a, const Vector2 *p_points_b) {
		_call(*p_points_a, Geometry2D::get_closest_point_to_segment_uncapped(*p_points_a, p_points_b[0], p_points_b[1]));
	}

	// Godot's pair for the point at `p_pair`: the point on its own segment and its projection onto the other's line.
	void _edge_pair(const ContactPair &p_pair, const Vector2 *p_points_a, const Vector2 *p_points_b, real_t p_d_a, real_t p_d_b, Vector2 &r_a, Vector2 &r_b) const {
		if (p_pair.a) {
			r_a = p_points_a[p_pair.idx];
			r_b = normal.plane_project(p_d_b, r_a);
		} else {
			r_b = p_points_b[p_pair.idx];
			r_a = normal.plane_project(p_d_a, r_b);
		}
	}

	// Returns whether the edges collide.
	bool _contacts_edge_edge(const Vector2 *p_points_a, const Vector2 *p_points_b) {
		const Vector2 n = normal;
		const Vector2 t = n.orthogonal();
		const real_t d_a = n.dot(p_points_a[0]);
		const real_t d_b = n.dot(p_points_b[0]);

		ContactPair pairs[4];
		for (int i = 0; i < 4; i++) {
			pairs[i].a = i < 2;
			pairs[i].idx = i % 2;
			pairs[i].d = t.dot(i < 2 ? p_points_a[i] : p_points_b[i - 2]);
		}

		SortArray<ContactPair> sorter;
		sorter.sort(pairs, 4);

		// The two middle points of the four along the edge; a pair with no depth along the normal is no contact.
		int contact_count = 0;
		for (int i = 1; i <= 2; i++) {
			Vector2 a;
			Vector2 b;
			_edge_pair(pairs[i], p_points_a, p_points_b, d_a, d_b, a, b);
			if (n.dot(a) > n.dot(b) - CMP_EPSILON) {
				continue;
			}
			_call(a, b);
			contact_count++;
		}

		if (contact_count > 0) {
			return true;
		}

		// No point has depth: the edges lie on one line (collinear segments). Godot reports a collision with no points
		// here, whether the edges overlap along the line or not; both are upstream bugs, fixed here (COMPAT_OVERLOADS).
		// The edges collide only when they overlap or touch, at the two ends of the overlap, or the one point where
		// they touch.
		const bool lowest_from_one_edge = pairs[0].a == pairs[1].a;
		if (lowest_from_one_edge && pairs[1].d < pairs[2].d) {
			return false;
		}

		for (int i = 1; i <= 2; i++) {
			if (i == 2 && pairs[2].d == pairs[1].d) {
				break;
			}
			Vector2 a;
			Vector2 b;
			_edge_pair(pairs[i], p_points_a, p_points_b, d_a, d_b, a, b);
			_call(a, b);
		}

		return true;
	}

	// Returns whether the shapes collide: only collinear edges can turn out not to.
	bool _contacts_from_supports(const Vector2 *p_points_a, int p_count_a, const Vector2 *p_points_b, int p_count_b) {
		const Vector2 *points_a = p_points_a;
		const Vector2 *points_b = p_points_b;
		int count_a = p_count_a;
		int count_b = p_count_b;
		if (p_count_a > p_count_b) {
			swap = !swap;
			normal = -normal;
			points_a = p_points_b;
			points_b = p_points_a;
			count_a = p_count_b;
			count_b = p_count_a;
		}

		if (count_a == 1 && count_b == 1) {
			_contacts_point_point(points_a, points_b);
		} else if (count_a == 1) {
			_contacts_point_edge(points_a, points_b);
		} else {
			return _contacts_edge_edge(points_a, points_b);
		}

		return true;
	}

	// Whether the segments collide, as SeparatorAxisTest2D::generate_contacts sets `collided`, except for collinear
	// segments (see _contacts_edge_edge).
	bool _generate_contacts() {
		if (best_axis == Vector2()) {
			return false;
		}

		Vector2 supports_a[2];
		int support_count_a = 0;
		if (segment_a.cast) {
			_get_supports_transformed_cast(segment_a, -best_axis, supports_a, support_count_a);
		} else {
			_get_supports(segment_a, segment_a.transform->basis_xform_inv(-best_axis).normalized(), supports_a, support_count_a);
			for (int i = 0; i < support_count_a; i++) {
				supports_a[i] = segment_a.transform->xform(supports_a[i]);
			}
		}

		Vector2 supports_b[2];
		int support_count_b = 0;
		if (segment_b.cast) {
			_get_supports_transformed_cast(segment_b, best_axis, supports_b, support_count_b);
		} else {
			_get_supports(segment_b, segment_b.transform->basis_xform_inv(best_axis).normalized(), supports_b, support_count_b);
			for (int i = 0; i < support_count_b; i++) {
				supports_b[i] = segment_b.transform->xform(supports_b[i]);
			}
		}

		normal = best_axis;
		return _contacts_from_supports(supports_a, support_count_a, supports_b, support_count_b);
	}

	static Segment _make_segment(const JoltSegmentShape2D &p_shape, const Transform2D &p_transform, const Vector2 &p_motion) {
		Segment segment;
		segment.a = p_shape.get_a();
		segment.b = p_shape.get_b();
		segment.n = (segment.b - segment.a).orthogonal();
		segment.transform = &p_transform;
		segment.motion = p_motion;
		segment.cast = p_motion != Vector2();
		return segment;
	}

public:
	GodotSegmentPair2D(const JoltSegmentShape2D &p_shape_a, const Transform2D &p_transform_a, const Vector2 &p_motion_a, const JoltSegmentShape2D &p_shape_b, const Transform2D &p_transform_b, const Vector2 &p_motion_b, Vector2 *r_results, int p_result_max, int &r_result_count) :
			segment_a(_make_segment(p_shape_a, p_transform_a, p_motion_a)),
			segment_b(_make_segment(p_shape_b, p_transform_b, p_motion_b)),
			results(r_results),
			result_max(p_result_max),
			result_count(&r_result_count) {}

	// _collision_segment_segment without a margin (shape_collide passes none) and without a previous axis.
	bool collide() {
		if (!_test_cast()) {
			return false;
		}
		if (!_test_axis(_get_xformed_normal(segment_a))) {
			return false;
		}
		if (!_test_axis(_get_xformed_normal(segment_b))) {
			return false;
		}
		return _generate_contacts();
	}
};
} // namespace

bool JoltShapeCollide2D::collide(const JoltShape2D &p_shape_a, const Transform2D &p_transform_a, const Vector2 &p_motion_a, const JoltShape2D &p_shape_b, const Transform2D &p_transform_b, const Vector2 &p_motion_b, Vector2 *r_results, int p_result_max, int &r_result_count) {
	r_result_count = 0;

	// Jolt collides a mesh or a plane only with convex shapes. Godot 2D has no contact between two concave polygons or
	// two world boundaries either. A world boundary and a concave polygon collide as solve_static_world_boundary has
	// them, with the polygon's motion.
	if (!p_shape_a.is_convex() && !p_shape_b.is_convex()) {
		const bool boundary_a = p_shape_a.get_type() == PS2DE::SHAPE_WORLD_BOUNDARY;
		const bool boundary_b = p_shape_b.get_type() == PS2DE::SHAPE_WORLD_BOUNDARY;
		if (boundary_a == boundary_b) {
			return false;
		}

		Vector2 on_boundary;
		Vector2 on_polygon;
		if (boundary_a) {
			if (!JoltCustomConcavePolygonShape2D::solve_world_boundary(p_shape_a, p_transform_a, p_shape_b, p_transform_b, p_motion_b, real_t(0.0), on_boundary, on_polygon)) {
				return false;
			}
			add_result(on_boundary, on_polygon, r_results, p_result_max, r_result_count);
		} else {
			if (!JoltCustomConcavePolygonShape2D::solve_world_boundary(p_shape_b, p_transform_b, p_shape_a, p_transform_a, p_motion_a, real_t(0.0), on_boundary, on_polygon)) {
				return false;
			}
			add_result(on_polygon, on_boundary, r_results, p_result_max, r_result_count);
		}
		return true;
	}

	if (p_shape_a.get_type() == PS2DE::SHAPE_SEGMENT && p_shape_b.get_type() == PS2DE::SHAPE_SEGMENT) {
		GodotSegmentPair2D pair(static_cast<const JoltSegmentShape2D &>(p_shape_a), p_transform_a, p_motion_a, static_cast<const JoltSegmentShape2D &>(p_shape_b), p_transform_b, p_motion_b, r_results, p_result_max, r_result_count);
		return pair.collide();
	}

	PlacedShape placed_a;
	PlacedShape placed_b;
	if (!place_shape(p_shape_a, p_transform_a, placed_a) || !place_shape(p_shape_b, p_transform_b, placed_b)) {
		return false;
	}

	// Motion, as in GodotCollisionSolver2D: a convex shape is swept by its motion (the support function moves along it),
	// and a separation ray grows by the part of the motion along it. Concave shapes and world boundaries keep still, and
	// so does the other shape of a pair with a separation ray (solve_separation_ray takes only the ray's motion).
	PlacedShape *placed[2] = { &placed_a, &placed_b };
	const Vector2 motions[2] = { p_motion_a, p_motion_b };
	const Transform2D *transforms[2] = { &p_transform_a, &p_transform_b };
	JPH::Ref<JoltCustomRayShape2D> extended_rays[2];
	JPH::Ref<JoltCustomMotionShape> motion_shapes[2];

	const bool is_ray[2] = { placed_a.shape->GetSubType() == JoltCustomShapeSubType::RAY_2D, placed_b.shape->GetSubType() == JoltCustomShapeSubType::RAY_2D };

	for (int i = 0; i < 2; i++) {
		PlacedShape &shape = *placed[i];
		if (motions[i] == Vector2() || shape.shape->GetType() != JPH::EShapeType::Convex || (!is_ray[i] && is_ray[1 - i])) {
			continue;
		}

		if (is_ray[i]) {
			const JoltCustomRayShape2D *ray = static_cast<const JoltCustomRayShape2D *>(shape.shape);
			const Vector2 ray_axis = transforms[i]->columns[1];
			const real_t ray_axis_length = ray_axis.length();
			if (ray_axis_length > real_t(0.0)) {
				const real_t extension = MAX(real_t(0.0), (ray_axis / ray_axis_length).dot(motions[i]));
				extended_rays[i] = new JoltCustomRayShape2D(ray->length + JoltUnits2D::length_to_jolt(extension / ray_axis_length), ray->slide_on_slope);
				shape.shape = extended_rays[i].GetPtr();
			}
			continue;
		}

		const JPH::Vec3 motion_local = shape.center_of_mass_transform.Multiply3x3Transposed(JoltConv2D::vec_to_jolt(motions[i]));
		motion_shapes[i] = new JoltCustomMotionShape(static_cast<const JPH::ConvexShape &>(*shape.shape));
		motion_shapes[i]->set_motion(motion_local);
		shape.shape = motion_shapes[i].GetPtr();
	}

	JPH::CollideShapeSettings settings;
	settings.mCollectFacesMode = p_result_max > 1 ? JPH::ECollectFacesMode::CollectFaces : JPH::ECollectFacesMode::NoFaces;
	settings.mMaxSeparationDistance = 0.0f;

	JPH::AllHitCollisionCollector<JPH::CollideShapeCollector> collector;
	JPH::CollisionDispatch::sCollideShapeVsShape(placed_a.shape, placed_b.shape, placed_a.scale, placed_b.scale, placed_a.center_of_mass_transform, placed_b.center_of_mass_transform, JPH::SubShapeIDCreator(), JPH::SubShapeIDCreator(), settings, collector);

	bool had_hit = false;

	for (JPH::CollideShapeResult &hit : collector.mHits) {
		// The placed shapes are the leaves: shape_collide places no compound, so the hit's sub-shape IDs are the leaves' own.
		if (!JoltPlanarHit2D::make_planar(*placed_a.shape, hit.mSubShapeID1, placed_a.center_of_mass_transform, placed_a.scale, *placed_b.shape, hit.mSubShapeID2, placed_b.center_of_mass_transform, placed_b.scale, hit)) {
			continue;
		}
		had_hit = true;

		JPH::Vec3 penetration_axis = hit.mPenetrationAxis;
		penetration_axis.SetZ(0.0f);
		penetration_axis = penetration_axis.NormalizedOr(JPH::Vec3::sZero());

		JPH::ContactPoints points_a;
		JPH::ContactPoints points_b;
		if (settings.mCollectFacesMode == JPH::ECollectFacesMode::CollectFaces && penetration_axis != JPH::Vec3::sZero()) {
			JPH::ManifoldBetweenTwoFaces(hit.mContactPointOn1, hit.mContactPointOn2, penetration_axis, MANIFOLD_TOLERANCE, hit.mShape1Face, hit.mShape2Face, points_a, points_b JPH_IF_DEBUG_RENDERER(, JPH::RVec3::sZero()));
		} else {
			points_a.push_back(hit.mContactPointOn1);
			points_b.push_back(hit.mContactPointOn2);
		}

		for (JPH::uint i = 0; i < points_a.size(); i++) {
			add_result(JoltConv2D::vec_to_godot(points_a[i]), JoltConv2D::vec_to_godot(points_b[i]), r_results, p_result_max, r_result_count);
		}
	}

	return had_hit;
}
