/**************************************************************************/
/*  jolt_custom_ray_shape_2d.h                                            */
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

// The 2D separation ray (subtype RAY_2D): from the shape origin along local +Y, as GodotSeparationRayShape2D, where
// the 3D custom ray points along +Z. Colliding it with another shape follows GodotCollisionSolver2D::
// solve_separation_ray: the contact pushes the ray's end back along the ray, or along the surface normal when
// `slide_on_slope` is set; a ray that starts inside a shape, or that hits a face from behind, has no contact.
class JoltCustomRayShape2DSettings final : public JPH::ConvexShapeSettings {
public:
	float length = 0.0f;
	bool slide_on_slope = false;

	JoltCustomRayShape2DSettings() = default;
	JoltCustomRayShape2DSettings(float p_length, bool p_slide_on_slope) :
			length(p_length), slide_on_slope(p_slide_on_slope) {}

	virtual JPH::ShapeSettings::ShapeResult Create() const override;
};

class JoltCustomRayShape2D final : public JPH::ConvexShape {
	static void _register_type();

public:
	float length = 0.0f;
	bool slide_on_slope = false;

	// Registers the shape's collision functions the first time it is called; later calls do nothing. A ray shape is
	// only built after this, so no collision can reach the dispatch table before it is filled.
	static void ensure_registered();

	JoltCustomRayShape2D() :
			JPH::ConvexShape(JoltCustomShapeSubType::RAY_2D) {}

	JoltCustomRayShape2D(const JoltCustomRayShape2DSettings &p_settings, JPH::Shape::ShapeResult &p_result) :
			JPH::ConvexShape(JoltCustomShapeSubType::RAY_2D, p_settings, p_result), length(p_settings.length), slide_on_slope(p_settings.slide_on_slope) {
		if (!p_result.HasError()) {
			p_result.Set(this);
		}
	}

	JoltCustomRayShape2D(float p_length, bool p_slide_on_slope) :
			JPH::ConvexShape(JoltCustomShapeSubType::RAY_2D), length(p_length), slide_on_slope(p_slide_on_slope) {}

	virtual JPH::AABox GetLocalBounds() const override;

	virtual float GetInnerRadius() const override;

	virtual JPH::MassProperties GetMassProperties() const override;

	virtual JPH::Vec3 GetSurfaceNormal(const JPH::SubShapeID &, JPH::Vec3Arg) const override { return JPH::Vec3::sAxisY(); }

	virtual void GetSubmergedVolume(JPH::Mat44Arg, JPH::Vec3Arg, const JPH::Plane &, float &r_total_volume, float &r_submerged_volume, JPH::Vec3 &r_center_of_buoyancy JPH_IF_DEBUG_RENDERER(, JPH::RVec3Arg)) const override {
		r_total_volume = 0.0f;
		r_submerged_volume = 0.0f;
		r_center_of_buoyancy = JPH::Vec3::sZero();
	}

#ifdef JPH_DEBUG_RENDERER
	virtual void Draw(JPH::DebugRenderer *p_renderer, JPH::RMat44Arg p_center_of_mass_transform, JPH::Vec3Arg p_scale, JPH::ColorArg p_color, bool p_use_material_colors, bool p_draw_wireframe) const override;
#endif

	virtual bool CastRay(const JPH::RayCast &, const JPH::SubShapeIDCreator &, JPH::RayCastResult &) const override { return false; }

	virtual void CastRay(const JPH::RayCast &, const JPH::RayCastSettings &, const JPH::SubShapeIDCreator &, JPH::CastRayCollector &, const JPH::ShapeFilter & = JPH::ShapeFilter()) const override {}

	virtual void CollidePoint(JPH::Vec3Arg, const JPH::SubShapeIDCreator &, JPH::CollidePointCollector &, const JPH::ShapeFilter & = JPH::ShapeFilter()) const override {}

	virtual void CollideSoftBodyVertices(JPH::Mat44Arg, JPH::Vec3Arg, const JPH::CollideSoftBodyVertexIterator &, JPH::uint, int) const override {}

	virtual JPH::Shape::Stats GetStats() const override { return JPH::Shape::Stats(sizeof(*this), 0); }

	virtual float GetVolume() const override { return 0.0f; }

	virtual const JPH::ConvexShape::Support *GetSupportFunction(JPH::ConvexShape::ESupportMode p_mode, JPH::ConvexShape::SupportBuffer &p_buffer, JPH::Vec3Arg p_scale) const override;
};
