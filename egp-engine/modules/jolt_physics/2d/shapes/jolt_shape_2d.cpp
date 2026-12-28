/**************************************************************************/
/*  jolt_shape_2d.cpp                                                     */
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

#include "jolt_shape_2d.h"

#include "../../misc/jolt_type_conversions.h"
#include "../../shapes/jolt_custom_instance_overrides_shape.h"
#include "../jolt_project_settings_2d.h"
#include "../misc/jolt_2d_conversions.h"
#include "../misc/jolt_2d_units.h"
#include "../misc/jolt_math_2d.h"
#include "../objects/jolt_shaped_object_2d.h"
#include "jolt_custom_round_shape_2d.h"

#include "core/math/math_funcs.h"

#include <Jolt/Physics/Collision/Shape/ConvexHullShape.h>
#include <Jolt/Physics/Collision/Shape/OffsetCenterOfMassShape.h>
#include <Jolt/Physics/Collision/Shape/RotatedTranslatedShape.h>
#include <Jolt/Physics/Collision/Shape/ScaledShape.h>

String JoltShape2D::_owners_to_string() const {
	const uint32_t owner_count = ref_counts_by_owner.size();

	if (owner_count == 0) {
		return "'<unknown>' and 0 other object(s)";
	}

	const JoltShapedObject2D &random_owner = *ref_counts_by_owner.begin()->key;

	return vformat("'%s' and %d other object(s)", random_owner.to_string(), int64_t(owner_count) - 1);
}

JoltShape2D::~JoltShape2D() = default;

float JoltShape2D::_get_half_depth() {
	return JoltProjectSettings2D::shape_half_depth;
}

void JoltShape2D::add_owner(JoltShapedObject2D *p_owner) {
	ref_counts_by_owner[p_owner]++;
}

void JoltShape2D::remove_owner(JoltShapedObject2D *p_owner) {
	if (--ref_counts_by_owner[p_owner] <= 0) {
		ref_counts_by_owner.erase(p_owner);
	}
}

void JoltShape2D::remove_self() {
	// `remove_owner` runs while the owners remove this shape, so iterate over a copy.
	const HashMap<JoltShapedObject2D *, int> ref_counts_by_owner_copy(ref_counts_by_owner);

	for (const KeyValue<JoltShapedObject2D *, int> &E : ref_counts_by_owner_copy) {
		E.key->remove_shape(this);
	}
}

void JoltShape2D::set_custom_solver_bias(real_t p_bias) {
	if (!Math::is_zero_approx(p_bias)) {
		WARN_PRINT_ONCE(vformat("Custom solver bias for shapes is not supported when using Jolt Physics 2D. The value is stored but ignored. This shape belongs to %s.", _owners_to_string()));
	}

	custom_solver_bias = p_bias;
}

JPH::ShapeRefC JoltShape2D::try_build() const {
	MutexLock jolt_ref_lock(jolt_ref_mutex);

	if (jolt_ref == nullptr) {
		jolt_ref = _build();
	}

	return jolt_ref;
}

JPH::ShapeRefC JoltShape2D::try_build_with_basis(const Transform2D &p_basis, real_t &r_rotation) const {
	r_rotation = JoltMath2D::get_rotation(p_basis);

	const JPH::ShapeRefC built = try_build();
	if (built == nullptr) {
		return nullptr;
	}

	// What is left after the rotation: the X column lies on +X, so this is a scale, possibly with a skew.
	const Transform2D linear = JoltMath2D::make_transform(-r_rotation, Vector2()) * Transform2D(p_basis.columns[0], p_basis.columns[1], Vector2());
	if (linear.is_equal_approx(Transform2D())) {
		return built;
	}

	return _build_linear(built, linear);
}

bool JoltShape2D::_is_scale(const Transform2D &p_linear) {
	return Math::is_zero_approx(p_linear.columns[1].x);
}

JPH::ShapeRefC JoltShape2D::_build_prism_hull(const Vector<Vector2> &p_points, const Transform2D &p_linear, const char *p_kind) const {
	ERR_FAIL_COND_V(p_points.is_empty(), nullptr);

	const float half_depth = _get_half_depth();

	JPH::Array<JPH::Vec3> jolt_points;
	jolt_points.reserve(static_cast<size_t>(p_points.size()) * 2);

	for (const Vector2 &point : p_points) {
		const Vector2 mapped = p_linear.basis_xform(point);
		const JPH::Vec3 jolt_point = JoltConv2D::vec_to_jolt(mapped);
		jolt_points.emplace_back(jolt_point.GetX(), jolt_point.GetY(), -half_depth);
		jolt_points.emplace_back(jolt_point.GetX(), jolt_point.GetY(), half_depth);
	}

	// Sharp corners, as Godot's convex shapes (see JoltRectangleShape2D::_build).
	const JPH::ConvexHullShapeSettings shape_settings(jolt_points, 0.0f);
	const JPH::ShapeSettings::ShapeResult shape_result = shape_settings.Create();
	// Collinear points give a flat hull, which Jolt rejects: the shape stays empty, as in Godot.
	ERR_FAIL_COND_V_MSG(shape_result.HasError(), nullptr, vformat("Failed to build Jolt Physics 2D %s shape with %d points. It returned the following error: '%s'. This shape belongs to %s.", p_kind, p_points.size(), to_godot(shape_result.GetError()), _owners_to_string()));

	return shape_result.Get();
}

