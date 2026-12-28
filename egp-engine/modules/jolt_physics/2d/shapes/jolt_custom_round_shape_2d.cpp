/**************************************************************************/
/*  jolt_custom_round_shape_2d.cpp                                        */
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


#include "jolt_custom_round_shape_2d.h"

#include "core/error/error_macros.h"

#include <Jolt/Physics/Collision/Shape/CapsuleShape.h>
#include <Jolt/Physics/Collision/Shape/SphereShape.h>
#include <Jolt/Physics/PhysicsSettings.h>

#ifdef JPH_DEBUG_RENDERER
#include <Jolt/Renderer/DebugRenderer.h>
#endif

#include <mutex>

namespace {

// The point of a capsule along Y (a sphere when `p_half_height` is 0) furthest along `p_direction`.
JPH::Vec3 get_capsule_support(JPH::Vec3Arg p_direction, float p_radius, float p_half_height) {
	const float length = p_direction.Length();
	JPH::Vec3 support = length > 0.0f ? p_direction * (p_radius / length) : JPH::Vec3::sZero();
	support.SetY(support.GetY() + (p_direction.GetY() >= 0.0f ? p_half_height : -p_half_height));
	return support;
}

class JoltCustomRoundShape2DSupport final : public JPH::ConvexShape::Support {
	JPH::Mat44 to_shape;
	JPH::Mat44 to_capsule;
	float radius = 0.0f;
	float half_height = 0.0f;

public:
	JoltCustomRoundShape2DSupport(JPH::Mat44Arg p_to_shape, float p_radius, float p_half_height) :
			to_shape(p_to_shape), to_capsule(p_to_shape.Transposed3x3()), radius(p_radius), half_height(p_half_height) {}

	// The support of a linear image L·K is L · support_K(transpose(L) · direction).
	virtual JPH::Vec3 GetSupport(JPH::Vec3Arg p_direction) const override {
		return to_shape.Multiply3x3(get_capsule_support(to_capsule.Multiply3x3(p_direction), radius, half_height));
	}

	// An ellipse has no convex radius: the whole shape is in the support.
	virtual float GetConvexRadius() const override { return 0.0f; }
};

static_assert(sizeof(JoltCustomRoundShape2DSupport) <= sizeof(JPH::ConvexShape::SupportBuffer), "Size of the 2D round shape support is larger than the size of the support buffer.");

JPH::Shape *construct_round_2d() {
	return new JoltCustomRoundShape2D();
}

float get_determinant_2d(JPH::Mat44Arg p_linear) {
	return p_linear(0, 0) * p_linear(1, 1) - p_linear(0, 1) * p_linear(1, 0);
}

} // namespace

JPH::ShapeSettings::ShapeResult JoltCustomRoundShape2DSettings::Create() const {
	if (mCachedResult.IsEmpty()) {
		new JoltCustomRoundShape2D(*this, mCachedResult);
	}

	return mCachedResult;
}

JoltCustomRoundShape2D::JoltCustomRoundShape2D(const JoltCustomRoundShape2DSettings &p_settings, JPH::Shape::ShapeResult &p_result) :
		JPH::ConvexShape(JoltCustomShapeSubType::ROUND_2D, p_settings, p_result), radius(p_settings.radius), half_height(p_settings.half_height), linear(p_settings.linear) {
	// Only X and Y are mapped; Z and the translation stay as they are.
	linear.SetColumn4(2, JPH::Vec4(0.0f, 0.0f, 1.0f, 0.0f));
	linear.SetColumn4(3, JPH::Vec4(0.0f, 0.0f, 0.0f, 1.0f));
	linear(2, 0) = 0.0f;
	linear(2, 1) = 0.0f;

	determinant = get_determinant_2d(linear);

	if (p_result.HasError()) {
		return;
	}

	if (!(radius > 0.0f) || half_height < 0.0f) {
		p_result.SetError("A 2D round shape needs a radius greater than 0 and a half height of at least 0.");
		return;
	}

	if (!(JPH::abs(determinant) > 0.0f)) {
		p_result.SetError("A 2D round shape needs an invertible linear map.");
		return;
	}

	linear_inverse = linear.Inversed3x3();

	p_result.Set(this);
}

