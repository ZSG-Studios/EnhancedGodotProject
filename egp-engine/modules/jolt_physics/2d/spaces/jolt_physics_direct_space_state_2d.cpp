/**************************************************************************/
/*  jolt_physics_direct_space_state_2d.cpp                                */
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

#include "jolt_physics_direct_space_state_2d.h"

#include "../../shapes/jolt_custom_motion_shape.h"
#include "../../shapes/jolt_custom_shape_type.h"
#include "../../spaces/jolt_query_collectors.h"
#include "../jolt_physics_server_2d.h"
#include "../misc/jolt_2d_conversions.h"
#include "../misc/jolt_math_2d.h"
#include "../misc/jolt_2d_units.h"
#include "../objects/jolt_body_2d.h"
#include "../objects/jolt_shaped_object_2d.h"
#include "../shapes/jolt_custom_concave_polygon_shape_2d.h"
#include "../shapes/jolt_shape_2d.h"
#include "../shapes/jolt_planar_hit_2d.h"
#include "../shapes/jolt_shape_instance_2d.h"
#include "jolt_motion_filter_2d.h"
#include "jolt_query_filter_2d.h"
#include "jolt_space_2d.h"

#include <Jolt/Physics/Body/Body.h>
#include <Jolt/Physics/Collision/CastResult.h>
#include <Jolt/Physics/Collision/CollidePointResult.h>
#include <Jolt/Physics/Collision/CollideShape.h>
#include <Jolt/Physics/Collision/ManifoldBetweenTwoFaces.h>
#include <Jolt/Physics/Collision/NarrowPhaseQuery.h>
#include <Jolt/Physics/Collision/RayCast.h>
#include <Jolt/Physics/Collision/Shape/ConvexShape.h>
#include <Jolt/Physics/Collision/Shape/DecoratedShape.h>
#include <Jolt/Physics/Collision/Shape/ScaledShape.h>
#include <Jolt/Physics/Collision/TransformedShape.h>
#include <Jolt/Physics/PhysicsSystem.h>

// Queries and the body motion test with Godot 2D semantics (PLAN-B 5.6). The algorithms are GodotSpace2D's and
// GodotPhysicsDirectSpaceState2D's: every (shape, other object's shape) pair is tested on its own, with Godot's
// point-pair callbacks, one-way rules and binary-search casts. The tests themselves are Jolt collisions of the
// extruded 2D shapes (PLAN-B D6) in metres; results are converted back to pixels.

namespace {

// GodotSpace2D's motion-test constants.
constexpr real_t TEST_MOTION_MARGIN_MIN_VALUE = real_t(0.0001);
constexpr real_t TEST_MOTION_MIN_CONTACT_DEPTH_FACTOR = real_t(0.05);
constexpr int MOTION_RECOVER_ATTEMPTS = 4;
constexpr real_t MOTION_RECOVER_FACTOR = real_t(0.4);
constexpr int MOTION_MAX_RECOVER_POINTS = 32;
constexpr uint32_t MOTION_MAX_EXCLUDED_PAIRS = 32;
constexpr int MOTION_CAST_STEPS = 8;

constexpr real_t EPSILON = real_t(CMP_EPSILON);

// Godot's one-way depth test is off when the depth is at least this.
constexpr real_t ONE_WAY_DEPTH_UNLIMITED = real_t(10e20);

// A 2D shape placed for a query: the built Jolt shape, its scale (x, y, 1) and its centre-of-mass transform.
struct QueryShape2D {
	JPH::ShapeRefC shape;
	JPH::Vec3 scale = JPH::Vec3::sOne();
	JPH::RMat44 transform_com = JPH::RMat44::sIdentity();
	bool convex = false;
	// The Godot shape and its Godot transform (pixels), for the pairs worked out as Godot does (solve_boundary_pair).
	const JoltShape2D *godot_shape = nullptr;
	Transform2D godot_transform;

	JPH::RVec3 get_base_offset() const { return transform_com.GetTranslation(); }

	// World bounds of the shape swept by `p_motion`, grown by `p_margin` (metres).
	JPH::AABox get_bounds(JPH::Vec3Arg p_motion, float p_margin) const {
		JPH::AABox bounds = shape->GetWorldSpaceBounds(transform_com, scale);
		JPH::AABox bounds_moved = bounds;
		bounds_moved.Translate(p_motion);
		bounds.Encapsulate(bounds_moved);
		bounds.ExpandBy(JPH::Vec3::sReplicate(p_margin));
		return bounds;
	}
};

// Places `p_shape` at the Godot transform `p_transform` (pixels), rotation, scale and skew alike, as
// GodotCollisionSolver2D does and as JoltShapeCollide2D's place_shape does. Like Godot, any scale is accepted, however
// small; only a transform that collapses the shape exactly is refused: a basis with a zero determinant, or for a
// separation ray, which uses only the Y column, a zero Y column. Fails too if the shape cannot be built.
bool make_query_shape(JoltShape2D &p_shape, const Transform2D &p_transform, QueryShape2D &r_query) {
	real_t rotation = real_t(0.0);
	JPH::ShapeRefC built;
	r_query.scale = JPH::Vec3::sOne();
	r_query.godot_shape = &p_shape;
	r_query.godot_transform = p_transform;

	if (p_shape.get_type() == PS2DE::SHAPE_SEPARATION_RAY) {
		// A ray is placed along the Y column of the transform, with its length scaled by that column.
		const Vector2 axis = p_transform.columns[1];
		ERR_FAIL_COND_V_MSG(axis == Vector2(), false, "A Jolt Physics 2D query was given a separation ray transform with a zero Y axis.");
		built = p_shape.try_build();
		rotation = JoltMath2D::atan2(-axis.x, axis.y);
		r_query.scale = JPH::Vec3(1.0f, static_cast<float>(axis.length()), 1.0f);
	} else {
		ERR_FAIL_COND_V_MSG(p_transform.determinant() == real_t(0.0), false, "A Jolt Physics 2D query was given a transform with a zero scale.");
		built = p_shape.try_build_with_basis(Transform2D(p_transform.columns[0], p_transform.columns[1], Vector2()), rotation);
	}

	if (built == nullptr) {
		return false;
	}

	// A scale without a skew comes back as a scaled shape: take the scale out, so that a convex shape stays convex and
	// can be swept by a motion. The inner shape is referenced before the scaled shape is released, which may free it.
	if (built->GetSubType() == JPH::EShapeSubType::Scaled) {
		const JPH::ScaledShape *scaled = static_cast<const JPH::ScaledShape *>(built.GetPtr());
		const JPH::ShapeRefC inner = scaled->GetInnerShape();
		r_query.scale = scaled->GetScale();
		built = inner;
	}

	const JPH::Quat jolt_rotation = JoltConv2D::rot_to_jolt(rotation);
	const JPH::RVec3 position = JoltConv2D::rvec_to_jolt(p_transform.get_origin());
	const JPH::Vec3 com_offset = jolt_rotation * (built->GetCenterOfMass() * r_query.scale);

	r_query.shape = built;
	r_query.transform_com = JPH::RMat44::sRotationTranslation(jolt_rotation, position + JPH::RVec3(com_offset));
	r_query.convex = built->GetType() == JPH::EShapeType::Convex;
	return true;
}

// One shape of another object, as Godot's broad phase returns it: the object, its Godot shape index and the Jolt
// shape placed in the world.
struct Leaf2D {
	const JoltShapedObject2D *object = nullptr;
	int shape_index = -1;
	JPH::TransformedShape transformed_shape;
};

void collect_leaves(const JoltSpace2D &p_space, const JPH::AABox &p_bounds, const JPH::BroadPhaseLayerFilter &p_broad_phase_layer_filter, const JPH::ObjectLayerFilter &p_object_layer_filter, const JPH::BodyFilter &p_body_filter, LocalVector<Leaf2D> &r_leaves) {
	r_leaves.clear();

	JoltQueryCollectorAll<JPH::TransformedShapeCollector, 32> collector;
	p_space.get_narrow_phase_query().CollectTransformedShapes(p_bounds, collector, p_broad_phase_layer_filter, p_object_layer_filter, p_body_filter);

	for (int i = 0; i < collector.get_hit_count(); ++i) {
		const JPH::TransformedShape &transformed_shape = collector.get_hit(i);

		const JoltShapedObject2D *object = p_space.try_get_shaped(transformed_shape.mBodyID);
		ERR_CONTINUE(object == nullptr);

		const int shape_index = object->find_shape_index(transformed_shape.mSubShapeIDCreator.GetID());
		ERR_CONTINUE(shape_index == -1);

		Leaf2D leaf;
		leaf.object = object;
		leaf.shape_index = shape_index;
		leaf.transformed_shape = transformed_shape;
		r_leaves.push_back(leaf);
	}
}

// One side of a hit for JoltPlanarHit2D: the shape the hit's sub-shape ID leads to, with the number of ID bits that lead
// to it, and its centre-of-mass transform relative to the query's base offset.
struct HitSide2D {
	const JPH::Shape *shape = nullptr;
	JPH::uint sub_shape_id_bits = 0;
	JPH::Mat44 transform_com = JPH::Mat44::sIdentity();
	JPH::Vec3 scale = JPH::Vec3::sOne();

