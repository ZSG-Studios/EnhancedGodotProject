/**************************************************************************/
/*  jolt_custom_round_shape_2d.h                                          */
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

// A 2D circle or capsule under any linear map of the plane (subtype ROUND_2D), as Godot collides it: GodotCircleShape2D
// and GodotCapsuleShape2D project through the full shape transform, so a non-uniform scale or a skew turns a circle
// into an ellipse. The shape is the image under `linear` of a Jolt capsule along Y (a sphere when `half_height` is 0);
// `linear` maps X and Y and keeps Z, so the section at z = 0 is the transformed 2D outline. Its support function is
// linear · support(transpose(linear) · direction), which is exact for any linear map.
class JoltCustomRoundShape2DSettings final : public JPH::ConvexShapeSettings {
public:
	float radius = 0.0f;
	float half_height = 0.0f;
	JPH::Mat44 linear = JPH::Mat44::sIdentity();

	JoltCustomRoundShape2DSettings() = default;
	JoltCustomRoundShape2DSettings(float p_radius, float p_half_height, JPH::Mat44Arg p_linear) :
			radius(p_radius), half_height(p_half_height), linear(p_linear) {}

	virtual JPH::ShapeSettings::ShapeResult Create() const override;
};

class JoltCustomRoundShape2D final : public JPH::ConvexShape {
	float radius = 0.0f;
	float half_height = 0.0f;
	JPH::Mat44 linear = JPH::Mat44::sIdentity();
	JPH::Mat44 linear_inverse = JPH::Mat44::sIdentity();
	float determinant = 1.0f;

	static void _register_type();

public:
	// Registers the shape's construct function the first time it is called. Collisions with other convex shapes, meshes
	// and planes are registered by Jolt for every convex subtype.
	static void ensure_registered();

	JoltCustomRoundShape2D() :
			JPH::ConvexShape(JoltCustomShapeSubType::ROUND_2D) {}

	JoltCustomRoundShape2D(const JoltCustomRoundShape2DSettings &p_settings, JPH::Shape::ShapeResult &p_result);

	float get_radius() const { return radius; }
	float get_half_height() const { return half_height; }
	JPH::Mat44 get_linear() const { return linear; }

	virtual JPH::AABox GetLocalBounds() const override;

	virtual float GetInnerRadius() const override;

	virtual JPH::MassProperties GetMassProperties() const override;

	virtual JPH::Vec3 GetSurfaceNormal(const JPH::SubShapeID &p_sub_shape_id, JPH::Vec3Arg p_local_surface_position) const override;

	virtual void GetSupportingFace(const JPH::SubShapeID &p_sub_shape_id, JPH::Vec3Arg p_direction, JPH::Vec3Arg p_scale, JPH::Mat44Arg p_center_of_mass_transform, JPH::Shape::SupportingFace &r_vertices) const override;

#ifdef JPH_DEBUG_RENDERER
	virtual void Draw(JPH::DebugRenderer *p_renderer, JPH::RMat44Arg p_center_of_mass_transform, JPH::Vec3Arg p_scale, JPH::ColorArg p_color, bool p_use_material_colors, bool p_draw_wireframe) const override;
#endif

	// Soft bodies do not exist in Jolt Physics 2D.
	virtual void CollideSoftBodyVertices(JPH::Mat44Arg, JPH::Vec3Arg, const JPH::CollideSoftBodyVertexIterator &, JPH::uint, int) const override {}

	virtual JPH::Shape::Stats GetStats() const override { return JPH::Shape::Stats(sizeof(*this), 0); }

	virtual float GetVolume() const override;

	virtual const JPH::ConvexShape::Support *GetSupportFunction(JPH::ConvexShape::ESupportMode p_mode, JPH::ConvexShape::SupportBuffer &p_buffer, JPH::Vec3Arg p_scale) const override;
};