void JoltCustomRoundShape2D::_register_type() {
	JPH::ShapeFunctions &shape_functions = JPH::ShapeFunctions::sGet(JoltCustomShapeSubType::ROUND_2D);

	shape_functions.mConstruct = construct_round_2d;
	shape_functions.mColor = JPH::Color::sOrange;
}

void JoltCustomRoundShape2D::ensure_registered() {
	static std::once_flag registered;
	std::call_once(registered, &JoltCustomRoundShape2D::_register_type);
}

JPH::AABox JoltCustomRoundShape2D::GetLocalBounds() const {
	// The extent along axis i is the support value along it: radius · |u| + half_height · |u.y|, u = row i of `linear`.
	JPH::Vec3 extent;
	for (int i = 0; i < 3; i++) {
		const JPH::Vec3 row(linear(static_cast<JPH::uint>(i), 0), linear(static_cast<JPH::uint>(i), 1), linear(static_cast<JPH::uint>(i), 2));
		extent.SetComponent(static_cast<JPH::uint>(i), radius * row.Length() + half_height * JPH::abs(row.GetY()));
	}

	return JPH::AABox(-extent, extent);
}

float JoltCustomRoundShape2D::GetInnerRadius() const {
	// The radius shrinks by the smallest singular value of the 2D map; Z keeps the radius.
	const float frobenius_sq = linear(0, 0) * linear(0, 0) + linear(0, 1) * linear(0, 1) + linear(1, 0) * linear(1, 0) + linear(1, 1) * linear(1, 1);
	const float discriminant = JPH::Sqrt(JPH::max(0.0f, frobenius_sq * frobenius_sq - 4.0f * determinant * determinant));
	const float largest = JPH::Sqrt(0.5f * (frobenius_sq + discriminant));
	const float smallest = largest > 0.0f ? JPH::abs(determinant) / largest : 0.0f;
	return radius * JPH::min(smallest, 1.0f);
}

JPH::MassProperties JoltCustomRoundShape2D::GetMassProperties() const {
	// Body mass and inertia come from Godot's 2D formulas (PLAN-B D7); these follow from the unmapped capsule so they are
	// valid. A linear map L scales the mass by |det L| and the second moments C = tr(I)/2 - I by L C transpose(L).
	JPH::RefConst<JPH::ConvexShape> capsule = half_height > 0.0f ? static_cast<const JPH::ConvexShape *>(new JPH::CapsuleShape(half_height, radius)) : static_cast<const JPH::ConvexShape *>(new JPH::SphereShape(radius));
	const JPH::MassProperties capsule_properties = capsule->GetMassProperties();

	const float scale = JPH::abs(determinant) * GetDensity() / capsule->GetDensity();
	const JPH::Mat44 &inertia = capsule_properties.mInertia;
	const float half_trace = 0.5f * (inertia(0, 0) + inertia(1, 1) + inertia(2, 2));

	float moments[3][3];
	for (JPH::uint r = 0; r < 3; r++) {
		for (JPH::uint c = 0; c < 3; c++) {
			moments[r][c] = (r == c ? half_trace : 0.0f) - inertia(r, c);
		}
	}

	float mapped[3][3];
	for (JPH::uint r = 0; r < 3; r++) {
		for (JPH::uint c = 0; c < 3; c++) {
			float sum = 0.0f;
			for (JPH::uint i = 0; i < 3; i++) {
				for (JPH::uint j = 0; j < 3; j++) {
					sum += linear(r, i) * moments[i][j] * linear(c, j);
				}
			}
			mapped[r][c] = sum * scale;
		}
	}

	const float mapped_trace = mapped[0][0] + mapped[1][1] + mapped[2][2];

	JPH::MassProperties mass_properties;
	mass_properties.mMass = capsule_properties.mMass * scale;
	mass_properties.mInertia = JPH::Mat44::sIdentity();
	for (JPH::uint r = 0; r < 3; r++) {
		for (JPH::uint c = 0; c < 3; c++) {
			mass_properties.mInertia(r, c) = (r == c ? mapped_trace : 0.0f) - mapped[r][c];
		}
	}

	return mass_properties;
}

