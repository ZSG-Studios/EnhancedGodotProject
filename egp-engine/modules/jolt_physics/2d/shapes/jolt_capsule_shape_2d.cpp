/**************************************************************************/
/*  jolt_capsule_shape_2d.cpp                                             */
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

#include "jolt_capsule_shape_2d.h"

#include "../../misc/jolt_type_conversions.h"
#include "../misc/jolt_2d_units.h"

#include <Jolt/Physics/Collision/Shape/CapsuleShape.h>
#include <Jolt/Physics/Collision/Shape/SphereShape.h>

JPH::ShapeRefC JoltCapsuleShape2D::_build() const {
	ERR_FAIL_COND_V_MSG(radius <= real_t(0.0), nullptr, vformat("Failed to build Jolt Physics 2D capsule shape with radius %f and height %f. The radius must be greater than 0. This shape belongs to %s.", radius, height, _owners_to_string()));

	const float jolt_radius = JoltUnits2D::length_to_jolt(radius);
	const float jolt_half_height = JoltUnits2D::length_to_jolt(height) / 2.0f;

	JPH::ShapeSettings::ShapeResult shape_result;
	if (jolt_half_height <= jolt_radius) {
		shape_result = JPH::SphereShapeSettings(jolt_radius).Create();
	} else {
		shape_result = JPH::CapsuleShapeSettings(jolt_half_height - jolt_radius, jolt_radius).Create();
	}

	ERR_FAIL_COND_V_MSG(shape_result.HasError(), nullptr, vformat("Failed to build Jolt Physics 2D capsule shape with radius %f and height %f. It returned the following error: '%s'. This shape belongs to %s.", radius, height, to_godot(shape_result.GetError()), _owners_to_string()));

	return shape_result.Get();
}

JPH::ShapeRefC JoltCapsuleShape2D::_build_linear(const JPH::Shape *p_built, const Transform2D &p_linear) const {
	// A uniform scale keeps the Jolt capsule; anything else stretches or skews it, as GodotCapsuleShape2D projects it.
	if (_is_scale(p_linear) && Math::is_equal_approx(Math::abs(p_linear.columns[1].y), p_linear.columns[0].x)) {
		return with_scale(p_built, Vector2(p_linear.columns[0].x, p_linear.columns[1].y));
	}

	const float jolt_radius = JoltUnits2D::length_to_jolt(radius);
	const float jolt_half_height = JoltUnits2D::length_to_jolt(height) / 2.0f;
	return _build_round(jolt_radius, MAX(jolt_half_height - jolt_radius, 0.0f), p_linear, "capsule");
}

void JoltCapsuleShape2D::set_data(const Variant &p_data) {
	ERR_FAIL_COND(p_data.get_type() != Variant::ARRAY && p_data.get_type() != Variant::VECTOR2);

	if (p_data.get_type() == Variant::ARRAY) {
		const Array arr = p_data;
		ERR_FAIL_COND(arr.size() != 2);
		height = arr[0];
		radius = arr[1];
	} else {
		const Vector2 radius_height = p_data;
		radius = radius_height.x;
		height = radius_height.y;
	}

	data = p_data;
	destroy();
}

Rect2 JoltCapsuleShape2D::get_rect() const {
	const Vector2 half_size(radius, height * real_t(0.5));
	return Rect2(-half_size, half_size * real_t(2.0));
}

real_t JoltCapsuleShape2D::get_moment_of_inertia(real_t p_mass, const Size2 &p_scale) const {
	// GodotCapsuleShape2D: the rectangle formula over the capsule's bounds.
	const Vector2 size = Vector2(radius * real_t(2.0), height) * p_scale;
	return p_mass * size.dot(size) / real_t(12.0);
}
