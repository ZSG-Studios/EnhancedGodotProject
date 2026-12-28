/**************************************************************************/
/*  jolt_segment_shape_2d.cpp                                             */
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

#include "jolt_segment_shape_2d.h"

#include "../../misc/jolt_type_conversions.h"
#include "../misc/jolt_2d_conversions.h"
#include "jolt_custom_segment_shape_2d.h"

JPH::ShapeRefC JoltSegmentShape2D::_build_segment(const Transform2D &p_linear) const {
	JoltCustomSegmentShape2D::ensure_registered();

	const JoltCustomSegmentShape2DSettings shape_settings(JoltConv2D::vec_to_jolt(p_linear.basis_xform(a)), JoltConv2D::vec_to_jolt(p_linear.basis_xform(b)), _get_half_depth());
	const JPH::ShapeSettings::ShapeResult shape_result = shape_settings.Create();
	ERR_FAIL_COND_V_MSG(shape_result.HasError(), nullptr, vformat("Failed to build Jolt Physics 2D segment shape from %v to %v. It returned the following error: '%s'. This shape belongs to %s.", a, b, to_godot(shape_result.GetError()), _owners_to_string()));

	return shape_result.Get();
}

JPH::ShapeRefC JoltSegmentShape2D::_build() const {
	return _build_segment(Transform2D());
}

JPH::ShapeRefC JoltSegmentShape2D::_build_linear(const JPH::Shape *, const Transform2D &p_linear) const {
	// GodotSegmentShape2D maps both points through the transform; so does this.
	return _build_segment(p_linear);
}

void JoltSegmentShape2D::set_data(const Variant &p_data) {
	ERR_FAIL_COND(p_data.get_type() != Variant::RECT2);

	const Rect2 points = p_data;
	a = points.position;
	b = points.size;
	destroy();
}

Rect2 JoltSegmentShape2D::get_rect() const {
	// GodotSegmentShape2D: the bounds of A and B, at least 0.001 px wide on each axis.
	Rect2 rect(a, Size2());
	rect.expand_to(b);

	if (rect.size.x == real_t(0.0)) {
		rect.size.x = real_t(0.001);
	}
	if (rect.size.y == real_t(0.0)) {
		rect.size.y = real_t(0.001);
	}

	return rect;
}

real_t JoltSegmentShape2D::get_moment_of_inertia(real_t p_mass, const Size2 &p_scale) const {
	// GodotSegmentShape2D: a rod about its own centre, I = m l² / 12.
	return p_mass * (a * p_scale).distance_squared_to(b * p_scale) / real_t(12.0);
}
