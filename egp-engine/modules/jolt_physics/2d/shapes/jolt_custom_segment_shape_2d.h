/**************************************************************************/
/*  jolt_custom_segment_shape_2d.h                                        */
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

#include <Jolt/Jolt.h>

#include <Jolt/Physics/Collision/Shape/ConvexShape.h>

// A 2D segment (subtype SEGMENT_2D): the line from A to B in the plane z = 0, extruded to ±half_depth like every other
// 2D shape, with no thickness and no convex radius, so contacts are where GodotSegmentShape2D reports them. It has two
// sides: a ray hits it from either side, and a point is never inside it, as in Godot.
class JoltCustomSegmentShape2DSettings final : public JPH::ConvexShapeSettings {
public:
	JPH::Vec3 a = JPH::Vec3::sZero();
	JPH::Vec3 b = JPH::Vec3::sZero();
	float half_depth = 0.0f;

	JoltCustomSegmentShape2DSettings() = default;
	JoltCustomSegmentShape2DSettings(JPH::Vec3Arg p_a, JPH::Vec3Arg p_b, float p_half_depth) :
			a(p_a), b(p_b), half_depth(p_half_depth) {}

	virtual JPH::ShapeSettings::ShapeResult Create() const override;
};

class JoltCustomSegmentShape2D final : public JPH::ConvexShape {
	JPH::Vec3 a = JPH::Vec3::sZero();
	JPH::Vec3 b = JPH::Vec3::sZero();
	float half_depth = 0.0f;

	static void _register_type();

	// The fraction along the ray where it crosses the segment's surface, or FLT_MAX when it does not.
	float _cast_ray(JPH::Vec3Arg p_origin, JPH::Vec3Arg p_direction) const;

public:
	// Registers the shape's construct function the first time it is called. Collisions with other convex shapes, meshes
	// and planes are registered by Jolt for every convex subtype.
	static void ensure_registered();

	JoltCustomSegmentShape2D() :
			JPH::ConvexShape(JoltCustomShapeSubType::SEGMENT_2D) {}

	JoltCustomSegmentShape2D(const JoltCustomSegmentShape2DSettings &p_settings, JPH::Shape::ShapeResult &p_result);

	// The unit normal of the line: B - A turned a quarter turn counter-clockwise. The other side has the opposite normal.
	JPH::Vec3 get_normal() const;

	virtual JPH::AABox GetLocalBounds() const override;

	virtual float GetInnerRadius() const override;

	virtual JPH::MassProperties GetMassProperties() const override;

	virtual JPH::Vec3 GetSurfaceNormal(const JPH::SubShapeID &p_sub_shape_id, JPH::Vec3Arg p_local_surface_position) const override;

	virtual void GetSupportingFace(const JPH::SubShapeID &p_sub_shape_id, JPH::Vec3Arg p_direction, JPH::Vec3Arg p_scale, JPH::Mat44Arg p_center_of_mass_transform, JPH::Shape::SupportingFace &r_vertices) const override;

#ifdef JPH_DEBUG_RENDERER
	virtual void Draw(JPH::DebugRenderer *p_renderer, JPH::RMat44Arg p_center_of_mass_transform, JPH::Vec3Arg p_scale, JPH::ColorArg p_color, bool p_use_material_colors, bool p_draw_wireframe) const override;
#endif

	virtual bool CastRay(const JPH::RayCast &p_ray, const JPH::SubShapeIDCreator &p_sub_shape_id_creator, JPH::RayCastResult &r_hit) const override;

	virtual void CastRay(const JPH::RayCast &p_ray, const JPH::RayCastSettings &p_ray_cast_settings, const JPH::SubShapeIDCreator &p_sub_shape_id_creator, JPH::CastRayCollector &p_collector, const JPH::ShapeFilter &p_shape_filter = JPH::ShapeFilter()) const override;

	// A line has no inside (GodotSegmentShape2D::contains_point is always false).
	virtual void CollidePoint(JPH::Vec3Arg, const JPH::SubShapeIDCreator &, JPH::CollidePointCollector &, const JPH::ShapeFilter & = JPH::ShapeFilter()) const override {}

	// Soft bodies do not exist in Jolt Physics 2D.
	virtual void CollideSoftBodyVertices(JPH::Mat44Arg, JPH::Vec3Arg, const JPH::CollideSoftBodyVertexIterator &, JPH::uint, int) const override {}

	// A line has no volume, so nothing of it is submerged.
	virtual void GetSubmergedVolume(JPH::Mat44Arg, JPH::Vec3Arg, const JPH::Plane &, float &r_total_volume, float &r_submerged_volume, JPH::Vec3 &r_center_of_buoyancy JPH_IF_DEBUG_RENDERER(, JPH::RVec3Arg)) const override {
		r_total_volume = 0.0f;
		r_submerged_volume = 0.0f;
		r_center_of_buoyancy = JPH::Vec3::sZero();
	}

	virtual JPH::Shape::Stats GetStats() const override { return JPH::Shape::Stats(sizeof(*this), 0); }

	virtual float GetVolume() const override { return 0.0f; }

	virtual const JPH::ConvexShape::Support *GetSupportFunction(JPH::ConvexShape::ESupportMode p_mode, JPH::ConvexShape::SupportBuffer &p_buffer, JPH::Vec3Arg p_scale) const override;
};
