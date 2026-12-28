/**************************************************************************/
/*  jolt_joint_helpers_2d.h                                               */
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

#include "core/math/vector2.h"

#include <Jolt/Jolt.h>

#include <Jolt/Physics/Body/Body.h>
#include <Jolt/Physics/Constraints/TwoBodyConstraint.h>

class JoltBody2D;

// Private helpers of the 2D joints (WP3). Not a contract header: only the files in 2d/joints include it.
namespace JoltJointHelpers2D {

// The Jolt bodies a joint's constraint connects. `r_jolt_body_b` stays null for a world joint (no body B). Returns
// false while a body exists but has no Jolt body yet (not in a space), so no constraint can be built.
bool get_jolt_bodies(const JoltBody2D *p_body_a, const JoltBody2D *p_body_b, JPH::Body *&r_jolt_body_a, JPH::Body *&r_jolt_body_b);

// A point in a body's Godot local frame (pixels, under Godot's full transform, scale and skew included, as
// GodotJoint2D keeps its anchors) as a Jolt point relative to the body's centre of mass, in metres
// (EConstraintSpace::LocalToBodyCOM). The Jolt body has only the rotation and origin, so the body's scale and skew
// (get_transform_linear) apply first. With no body, `p_local_point` is a world point and comes back in metres, which
// is what `JPH::Body::sFixedToWorld` expects.
JPH::RVec3 point_to_jolt_com(const JoltBody2D *p_body, const JPH::Body *p_jolt_body, const Vector2 &p_local_point);

// Creates the constraint between body A and body B, or between body A and the world when there is no body B.
JPH::TwoBodyConstraint *create_constraint(const JPH::TwoBodyConstraintSettings &p_settings, JPH::Body &p_jolt_body_a, JPH::Body *p_jolt_body_b);

} // namespace JoltJointHelpers2D
