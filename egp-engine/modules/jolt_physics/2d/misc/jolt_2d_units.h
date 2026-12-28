/**************************************************************************/
/*  jolt_2d_units.h                                                       */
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

#pragma once

#include "../jolt_project_settings_2d.h"

#include "core/math/math_defs.h"

// Unit scale between Godot 2D (pixels) and the Jolt simulation (metres), see PLAN-B section 2.
// `k` is `physics/jolt_physics_2d/units/pixels_per_meter`. Mass, angles, angular velocity and spring stiffness and damping
// keep their values. This header must not include Jolt: engine tests include it.
namespace JoltUnits2D {

_FORCE_INLINE_ float pixels_per_meter() {
	return JoltProjectSettings2D::pixels_per_meter;
}

// Length, position, linear velocity and acceleration, force and linear impulse: divide by k.
_FORCE_INLINE_ float length_to_jolt(real_t p_pixels) {
	return static_cast<float>(p_pixels) / pixels_per_meter();
}

_FORCE_INLINE_ real_t length_to_godot(float p_meters) {
	return static_cast<real_t>(p_meters * pixels_per_meter());
}

// Torque, angular impulse and moment of inertia: divide by k squared.
_FORCE_INLINE_ float area_to_jolt(real_t p_pixels_squared) {
	const float k = pixels_per_meter();
	return static_cast<float>(p_pixels_squared) / (k * k);
}

_FORCE_INLINE_ real_t area_to_godot(float p_meters_squared) {
	const float k = pixels_per_meter();
	return static_cast<real_t>(p_meters_squared * k * k);
}

// Godot's default safe margin is 0.08 px; Jolt's collision tolerance is 1e-4 m, so margins never go below it.
_FORCE_INLINE_ float margin_to_jolt(real_t p_pixels) {
	const float margin = length_to_jolt(p_pixels);
	return margin < 1.0e-4f ? 1.0e-4f : margin;
}

} // namespace JoltUnits2D
