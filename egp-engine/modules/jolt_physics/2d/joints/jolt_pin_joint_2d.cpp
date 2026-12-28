/**************************************************************************/
/*  jolt_pin_joint_2d.cpp                                                 */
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

#include "jolt_pin_joint_2d.h"

#include "jolt_joint_helpers_2d.h"

#include "../misc/jolt_math_2d.h"
#include "../objects/jolt_body_2d.h"
#include "../spaces/jolt_space_2d.h"

#include "jolt_pin_constraint_2d.h"

// PinJoint2D as JoltPinConstraint2D (PLAN-B 5.7 and 12), which runs GodotPinJoint2D's solver: the anchor held by a
// velocity bias with the pin's softness and the joint's bias; a motor on B's angular velocity minus A's; and angular
// limits on the world angle of the line from A's origin to B's, measured from that angle at `joint_make_pin`. Limits
// and motor act only when there is a body B, and their impulse is limited by the joint's max force. A positive angle
// is a positive 2D rotation (+Z in Jolt, PLAN-B D3), so Godot's lower and upper need no sign change.

namespace {

JoltPinConstraint2D *get_pin(const JPH::Ref<JPH::Constraint> &p_jolt_ref) {
	return static_cast<JoltPinConstraint2D *>(p_jolt_ref.GetPtr());
}

// Godot ignores the limits without a body B. It keeps them with lower above upper: the angle is then always past one.
bool are_limits_active(bool p_enabled, bool p_has_body_b) {
	return p_enabled && p_has_body_b;
}

} // namespace

JoltPinJoint2D::JoltPinJoint2D(const JoltJoint2D &p_old_joint, JoltBody2D *p_body_a, JoltBody2D *p_body_b, const Vector2 &p_anchor) :
		JoltJoint2D(p_old_joint, p_body_a, p_body_b) {
	local_anchor_a = body_a->get_transform_scaled().affine_inverse().xform(p_anchor);
	local_anchor_b = body_b != nullptr ? body_b->get_transform_scaled().affine_inverse().xform(p_anchor) : p_anchor;

	// GodotPinJoint2D: A's origin .angle_to_point(B's origin), only with a body B.
	if (body_b != nullptr) {
		initial_angle = JoltMath2D::angle(body_b->get_transform().get_origin() - body_a->get_transform().get_origin());
	}

	rebuild();
}

real_t JoltPinJoint2D::get_param(PS2DE::PinJointParam p_param) const {
	switch (p_param) {
		case PS2DE::PIN_JOINT_SOFTNESS: {
			return softness;
		}
		case PS2DE::PIN_JOINT_LIMIT_UPPER: {
			return limit_upper;
		}
		case PS2DE::PIN_JOINT_LIMIT_LOWER: {
			return limit_lower;
		}
		case PS2DE::PIN_JOINT_MOTOR_TARGET_VELOCITY: {
			return motor_target_velocity;
		}
		default: {
			ERR_FAIL_V_MSG(real_t(0.0), vformat("Unhandled pin joint parameter: '%d'. This should not happen. Please report this.", static_cast<int>(p_param)));
		}
	}
}

void JoltPinJoint2D::set_param(PS2DE::PinJointParam p_param, real_t p_value) {
	switch (p_param) {
		case PS2DE::PIN_JOINT_SOFTNESS: {
			softness = p_value;

			if (JoltPinConstraint2D *pin = get_pin(jolt_ref)) {
				pin->set_softness(softness);
				_wake_up_bodies();
			}
		} break;
		case PS2DE::PIN_JOINT_LIMIT_UPPER: {
			limit_upper = p_value;

			if (JoltPinConstraint2D *pin = get_pin(jolt_ref)) {
				pin->set_limits(are_limits_active(angular_limit_enabled, body_b != nullptr), limit_lower, limit_upper);
				_wake_up_bodies();
			}
		} break;
		case PS2DE::PIN_JOINT_LIMIT_LOWER: {
			limit_lower = p_value;

			if (JoltPinConstraint2D *pin = get_pin(jolt_ref)) {
				pin->set_limits(are_limits_active(angular_limit_enabled, body_b != nullptr), limit_lower, limit_upper);
				_wake_up_bodies();
			}
		} break;
		case PS2DE::PIN_JOINT_MOTOR_TARGET_VELOCITY: {
			motor_target_velocity = p_value;

			if (JoltPinConstraint2D *pin = get_pin(jolt_ref)) {
				pin->set_motor(motor_enabled && body_b != nullptr, motor_target_velocity);
				_wake_up_bodies();
			}
		} break;
		default: {
			ERR_FAIL_MSG(vformat("Unhandled pin joint parameter: '%d'. This should not happen. Please report this.", static_cast<int>(p_param)));
		} break;
	}
}

