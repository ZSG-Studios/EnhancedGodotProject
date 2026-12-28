/**************************************************************************/
/*  jolt_world_boundary_shape_2d.cpp                                      */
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

#include "jolt_world_boundary_shape_2d.h"

#include "../../misc/jolt_type_conversions.h"
#include "../jolt_project_settings_2d.h"
#include "../misc/jolt_2d_conversions.h"

#include <Jolt/Physics/Collision/Shape/PlaneShape.h>

JPH::ShapeRefC JoltWorldBoundaryShape2D::_build() const {
	return _build_plane(Transform2D());
}

JPH::ShapeRefC JoltWorldBoundaryShape2D::_build_linear(const JPH::Shape *, const Transform2D &p_linear) const {
	return _build_plane(p_linear);
}

JPH::ShapeRefC JoltWorldBoundaryShape2D::_build_plane(const Transform2D &p_linear) const {
	// Godot's line has the normal mapped by the transform (then normalized) and goes through the mapped point
	// normal * d. The normal is not normalized before that, so a normal of length k puts the line k * d from the origin.
	const Vector2 mapped_normal = p_linear.basis_xform(normal);
	const real_t mapped_normal_length = mapped_normal.length();
	ERR_FAIL_COND_V_MSG(Math::is_zero_approx(mapped_normal_length), nullptr, vformat("Failed to build Jolt Physics 2D world boundary shape with normal %v and distance %f. The normal must not be zero. This shape belongs to %s.", normal, distance, _owners_to_string()));

	const Vector2 unit_normal = mapped_normal / mapped_normal_length;
	const real_t line_distance = unit_normal.dot(p_linear.basis_xform(normal * distance));

	// Jolt's plane holds the points p with n · p + c = 0, so c = -d.
	const JPH::Plane plane(JoltConv2D::dir_to_jolt(unit_normal), -JoltUnits2D::length_to_jolt(line_distance));
	const float half_size = JoltProjectSettings2D::world_boundary_shape_size / 2.0f;

	const JPH::PlaneShapeSettings shape_settings(plane, nullptr, half_size);
	const JPH::ShapeSettings::ShapeResult shape_result = shape_settings.Create();
	ERR_FAIL_COND_V_MSG(shape_result.HasError(), nullptr, vformat("Failed to build Jolt Physics 2D world boundary shape with normal %v and distance %f. It returned the following error: '%s'. This shape belongs to %s.", normal, distance, to_godot(shape_result.GetError()), _owners_to_string()));

	return shape_result.Get();
}

Variant JoltWorldBoundaryShape2D::get_data() const {
	Array data;
	data.resize(2);
	data[0] = normal;
	data[1] = distance;
	return data;
}

void JoltWorldBoundaryShape2D::set_data(const Variant &p_data) {
	ERR_FAIL_COND(p_data.get_type() != Variant::ARRAY);

	const Array data = p_data;
	ERR_FAIL_COND(data.size() != 2);

	normal = data[0];
	distance = data[1];
	destroy();
}

Rect2 JoltWorldBoundaryShape2D::get_rect() const {
	return Rect2(Vector2(real_t(-1e15), real_t(-1e15)), Vector2(real_t(1e15 * 2), real_t(1e15 * 2)));
}