	JPH::SubShapeID get_leaf_sub_shape_id(const JPH::SubShapeID &p_sub_shape_id) const {
		JPH::SubShapeID remainder = p_sub_shape_id;
		if (sub_shape_id_bits > 0) {
			p_sub_shape_id.PopID(sub_shape_id_bits, remainder);
		}
		return remainder;
	}
};

// Puts each hit back in the XY plane (JoltPlanarHit2D: a deep overlap in the plane otherwise resolves along Z through
// the prism caps, with one contact of no depth) and passes it on; hits whose outlines do not overlap are dropped.
class PlanarCollector2D final : public JPH::CollideShapeCollector {
	const HitSide2D &side1;
	const HitSide2D &side2;
	JPH::CollideShapeCollector &target;

public:
	PlanarCollector2D(const HitSide2D &p_side1, const HitSide2D &p_side2, JPH::CollideShapeCollector &r_target) :
			side1(p_side1),
			side2(p_side2),
			target(r_target) {}

	virtual void AddHit(const JPH::CollideShapeResult &p_hit) override {
		JPH::CollideShapeResult hit = p_hit;
		if (!JoltPlanarHit2D::make_planar(*side1.shape, side1.get_leaf_sub_shape_id(hit.mSubShapeID1), side1.transform_com, side1.scale, *side2.shape, side2.get_leaf_sub_shape_id(hit.mSubShapeID2), side2.transform_com, side2.scale, hit)) {
			return;
		}

		target.AddHit(hit);

		if (target.ShouldEarlyOut()) {
			ForceEarlyOut();
		}
	}
};

// The shape of a leaf without its instance-overrides decorator (JoltShape2D::with_instance_overrides), which passes
// sub-shape IDs through unchanged.
const JPH::Shape *get_leaf_inner_shape(const Leaf2D &p_leaf) {
	const JPH::Shape *leaf_shape = p_leaf.transformed_shape.mShape;
	if (leaf_shape->GetSubType() == JoltCustomShapeSubType::INSTANCE_OVERRIDES) {
		leaf_shape = static_cast<const JPH::DecoratedShape *>(leaf_shape)->GetInnerShape();
	}
	return leaf_shape;
}

// Collides the query shape, swept by `p_motion` when it is not zero, with one leaf. Faces are collected only without
// motion (the motion shape has no faces). A concave query shape is not swept: its motion is ignored and it
// collides where it starts, as in Godot (GodotCollisionSolver2D::solve_concave drops the concave shape's motion).
// cast_motion then gives 1.0/1.0 for it, as it ignores what the shape starts inside. (Against a world boundary,
// leaf_collides and add_leaf_point_pairs use solve_boundary_pair instead, which moves it.) Every hit is kept in the XY
// plane (PlanarCollector2D).
void collide_leaf(const QueryShape2D &p_query, JPH::Vec3Arg p_motion, float p_margin, bool p_collect_faces, const Leaf2D &p_leaf, JPH::CollideShapeCollector &r_collector) {
	JPH::CollideShapeSettings settings;
	settings.mMaxSeparationDistance = p_margin;

	const JPH::RVec3 base_offset = p_query.get_base_offset();
	const JPH::Shape *leaf_shape = get_leaf_inner_shape(p_leaf);

	HitSide2D query_side;
	query_side.shape = p_query.shape;
	query_side.transform_com = p_query.transform_com.PostTranslated(-base_offset).ToMat44();
	query_side.scale = p_query.scale;

	HitSide2D leaf_side;
	leaf_side.shape = leaf_shape;
	leaf_side.sub_shape_id_bits = p_leaf.transformed_shape.mSubShapeIDCreator.GetNumBitsWritten();
	leaf_side.transform_com = p_leaf.transformed_shape.GetCenterOfMassTransform().PostTranslated(-base_offset).ToMat44();
	leaf_side.scale = p_leaf.transformed_shape.GetShapeScale();

	if (p_motion.IsNearZero() || !p_query.convex) {
		if (p_collect_faces) {
			settings.mCollectFacesMode = JPH::ECollectFacesMode::CollectFaces;
		}
		PlanarCollector2D planar_collector(query_side, leaf_side, r_collector);
		p_leaf.transformed_shape.CollideShape(p_query.shape, p_query.scale, p_query.transform_com, settings, base_offset, planar_collector);
		return;
	}

	JoltCustomMotionShape motion_shape(static_cast<const JPH::ConvexShape &>(*p_query.shape));
	motion_shape.set_motion(p_query.transform_com.Multiply3x3Transposed(p_motion));
	query_side.shape = &motion_shape;

	PlanarCollector2D planar_collector(query_side, leaf_side, r_collector);
	p_leaf.transformed_shape.CollideShape(&motion_shape, p_query.scale, p_query.transform_com, settings, base_offset, planar_collector);
}

// GodotCollisionSolver2D::solve_static_world_boundary for a query and a leaf that are a world boundary and a concave
// polygon, in either role. Godot moves the polygon's support by the polygon's own margin and motion: the query's when
// the polygon is the query, none when it is the leaf, so a world boundary query's margin and motion play no part. The
// Jolt shapes have neither Godot's point order nor that rule. Returns false when the pair is not one of these; otherwise
// r_hit says whether they touch, with the contact's points on the query and on the leaf in pixels. The motion and margin are
// Godot's, in pixels, so they reach the solver unrounded.
bool solve_boundary_pair(const QueryShape2D &p_query, const Vector2 &p_motion, real_t p_margin, const Leaf2D &p_leaf, bool &r_hit, Vector2 &r_on_query, Vector2 &r_on_leaf) {
	if (p_query.godot_shape == nullptr) {
		return false;
	}

	const JoltShape2D *leaf_shape = p_leaf.object->get_shape(p_leaf.shape_index);
	const PS2DE::ShapeType query_type = p_query.godot_shape->get_type();
	const PS2DE::ShapeType leaf_type = leaf_shape->get_type();
	const Transform2D leaf_transform = p_leaf.object->get_transform_scaled() * p_leaf.object->get_shape_transform_scaled(p_leaf.shape_index);

	if (query_type == PS2DE::SHAPE_CONCAVE_POLYGON && leaf_type == PS2DE::SHAPE_WORLD_BOUNDARY) {
		r_hit = JoltCustomConcavePolygonShape2D::solve_world_boundary(*leaf_shape, leaf_transform, *p_query.godot_shape, p_query.godot_transform, p_motion, p_margin, r_on_leaf, r_on_query);
		return true;
	}

	if (query_type == PS2DE::SHAPE_WORLD_BOUNDARY && leaf_type == PS2DE::SHAPE_CONCAVE_POLYGON) {
		r_hit = JoltCustomConcavePolygonShape2D::solve_world_boundary(*p_query.godot_shape, p_query.godot_transform, *leaf_shape, leaf_transform, Vector2(), real_t(0.0), r_on_query, r_on_leaf);
		return true;
	}

	return false;
}

bool leaf_collides(const QueryShape2D &p_query, JPH::Vec3Arg p_motion, float p_margin, const Vector2 &p_godot_motion, real_t p_godot_margin, const Leaf2D &p_leaf) {
	bool hit = false;
	Vector2 on_query;
	Vector2 on_leaf;
	if (solve_boundary_pair(p_query, p_godot_motion, p_godot_margin, p_leaf, hit, on_query, on_leaf)) {
		return hit;
	}

	JoltQueryCollectorAny<JPH::CollideShapeCollector> collector;
	collide_leaf(p_query, p_motion, p_margin, false, p_leaf, collector);
	return collector.had_hit();
}

// Godot's point pairs for one Jolt hit, in pixels: `a` on the query shape grown by the margin, `b` on the other
// shape. With faces, the pairs are the contact manifold; the prism's front and back points fall on the same 2D
// point and are kept once.
struct PointPair2D {
	Vector2 a;
	Vector2 b;
};

void hit_point_pairs(const JoltSpace2D &p_space, const JPH::CollideShapeResult &p_hit, JPH::RVec3Arg p_base_offset, float p_margin, LocalVector<PointPair2D> &r_pairs) {
	r_pairs.clear();

	const JPH::Vec3 axis = p_hit.mPenetrationAxis.NormalizedOr(JPH::Vec3::sZero());

	JPH::ContactPoints points1;
	JPH::ContactPoints points2;
	if (!p_hit.mShape1Face.empty() && !p_hit.mShape2Face.empty() && !axis.IsNearZero()) {
		const float tolerance = p_space.get_physics_system().GetPhysicsSettings().mManifoldTolerance;
		JPH::ManifoldBetweenTwoFaces(p_hit.mContactPointOn1, p_hit.mContactPointOn2, axis, p_margin + tolerance, p_hit.mShape1Face, p_hit.mShape2Face, points1, points2 JPH_IF_DEBUG_RENDERER(, p_base_offset));
	} else {
		points1.push_back(p_hit.mContactPointOn1);
		points2.push_back(p_hit.mContactPointOn2);
	}

	const JPH::Vec3 margin_offset = axis * p_margin;
	for (JPH::uint i = 0; i < points1.size(); ++i) {
		PointPair2D pair;
		pair.a = JoltConv2D::vec_to_godot(p_base_offset + (points1[i] + margin_offset));
		pair.b = JoltConv2D::vec_to_godot(p_base_offset + points2[i]);

		bool duplicate = false;
		for (const PointPair2D &existing : r_pairs) {
			if (existing.a.is_equal_approx(pair.a) && existing.b.is_equal_approx(pair.b)) {
				duplicate = true;
				break;
			}
		}

		if (!duplicate) {
			r_pairs.push_back(pair);
		}
	}
}

// GodotPhysicsServer2D's CollCbkData and _shape_col_cbk: keeps the deepest `max` point pairs (interleaved a, b in
// `ptr`) and applies the one-way direction and depth.
struct PointCallback2D {
	Vector2 *ptr = nullptr;
	int max = 0;
	int amount = 0;
	int passed = 0;
	int invalid_by_dir = 0;
	Vector2 valid_dir;
	real_t valid_depth = real_t(0.0);

