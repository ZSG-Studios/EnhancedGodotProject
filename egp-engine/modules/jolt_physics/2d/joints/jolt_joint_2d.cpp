/**************************************************************************/
/*  jolt_joint_2d.cpp                                                     */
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

#include "jolt_joint_2d.h"

#include "jolt_godot_constraint_2d.h"
#include "jolt_joint_helpers_2d.h"

#include "../misc/jolt_2d_conversions.h"
#include "../objects/jolt_body_2d.h"
#include "../spaces/jolt_space_2d.h"

bool JoltJointHelpers2D::get_jolt_bodies(const JoltBody2D *p_body_a, const JoltBody2D *p_body_b, JPH::Body *&r_jolt_body_a, JPH::Body *&r_jolt_body_b) {
	r_jolt_body_a = p_body_a != nullptr ? p_body_a->get_jolt_body() : nullptr;
	r_jolt_body_b = p_body_b != nullptr ? p_body_b->get_jolt_body() : nullptr;

	if (r_jolt_body_a == nullptr || (p_body_b != nullptr && r_jolt_body_b == nullptr)) {
		return false;
	}

	return true;
}

JPH::RVec3 JoltJointHelpers2D::point_to_jolt_com(const JoltBody2D *p_body, const JPH::Body *p_jolt_body, const Vector2 &p_local_point) {
	if (p_body == nullptr || p_jolt_body == nullptr) {
		return JPH::RVec3(JoltConv2D::vec_to_jolt(p_local_point));
	}

	const JPH::Vec3 point = JoltConv2D::vec_to_jolt(p_body->get_transform_linear().xform(p_local_point));

	return JPH::RVec3(point - p_jolt_body->GetShape()->GetCenterOfMass());
}

JPH::TwoBodyConstraint *JoltJointHelpers2D::create_constraint(const JPH::TwoBodyConstraintSettings &p_settings, JPH::Body &p_jolt_body_a, JPH::Body *p_jolt_body_b) {
	if (p_jolt_body_b == nullptr) {
		return p_settings.Create(p_jolt_body_a, JPH::Body::sFixedToWorld);
	}

	return p_settings.Create(p_jolt_body_a, *p_jolt_body_b);
}

void JoltJoint2D::_wake_up_bodies() {
	if (body_a != nullptr) {
		body_a->wake_up();
	}

	if (body_b != nullptr) {
		body_b->wake_up();
	}
}

String JoltJoint2D::_bodies_to_string() const {
	return vformat("'%s' and '%s'", body_a != nullptr ? body_a->to_string() : "<unknown>", body_b != nullptr ? body_b->to_string() : "<World>");
}

JoltJoint2D::JoltJoint2D(const JoltJoint2D &p_old_joint, JoltBody2D *p_body_a, JoltBody2D *p_body_b) :
		body_a(p_body_a),
		body_b(p_body_b),
		rid(p_old_joint.rid),
		bias(p_old_joint.bias),
		max_bias(p_old_joint.max_bias),
		max_force(p_old_joint.max_force),
		collision_disabled(p_old_joint.collision_disabled) {
	body_a->add_joint(this);

	if (body_b != nullptr) {
		body_b->add_joint(this);
	}
}

JoltJoint2D::~JoltJoint2D() {
	if (body_a != nullptr) {
		body_a->remove_joint(this);
	}

	if (body_b != nullptr) {
		body_b->remove_joint(this);
	}

	destroy();
}

JoltSpace2D *JoltJoint2D::get_space() const {
	if (body_a != nullptr && body_b != nullptr) {
		JoltSpace2D *space_a = body_a->get_space();
		JoltSpace2D *space_b = body_b->get_space();

		if (space_a == nullptr || space_b == nullptr) {
			return nullptr;
		}

		ERR_FAIL_COND_V_MSG(space_a != space_b, nullptr, vformat("Joint was found to connect bodies in different physics spaces. This joint will effectively be disabled. This joint connects %s.", _bodies_to_string()));

		return space_a;
	}

	if (body_a != nullptr) {
		return body_a->get_space();
	}

	if (body_b != nullptr) {
		return body_b->get_space();
	}

	return nullptr;
}

real_t JoltJoint2D::get_param(PS2DE::JointParam p_param) const {
	switch (p_param) {
		case PS2DE::JOINT_PARAM_BIAS: {
			return bias;
		}
		case PS2DE::JOINT_PARAM_MAX_BIAS: {
			return max_bias;
		}
		case PS2DE::JOINT_PARAM_MAX_FORCE: {
			return max_force;
		}
		default: {
			ERR_FAIL_V_MSG(real_t(0.0), vformat("Unhandled joint parameter: '%d'. This should not happen. Please report this.", static_cast<int>(p_param)));
		}
	}
}

void JoltJoint2D::set_param(PS2DE::JointParam p_param, real_t p_value) {
	// As GodotJoint2D: the pin and the groove use the bias, max bias and max force (JoltGodotConstraint2D, PLAN-B 5.7
	// and 12); the damped spring ignores them, as GodotDampedSpringJoint2D does.
	switch (p_param) {
		case PS2DE::JOINT_PARAM_BIAS: {
			bias = p_value;
		} break;
		case PS2DE::JOINT_PARAM_MAX_BIAS: {
			max_bias = p_value;
		} break;
		case PS2DE::JOINT_PARAM_MAX_FORCE: {
			max_force = p_value;
		} break;
		default: {
			ERR_FAIL_MSG(vformat("Unhandled joint parameter: '%d'. This should not happen. Please report this.", static_cast<int>(p_param)));
		} break;
	}

	if (jolt_ref != nullptr && (get_type() == PS2DE::JOINT_TYPE_PIN || get_type() == PS2DE::JOINT_TYPE_GROOVE)) {
		static_cast<JoltGodotConstraint2D *>(jolt_ref.GetPtr())->set_joint_params(bias, max_bias, max_force);
		_wake_up_bodies();
	}
}

void JoltJoint2D::set_collision_disabled(bool p_disabled) {
	// Only the setting: as GodotConstraint2D, the joint never touches its bodies' collision exceptions. The server changes
	// them in joint_disable_collisions_between_bodies.
	collision_disabled = p_disabled;
}

void JoltJoint2D::destroy() {
	if (jolt_ref == nullptr) {
		return;
	}

	JoltSpace2D *space = get_space();
	if (space != nullptr) {
		space->remove_joint(this);
	}

	jolt_ref = nullptr;
}

void JoltJoint2D::body_freed(JoltBody2D *p_body) {
	// Leaving its space already made the body drop the constraint; this is a no-op then.
	destroy();

	JoltBody2D *other_body = p_body == body_a ? body_b : body_a;
	if (other_body != nullptr && other_body != p_body) {
		other_body->remove_joint(this);
	}

	body_a = nullptr;
	body_b = nullptr;
}
