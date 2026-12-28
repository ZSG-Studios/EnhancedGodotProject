/**************************************************************************/
/*  jolt_custom_concave_polygon_shape_2d.cpp                              */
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

#include "jolt_custom_concave_polygon_shape_2d.h"

#include "../misc/jolt_2d_conversions.h"
#include "../misc/jolt_2d_units.h"
#include "jolt_shape_2d.h"

#include "core/error/error_macros.h"
#include "core/templates/hash_map.h"
#include "core/variant/array.h"

#include <Jolt/Physics/Collision/CollideShape.h>
#include <Jolt/Physics/Collision/CollisionDispatch.h>
#include <Jolt/Physics/Collision/Shape/PlaneShape.h>
#include <Jolt/Physics/Collision/ShapeCast.h>

namespace {

JPH::Shape *construct_concave_polygon_2d() {
	return new JoltCustomConcavePolygonShape2D();
}

// Every pair but the one with a plane is the mesh's.
void collide_concave_polygon_vs_shape(const JPH::Shape *p_shape1, const JPH::Shape *p_shape2, JPH::Vec3Arg p_scale1, JPH::Vec3Arg p_scale2, JPH::Mat44Arg p_center_of_mass_transform1, JPH::Mat44Arg p_center_of_mass_transform2, const JPH::SubShapeIDCreator &p_sub_shape_id_creator1, const JPH::SubShapeIDCreator &p_sub_shape_id_creator2, const JPH::CollideShapeSettings &p_collide_shape_settings, JPH::CollideShapeCollector &p_collector, const JPH::ShapeFilter &p_shape_filter) {
	ERR_FAIL_COND(p_shape1->GetSubType() != JoltCustomShapeSubType::CONCAVE_POLYGON_2D);

	const JoltCustomConcavePolygonShape2D *shape1 = static_cast<const JoltCustomConcavePolygonShape2D *>(p_shape1);
	JPH::CollisionDispatch::sCollideShapeVsShape(shape1->GetInnerShape(), p_shape2, p_scale1, p_scale2, p_center_of_mass_transform1, p_center_of_mass_transform2, p_sub_shape_id_creator1, p_sub_shape_id_creator2, p_collide_shape_settings, p_collector, p_shape_filter);
}

void collide_shape_vs_concave_polygon(const JPH::Shape *p_shape1, const JPH::Shape *p_shape2, JPH::Vec3Arg p_scale1, JPH::Vec3Arg p_scale2, JPH::Mat44Arg p_center_of_mass_transform1, JPH::Mat44Arg p_center_of_mass_transform2, const JPH::SubShapeIDCreator &p_sub_shape_id_creator1, const JPH::SubShapeIDCreator &p_sub_shape_id_creator2, const JPH::CollideShapeSettings &p_collide_shape_settings, JPH::CollideShapeCollector &p_collector, const JPH::ShapeFilter &p_shape_filter) {
	ERR_FAIL_COND(p_shape2->GetSubType() != JoltCustomShapeSubType::CONCAVE_POLYGON_2D);

	const JoltCustomConcavePolygonShape2D *shape2 = static_cast<const JoltCustomConcavePolygonShape2D *>(p_shape2);
	JPH::CollisionDispatch::sCollideShapeVsShape(p_shape1, shape2->GetInnerShape(), p_scale1, p_scale2, p_center_of_mass_transform1, p_center_of_mass_transform2, p_sub_shape_id_creator1, p_sub_shape_id_creator2, p_collide_shape_settings, p_collector, p_shape_filter);
}

void cast_concave_polygon_vs_shape(const JPH::ShapeCast &p_shape_cast, const JPH::ShapeCastSettings &p_shape_cast_settings, const JPH::Shape *p_shape, JPH::Vec3Arg p_scale, const JPH::ShapeFilter &p_shape_filter, JPH::Mat44Arg p_center_of_mass_transform2, const JPH::SubShapeIDCreator &p_sub_shape_id_creator1, const JPH::SubShapeIDCreator &p_sub_shape_id_creator2, JPH::CastShapeCollector &p_collector) {
	ERR_FAIL_COND(p_shape_cast.mShape->GetSubType() != JoltCustomShapeSubType::CONCAVE_POLYGON_2D);

	const JoltCustomConcavePolygonShape2D *shape = static_cast<const JoltCustomConcavePolygonShape2D *>(p_shape_cast.mShape);
	const JPH::ShapeCast shape_cast(shape->GetInnerShape(), p_shape_cast.mScale, p_shape_cast.mCenterOfMassStart, p_shape_cast.mDirection);
	JPH::CollisionDispatch::sCastShapeVsShapeLocalSpace(shape_cast, p_shape_cast_settings, p_shape, p_scale, p_shape_filter, p_center_of_mass_transform2, p_sub_shape_id_creator1, p_sub_shape_id_creator2, p_collector);
}

void cast_shape_vs_concave_polygon(const JPH::ShapeCast &p_shape_cast, const JPH::ShapeCastSettings &p_shape_cast_settings, const JPH::Shape *p_shape, JPH::Vec3Arg p_scale, const JPH::ShapeFilter &p_shape_filter, JPH::Mat44Arg p_center_of_mass_transform2, const JPH::SubShapeIDCreator &p_sub_shape_id_creator1, const JPH::SubShapeIDCreator &p_sub_shape_id_creator2, JPH::CastShapeCollector &p_collector) {
	ERR_FAIL_COND(p_shape->GetSubType() != JoltCustomShapeSubType::CONCAVE_POLYGON_2D);

	const JoltCustomConcavePolygonShape2D *shape = static_cast<const JoltCustomConcavePolygonShape2D *>(p_shape);
	JPH::CollisionDispatch::sCastShapeVsShapeLocalSpace(p_shape_cast, p_shape_cast_settings, shape->GetInnerShape(), p_scale, p_shape_filter, p_center_of_mass_transform2, p_sub_shape_id_creator1, p_sub_shape_id_creator2, p_collector);
}

// The polygon against a WorldBoundaryShape2D, as GodotCollisionSolver2D::solve_static_world_boundary: one contact at
// the polygon's support against the boundary's normal when it is below the boundary. Within
// mMaxSeparationDistance above it, the contact is reported as Jolt reports one for any other pair, with a negative
// depth; with 0 this is exactly Godot's test.
void collide_concave_polygon_vs_plane(const JPH::Shape *p_shape1, const JPH::Shape *p_shape2, JPH::Vec3Arg p_scale1, JPH::Vec3Arg p_scale2, JPH::Mat44Arg p_center_of_mass_transform1, JPH::Mat44Arg p_center_of_mass_transform2, const JPH::SubShapeIDCreator &p_sub_shape_id_creator1, const JPH::SubShapeIDCreator &p_sub_shape_id_creator2, const JPH::CollideShapeSettings &p_collide_shape_settings, JPH::CollideShapeCollector &p_collector, const JPH::ShapeFilter &) {
	ERR_FAIL_COND(p_shape1->GetSubType() != JoltCustomShapeSubType::CONCAVE_POLYGON_2D);
	ERR_FAIL_COND(p_shape2->GetSubType() != JPH::EShapeSubType::Plane);
	const JoltCustomConcavePolygonShape2D *polygon = static_cast<const JoltCustomConcavePolygonShape2D *>(p_shape1);
	const JPH::PlaneShape *plane_shape = static_cast<const JPH::PlaneShape *>(p_shape2);

	// The boundary as Godot has it: the points x with normal.dot(x) == d, in pixels.
	const JPH::Plane plane = plane_shape->GetPlane().Scaled(p_scale2).GetTransformed(p_center_of_mass_transform2);
	const JPH::Vec3 jolt_normal = plane.GetNormal();
	const Vector2 normal(static_cast<real_t>(jolt_normal.GetX()), static_cast<real_t>(jolt_normal.GetY()));
	const real_t d = JoltUnits2D::length_to_godot(-plane.GetConstant());

	// The polygon's Godot transform: its placement (a rotation about Z and a position), then its scale, then the linear
	// map its mesh was built with. The mesh's centre of mass is its origin.
	const JPH::Vec3 axis_x = p_center_of_mass_transform1.GetAxisX();
	const JPH::Vec3 axis_y = p_center_of_mass_transform1.GetAxisY();
	const Transform2D placement(Vector2(static_cast<real_t>(axis_x.GetX()), static_cast<real_t>(axis_x.GetY())), Vector2(static_cast<real_t>(axis_y.GetX()), static_cast<real_t>(axis_y.GetY())), JoltConv2D::vec_to_godot(p_center_of_mass_transform1.GetTranslation()));
	const Transform2D scale(Vector2(static_cast<real_t>(p_scale1.GetX()), real_t(0.0)), Vector2(real_t(0.0), static_cast<real_t>(p_scale1.GetY())), Vector2());
	const Transform2D transform = placement * scale * polygon->get_linear();

	// Body pairs pass no margin and no motion to solve_static_world_boundary.
	Vector2 support;
	if (!polygon->get_world_boundary_support(transform, Vector2(), real_t(0.0), normal, support)) {
		return;
	}
	const real_t pd = normal.dot(support);
	const float penetration_depth = JoltUnits2D::length_to_jolt(d - pd);
	if (!(penetration_depth > -p_collide_shape_settings.mMaxSeparationDistance)) {
		return;
	}

	const Vector2 support_boundary = support - normal * (pd - d);
	const float z = p_center_of_mass_transform1.GetTranslation().GetZ();
	JPH::Vec3 point1 = JoltConv2D::vec_to_jolt(support);
	point1.SetZ(z);
	JPH::Vec3 point2 = JoltConv2D::vec_to_jolt(support_boundary);
	point2.SetZ(z);
	const JPH::CollideShapeResult result(point1, point2, -jolt_normal, penetration_depth, p_sub_shape_id_creator1.GetID(), p_sub_shape_id_creator2.GetID(), JPH::TransformedShape::sGetBodyID(p_collector.GetContext()));
	p_collector.AddHit(result);
}

} // namespace