	void add(const Vector2 &p_point_a, const Vector2 &p_point_b) {
		if (max == 0) {
			return;
		}

		const Vector2 rel_dir = p_point_a - p_point_b;
		const real_t rel_length2 = rel_dir.length_squared();
		if (valid_dir != Vector2()) {
			if (valid_depth < ONE_WAY_DEPTH_UNLIMITED) {
				if (rel_length2 > valid_depth * valid_depth || (rel_length2 > EPSILON && valid_dir.dot(rel_dir.normalized()) < EPSILON)) {
					invalid_by_dir++;
					return;
				}
			} else if (rel_length2 > real_t(0.0) && valid_dir.dot(rel_dir.normalized()) < EPSILON) {
				return;
			}
		}

		if (amount == max) {
			real_t min_depth = real_t(1e20);
			int min_depth_index = 0;
			for (int i = 0; i < amount; i++) {
				const real_t depth = ptr[i * 2 + 0].distance_squared_to(ptr[i * 2 + 1]);
				if (depth < min_depth) {
					min_depth = depth;
					min_depth_index = i;
				}
			}

			if (rel_length2 < min_depth) {
				return;
			}

			ptr[min_depth_index * 2 + 0] = p_point_a;
			ptr[min_depth_index * 2 + 1] = p_point_b;
			passed++;
		} else {
			ptr[amount * 2 + 0] = p_point_a;
			ptr[amount * 2 + 1] = p_point_b;
			amount++;
			passed++;
		}
	}
};

// GodotSpace2D's _RestCallbackData2D and _rest_cbk_result: the deepest allowed point pair.
struct RestCallback2D {
	const JoltShapedObject2D *object = nullptr;
	const JoltShapedObject2D *best_object = nullptr;
	int local_shape = 0;
	int best_local_shape = 0;
	int shape = 0;
	int best_shape = 0;
	Vector2 best_contact;
	Vector2 best_normal;
	real_t best_len = real_t(0.0);
	Vector2 valid_dir;
	real_t valid_depth = real_t(0.0);
	real_t min_allowed_depth = real_t(0.0);

