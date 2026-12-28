/**************************************************************************/
/*  jolt_custom_concave_polygon_shape_2d.h                                */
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

#include "../../shapes/jolt_custom_shape_type.h"

#include "core/math/transform_2d.h"
#include "core/math/vector2.h"
#include "core/templates/local_vector.h"
#include "core/templates/vector.h"

#include <Jolt/Jolt.h>

#include <Jolt/Physics/Collision/Shape/DecoratedShape.h>
#include <Jolt/Physics/Collision/TransformedShape.h>

class JoltShape2D;

// A ConcavePolygonShape2D's mesh (subtype CONCAVE_POLYGON_2D) with what GodotCollisionSolver2D needs that the mesh
// does not keep: the polygon's points in GodotConcavePolygonShape2D's order, in pixels, and the linear map the mesh
// was built with. Against a world boundary (a Jolt plane) it collides as solve_static_world_boundary does; everything
// else goes to the mesh. The shape is built from the Godot shape and is not part of the rollback record.
class JoltCustomConcavePolygonShape2DSettings final : public JPH::DecoratedShapeSettings {
public:
	LocalVector<Vector2> points;
	Transform2D linear;

	using JPH::DecoratedShapeSettings::DecoratedShapeSettings;

	virtual ShapeResult Create() const override;
};

class JoltCustomConcavePolygonShape2D final : public JPH::DecoratedShape {
	LocalVector<Vector2> points;
	Transform2D linear;

public:
	// Registers the shape and its collisions: with a plane as above, with anything else through the mesh. Call once,
	// before any 2D shape is built.
	static void register_type();

	// The points of GodotConcavePolygonShape2D::set_data for `p_segments` (pairs of points), in its order: each distinct
	// point where it first appears.
	static LocalVector<Vector2> get_godot_points(const Vector<Vector2> &p_segments);

	JoltCustomConcavePolygonShape2D() :
			JPH::DecoratedShape(JoltCustomShapeSubType::CONCAVE_POLYGON_2D) {}

	JoltCustomConcavePolygonShape2D(const JoltCustomConcavePolygonShape2DSettings &p_settings, JPH::Shape::ShapeResult &p_result) :
			JPH::DecoratedShape(JoltCustomShapeSubType::CONCAVE_POLYGON_2D, p_settings, p_result),
			points(p_settings.points),
			linear(p_settings.linear) {
		if (!p_result.HasError()) {
			p_result.Set(this);
		}
	}

	// The linear map the mesh was built with; the rest of the polygon's Godot transform is the Jolt placement and scale.
	const Transform2D &get_linear() const { return linear; }

	// GodotConcavePolygonShape2D::get_supports for the direction -p_normal of a world boundary, as
	// GodotCollisionSolver2D::solve_static_world_boundary takes it: the first of the points furthest along the direction
	// mapped into the polygon's space, moved out by p_margin along itself, then placed by p_transform (the polygon's full
	// Godot transform) and moved by p_motion, in pixels. False when the polygon has no point to give, as when it is empty.
	bool get_world_boundary_support(const Transform2D &p_transform, const Vector2 &p_motion, real_t p_margin, const Vector2 &p_normal, Vector2 &r_support) const;

	// GodotCollisionSolver2D::solve_static_world_boundary for a WorldBoundaryShape2D and a ConcavePolygonShape2D with
	// their Godot transforms, in pixels, for the queries that have both (only the polygon has a motion and a margin). On a
	// hit, r_on_boundary and r_on_polygon are the contact's points on each. False when the support is not below the
	// boundary, or when a shape cannot be built.
	static bool solve_world_boundary(const JoltShape2D &p_boundary, const Transform2D &p_boundary_transform, const JoltShape2D &p_polygon, const Transform2D &p_polygon_transform, const Vector2 &p_polygon_motion, real_t p_polygon_margin, Vector2 &r_on_boundary, Vector2 &r_on_polygon);

	virtual JPH::AABox GetLocalBounds() const override { return mInnerShape->GetLocalBounds(); }

	virtual JPH::AABox GetWorldSpaceBounds(JPH::Mat44Arg p_center_of_mass_transform, JPH::Vec3Arg p_scale) const override { return mInnerShape->GetWorldSpaceBounds(p_center_of_mass_transform, p_scale); }

	virtual float GetInnerRadius() const override { return mInnerShape->GetInnerRadius(); }

	virtual JPH::MassProperties GetMassProperties() const override { return mInnerShape->GetMassProperties(); }

	virtual JPH::Vec3 GetSurfaceNormal(const JPH::SubShapeID &p_sub_shape_id, JPH::Vec3Arg p_local_surface_position) const override { return mInnerShape->GetSurfaceNormal(p_sub_shape_id, p_local_surface_position); }

