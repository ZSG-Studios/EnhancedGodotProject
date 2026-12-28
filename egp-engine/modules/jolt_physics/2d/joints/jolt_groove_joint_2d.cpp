/**************************************************************************/
/*  jolt_groove_joint_2d.cpp                                              */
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

#include "jolt_groove_joint_2d.h"

#include "jolt_joint_helpers_2d.h"

#include "../objects/jolt_body_2d.h"
#include "../spaces/jolt_space_2d.h"

#include "jolt_groove_constraint_2d.h"

// GrooveJoint2D as JoltGrooveConstraint2D (PLAN-B 5.7 and 12), which runs GodotGrooveJoint2D's solver: body B's anchor
// slides along the groove on body A and stops at its ends, and B rotates freely. The joint's bias, max bias and max
// force act as in Godot.

JoltGrooveJoint2D::JoltGrooveJoint2D(const JoltJoint2D &p_old_joint, JoltBody2D *p_body_a, JoltBody2D *p_body_b, const Vector2 &p_groove1, const Vector2 &p_groove2, const Vector2 &p_anchor_b) :
		JoltJoint2D(p_old_joint, p_body_a, p_body_b) {
	const Transform2D inverse_a = body_a->get_transform_scaled().affine_inverse();
	local_groove_a1 = inverse_a.xform(p_groove1);
	local_groove_a2 = inverse_a.xform(p_groove2);
	local_anchor_b = body_b != nullptr ? body_b->get_transform_scaled().affine_inverse().xform(p_anchor_b) : p_anchor_b;

	rebuild();
}

void JoltGrooveJoint2D::rebuild() {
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

	JoltGrooveConstraintSettings2D constraint_settings;
	constraint_settings.groove1 = JPH::Vec3(JoltJointHelpers2D::point_to_jolt_com(body_a, jolt_body_a, local_groove_a1));
	constraint_settings.groove2 = JPH::Vec3(JoltJointHelpers2D::point_to_jolt_com(body_a, jolt_body_a, local_groove_a2));
	constraint_settings.anchor2 = JPH::Vec3(JoltJointHelpers2D::point_to_jolt_com(body_b, jolt_body_b, local_anchor_b));
	constraint_settings.space = space;
	constraint_settings.bias = bias;
	constraint_settings.max_bias = max_bias;
	constraint_settings.max_force = max_force;

	jolt_ref = JoltJointHelpers2D::create_constraint(constraint_settings, *jolt_body_a, jolt_body_b);

	space->add_joint(this);

	_wake_up_bodies();
}

void JoltGrooveJoint2D::refresh_anchors() {
	JoltGrooveConstraint2D *groove = static_cast<JoltGrooveConstraint2D *>(jolt_ref.GetPtr());
	JPH::Body *jolt_body_a = nullptr;
	JPH::Body *jolt_body_b = nullptr;
	if (groove == nullptr || !JoltJointHelpers2D::get_jolt_bodies(body_a, body_b, jolt_body_a, jolt_body_b)) {
		return;
	}

	groove->set_local_points(JPH::Vec3(JoltJointHelpers2D::point_to_jolt_com(body_a, jolt_body_a, local_groove_a1)), JPH::Vec3(JoltJointHelpers2D::point_to_jolt_com(body_a, jolt_body_a, local_groove_a2)), JPH::Vec3(JoltJointHelpers2D::point_to_jolt_com(body_b, jolt_body_b, local_anchor_b)));
}