	void add(const Vector2 &p_point_a, const Vector2 &p_point_b) {
		const Vector2 contact_rel = p_point_b - p_point_a;
		const real_t len = contact_rel.length();
		if (len < min_allowed_depth || len <= best_len) {
			return;
		}

		const Vector2 normal = contact_rel / len;
		if (valid_dir != Vector2()) {
			if (len > valid_depth || valid_dir.dot(normal) > -EPSILON) {
				return;
			}
		}

		best_len = len;
		best_contact = p_point_b;
		best_normal = normal;
		best_object = object;
		best_shape = shape;
		best_local_shape = local_shape;
	}
};

// Feeds every point pair of the query shape against one leaf to a callback.
template <typename TCallback>
void add_leaf_point_pairs(const JoltSpace2D &p_space, const QueryShape2D &p_query, JPH::Vec3Arg p_motion, float p_margin, const Vector2 &p_godot_motion, real_t p_godot_margin, const Leaf2D &p_leaf, TCallback &r_callback) {
	bool hit = false;
	Vector2 on_query;
	Vector2 on_leaf;
	if (solve_boundary_pair(p_query, p_godot_motion, p_godot_margin, p_leaf, hit, on_query, on_leaf)) {
		if (hit) {
			r_callback.add(on_query, on_leaf);
		}
		return;
	}

	JoltQueryCollectorAnyMulti<JPH::CollideShapeCollector, 32> collector;
	collide_leaf(p_query, p_motion, p_margin, true, p_leaf, collector);

	LocalVector<PointPair2D> pairs;
	for (int i = 0; i < collector.get_hit_count(); ++i) {
		hit_point_pairs(p_space, collector.get_hit(i), p_query.get_base_offset(), p_margin, pairs);
		for (const PointPair2D &pair : pairs) {
			r_callback.add(pair.a, pair.b);
		}
	}
}

// One-way collision of a leaf, as GodotSpace2D reads it: the direction in world space (the shape transform with its
// scale, then normalised) and the user margin.
bool get_one_way(const Leaf2D &p_leaf, Vector2 &r_direction, real_t &r_margin) {
	const JoltShapeInstance2D *instance = p_leaf.object->get_shape_instance(p_leaf.shape_index);
	if (instance == nullptr || !instance->is_one_way()) {
		return false;
	}

	const Transform2D shape_transform = p_leaf.object->get_transform_scaled() * p_leaf.object->get_shape_transform_scaled(p_leaf.shape_index);
	r_direction = shape_transform.basis_xform(instance->get_one_way_direction()).normalized();
	r_margin = instance->get_one_way_margin();
	return true;
}

// The depth a one-way contact may have: the user margin, never less than the motion margin, plus the distance a
// moving platform travelled against the direction in the last step (GodotSpace2D's moving-platform fix).
real_t get_one_way_depth(const Leaf2D &p_leaf, const Vector2 &p_direction, real_t p_one_way_margin, real_t p_margin, float p_last_step) {
	real_t depth = MAX(p_one_way_margin, p_margin);

	const JoltBody2D *body = p_leaf.object->as_body();
	if (body != nullptr && (body->is_kinematic() || body->is_rigid_free())) {
		// Godot's linear_velocity of a kinematic body holds the velocity set on it too, from the moment it is set
		// (GodotBody2D::set_state); here that part is the surface velocity, zero for a rigid body.
		Vector2 motion = (body->get_linear_velocity() + body->get_linear_surface_velocity()) * static_cast<real_t>(p_last_step);
		const real_t motion_length = motion.length();
		motion.normalize();
		depth += motion_length * MAX(motion.dot(-p_direction), real_t(0.0));
	}

	return depth;
}

// Sets the one-way direction and depth of a callback for one (body shape, leaf) pair, or clears them.
template <typename TCallback>
void set_one_way(const JoltShape2D &p_body_shape, const Leaf2D &p_leaf, real_t p_margin, float p_last_step, TCallback &r_callback) {
	Vector2 direction;
	real_t one_way_margin = real_t(0.0);
	if (p_body_shape.allows_one_way_collision() && get_one_way(p_leaf, direction, one_way_margin)) {
		r_callback.valid_dir = direction;
		r_callback.valid_depth = get_one_way_depth(p_leaf, direction, one_way_margin, p_margin, p_last_step);
	} else {
		r_callback.valid_dir = Vector2();
		r_callback.valid_depth = real_t(0.0);
	}
}

// Godot's separation ray acts as a regular shape in the cast when `slide_on_slope` is set.
bool separation_ray_slides_on_slope(const JoltShape2D &p_shape) {
	const Variant data = p_shape.get_data();
	if (data.get_type() != Variant::DICTIONARY) {
		return false;
	}

	const Dictionary dictionary = data;
	return dictionary.get("slide_on_slope", false);
}

// Godot's binary search for the last free fraction of a motion: 8 steps, biased towards the end found so far.
void binary_search_motion(const QueryShape2D &p_query, JPH::Vec3Arg p_motion, float p_margin, const Vector2 &p_godot_motion, real_t p_godot_margin, const Leaf2D &p_leaf, real_t &r_low, real_t &r_high) {
	r_low = real_t(0.0);
	r_high = real_t(1.0);
	real_t fraction_coeff = real_t(0.5);
	for (int step = 0; step < MOTION_CAST_STEPS; step++) {
		const real_t fraction = r_low + (r_high - r_low) * fraction_coeff;
		if (leaf_collides(p_query, p_motion * static_cast<float>(fraction), p_margin, p_godot_motion * fraction, p_godot_margin, p_leaf)) {
			r_high = fraction;
			fraction_coeff = (step == 0 || r_low > real_t(0.0)) ? real_t(0.5) : real_t(0.25);
		} else {
			r_low = fraction;
			fraction_coeff = (step == 0 || r_high < real_t(1.0)) ? real_t(0.5) : real_t(0.75);
		}
	}
}

struct ExcludedPair2D {
	int local_shape = -1;
	const JoltShapedObject2D *object = nullptr;
	int shape_index = -1;
};

bool is_excluded(const LocalVector<ExcludedPair2D> &p_excluded, int p_local_shape, const Leaf2D &p_leaf) {
	for (const ExcludedPair2D &pair : p_excluded) {
		if (pair.local_shape == p_local_shape && pair.object == p_leaf.object && pair.shape_index == p_leaf.shape_index) {
			return true;
		}
	}

	return false;
}

// The moving body's shapes that take part in a motion test.
struct MotionShape2D {
	int index = -1;
	JoltShape2D *shape = nullptr;
	Transform2D transform;
};

} // namespace