bool JoltPinJoint2D::get_flag(PS2DE::PinJointFlag p_flag) const {
	switch (p_flag) {
		case PS2DE::PIN_JOINT_FLAG_ANGULAR_LIMIT_ENABLED: {
			return angular_limit_enabled;
		}
		case PS2DE::PIN_JOINT_FLAG_MOTOR_ENABLED: {
			return motor_enabled;
		}
		default: {
			ERR_FAIL_V_MSG(false, vformat("Unhandled pin joint flag: '%d'. This should not happen. Please report this.", static_cast<int>(p_flag)));
		}
	}
}

void JoltPinJoint2D::set_flag(PS2DE::PinJointFlag p_flag, bool p_enabled) {
	switch (p_flag) {
		case PS2DE::PIN_JOINT_FLAG_ANGULAR_LIMIT_ENABLED: {
			angular_limit_enabled = p_enabled;

			if (JoltPinConstraint2D *pin = get_pin(jolt_ref)) {
				pin->set_limits(are_limits_active(angular_limit_enabled, body_b != nullptr), limit_lower, limit_upper);
				_wake_up_bodies();
			}
		} break;
		case PS2DE::PIN_JOINT_FLAG_MOTOR_ENABLED: {
			motor_enabled = p_enabled;

			if (JoltPinConstraint2D *pin = get_pin(jolt_ref)) {
				pin->set_motor(motor_enabled && body_b != nullptr, motor_target_velocity);
				_wake_up_bodies();
			}
		} break;
		default: {
			ERR_FAIL_MSG(vformat("Unhandled pin joint flag: '%d'. This should not happen. Please report this.", static_cast<int>(p_flag)));
		} break;
	}
}

void JoltPinJoint2D::rebuild() {
	destroy();

	JoltSpace2D *space = get_space();
	if (space == nullptr) {
		return;
	}

	JPH::Body *jolt_body_a = nullptr;
	JPH::Body *jolt_body_b = nullptr;
	if (!JoltJointHelpers2D::get_jolt_bodies(body_a, body_b, jolt_body_a, jolt_body_b)) {
		return;
	}

	JoltPinConstraintSettings2D constraint_settings;
	constraint_settings.point1 = JPH::Vec3(JoltJointHelpers2D::point_to_jolt_com(body_a, jolt_body_a, local_anchor_a));
	constraint_settings.point2 = JPH::Vec3(JoltJointHelpers2D::point_to_jolt_com(body_b, jolt_body_b, local_anchor_b));
	constraint_settings.space = space;
	constraint_settings.bias = bias;
	constraint_settings.max_bias = max_bias;
	constraint_settings.max_force = max_force;
	constraint_settings.softness = softness;
	constraint_settings.initial_angle = initial_angle;
	constraint_settings.limits_enabled = are_limits_active(angular_limit_enabled, body_b != nullptr);
	constraint_settings.limit_lower = limit_lower;
	constraint_settings.limit_upper = limit_upper;
	constraint_settings.motor_enabled = motor_enabled && body_b != nullptr;
	constraint_settings.motor_target_velocity = motor_target_velocity;

	jolt_ref = JoltJointHelpers2D::create_constraint(constraint_settings, *jolt_body_a, jolt_body_b);

	space->add_joint(this);

	_wake_up_bodies();
}

void JoltPinJoint2D::refresh_anchors() {
	JoltPinConstraint2D *pin = get_pin(jolt_ref);
	JPH::Body *jolt_body_a = nullptr;
	JPH::Body *jolt_body_b = nullptr;
	if (pin == nullptr || !JoltJointHelpers2D::get_jolt_bodies(body_a, body_b, jolt_body_a, jolt_body_b)) {
		return;
	}

	pin->set_local_points(JPH::Vec3(JoltJointHelpers2D::point_to_jolt_com(body_a, jolt_body_a, local_anchor_a)), JPH::Vec3(JoltJointHelpers2D::point_to_jolt_com(body_b, jolt_body_b, local_anchor_b)));
}