JPH::ShapeSettings::ShapeResult JoltCustomConcavePolygonShape2DSettings::Create() const {
	if (mCachedResult.IsEmpty()) {
		new JoltCustomConcavePolygonShape2D(*this, mCachedResult);
	}

	return mCachedResult;
}

void JoltCustomConcavePolygonShape2D::register_type() {
	JPH::ShapeFunctions &shape_functions = JPH::ShapeFunctions::sGet(JoltCustomShapeSubType::CONCAVE_POLYGON_2D);

	shape_functions.mConstruct = construct_concave_polygon_2d;
	shape_functions.mColor = JPH::Color::sOrange;

	for (const JPH::EShapeSubType sub_type : JPH::sAllSubShapeTypes) {
		JPH::CollisionDispatch::sRegisterCollideShape(JoltCustomShapeSubType::CONCAVE_POLYGON_2D, sub_type, collide_concave_polygon_vs_shape);
		JPH::CollisionDispatch::sRegisterCollideShape(sub_type, JoltCustomShapeSubType::CONCAVE_POLYGON_2D, collide_shape_vs_concave_polygon);
		JPH::CollisionDispatch::sRegisterCastShape(JoltCustomShapeSubType::CONCAVE_POLYGON_2D, sub_type, cast_concave_polygon_vs_shape);
		JPH::CollisionDispatch::sRegisterCastShape(sub_type, JoltCustomShapeSubType::CONCAVE_POLYGON_2D, cast_shape_vs_concave_polygon);
	}

	JPH::CollisionDispatch::sRegisterCollideShape(JoltCustomShapeSubType::CONCAVE_POLYGON_2D, JPH::EShapeSubType::Plane, collide_concave_polygon_vs_plane);
	JPH::CollisionDispatch::sRegisterCollideShape(JPH::EShapeSubType::Plane, JoltCustomShapeSubType::CONCAVE_POLYGON_2D, JPH::CollisionDispatch::sReversedCollideShape);
}