JoltPhysicsDirectSpaceState2D::JoltPhysicsDirectSpaceState2D(JoltSpace2D *p_space) :
		space(p_space) {
}

bool JoltPhysicsDirectSpaceState2D::intersect_ray(const PS2DT::RayParameters &p_parameters, PS2DT::RayResult &r_result) {
	ERR_FAIL_COND_V_MSG(space->is_stepping(), false, "intersect_ray must not be called while the physics space is being stepped.");

	space->flush_pending_objects();

	const JoltQueryFilter2D query_filter(*space, p_parameters.collision_mask, p_parameters.collide_with_bodies, p_parameters.collide_with_areas, p_parameters.exclude);

	const JPH::RVec3 from = JoltConv2D::rvec_to_jolt(p_parameters.from);
	const JPH::Vec3 vector = JoltConv2D::vec_to_jolt(p_parameters.to - p_parameters.from);
	const JPH::RRayCast ray(from, vector);

	// A ray starting inside a shape hits it at the start with `hit_from_inside`, and otherwise ignores it: Jolt
	// ignores convex back faces by default. Separation rays cannot be hit (their Jolt shape has no ray test).
	JPH::RayCastSettings settings;
	settings.mTreatConvexAsSolid = p_parameters.hit_from_inside;

	JoltQueryCollectorClosest<JPH::CastRayCollector> collector;
	space->get_narrow_phase_query().CastRay(ray, settings, collector, query_filter, query_filter, query_filter);

	if (!collector.had_hit()) {
		return false;
	}

	const JPH::RayCastResult &hit = collector.get_hit();

	const JoltShapedObject2D *object = space->try_get_shaped(hit.mBodyID);
	ERR_FAIL_NULL_V(object, false);

	const int shape_index = object->find_shape_index(hit.mSubShapeID2);
	ERR_FAIL_COND_V(shape_index == -1, false);

	if (p_parameters.hit_from_inside && hit.mFraction <= 0.0f) {
		r_result.position = p_parameters.from;
		r_result.normal = Vector2();
	} else {
		const JPH::RVec3 position = ray.GetPointOnRay(hit.mFraction);

		JPH::Vec3 normal = object->get_jolt_body()->GetWorldSpaceSurfaceNormal(hit.mSubShapeID2, position);
		if (normal.Dot(vector) > 0.0f) {
			normal = -normal;
		}

		r_result.position = JoltConv2D::vec_to_godot(position);
		r_result.normal = JoltConv2D::dir_to_godot(normal);
	}

	r_result.rid = object->get_rid();
	r_result.collider_id = object->get_instance_id();
	r_result.shape = shape_index;

	return true;
}

int JoltPhysicsDirectSpaceState2D::intersect_point(const PS2DT::PointParameters &p_parameters, PS2DT::ShapeResult *r_results, int p_result_max) {
	ERR_FAIL_COND_V_MSG(space->is_stepping(), 0, "intersect_point must not be called while the physics space is being stepped.");

	if (p_result_max <= 0) {
		return 0;
	}

	space->flush_pending_objects();

	JoltQueryFilter2D query_filter(*space, p_parameters.collision_mask, p_parameters.collide_with_bodies, p_parameters.collide_with_areas, p_parameters.exclude);
	query_filter.set_point_query(p_parameters.canvas_instance_id, p_parameters.pick_point);

	JoltQueryCollectorAll<JPH::CollidePointCollector, 32> collector;
	space->get_narrow_phase_query().CollidePoint(JoltConv2D::rvec_to_jolt(p_parameters.position), collector, query_filter, query_filter, query_filter);

	int count = 0;
	for (int i = 0; i < collector.get_hit_count() && count < p_result_max; ++i) {
		const JPH::CollidePointResult &hit = collector.get_hit(i);

		const JoltShapedObject2D *object = space->try_get_shaped(hit.mBodyID);
		ERR_CONTINUE(object == nullptr);

		const int shape_index = object->find_shape_index(hit.mSubShapeID2);
		ERR_CONTINUE(shape_index == -1);

		// GodotShape2D::contains_point is false for segments, concave polygons and separation rays.
		const PS2DE::ShapeType type = object->get_shape(shape_index)->get_type();
		if (type == PS2DE::SHAPE_SEGMENT || type == PS2DE::SHAPE_CONCAVE_POLYGON || type == PS2DE::SHAPE_SEPARATION_RAY) {
			continue;
		}

		PS2DT::ShapeResult &result = r_results[count++];
		result.rid = object->get_rid();
		result.collider_id = object->get_instance_id();
		result.shape = shape_index;
	}

	return count;
}

