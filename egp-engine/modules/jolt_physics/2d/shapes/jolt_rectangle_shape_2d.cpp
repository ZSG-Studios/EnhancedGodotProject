/**************************************************************************/
/*  jolt_rectangle_shape_2d.cpp                                           */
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

#include "jolt_rectangle_shape_2d.h"

#include "../../misc/jolt_type_conversions.h"
#include "../misc/jolt_2d_units.h"

#include <Jolt/Physics/Collision/Shape/BoxShape.h>

JPH::ShapeRefC JoltRectangleShape2D::_build() const {
	ERR_FAIL_COND_V_MSG(half_extents.x <= real_t(0.0) || half_extents.y <= real_t(0.0), nullptr, vformat("Failed to build Jolt Physics 2D rectangle shape with half extents %v. Both must be greater than 0. This shape belongs to %s.", half_extents, _owners_to_string()));

	const JPH::Vec3 jolt_half_extents(JoltUnits2D::length_to_jolt(half_extents.x), JoltUnits2D::length_to_jolt(half_extents.y), _get_half_depth());
	// Sharp corners, as GodotRectangleShape2D: a convex radius would round them, leaving a notch at the seam between two
	// boxes side by side that a sliding body catches on.
	const JPH::BoxShapeSettings shape_settings(jolt_half_extents, 0.0f);
	const JPH::ShapeSettings::ShapeResult shape_result = shape_settings.Create();
	ERR_FAIL_COND_V_MSG(shape_result.HasError(), nullptr, vformat("Failed to build Jolt Physics 2D rectangle shape with half extents %v. It returned the following error: '%s'. This shape belongs to %s.", half_extents, to_godot(shape_result.GetError()), _owners_to_string()));

	return shape_result.Get();
}

JPH::ShapeRefC JoltRectangleShape2D::_build_linear(const JPH::Shape *p_built, const Transform2D &p_linear) const {
	// Jolt scales a box exactly; a skew makes it a parallelogram, which GodotRectangleShape2D projects exactly too.
	if (_is_scale(p_linear)) {
		return with_scale(p_built, Vector2(p_linear.columns[0].x, p_linear.columns[1].y));
	}

	const Vector<Vector2> corners = { -half_extents, Vector2(half_extents.x, -half_extents.y), half_extents, Vector2(-half_extents.x, half_extents.y) };
	return _build_prism_hull(corners, p_linear, "rectangle");
}

void JoltRectangleShape2D::set_data(const Variant &p_data) {
	ERR_FAIL_COND(p_data.get_type() != Variant::VECTOR2);

	half_extents = p_data;
	destroy();
}

Rect2 JoltRectangleShape2D::get_rect() const {
	return Rect2(-half_extents, half_extents * real_t(2.0));
}

real_t JoltRectangleShape2D::get_moment_of_inertia(real_t p_mass, const Size2 &p_scale) const {
	// GodotRectangleShape2D: I = m (w² + h²) / 12.
	const Vector2 size = half_extents * real_t(2.0) * p_scale;
	return p_mass * size.dot(size) / real_t(12.0);
}
