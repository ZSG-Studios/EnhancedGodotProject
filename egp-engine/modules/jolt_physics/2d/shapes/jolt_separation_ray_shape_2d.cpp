/**************************************************************************/
/*  jolt_separation_ray_shape_2d.cpp                                      */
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

#include "jolt_separation_ray_shape_2d.h"

#include "../../misc/jolt_type_conversions.h"
#include "../misc/jolt_2d_units.h"
#include "../misc/jolt_math_2d.h"
#include "jolt_custom_ray_shape_2d.h"

JPH::ShapeRefC JoltSeparationRayShape2D::_build() const {
	ERR_FAIL_COND_V_MSG(length < real_t(0.0), nullptr, vformat("Failed to build Jolt Physics 2D separation ray shape with length %f. The length must not be negative. This shape belongs to %s.", length, _owners_to_string()));

	return _build_ray(JoltUnits2D::length_to_jolt(length));
}

JPH::ShapeRefC JoltSeparationRayShape2D::_build_linear(const JPH::Shape *, const Transform2D &p_linear) const {
	// GodotCollisionSolver2D::solve_separation_ray casts from the origin to the Y column of the transform times the
	// length: build a ray that long and turn its +Y onto that column.
	const Vector2 axis = p_linear.columns[1];
	const real_t axis_length = axis.length();
	ERR_FAIL_COND_V_MSG(Math::is_zero_approx(axis_length), nullptr, vformat("Failed to build Jolt Physics 2D separation ray shape with the linear map %s, which has no Y axis. This shape belongs to %s.", p_linear, _owners_to_string()));

	const JPH::ShapeRefC ray = _build_ray(JoltUnits2D::length_to_jolt(length * axis_length));
	if (ray == nullptr) {
		return nullptr;
	}

	// The rotation that turns (0, 1) onto the axis: (-sin a, cos a) = axis / |axis|.
	const real_t angle = JoltMath2D::atan2(-axis.x, axis.y);
	if (Math::is_zero_approx(angle)) {
		return ray;
	}

	return with_transform(ray, JoltMath2D::make_transform(angle, Vector2()));
}

JPH::ShapeRefC JoltSeparationRayShape2D::_build_ray(float p_length) const {
	JoltCustomRayShape2D::ensure_registered();

	const JoltCustomRayShape2DSettings shape_settings(p_length, slide_on_slope);
	const JPH::ShapeSettings::ShapeResult shape_result = shape_settings.Create();
	ERR_FAIL_COND_V_MSG(shape_result.HasError(), nullptr, vformat("Failed to build Jolt Physics 2D separation ray shape with length %f. It returned the following error: '%s'. This shape belongs to %s.", length, to_godot(shape_result.GetError()), _owners_to_string()));

	return shape_result.Get();
}

Variant JoltSeparationRayShape2D::get_data() const {
	Dictionary data;
	data["length"] = length;
	data["slide_on_slope"] = slide_on_slope;
	return data;
}

void JoltSeparationRayShape2D::set_data(const Variant &p_data) {
	ERR_FAIL_COND(p_data.get_type() != Variant::DICTIONARY);

	const Dictionary data = p_data;
	length = data["length"];
	slide_on_slope = data["slide_on_slope"];
	destroy();
}

Rect2 JoltSeparationRayShape2D::get_rect() const {
	// GodotSeparationRayShape2D's bounds.
	return Rect2(real_t(0.0), real_t(0.0), real_t(0.001), length);
}