int JoltPhysicsDirectSpaceState2D::intersect_shape(const PS2DT::ShapeParameters &p_parameters, PS2DT::ShapeResult *r_results, int p_result_max) {
	ERR_FAIL_COND_V_MSG(space->is_stepping(), 0, "intersect_shape must not be called while the physics space is being stepped.");

	if (p_result_max <= 0) {
		return 0;
	}

	space->flush_pending_objects();

	JoltShape2D *shape = space->get_server()->get_shape(p_parameters.shape_rid);
	ERR_FAIL_NULL_V(shape, 0);

	QueryShape2D query;
	if (!make_query_shape(*shape, p_parameters.transform, query)) {
		return 0;
	}

	const JPH::Vec3 motion = JoltConv2D::vec_to_jolt(p_parameters.motion);
	ERR_FAIL_COND_V_MSG(!p_parameters.motion.is_finite(), 0, "intersect_shape was given a motion that is not finite.");

	const float margin = JoltUnits2D::length_to_jolt(p_parameters.margin);
	const JoltQueryFilter2D query_filter(*space, p_parameters.collision_mask, p_parameters.collide_with_bodies, p_parameters.collide_with_areas, p_parameters.exclude);

	LocalVector<Leaf2D> leaves;
	collect_leaves(*space, query.get_bounds(motion, margin), query_filter, query_filter, query_filter, leaves);

	int count = 0;
	for (const Leaf2D &leaf : leaves) {
		if (count >= p_result_max) {
			break;
		}

		if (!leaf_collides(query, motion, margin, p_parameters.motion, p_parameters.margin, leaf)) {
			continue;
		}

		PS2DT::ShapeResult &result = r_results[count++];
		result.rid = leaf.object->get_rid();
		result.collider_id = leaf.object->get_instance_id();
		result.shape = leaf.shape_index;
	}

	return count;
}

bool JoltPhysicsDirectSpaceState2D::cast_motion(const PS2DT::ShapeParameters &p_parameters, real_t &r_closest_safe, real_t &r_closest_unsafe) {
	r_closest_safe = real_t(1.0);
	r_closest_unsafe = real_t(1.0);

	ERR_FAIL_COND_V_MSG(space->is_stepping(), false, "cast_motion must not be called while the physics space is being stepped.");

	space->flush_pending_objects();

	JoltShape2D *shape = space->get_server()->get_shape(p_parameters.shape_rid);
	ERR_FAIL_NULL_V(shape, false);

	QueryShape2D query;
	if (!make_query_shape(*shape, p_parameters.transform, query)) {
		return false;
	}

	ERR_FAIL_COND_V_MSG(!p_parameters.motion.is_finite(), false, "cast_motion was given a motion that is not finite.");

	const JPH::Vec3 motion = JoltConv2D::vec_to_jolt(p_parameters.motion);
	const float margin = JoltUnits2D::length_to_jolt(p_parameters.margin);
	const JoltQueryFilter2D query_filter(*space, p_parameters.collision_mask, p_parameters.collide_with_bodies, p_parameters.collide_with_areas, p_parameters.exclude);

	LocalVector<Leaf2D> leaves;
	collect_leaves(*space, query.get_bounds(motion, margin), query_filter, query_filter, query_filter, leaves);

	for (const Leaf2D &leaf : leaves) {
		// Does it collide going all the way? Objects the shape starts inside are ignored.
		if (!leaf_collides(query, motion, margin, p_parameters.motion, p_parameters.margin, leaf) || leaf_collides(query, JPH::Vec3::sZero(), margin, Vector2(), p_parameters.margin, leaf)) {
			continue;
		}

		real_t low = real_t(0.0);
		real_t high = real_t(1.0);
		binary_search_motion(query, motion, margin, p_parameters.motion, p_parameters.margin, leaf, low, high);

		if (low < r_closest_safe) {
			r_closest_safe = low;
			r_closest_unsafe = high;
		}
	}

	return true;
}

bool JoltPhysicsDirectSpaceState2D::collide_shape(const PS2DT::ShapeParameters &p_parameters, Vector2 *r_results, int p_result_max, int &r_result_count) {
	r_result_count = 0;

	ERR_FAIL_COND_V_MSG(space->is_stepping(), false, "collide_shape must not be called while the physics space is being stepped.");

	if (p_result_max <= 0) {
		return false;
	}

	space->flush_pending_objects();

	JoltShape2D *shape = space->get_server()->get_shape(p_parameters.shape_rid);
	ERR_FAIL_NULL_V(shape, false);

	QueryShape2D query;
	if (!make_query_shape(*shape, p_parameters.transform, query)) {
		return false;
	}

	const JPH::Vec3 motion = JoltConv2D::vec_to_jolt(p_parameters.motion);
	ERR_FAIL_COND_V_MSG(!p_parameters.motion.is_finite(), false, "collide_shape was given a motion that is not finite.");

	const float margin = JoltUnits2D::length_to_jolt(p_parameters.margin);
	const JoltQueryFilter2D query_filter(*space, p_parameters.collision_mask, p_parameters.collide_with_bodies, p_parameters.collide_with_areas, p_parameters.exclude);

	LocalVector<Leaf2D> leaves;
	collect_leaves(*space, query.get_bounds(motion, margin), query_filter, query_filter, query_filter, leaves);

	PointCallback2D callback;
	callback.ptr = r_results;
	callback.max = p_result_max;

	bool collided = false;
	for (const Leaf2D &leaf : leaves) {
		const int passed_before = callback.passed;
		add_leaf_point_pairs(*space, query, motion, margin, p_parameters.motion, p_parameters.margin, leaf, callback);
		if (callback.passed > passed_before) {
			collided = callback.amount > 0;
		}
	}

	r_result_count = callback.amount;
	return collided;
}

bool JoltPhysicsDirectSpaceState2D::rest_info(const PS2DT::ShapeParameters &p_parameters, PS2DT::ShapeRestInfo *r_info) {
	ERR_FAIL_COND_V_MSG(space->is_stepping(), false, "get_rest_info must not be called while the physics space is being stepped.");
	ERR_FAIL_NULL_V(r_info, false);

	space->flush_pending_objects();

	JoltShape2D *shape = space->get_server()->get_shape(p_parameters.shape_rid);
	ERR_FAIL_NULL_V(shape, false);

	QueryShape2D query;
	if (!make_query_shape(*shape, p_parameters.transform, query)) {
		return false;
	}

	const JPH::Vec3 motion = JoltConv2D::vec_to_jolt(p_parameters.motion);
	ERR_FAIL_COND_V_MSG(!p_parameters.motion.is_finite(), false, "get_rest_info was given a motion that is not finite.");

	// Godot's margin, for solve_boundary_pair.
	const real_t godot_margin = MAX(p_parameters.margin, TEST_MOTION_MARGIN_MIN_VALUE);
	const float margin = JoltUnits2D::margin_to_jolt(MAX(p_parameters.margin, TEST_MOTION_MARGIN_MIN_VALUE));
	const real_t margin_pixels = JoltUnits2D::length_to_godot(margin);
	const JoltQueryFilter2D query_filter(*space, p_parameters.collision_mask, p_parameters.collide_with_bodies, p_parameters.collide_with_areas, p_parameters.exclude);

	LocalVector<Leaf2D> leaves;
	collect_leaves(*space, query.get_bounds(motion, margin), query_filter, query_filter, query_filter, leaves);

	// The allowed depth can't be lower than the motion length, to handle contacts at low speed.
	RestCallback2D callback;
	callback.min_allowed_depth = MIN(p_parameters.motion.length(), margin_pixels * TEST_MOTION_MIN_CONTACT_DEPTH_FACTOR);

	for (const Leaf2D &leaf : leaves) {
		callback.valid_dir = Vector2();
		callback.object = leaf.object;
		callback.shape = leaf.shape_index;
		callback.local_shape = 0;
		add_leaf_point_pairs(*space, query, motion, margin, p_parameters.motion, godot_margin, leaf, callback);
	}

	if (callback.best_len == real_t(0.0) || callback.best_object == nullptr) {
		return false;
	}

	r_info->collider_id = callback.best_object->get_instance_id();
	r_info->shape = callback.best_shape;
	r_info->normal = callback.best_normal;
	r_info->point = callback.best_contact;
	r_info->rid = callback.best_object->get_rid();
	r_info->linear_velocity = callback.best_object->get_velocity_at_position(callback.best_contact);

	return true;
}

