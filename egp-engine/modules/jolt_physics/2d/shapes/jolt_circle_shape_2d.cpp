/**************************************************************************/
/*  jolt_circle_shape_2d.cpp                                              */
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

#include "jolt_circle_shape_2d.h"

#include "../../misc/jolt_type_conversions.h"
#include "../misc/jolt_2d_units.h"

#include <Jolt/Physics/Collision/Shape/SphereShape.h>

JPH::ShapeRefC JoltCircleShape2D::_build() const {
	ERR_FAIL_COND_V_MSG(radius <= real_t(0.0), nullptr, vformat("Failed to build Jolt Physics 2D circle shape with radius %f. The radius must be greater than 0. This shape belongs to %s.", radius, _owners_to_string()));

	const JPH::SphereShapeSettings shape_settings(JoltUnits2D::length_to_jolt(radius));
	const JPH::ShapeSettings::ShapeResult shape_result = shape_settings.Create();
	ERR_FAIL_COND_V_MSG(shape_result.HasError(), nullptr, vformat("Failed to build Jolt Physics 2D circle shape with radius %f. It returned the following error: '%s'. This shape belongs to %s.", radius, to_godot(shape_result.GetError()), _owners_to_string()));

	return shape_result.Get();
}

JPH::ShapeRefC JoltCircleShape2D::_build_linear(const JPH::Shape *p_built, const Transform2D &p_linear) const {
	// A uniform scale keeps the circle a sphere; anything else makes it an ellipse, as GodotCircleShape2D projects it.
	if (_is_scale(p_linear) && Math::is_equal_approx(Math::abs(p_linear.columns[1].y), p_linear.columns[0].x)) {
		return with_scale(p_built, Vector2(p_linear.columns[0].x, p_linear.columns[1].y));
	}

	return _build_round(JoltUnits2D::length_to_jolt(radius), 0.0f, p_linear, "circle");
}

void JoltCircleShape2D::set_data(const Variant &p_data) {
	ERR_FAIL_COND(!p_data.is_num());

	radius = p_data;
	destroy();
}

Rect2 JoltCircleShape2D::get_rect() const {
	return Rect2(-radius, -radius, radius * real_t(2.0), radius * real_t(2.0));
}

real_t JoltCircleShape2D::get_moment_of_inertia(real_t p_mass, const Size2 &p_scale) const {
	// GodotCircleShape2D: an ellipse of semi-axes a and b has I = m (a² + b²) / 4.
	const real_t a = radius * p_scale.x;
	const real_t b = radius * p_scale.y;
	return p_mass * (a * a + b * b) / real_t(4.0);
}