LocalVector<Vector2> JoltCustomConcavePolygonShape2D::get_godot_points(const Vector<Vector2> &p_segments) {
	HashMap<Point2, int> point_map;
	for (const Vector2 &point : p_segments) {
		if (!point_map.has(point)) {
			const int index = static_cast<int>(point_map.size());
			point_map[point] = index;
		}
	}

	LocalVector<Vector2> points;
	points.resize(point_map.size());
	for (const KeyValue<Point2, int> &E : point_map) {
		points[static_cast<uint32_t>(E.value)] = E.key;
	}
	return points;
}

bool JoltCustomConcavePolygonShape2D::get_world_boundary_support(const Transform2D &p_transform, const Vector2 &p_motion, real_t p_margin, const Vector2 &p_normal, Vector2 &r_support) const {
	// GodotConcavePolygonShape2D::get_supports, with the direction solve_static_world_boundary gives it.
	const Vector2 direction = p_transform.affine_inverse().basis_xform(-p_normal).normalized();
	real_t best = real_t(-1e10);
	uint32_t index = 0;
	bool found = false;
	for (uint32_t i = 0; i < points.size(); i++) {
		const real_t distance = direction.dot(points[i]);
		if (distance > best) {
			best = distance;
			index = i;
			found = true;
		}
	}
	if (!found) {
		return false;
	}

	Vector2 support = points[index];
	support += p_margin * support.normalized();
	r_support = p_transform.xform(support) + p_motion;
	return true;
}