JPH::ShapeRefC JoltShape2D::_build_round(float p_radius, float p_half_height, const Transform2D &p_linear, const char *p_kind) const {
	JoltCustomRoundShape2D::ensure_registered();

	JPH::Mat44 linear = JPH::Mat44::sIdentity();
	linear(0, 0) = static_cast<float>(p_linear.columns[0].x);
	linear(1, 0) = static_cast<float>(p_linear.columns[0].y);
	linear(0, 1) = static_cast<float>(p_linear.columns[1].x);
	linear(1, 1) = static_cast<float>(p_linear.columns[1].y);

	const JoltCustomRoundShape2DSettings shape_settings(p_radius, p_half_height, linear);
	const JPH::ShapeSettings::ShapeResult shape_result = shape_settings.Create();
	ERR_FAIL_COND_V_MSG(shape_result.HasError(), nullptr, vformat("Failed to build Jolt Physics 2D %s shape with the linear map %s. It returned the following error: '%s'. This shape belongs to %s.", p_kind, p_linear, to_godot(shape_result.GetError()), _owners_to_string()));

	return shape_result.Get();
}

void JoltShape2D::destroy() {
	{
		MutexLock jolt_ref_lock(jolt_ref_mutex);
		jolt_ref = nullptr;
	}

	for (const KeyValue<JoltShapedObject2D *, int> &E : ref_counts_by_owner) {
		E.key->_shapes_changed();
		// GodotShape2D::configure: each owner's _shape_changed moves its shapes in the broad phase at once.
		E.key->godot_shape_changed();
	}
}

JPH::ShapeRefC JoltShape2D::with_scale(const JPH::Shape *p_shape, const Vector2 &p_scale) {
	ERR_FAIL_NULL_V(p_shape, nullptr);

	// (sx, sy, 1) keeps a prism's depth. Jolt scales a sphere or capsule only uniformly, and _build_linear hands them only
	// a uniform 2D scale (|sx| = |sy|), so Z takes |sx| as well: the shape reaches +-r |sx| along Z, as it is round.
	const float scale_x = static_cast<float>(p_scale.x);
	const float scale_y = static_cast<float>(p_scale.y);
	JPH::Vec3 scale(scale_x, scale_y, 1.0f);
	if (!p_shape->IsValidScale(scale)) {
		scale.SetZ(Math::abs(scale_x));
	}

	const JPH::ScaledShapeSettings shape_settings(p_shape, p_shape->MakeScaleValid(scale));
	const JPH::ShapeSettings::ShapeResult shape_result = shape_settings.Create();
	ERR_FAIL_COND_V_MSG(shape_result.HasError(), nullptr, vformat("Failed to scale shape with {scale=%v}. It returned the following error: '%s'.", p_scale, to_godot(shape_result.GetError())));

	return shape_result.Get();
}

JPH::ShapeRefC JoltShape2D::with_transform(const JPH::Shape *p_shape, const Transform2D &p_transform_unscaled) {
	ERR_FAIL_NULL_V(p_shape, nullptr);

	const JPH::RotatedTranslatedShapeSettings shape_settings(JoltConv2D::vec_to_jolt(p_transform_unscaled.get_origin()), JoltConv2D::rot_to_jolt(JoltMath2D::get_rotation(p_transform_unscaled)), p_shape);
	const JPH::ShapeSettings::ShapeResult shape_result = shape_settings.Create();
	ERR_FAIL_COND_V_MSG(shape_result.HasError(), nullptr, vformat("Failed to offset shape with {transform=%s}. It returned the following error: '%s'.", p_transform_unscaled, to_godot(shape_result.GetError())));

	return shape_result.Get();
}

JPH::ShapeRefC JoltShape2D::with_center_of_mass(const JPH::Shape *p_shape, const Vector2 &p_center_of_mass) {
	ERR_FAIL_NULL_V(p_shape, nullptr);

	const JPH::Vec3 center_of_mass_inner = p_shape->GetCenterOfMass();
	const JPH::Vec3 center_of_mass_offset = JoltConv2D::vec_to_jolt(p_center_of_mass) - center_of_mass_inner;

	if (center_of_mass_offset.IsNearZero()) {
		return p_shape;
	}

	const JPH::OffsetCenterOfMassShapeSettings shape_settings(center_of_mass_offset, p_shape);
	const JPH::ShapeSettings::ShapeResult shape_result = shape_settings.Create();
	ERR_FAIL_COND_V_MSG(shape_result.HasError(), nullptr, vformat("Failed to offset center of mass to {center_of_mass=%v}. It returned the following error: '%s'.", p_center_of_mass, to_godot(shape_result.GetError())));

	return shape_result.Get();
}

JPH::ShapeRefC JoltShape2D::with_instance_overrides(const JPH::Shape *p_shape, uint64_t p_user_data) {
	ERR_FAIL_NULL_V(p_shape, nullptr);

	// The 3D module's decorator carries the instance id as sub-shape user data. 2D meshes are emitted in both windings
	// (PLAN-B 5.1), so no back-face override is needed.
	JoltCustomInstanceOverridesShapeSettings shape_settings(p_shape);
	shape_settings.mUserData = static_cast<JPH::uint64>(p_user_data);
	shape_settings.object_back_face_collision = false;
	shape_settings.shape_back_face_collision = false;

	const JPH::ShapeSettings::ShapeResult shape_result = shape_settings.Create();
	ERR_FAIL_COND_V_MSG(shape_result.HasError(), nullptr, vformat("Failed to set instance overrides on shape. It returned the following error: '%s'.", to_godot(shape_result.GetError())));

	return shape_result.Get();
}