JPH::Vec3 JoltCustomRoundShape2D::GetSurfaceNormal(const JPH::SubShapeID &, JPH::Vec3Arg p_local_surface_position) const {
	// The capsule's normal at the unmapped point, mapped as normals map: by transpose(inverse(L)).
	JPH::Vec3 capsule_point = linear_inverse.Multiply3x3(p_local_surface_position);
	capsule_point.SetY(capsule_point.GetY() - JPH::Clamp(capsule_point.GetY(), -half_height, half_height));
	const JPH::Vec3 capsule_normal = capsule_point.NormalizedOr(JPH::Vec3::sAxisY());
	return linear_inverse.Multiply3x3Transposed(capsule_normal).NormalizedOr(capsule_normal);
}

void JoltCustomRoundShape2D::GetSupportingFace(const JPH::SubShapeID &, JPH::Vec3Arg p_direction, JPH::Vec3Arg p_scale, JPH::Mat44Arg p_center_of_mass_transform, JPH::Shape::SupportingFace &r_vertices) const {
	// Only a capsule's straight sides are faces, as in CapsuleShape::GetSupportingFace. A face of L·K whose normal is
	// parallel to the direction comes from the face of K whose normal is parallel to transpose(L) · direction.
	if (half_height <= 0.0f) {
		return;
	}

	const JPH::Mat44 to_shape = JPH::Mat44::sScale(p_scale) * linear;
	const JPH::Vec3 direction = to_shape.Multiply3x3Transposed(p_direction);

	JPH::Vec3 horizontal = direction;
	horizontal.SetY(0.0f);
	if (horizontal.Length() == 0.0f) {
		return;
	}

	const float direction_length = direction.Length();
	const JPH::Vec3 support = (radius / direction_length) * direction;
	const JPH::Vec3 support_top = JPH::Vec3(0.0f, half_height, 0.0f) - support;
	const JPH::Vec3 support_bottom = JPH::Vec3(0.0f, -half_height, 0.0f) - support;

	if (JPH::abs(support_top.Dot(direction) - support_bottom.Dot(direction)) < JPH::cCapsuleProjectionSlop * direction_length) {
		r_vertices.push_back(p_center_of_mass_transform * to_shape.Multiply3x3(support_top));
		r_vertices.push_back(p_center_of_mass_transform * to_shape.Multiply3x3(support_bottom));
	}
}

#ifdef JPH_DEBUG_RENDERER

void JoltCustomRoundShape2D::Draw(JPH::DebugRenderer *p_renderer, JPH::RMat44Arg p_center_of_mass_transform, JPH::Vec3Arg p_scale, JPH::ColorArg p_color, bool p_use_material_colors, bool) const {
	// The 2D outline, at z = 0.
	constexpr int SEGMENTS = 32;
	const JPH::Mat44 to_shape = JPH::Mat44::sScale(p_scale) * linear;
	const JPH::Mat44 to_capsule = to_shape.Transposed3x3();
	const JPH::Color color = p_use_material_colors ? GetMaterial()->GetDebugColor() : p_color;

	const auto outline_point = [&](int p_index) -> JPH::RVec3 {
		const float angle = static_cast<float>(p_index) * (2.0f * JPH::JPH_PI / static_cast<float>(SEGMENTS));
		const JPH::Vec3 direction(JPH::Cos(angle), JPH::Sin(angle), 0.0f);
		return p_center_of_mass_transform * to_shape.Multiply3x3(get_capsule_support(to_capsule.Multiply3x3(direction), radius, half_height));
	};

	JPH::RVec3 previous = outline_point(0);
	for (int i = 1; i <= SEGMENTS; i++) {
		const JPH::RVec3 point = outline_point(i);
		p_renderer->DrawLine(previous, point, color);
		previous = point;
	}
}

#endif

float JoltCustomRoundShape2D::GetVolume() const {
	const float sphere_volume = (4.0f / 3.0f) * JPH::JPH_PI * radius * radius * radius;
	const float cylinder_volume = 2.0f * half_height * JPH::JPH_PI * radius * radius;
	return (sphere_volume + cylinder_volume) * JPH::abs(determinant);
}

const JPH::ConvexShape::Support *JoltCustomRoundShape2D::GetSupportFunction(JPH::ConvexShape::ESupportMode, JPH::ConvexShape::SupportBuffer &p_buffer, JPH::Vec3Arg p_scale) const {
	return new (&p_buffer) JoltCustomRoundShape2DSupport(JPH::Mat44::sScale(p_scale) * linear, radius, half_height);
}
