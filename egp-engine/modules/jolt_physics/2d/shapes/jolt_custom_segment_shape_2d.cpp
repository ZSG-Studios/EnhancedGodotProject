/**************************************************************************/
/*  jolt_custom_segment_shape_2d.cpp                                      */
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


#include "jolt_custom_segment_shape_2d.h"

#include <Jolt/Physics/Collision/CastResult.h>
#include <Jolt/Physics/Collision/RayCast.h>
#include <Jolt/Physics/Collision/TransformedShape.h>

#ifdef JPH_DEBUG_RENDERER
#include <Jolt/Renderer/DebugRenderer.h>
#endif

#include <cfloat>
#include <mutex>

namespace {

class JoltCustomSegmentShape2DSupport final : public JPH::ConvexShape::Support {
	JPH::Vec3 a;
	JPH::Vec3 b;
	float half_depth = 0.0f;

public:
	JoltCustomSegmentShape2DSupport(JPH::Vec3Arg p_a, JPH::Vec3Arg p_b, float p_half_depth) :
			a(p_a), b(p_b), half_depth(p_half_depth) {}

	virtual JPH::Vec3 GetSupport(JPH::Vec3Arg p_direction) const override {
		JPH::Vec3 support = p_direction.Dot(a) >= p_direction.Dot(b) ? a : b;
		support.SetZ(p_direction.GetZ() >= 0.0f ? half_depth : -half_depth);
		return support;
	}

	// A line has no convex radius.
	virtual float GetConvexRadius() const override { return 0.0f; }
};

static_assert(sizeof(JoltCustomSegmentShape2DSupport) <= sizeof(JPH::ConvexShape::SupportBuffer), "Size of the 2D segment support is larger than the size of the support buffer.");

JPH::Shape *construct_segment_2d() {
	return new JoltCustomSegmentShape2D();
}

} // namespace

JPH::ShapeSettings::ShapeResult JoltCustomSegmentShape2DSettings::Create() const {
	if (mCachedResult.IsEmpty()) {
		new JoltCustomSegmentShape2D(*this, mCachedResult);
	}

	return mCachedResult;
}

JoltCustomSegmentShape2D::JoltCustomSegmentShape2D(const JoltCustomSegmentShape2DSettings &p_settings, JPH::Shape::ShapeResult &p_result) :
		JPH::ConvexShape(JoltCustomShapeSubType::SEGMENT_2D, p_settings, p_result), a(p_settings.a.GetX(), p_settings.a.GetY(), 0.0f), b(p_settings.b.GetX(), p_settings.b.GetY(), 0.0f), half_depth(p_settings.half_depth) {
	if (p_result.HasError()) {
		return;
	}

	if (!((b - a).LengthSq() > 0.0f) || !(half_depth > 0.0f)) {
		p_result.SetError("A 2D segment shape needs two different points and a half depth greater than 0.");
		return;
	}

	p_result.Set(this);
}

void JoltCustomSegmentShape2D::_register_type() {
	JPH::ShapeFunctions &shape_functions = JPH::ShapeFunctions::sGet(JoltCustomShapeSubType::SEGMENT_2D);

	shape_functions.mConstruct = construct_segment_2d;
	shape_functions.mColor = JPH::Color::sYellow;
}

void JoltCustomSegmentShape2D::ensure_registered() {
	static std::once_flag registered;
	std::call_once(registered, &JoltCustomSegmentShape2D::_register_type);
}

JPH::Vec3 JoltCustomSegmentShape2D::get_normal() const {
	const JPH::Vec3 along = b - a;
	return JPH::Vec3(-along.GetY(), along.GetX(), 0.0f).Normalized();
}

float JoltCustomSegmentShape2D::_cast_ray(JPH::Vec3Arg p_origin, JPH::Vec3Arg p_direction) const {
	const JPH::Vec3 normal = get_normal();
	const float denominator = normal.Dot(p_direction);
	if (denominator == 0.0f) {
		return FLT_MAX; // Along the line: Godot's segment is not hit edge-on either.
	}

	const float fraction = normal.Dot(a - p_origin) / denominator;
	if (fraction < 0.0f || fraction > 1.0f) {
		return FLT_MAX;
	}

	const JPH::Vec3 point = p_origin + p_direction * fraction;
	const JPH::Vec3 along = b - a;
	const float position = (point - a).Dot(along) / along.LengthSq();
	if (position < 0.0f || position > 1.0f || JPH::abs(point.GetZ()) > half_depth) {
		return FLT_MAX;
	}

	return fraction;
}

JPH::AABox JoltCustomSegmentShape2D::GetLocalBounds() const {
	const JPH::Vec3 depth(0.0f, 0.0f, half_depth);
	return JPH::AABox(JPH::Vec3::sMin(a, b) - depth, JPH::Vec3::sMax(a, b) + depth);
}

float JoltCustomSegmentShape2D::GetInnerRadius() const {
	// The line is infinitely thin; this is small enough to act as zero and large enough to avoid numerical trouble, as
	// for the separation ray.
	return 0.0001f;
}

JPH::MassProperties JoltCustomSegmentShape2D::GetMassProperties() const {
	// The line has no volume. Body mass and inertia come from Godot's 2D formulas (PLAN-B D7), so these are never used
	// for the simulation; they only have to be valid.
	JPH::MassProperties mass_properties;
	mass_properties.mMass = 1.0f;
	mass_properties.mInertia = JPH::Mat44::sIdentity();

	return mass_properties;
}

