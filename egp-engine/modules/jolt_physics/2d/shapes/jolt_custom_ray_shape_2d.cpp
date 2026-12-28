/**************************************************************************/
/*  jolt_custom_ray_shape_2d.cpp                                          */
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

#include "jolt_custom_ray_shape_2d.h"

#include "../../spaces/jolt_query_collectors.h"

#include "core/error/error_macros.h"
#include "core/math/math_defs.h"

#include <Jolt/Physics/Collision/CastResult.h>
#include <Jolt/Physics/Collision/CollideShape.h>
#include <Jolt/Physics/Collision/CollisionDispatch.h>
#include <Jolt/Physics/Collision/RayCast.h>
#include <Jolt/Physics/Collision/TransformedShape.h>

#ifdef JPH_DEBUG_RENDERER
#include <Jolt/Renderer/DebugRenderer.h>
#endif

#include <mutex>

namespace {

class JoltCustomRayShape2DSupport final : public JPH::ConvexShape::Support {
	float length = 0.0f;

public:
	explicit JoltCustomRayShape2DSupport(float p_length) :
			length(p_length) {}

	virtual JPH::Vec3 GetSupport(JPH::Vec3Arg p_direction) const override {
		if (p_direction.GetY() > 0.0f) {
			return JPH::Vec3(0.0f, length, 0.0f);
		} else {
			return JPH::Vec3::sZero();
		}
	}

