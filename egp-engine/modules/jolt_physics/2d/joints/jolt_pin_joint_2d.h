/**************************************************************************/
/*  jolt_pin_joint_2d.h                                                   */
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

// PinJoint2D. Contract: WP1 owns this header, WP3 the .cpp (JoltPinConstraint2D, PLAN-B 5.7 and 12).
class JoltPinJoint2D final : public JoltJoint2D {
	Vector2 local_anchor_a;
	Vector2 local_anchor_b;

	real_t softness = real_t(0.0);
	real_t limit_lower = real_t(0.0);
	real_t limit_upper = real_t(0.0);
	real_t motor_target_velocity = real_t(0.0);
	// The world angle of the line from A's origin to B's at `joint_make_pin`: the zero of the angular limits, kept
	// across rebuilds, as GodotPinJoint2D::initial_angle.
	real_t initial_angle = real_t(0.0);

	bool angular_limit_enabled = false;
	bool motor_enabled = false;

public:
	// `p_anchor` is a global position in pixels. A null `p_body_b` pins body A to the world.
	JoltPinJoint2D(const JoltJoint2D &p_old_joint, JoltBody2D *p_body_a, JoltBody2D *p_body_b, const Vector2 &p_anchor);

	virtual PS2DE::JointType get_type() const override { return PS2DE::JOINT_TYPE_PIN; }

	real_t get_param(PS2DE::PinJointParam p_param) const;
	void set_param(PS2DE::PinJointParam p_param, real_t p_value);

	bool get_flag(PS2DE::PinJointFlag p_flag) const;
	void set_flag(PS2DE::PinJointFlag p_flag, bool p_enabled);

	virtual void rebuild() override;
	// Moves the constraint's points to the bodies' centres of mass after a shape change, keeping the constraint, its
	// solver state and the bodies' sleep.
	virtual void refresh_anchors() override;
};