JPH::Vec3 JoltCustomSegmentShape2D::GetSurfaceNormal(const JPH::SubShapeID &, JPH::Vec3Arg) const {
	// One of the two sides; a caller that knows the side it came from turns it (see JoltCustomRayShape2D).
	return get_normal();
}

void JoltCustomSegmentShape2D::GetSupportingFace(const JPH::SubShapeID &, JPH::Vec3Arg p_direction, JPH::Vec3Arg p_scale, JPH::Mat44Arg p_center_of_mass_transform, JPH::Shape::SupportingFace &r_vertices) const {
	// The face that looks against `p_direction`, as Jolt's shapes choose it: the side of the line, an end edge, or the
	// top or bottom line.
	const JPH::Vec3 scaled_a = p_scale * a;
	const JPH::Vec3 scaled_b = p_scale * b;
	const float scaled_half_depth = JPH::abs(p_scale.GetZ()) * half_depth;
	const JPH::Vec3 along = scaled_b - scaled_a;
	const JPH::Vec3 tangent = along.Normalized();
	const JPH::Vec3 normal(-tangent.GetY(), tangent.GetX(), 0.0f);

	const float along_normal = p_direction.Dot(normal);
	const float along_tangent = JPH::abs(p_direction.Dot(tangent));
	const float along_depth = JPH::abs(p_direction.GetZ());

	const auto add = [&](JPH::Vec3Arg p_point, float p_z) {
		r_vertices.push_back(p_center_of_mass_transform * JPH::Vec3(p_point.GetX(), p_point.GetY(), p_z));
	};

	if (along_depth > JPH::abs(along_normal) && along_depth > along_tangent) {
		const float z = p_direction.GetZ() < 0.0f ? scaled_half_depth : -scaled_half_depth;
		add(scaled_a, z);
		add(scaled_b, z);
	} else if (JPH::abs(along_normal) >= along_tangent) {
		// Counter-clockwise around the face's outward normal, which is -normal for this order.
		if (along_normal > 0.0f) {
			add(scaled_a, -scaled_half_depth);
			add(scaled_b, -scaled_half_depth);
			add(scaled_b, scaled_half_depth);
			add(scaled_a, scaled_half_depth);
		} else {
			add(scaled_a, scaled_half_depth);
			add(scaled_b, scaled_half_depth);
			add(scaled_b, -scaled_half_depth);
			add(scaled_a, -scaled_half_depth);
		}
	} else {
		const JPH::Vec3 end = p_direction.Dot(scaled_a) <= p_direction.Dot(scaled_b) ? scaled_a : scaled_b;
		add(end, -scaled_half_depth);
		add(end, scaled_half_depth);
	}
}

#ifdef JPH_DEBUG_RENDERER

void JoltCustomSegmentShape2D::Draw(JPH::DebugRenderer *p_renderer, JPH::RMat44Arg p_center_of_mass_transform, JPH::Vec3Arg p_scale, JPH::ColorArg p_color, bool p_use_material_colors, bool) const {
	const JPH::Color color = p_use_material_colors ? GetMaterial()->GetDebugColor() : p_color;
	const JPH::Vec3 depth(0.0f, 0.0f, half_depth);
	const JPH::RVec3 corners[4] = {
		p_center_of_mass_transform * (p_scale * (a - depth)),
		p_center_of_mass_transform * (p_scale * (b - depth)),
		p_center_of_mass_transform * (p_scale * (b + depth)),
		p_center_of_mass_transform * (p_scale * (a + depth)),
	};
	for (int i = 0; i < 4; i++) {
		p_renderer->DrawLine(corners[i], corners[(i + 1) % 4], color);
	}
}

#endif

bool JoltCustomSegmentShape2D::CastRay(const JPH::RayCast &p_ray, const JPH::SubShapeIDCreator &p_sub_shape_id_creator, JPH::RayCastResult &r_hit) const {
	const float fraction = _cast_ray(p_ray.mOrigin, p_ray.mDirection);
	if (fraction < r_hit.mFraction) {
		r_hit.mFraction = fraction;
		r_hit.mSubShapeID2 = p_sub_shape_id_creator.GetID();
		return true;
	}

	return false;
}

void JoltCustomSegmentShape2D::CastRay(const JPH::RayCast &p_ray, const JPH::RayCastSettings &, const JPH::SubShapeIDCreator &p_sub_shape_id_creator, JPH::CastRayCollector &p_collector, const JPH::ShapeFilter &p_shape_filter) const {
	// Both sides are front faces and there is no inside, so the back face and solid settings change nothing.
	if (!p_shape_filter.ShouldCollide(this, p_sub_shape_id_creator.GetID())) {
		return;
	}

	const float fraction = _cast_ray(p_ray.mOrigin, p_ray.mDirection);
	if (fraction < p_collector.GetEarlyOutFraction()) {
		JPH::RayCastResult hit;
		hit.mBodyID = JPH::TransformedShape::sGetBodyID(p_collector.GetContext());
		hit.mFraction = fraction;
		hit.mSubShapeID2 = p_sub_shape_id_creator.GetID();
		p_collector.AddHit(hit);
	}
}

const JPH::ConvexShape::Support *JoltCustomSegmentShape2D::GetSupportFunction(JPH::ConvexShape::ESupportMode, JPH::ConvexShape::SupportBuffer &p_buffer, JPH::Vec3Arg p_scale) const {
	return new (&p_buffer) JoltCustomSegmentShape2DSupport(p_scale * a, p_scale * b, JPH::abs(p_scale.GetZ()) * half_depth);
}
