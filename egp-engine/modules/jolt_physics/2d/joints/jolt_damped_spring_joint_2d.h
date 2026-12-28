/**************************************************************************/
/*  jolt_damped_spring_joint_2d.h                                         */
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

#include "jolt_joint_2d.h"

// DampedSpringJoint2D. Contract: WP1 owns this header, WP3 the .cpp (Jolt DistanceConstraint with a spring,
// PLAN-B 5.8).
class JoltDampedSpringJoint2D final : public JoltJoint2D {
	Vector2 local_anchor_a;
	Vector2 local_anchor_b;

	real_t rest_length = real_t(0.0);
	real_t stiffness = real_t(20.0);
	real_t damping = real_t(1.5);

public:
	// The anchors are global positions in pixels. The rest length starts as the distance between them, as in Godot.
	JoltDampedSpringJoint2D(const JoltJoint2D &p_old_joint, JoltBody2D *p_body_a, JoltBody2D *p_body_b, const Vector2 &p_anchor_a, const Vector2 &p_anchor_b);

	virtual PS2DE::JointType get_type() const override { return PS2DE::JOINT_TYPE_DAMPED_SPRING; }

	real_t get_param(PS2DE::DampedSpringParam p_param) const;
	void set_param(PS2DE::DampedSpringParam p_param, real_t p_value);

	virtual void rebuild() override;
	// Moves the constraint's points to the bodies' centres of mass after a shape change, keeping the constraint, its
	// solver state and the bodies' sleep.
	virtual void refresh_anchors() override;
};
