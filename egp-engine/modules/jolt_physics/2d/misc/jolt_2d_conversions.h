/**************************************************************************/
/*  jolt_2d_conversions.h                                                 */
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

#include "jolt_2d_units.h"
#include "jolt_math_2d.h"

#include "core/math/rect2.h"
#include "core/math/transform_2d.h"

#include <Jolt/Jolt.h>

#include <Jolt/Geometry/AABox.h>
#include <Jolt/Math/Quat.h>
#include <Jolt/Math/Vec3.h>

// Conversions between Godot 2D values (pixels, y down) and Jolt (metres). A 2D point (x, y) is the Jolt point
// (x / k, y / k, 0), and a 2D rotation `a` is a rotation by `a` about +Z, so Transform2D's x axis (cos a, sin a)
// equals the rotated Jolt x axis and no sign flips are needed (PLAN-B D3). Names carry a `2d` part so they never
// overload the 3D module's `to_jolt`/`to_godot`.
namespace JoltConv2D {

// Points, offsets, linear velocities, accelerations, forces and linear impulses (all divide by k).
_FORCE_INLINE_ JPH::Vec3 vec_to_jolt(const Vector2 &p_vec) {
	return JPH::Vec3(JoltUnits2D::length_to_jolt(p_vec.x), JoltUnits2D::length_to_jolt(p_vec.y), 0.0f);
}

_FORCE_INLINE_ JPH::RVec3 rvec_to_jolt(const Vector2 &p_vec) {
	return JPH::RVec3(JoltUnits2D::length_to_jolt(p_vec.x), JoltUnits2D::length_to_jolt(p_vec.y), 0.0f);
}

_FORCE_INLINE_ Vector2 vec_to_godot(const JPH::Vec3 &p_vec) {
	return Vector2(JoltUnits2D::length_to_godot(p_vec.GetX()), JoltUnits2D::length_to_godot(p_vec.GetY()));
}

#ifdef JPH_DOUBLE_PRECISION
_FORCE_INLINE_ Vector2 vec_to_godot(const JPH::DVec3 &p_vec) {
	return Vector2(JoltUnits2D::length_to_godot(static_cast<float>(p_vec.GetX())), JoltUnits2D::length_to_godot(static_cast<float>(p_vec.GetY())));
}
#endif

// Directions and normals: no unit scale. The Z part is dropped and the rest renormalised; a direction that was
// (almost) all Z becomes zero, so callers can detect it.
_FORCE_INLINE_ JPH::Vec3 dir_to_jolt(const Vector2 &p_dir) {
	return JPH::Vec3(static_cast<float>(p_dir.x), static_cast<float>(p_dir.y), 0.0f);
}

_FORCE_INLINE_ Vector2 dir_to_godot(const JPH::Vec3 &p_dir) {
	const Vector2 planar(static_cast<real_t>(p_dir.GetX()), static_cast<real_t>(p_dir.GetY()));
	const real_t length = planar.length();
	return length > real_t(1.0e-6) ? planar / length : Vector2();
}

// Rotation about +Z by `p_angle` radians, and back. Only the Z twist is read back.
_FORCE_INLINE_ JPH::Quat rot_to_jolt(real_t p_angle) {
	return JPH::Quat::sRotation(JPH::Vec3::sAxisZ(), static_cast<float>(p_angle));
}

_FORCE_INLINE_ real_t rot_to_godot(const JPH::Quat &p_rotation) {
	const JPH::Vec3 x_axis = p_rotation.RotateAxisX();
	return JoltMath2D::atan2(x_axis.GetY(), x_axis.GetX());
}

// Angular velocity, torque and angular impulse are scalars about +Z. Angular velocity keeps its value; torque and
// angular impulse divide by k squared (use JoltUnits2D::area_to_jolt for those).
_FORCE_INLINE_ JPH::Vec3 angular_velocity_to_jolt(real_t p_angular_velocity) {
	return JPH::Vec3(0.0f, 0.0f, static_cast<float>(p_angular_velocity));
}

_FORCE_INLINE_ real_t angular_velocity_to_godot(const JPH::Vec3 &p_angular_velocity) {
	return static_cast<real_t>(p_angular_velocity.GetZ());
}

// A Transform2D's rotation and origin. Scale and skew are not part of a Jolt body transform: callers take them out
// first (shape instances keep the scale, skew is rejected with a warning).
_FORCE_INLINE_ void transform_to_jolt(const Transform2D &p_transform, JPH::RVec3 &r_position, JPH::Quat &r_rotation) {
	r_position = rvec_to_jolt(p_transform.get_origin());
	r_rotation = rot_to_jolt(JoltMath2D::get_rotation(p_transform));
}

_FORCE_INLINE_ Transform2D transform_to_godot(const JPH::RVec3 &p_position, const JPH::Quat &p_rotation) {
	return JoltMath2D::make_transform(rot_to_godot(p_rotation), vec_to_godot(p_position));
}

// Axis-aligned bounds: the XY part in pixels.
_FORCE_INLINE_ Rect2 rect_to_godot(const JPH::AABox &p_box) {
	const Vector2 min = vec_to_godot(p_box.mMin);
	const Vector2 max = vec_to_godot(p_box.mMax);
	return Rect2(min, max - min);
}

} // namespace JoltConv2D