	virtual float GetConvexRadius() const override { return 0.0f; }
};

static_assert(sizeof(JoltCustomRayShape2DSupport) <= sizeof(JPH::ConvexShape::SupportBuffer), "Size of the 2D separation ray support is larger than the size of the support buffer.");

JPH::Shape *construct_ray_2d() {
	return new JoltCustomRayShape2D();
}

void collide_ray_2d_vs_shape(const JPH::Shape *p_shape1, const JPH::Shape *p_shape2, JPH::Vec3Arg p_scale1, JPH::Vec3Arg p_scale2, JPH::Mat44Arg p_center_of_mass_transform1, JPH::Mat44Arg p_center_of_mass_transform2, const JPH::SubShapeIDCreator &p_sub_shape_id_creator1, const JPH::SubShapeIDCreator &p_sub_shape_id_creator2, const JPH::CollideShapeSettings &p_collide_shape_settings, JPH::CollideShapeCollector &p_collector, const JPH::ShapeFilter &) {
	ERR_FAIL_COND(p_shape1->GetSubType() != JoltCustomShapeSubType::RAY_2D);

	const JoltCustomRayShape2D *shape1 = static_cast<const JoltCustomRayShape2D *>(p_shape1);

	const JPH::Mat44 transform1 = p_center_of_mass_transform1 * JPH::Mat44::sScale(p_scale1);
	const JPH::Mat44 transform2 = p_center_of_mass_transform2 * JPH::Mat44::sScale(p_scale2);
	const JPH::Mat44 transform_inv2 = transform2.Inversed();

	// The ray's local +Y axis, with the scale taken out of the direction and put into the length.
	const JPH::Vec3 ray_axis = transform1.GetAxisY();
	const float ray_axis_length = ray_axis.Length();
	if (ray_axis_length <= 0.0f) {
		return;
	}

	const JPH::Vec3 ray_direction = ray_axis / ray_axis_length;
	const float ray_length = shape1->length * ray_axis_length;
	const float ray_length_padded = ray_length + p_collide_shape_settings.mMaxSeparationDistance;

	const JPH::Vec3 ray_start = transform1.GetTranslation();
	const JPH::Vec3 ray_start2 = transform_inv2 * ray_start;
	const JPH::Vec3 ray_vector_padded2 = transform_inv2.Multiply3x3(ray_direction * ray_length_padded);

	const JPH::RayCast ray_cast(ray_start2, ray_vector_padded2);

	// A hit from inside a shape, or on a face seen from behind, is no contact (solve_separation_ray discards both). The
	// 2D meshes are emitted in both windings, so ignoring back faces still finds the face that looks at the ray.
	JPH::RayCastSettings ray_cast_settings;
	ray_cast_settings.SetBackFaceMode(JPH::EBackFaceMode::IgnoreBackFaces);
	ray_cast_settings.mTreatConvexAsSolid = false;

	JoltQueryCollectorClosest<JPH::CastRayCollector> ray_collector;

	p_shape2->CastRay(ray_cast, ray_cast_settings, p_sub_shape_id_creator2, ray_collector);

	if (!ray_collector.had_hit()) {
		return;
	}

	const JPH::RayCastResult &hit = ray_collector.get_hit();

	const float hit_distance = ray_length_padded * hit.mFraction;
	const float hit_depth = ray_length - hit_distance;

	if (-hit_depth >= p_collector.GetEarlyOutFraction()) {
		return;
	}

	// `hit.mSubShapeID2` may hold a path through compound shapes that contain `p_shape2`; keep only the part that
	// `p_shape2` understands.
	JPH::SubShapeID local_sub_shape_id2;
	hit.mSubShapeID2.PopID(p_sub_shape_id_creator2.GetNumBitsWritten(), local_sub_shape_id2);

	const JPH::Vec3 hit_point2 = ray_cast.GetPointOnRay(hit.mFraction);

	// The surface normal in world space: normals transform by the inverse transpose, which also covers a non-uniform
	// scale.
	const JPH::Vec3 surface_normal2 = p_shape2->GetSurfaceNormal(local_sub_shape_id2, hit_point2);
	JPH::Vec3 surface_normal = transform_inv2.Multiply3x3Transposed(surface_normal2).NormalizedOr(-ray_direction);

	// A segment has two sides: the one the ray comes from faces it.
	if (p_shape2->GetSubType() == JoltCustomShapeSubType::SEGMENT_2D && surface_normal.Dot(ray_direction) > 0.0f) {
		surface_normal = -surface_normal;
	}

	// Godot discards a hit whose face does not oppose the ray (n · (from - to) < CMP_EPSILON).
	if (-surface_normal.Dot(ray_direction) < static_cast<float>(CMP_EPSILON)) {
		return;
	}

	const JPH::Vec3 hit_point_on_1 = ray_start + ray_direction * ray_length;
	JPH::Vec3 hit_point_on_2 = transform2 * hit_point2;
	JPH::Vec3 contact_normal = -ray_direction;

	if (shape1->slide_on_slope) {
		// The contact is along the surface normal, by the depth along the ray (support_B = support_A + depth * n in
		// Godot, which only sees overlaps), so a ray on a slope does not push its body sideways down the slope. The depth
		// stays signed, as in the contact along the ray above: a speculative hit within the margin is a gap, and its
		// point on shape 2 must stay beyond the ray end, or the gap would count as a penetration.
		contact_normal = surface_normal;
		hit_point_on_2 = hit_point_on_1 + surface_normal * hit_depth;
	}

	JPH::CollideShapeResult result(hit_point_on_1, hit_point_on_2, -contact_normal, hit_depth, p_sub_shape_id_creator1.GetID(), hit.mSubShapeID2, JPH::TransformedShape::sGetBodyID(p_collector.GetContext()));

	if (p_collide_shape_settings.mCollectFacesMode == JPH::ECollectFacesMode::CollectFaces) {
		p_shape2->GetSupportingFace(local_sub_shape_id2, transform_inv2.Multiply3x3(-contact_normal), p_scale2, p_center_of_mass_transform2, result.mShape2Face);
	}

	p_collector.AddHit(result);
}

void collide_noop(const JPH::Shape *, const JPH::Shape *, JPH::Vec3Arg, JPH::Vec3Arg, JPH::Mat44Arg, JPH::Mat44Arg, const JPH::SubShapeIDCreator &, const JPH::SubShapeIDCreator &, const JPH::CollideShapeSettings &, JPH::CollideShapeCollector &, const JPH::ShapeFilter &) {
}

void cast_noop(const JPH::ShapeCast &, const JPH::ShapeCastSettings &, const JPH::Shape *, JPH::Vec3Arg, const JPH::ShapeFilter &, JPH::Mat44Arg, const JPH::SubShapeIDCreator &, const JPH::SubShapeIDCreator &, JPH::CastShapeCollector &) {
}

} // namespace

JPH::ShapeSettings::ShapeResult JoltCustomRayShape2DSettings::Create() const {
	if (mCachedResult.IsEmpty()) {
		new JoltCustomRayShape2D(*this, mCachedResult);
	}

	return mCachedResult;
}