bool JoltCustomConcavePolygonShape2D::solve_world_boundary(const JoltShape2D &p_boundary, const Transform2D &p_boundary_transform, const JoltShape2D &p_polygon, const Transform2D &p_polygon_transform, const Vector2 &p_polygon_motion, real_t p_polygon_margin, Vector2 &r_on_boundary, Vector2 &r_on_polygon) {
	ERR_FAIL_COND_V(p_boundary.get_type() != PS2DE::SHAPE_WORLD_BOUNDARY, false);
	ERR_FAIL_COND_V(p_polygon.get_type() != PS2DE::SHAPE_CONCAVE_POLYGON, false);

	// GodotWorldBoundaryShape2D's normal and d, placed as solve_static_world_boundary places them.
	const Array data = p_boundary.get_data();
	ERR_FAIL_COND_V(data.size() != 2, false);
	const Vector2 boundary_normal = data[0];
	const real_t boundary_d = data[1];
	const Vector2 normal = p_boundary_transform.basis_xform(boundary_normal).normalized();
	const Vector2 point = p_boundary_transform.xform(boundary_normal * boundary_d);
	const real_t d = normal.dot(point);

	// The polygon built without a linear map: its points are the shape's own, and p_polygon_transform is all of it.
	const JPH::ShapeRefC built = p_polygon.try_build();
	if (built == nullptr) {
		return false;
	}
	ERR_FAIL_COND_V(built->GetSubType() != JoltCustomShapeSubType::CONCAVE_POLYGON_2D, false);
	const JoltCustomConcavePolygonShape2D *polygon = static_cast<const JoltCustomConcavePolygonShape2D *>(built.GetPtr());

	Vector2 support;
	if (!polygon->get_world_boundary_support(p_polygon_transform, p_polygon_motion, p_polygon_margin, normal, support)) {
		return false;
	}

	const real_t pd = normal.dot(support);
	if (pd >= d) {
		return false;
	}

	r_on_polygon = support;
	r_on_boundary = support - normal * (pd - d);
	return true;
}