	virtual JPH::TransformedShape GetSubShapeTransformedShape(const JPH::SubShapeID &p_sub_shape_id, JPH::Vec3Arg p_position_com, JPH::QuatArg p_rotation, JPH::Vec3Arg p_scale, JPH::SubShapeID &p_remainder) const override { return mInnerShape->GetSubShapeTransformedShape(p_sub_shape_id, p_position_com, p_rotation, p_scale, p_remainder); }

	virtual void GetSubmergedVolume(JPH::Mat44Arg p_center_of_mass_transform, JPH::Vec3Arg p_scale, const JPH::Plane &p_surface, float &p_total_volume, float &p_submerged_volume, JPH::Vec3 &p_center_of_buoyancy JPH_IF_DEBUG_RENDERER(, JPH::RVec3Arg p_base_offset)) const override { mInnerShape->GetSubmergedVolume(p_center_of_mass_transform, p_scale, p_surface, p_total_volume, p_submerged_volume, p_center_of_buoyancy JPH_IF_DEBUG_RENDERER(, p_base_offset)); }

#ifdef JPH_DEBUG_RENDERER
	virtual void Draw(JPH::DebugRenderer *p_renderer, JPH::RMat44Arg p_center_of_mass_transform, JPH::Vec3Arg p_scale, JPH::ColorArg p_color, bool p_use_material_colors, bool p_draw_wireframe) const override { mInnerShape->Draw(p_renderer, p_center_of_mass_transform, p_scale, p_color, p_use_material_colors, p_draw_wireframe); }

	virtual void DrawGetSupportFunction(JPH::DebugRenderer *p_renderer, JPH::RMat44Arg p_center_of_mass_transform, JPH::Vec3Arg p_scale, JPH::ColorArg p_color, bool p_draw_support_direction) const override { mInnerShape->DrawGetSupportFunction(p_renderer, p_center_of_mass_transform, p_scale, p_color, p_draw_support_direction); }

	virtual void DrawGetSupportingFace(JPH::DebugRenderer *p_renderer, JPH::RMat44Arg p_center_of_mass_transform, JPH::Vec3Arg p_scale) const override { mInnerShape->DrawGetSupportingFace(p_renderer, p_center_of_mass_transform, p_scale); }
#endif

	virtual bool CastRay(const JPH::RayCast &p_ray, const JPH::SubShapeIDCreator &p_sub_shape_id_creator, JPH::RayCastResult &p_hit) const override { return mInnerShape->CastRay(p_ray, p_sub_shape_id_creator, p_hit); }

	virtual void CastRay(const JPH::RayCast &p_ray, const JPH::RayCastSettings &p_ray_cast_settings, const JPH::SubShapeIDCreator &p_sub_shape_id_creator, JPH::CastRayCollector &p_collector, const JPH::ShapeFilter &p_shape_filter = JPH::ShapeFilter()) const override { mInnerShape->CastRay(p_ray, p_ray_cast_settings, p_sub_shape_id_creator, p_collector, p_shape_filter); }

	virtual void CollidePoint(JPH::Vec3Arg p_point, const JPH::SubShapeIDCreator &p_sub_shape_id_creator, JPH::CollidePointCollector &p_collector, const JPH::ShapeFilter &p_shape_filter = JPH::ShapeFilter()) const override { mInnerShape->CollidePoint(p_point, p_sub_shape_id_creator, p_collector, p_shape_filter); }

	virtual void CollideSoftBodyVertices(JPH::Mat44Arg p_center_of_mass_transform, JPH::Vec3Arg p_scale, const JPH::CollideSoftBodyVertexIterator &p_vertices, JPH::uint p_num_vertices, int p_colliding_shape_index) const override { mInnerShape->CollideSoftBodyVertices(p_center_of_mass_transform, p_scale, p_vertices, p_num_vertices, p_colliding_shape_index); }

	virtual void TransformShape(JPH::Mat44Arg p_center_of_mass_transform, JPH::TransformedShapeCollector &p_collector) const override { mInnerShape->TransformShape(p_center_of_mass_transform, p_collector); }

	virtual void GetTrianglesStart(JPH::Shape::GetTrianglesContext &p_context, const JPH::AABox &p_box, JPH::Vec3Arg p_position_com, JPH::QuatArg p_rotation, JPH::Vec3Arg p_scale) const override { mInnerShape->GetTrianglesStart(p_context, p_box, p_position_com, p_rotation, p_scale); }

	virtual int GetTrianglesNext(JPH::Shape::GetTrianglesContext &p_context, int p_max_triangles_requested, JPH::Float3 *p_triangle_vertices, const JPH::PhysicsMaterial **p_materials = nullptr) const override { return mInnerShape->GetTrianglesNext(p_context, p_max_triangles_requested, p_triangle_vertices, p_materials); }

	virtual JPH::Shape::Stats GetStats() const override { return JPH::Shape::Stats(sizeof(*this) + points.size() * sizeof(Vector2), 0); }

	virtual float GetVolume() const override { return mInnerShape->GetVolume(); }
};