bool JoltPhysicsDirectSpaceState2D::body_test_motion(const JoltBody2D &p_body, const PS2DT::MotionParameters &p_parameters, PS2DT::MotionResult *r_result) const {
	ERR_FAIL_COND_V_MSG(space->is_stepping(), false, "body_test_motion (maybe from move_and_slide?) must not be called while the physics space is being stepped.");
	ERR_FAIL_COND_V_MSG(!p_parameters.motion.is_finite(), false, "body_test_motion was given a motion that is not finite.");

	if (r_result != nullptr) {
		r_result->collider_id = ObjectID();
		r_result->collider_shape = 0;
	}

	LocalVector<MotionShape2D> body_shapes;
	if (p_body.in_space()) {
		space->flush_pending_objects();

		for (int i = 0; i < p_body.get_shape_count(); i++) {
			if (p_body.is_shape_disabled(i)) {
				continue;
			}

			MotionShape2D body_shape;
			body_shape.index = i;
			body_shape.shape = p_body.get_shape(i);
			body_shape.transform = p_body.get_shape_transform_scaled(i);
			if (body_shape.shape != nullptr) {
				body_shapes.push_back(body_shape);
			}
		}
	}

	if (body_shapes.is_empty()) {
		if (r_result != nullptr) {
			r_result->travel = p_parameters.motion;
		}
		return false;
	}

	// Godot's margin, for solve_boundary_pair.
	const real_t godot_margin = MAX(p_parameters.margin, TEST_MOTION_MARGIN_MIN_VALUE);
	// Godot never lets the margin reach zero; Jolt's collision tolerance sets the lower bound here.
	const float margin = JoltUnits2D::margin_to_jolt(MAX(p_parameters.margin, TEST_MOTION_MARGIN_MIN_VALUE));
	const real_t margin_pixels = JoltUnits2D::length_to_godot(margin);
	const real_t min_contact_depth = margin_pixels * TEST_MOTION_MIN_CONTACT_DEPTH_FACTOR;
	const real_t motion_length = p_parameters.motion.length();
	const Vector2 motion_normal = motion_length > real_t(0.0) ? p_parameters.motion / motion_length : Vector2();
	const JPH::Vec3 motion = JoltConv2D::vec_to_jolt(p_parameters.motion);
	const float last_step = space->get_last_step();

	const JoltMotionFilter2D motion_filter(p_body, p_parameters.exclude_bodies, p_parameters.exclude_objects);

	Transform2D body_transform = p_parameters.from;
	LocalVector<ExcludedPair2D> excluded_pairs;
	LocalVector<Leaf2D> leaves;
	QueryShape2D query;

	// Step 1: recover from overlaps, pushing out by Godot's factor of the depth, weighted by collision priority.
	bool recovered = false;
	for (int attempt = 0; attempt < MOTION_RECOVER_ATTEMPTS; attempt++) {
		Vector2 points[MOTION_MAX_RECOVER_POINTS * 2];
		real_t priorities[MOTION_MAX_RECOVER_POINTS] = {};

		PointCallback2D callback;
		callback.ptr = points;
		callback.max = MOTION_MAX_RECOVER_POINTS;

		// Only the last attempt's exclusions are valid.
		excluded_pairs.clear();

		int priority_amount = 0;
		bool collided = false;

		for (const MotionShape2D &body_shape : body_shapes) {
			if (!make_query_shape(*body_shape.shape, body_transform * body_shape.transform, query)) {
				continue;
			}

			collect_leaves(*space, query.get_bounds(JPH::Vec3::sZero(), margin), motion_filter, motion_filter, motion_filter, leaves);

			for (const Leaf2D &leaf : leaves) {
				set_one_way(*body_shape.shape, leaf, margin_pixels, last_step, callback);
				callback.invalid_by_dir = 0;

				const int passed_before = callback.passed;
				add_leaf_point_pairs(*space, query, JPH::Vec3::sZero(), margin, Vector2(), godot_margin, leaf, callback);
				const bool did_collide = callback.passed > passed_before;

				const JoltBody2D *other_body = leaf.object->as_body();
				const real_t priority = other_body != nullptr ? other_body->get_collision_priority() : real_t(1.0);
				while (callback.amount > priority_amount) {
					priorities[priority_amount++] = priority;
				}

				if (!did_collide && callback.invalid_by_dir > 0 && excluded_pairs.size() < MOTION_MAX_EXCLUDED_PAIRS) {
					ExcludedPair2D excluded;
					excluded.local_shape = body_shape.index;
					excluded.object = leaf.object;
					excluded.shape_index = leaf.shape_index;
					excluded_pairs.push_back(excluded);
				}

				collided = collided || did_collide;
			}
		}

		if (!collided) {
			break;
		}

		real_t total_weight = real_t(0.0);
		for (int i = 0; i < callback.amount; i++) {
			total_weight += priorities[i];
		}
		const real_t inv_total_weight = Math::is_zero_approx(total_weight) ? real_t(1.0) : static_cast<real_t>(callback.amount) / total_weight;

		recovered = true;

		Vector2 recover_motion;
		for (int i = 0; i < callback.amount; i++) {
			const Vector2 a = points[i * 2 + 0];
			const Vector2 b = points[i * 2 + 1];

			// The plane on b facing a, and the depth of a below it after the recovery so far.
			const Vector2 normal = (a - b).normalized();
			const real_t depth = normal.dot(a + recover_motion) - normal.dot(b);
			if (depth > min_contact_depth + EPSILON) {
				recover_motion -= normal * (depth - min_contact_depth) * MOTION_RECOVER_FACTOR * priorities[i] * inv_total_weight;
			}
		}

		if (recover_motion == Vector2()) {
			break;
		}

		body_transform.columns[2] += recover_motion;
	}

	// Step 2: cast each shape along the motion against each other shape it would hit.
	real_t safe = real_t(1.0);
	real_t unsafe = real_t(1.0);
	int best_shape = -1;

	const real_t contact_max_allowed_penetration = space->get_param(PS2DE::SPACE_PARAM_CONTACT_MAX_ALLOWED_PENETRATION);

	for (const MotionShape2D &body_shape : body_shapes) {
		// Colliding separation rays lets a body snap to the ground; in regular motion they are not needed, unless
		// `slide_on_slope` makes the ray act like a regular shape.
		if (!p_parameters.collide_separation_ray && body_shape.shape->get_type() == PS2DE::SHAPE_SEPARATION_RAY && !separation_ray_slides_on_slope(*body_shape.shape)) {
			continue;
		}

		if (!make_query_shape(*body_shape.shape, body_transform * body_shape.transform, query)) {
			continue;
		}

		collect_leaves(*space, query.get_bounds(motion, 0.0f), motion_filter, motion_filter, motion_filter, leaves);

		bool stuck = false;
		real_t best_safe = real_t(1.0);
		real_t best_unsafe = real_t(1.0);

		for (const Leaf2D &leaf : leaves) {
			if (is_excluded(excluded_pairs, body_shape.index, leaf)) {
				continue;
			}

			// Does it collide going all the way? A concave body shape is not swept (collide_leaf), so this is whether
			// it overlaps where it is; then it is stuck, as in Godot. Against a world boundary it is swept, as Godot
			// sweeps it there (solve_boundary_pair).
			if (!leaf_collides(query, motion, 0.0f, p_parameters.motion, real_t(0.0), leaf)) {
				continue;
			}

			Vector2 one_way_direction;
			real_t one_way_margin = real_t(0.0);
			const bool one_way = body_shape.shape->allows_one_way_collision() && get_one_way(leaf, one_way_direction, one_way_margin);

			// Overlapping at the start: stuck, unless moving away from a one-way shape.
			if (leaf_collides(query, JPH::Vec3::sZero(), 0.0f, Vector2(), real_t(0.0), leaf)) {
				if (one_way && motion_normal.dot(one_way_direction) < real_t(0.0)) {
					continue;
				}

				stuck = true;
				break;
			}

			real_t low = real_t(0.0);
			real_t high = real_t(1.0);
			binary_search_motion(query, motion, 0.0f, p_parameters.motion, real_t(0.0), leaf, low, high);

			if (one_way) {
				// The pair only counts if a contact a little further along faces the one-way direction (Godot
				// extends the fraction by the space's allowed penetration, with no depth limit).
				PointCallback2D direction_callback;
				Vector2 direction_points[2];
				direction_callback.ptr = direction_points;
				direction_callback.max = 1;
				direction_callback.valid_dir = one_way_direction;
				direction_callback.valid_depth = ONE_WAY_DEPTH_UNLIMITED;

				add_leaf_point_pairs(*space, query, motion * static_cast<float>(high + contact_max_allowed_penetration), 0.0f, p_parameters.motion * (high + contact_max_allowed_penetration), real_t(0.0), leaf, direction_callback);
				if (direction_callback.passed == 0) {
					continue;
				}
			}

			if (low < best_safe) {
				best_safe = low;
				best_unsafe = high;
			}
		}

		if (stuck) {
			safe = real_t(0.0);
			unsafe = real_t(0.0);
			best_shape = body_shape.index;
			break;
		}

		if (best_safe == real_t(1.0)) {
			continue;
		}

		if (best_safe < safe) {
			safe = best_safe;
			unsafe = best_unsafe;
			best_shape = body_shape.index;
		}
	}

	// Step 3: the collision at the unsafe position, the deepest allowed contact of the best shape (or of every
	// shape when the motion is free and only the recovery collided).
	bool collided = false;
	if ((p_parameters.recovery_as_collision && recovered) || safe < real_t(1.0)) {
		if (safe >= real_t(1.0)) {
			best_shape = -1;
		}

		Transform2D unsafe_transform = body_transform;
		unsafe_transform.columns[2] += p_parameters.motion * unsafe;

		// The allowed depth can't be lower than the motion length, to handle contacts at low speed.
		RestCallback2D callback;
		callback.min_allowed_depth = MIN(motion_length, min_contact_depth);

		for (const MotionShape2D &body_shape : body_shapes) {
			if (best_shape != -1 && body_shape.index != best_shape) {
				continue;
			}

			if (!make_query_shape(*body_shape.shape, unsafe_transform * body_shape.transform, query)) {
				continue;
			}

			collect_leaves(*space, query.get_bounds(JPH::Vec3::sZero(), margin), motion_filter, motion_filter, motion_filter, leaves);

			for (const Leaf2D &leaf : leaves) {
				if (is_excluded(excluded_pairs, body_shape.index, leaf)) {
					continue;
				}

				set_one_way(*body_shape.shape, leaf, margin_pixels, last_step, callback);
				callback.object = leaf.object;
				callback.shape = leaf.shape_index;
				callback.local_shape = body_shape.index;
				add_leaf_point_pairs(*space, query, JPH::Vec3::sZero(), margin, Vector2(), godot_margin, leaf, callback);
			}
		}

		if (callback.best_len != real_t(0.0) && callback.best_object != nullptr) {
			if (r_result != nullptr) {
				r_result->collider = callback.best_object->get_rid();
				r_result->collider_id = callback.best_object->get_instance_id();
				r_result->collider_shape = callback.best_shape;
				r_result->collision_local_shape = callback.best_local_shape;
				r_result->collision_normal = callback.best_normal;
				r_result->collision_point = callback.best_contact;
				r_result->collision_depth = callback.best_len;
				r_result->collision_safe_fraction = safe;
				r_result->collision_unsafe_fraction = unsafe;
				r_result->collider_velocity = callback.best_object->get_velocity_at_position(callback.best_contact);
				r_result->travel = p_parameters.motion * safe + (body_transform.get_origin() - p_parameters.from.get_origin());
				r_result->remainder = p_parameters.motion - p_parameters.motion * safe;
			}

			collided = true;
		}
	}

	if (!collided && r_result != nullptr) {
		r_result->travel = p_parameters.motion + (body_transform.get_origin() - p_parameters.from.get_origin());
		r_result->remainder = Vector2();
	}

	return collided;
}