void JoltCustomRayShape2D::_register_type() {
	JPH::ShapeFunctions &shape_functions = JPH::ShapeFunctions::sGet(JoltCustomShapeSubType::RAY_2D);

	shape_functions.mConstruct = construct_ray_2d;
	shape_functions.mColor = JPH::Color::sDarkRed;

	static constexpr JPH::EShapeSubType concrete_sub_types[] = {
		JPH::EShapeSubType::Sphere,
		JPH::EShapeSubType::Box,
		JPH::EShapeSubType::Triangle,
		JPH::EShapeSubType::Capsule,
		JPH::EShapeSubType::TaperedCapsule,
		JPH::EShapeSubType::Cylinder,
		JPH::EShapeSubType::ConvexHull,
		JPH::EShapeSubType::Mesh,
		JPH::EShapeSubType::HeightField,
		JPH::EShapeSubType::Plane,
		JPH::EShapeSubType::TaperedCylinder,
		JoltCustomShapeSubType::ROUND_2D,
		JoltCustomShapeSubType::SEGMENT_2D
	};

	for (const JPH::EShapeSubType concrete_sub_type : concrete_sub_types) {
		JPH::CollisionDispatch::sRegisterCollideShape(JoltCustomShapeSubType::RAY_2D, concrete_sub_type, collide_ray_2d_vs_shape);
		JPH::CollisionDispatch::sRegisterCollideShape(concrete_sub_type, JoltCustomShapeSubType::RAY_2D, JPH::CollisionDispatch::sReversedCollideShape);
	}

	// Rays never collide with rays, in 2D or 3D (GodotCollisionSolver2D returns no contact for two separation rays).
	static constexpr JPH::EShapeSubType ray_sub_types[] = { JoltCustomShapeSubType::RAY_2D, JoltCustomShapeSubType::RAY };
	for (const JPH::EShapeSubType ray_sub_type : ray_sub_types) {
		JPH::CollisionDispatch::sRegisterCollideShape(JoltCustomShapeSubType::RAY_2D, ray_sub_type, collide_noop);
		JPH::CollisionDispatch::sRegisterCollideShape(ray_sub_type, JoltCustomShapeSubType::RAY_2D, collide_noop);
	}

	// A ray is never cast and never hit by a cast, as with the 3D ray.
	for (const JPH::EShapeSubType sub_type : JPH::sAllSubShapeTypes) {
		JPH::CollisionDispatch::sRegisterCastShape(JoltCustomShapeSubType::RAY_2D, sub_type, cast_noop);
		JPH::CollisionDispatch::sRegisterCastShape(sub_type, JoltCustomShapeSubType::RAY_2D, cast_noop);
	}
}

void JoltCustomRayShape2D::ensure_registered() {
	static std::once_flag registered;
	std::call_once(registered, &JoltCustomRayShape2D::_register_type);
}

JPH::AABox JoltCustomRayShape2D::GetLocalBounds() const {
	const float radius = GetInnerRadius();
	return JPH::AABox(JPH::Vec3(-radius, 0.0f, -radius), JPH::Vec3(radius, length, radius));
}

float JoltCustomRayShape2D::GetInnerRadius() const {
	// The ray is infinitely thin; this is small enough to act as zero and large enough to avoid numerical trouble, as
	// in the 3D ray.
	return 0.0001f;
}

JPH::MassProperties JoltCustomRayShape2D::GetMassProperties() const {
	// The ray has no volume. Body mass and inertia come from Godot's 2D formulas (PLAN-B D7), so these are never used
	// for the simulation; they only have to be valid.
	JPH::MassProperties mass_properties;
	mass_properties.mMass = 1.0f;
	mass_properties.mInertia = JPH::Mat44::sIdentity();

	return mass_properties;
}

#ifdef JPH_DEBUG_RENDERER

void JoltCustomRayShape2D::Draw(JPH::DebugRenderer *p_renderer, JPH::RMat44Arg p_center_of_mass_transform, JPH::Vec3Arg p_scale, JPH::ColorArg p_color, bool p_use_material_colors, bool) const {
	p_renderer->DrawArrow(p_center_of_mass_transform.GetTranslation(), p_center_of_mass_transform * JPH::Vec3(0, length * p_scale.GetY(), 0), p_use_material_colors ? GetMaterial()->GetDebugColor() : p_color, 0.1f);
}

#endif

const JPH::ConvexShape::Support *JoltCustomRayShape2D::GetSupportFunction(JPH::ConvexShape::ESupportMode, JPH::ConvexShape::SupportBuffer &p_buffer, JPH::Vec3Arg p_scale) const {
	return new (&p_buffer) JoltCustomRayShape2DSupport(p_scale.GetY() * length);
}
