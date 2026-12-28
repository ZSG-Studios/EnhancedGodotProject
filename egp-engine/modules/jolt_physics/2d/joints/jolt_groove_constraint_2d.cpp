/**************************************************************************/
/*  jolt_groove_constraint_2d.cpp                                         */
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

//based on chipmunk joint constraints

/* Copyright (c) 2007 Scott Lembcke
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to deal
 * in the Software without restriction, including without limitation the rights
 * to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 * copies of the Software, and to permit persons to whom the Software is
 * furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in
 * all copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 * SOFTWARE.
 */

#include "jolt_groove_constraint_2d.h"

#include <Jolt/Physics/Body/Body.h>
#include <Jolt/Physics/StateRecorder.h>

#ifdef JPH_DEBUG_RENDERER
#include <Jolt/Renderer/DebugRenderer.h>
#endif

// The solver below is GodotGrooveJoint2D's setup, pre_solve and solve (godot_joints_2d.cpp at the pinned upstream
// commit), line for line, in Godot's units. Setup runs in SetupVelocityConstraint, pre_solve in
// WarmStartVelocityConstraint and solve in each velocity step. Offsets are from the centres of mass, which Godot
// subtracts where it uses them.

namespace {

// godot_joints_2d.cpp's k_tensor: the inverse of the 2x2 effective mass at the two offsets.
void k_tensor(const JoltGodotSolverBody2D &a, const JoltGodotSolverBody2D &b, const Vector2 &r1, const Vector2 &r2, Vector2 *k1, Vector2 *k2) {
	real_t k11, k12, k21, k22;
	real_t m_sum = a.inv_mass + b.inv_mass;

	// start with I*m_sum
	k11 = m_sum;
	k12 = 0.0f;
	k21 = 0.0f;
	k22 = m_sum;

	// add the influence from r1
	real_t a_i_inv = a.inv_inertia;
	real_t r1xsq = r1.x * r1.x * a_i_inv;
	real_t r1ysq = r1.y * r1.y * a_i_inv;
	real_t r1nxy = -r1.x * r1.y * a_i_inv;
	k11 += r1ysq;
	k12 += r1nxy;
	k21 += r1nxy;
	k22 += r1xsq;

	// add the influence from r2
	real_t b_i_inv = b.inv_inertia;
	real_t r2xsq = r2.x * r2.x * b_i_inv;
	real_t r2ysq = r2.y * r2.y * b_i_inv;
	real_t r2nxy = -r2.x * r2.y * b_i_inv;
	k11 += r2ysq;
	k12 += r2nxy;
	k21 += r2nxy;
	k22 += r2xsq;

	// invert
	real_t determinant = k11 * k22 - k12 * k21;
	ERR_FAIL_COND(determinant == 0.0f);

	real_t det_inv = 1.0f / determinant;
	*k1 = Vector2(k22 * det_inv, -k12 * det_inv);
	*k2 = Vector2(-k21 * det_inv, k11 * det_inv);
}

Vector2 mult_k(const Vector2 &vr, const Vector2 &k1, const Vector2 &k2) {
	return Vector2(vr.dot(k1), vr.dot(k2));
}

// godot_joints_2d.cpp's relative_velocity.
Vector2 relative_velocity(const JoltGodotSolverBody2D &a, const JoltGodotSolverBody2D &b, bool p_has_b, const Vector2 &r1, const Vector2 &r2) {
	Vector2 sum = a.get_linear_velocity() - r1.orthogonal() * a.get_angular_velocity();
	if (p_has_b) {
		return (b.get_linear_velocity() - r2.orthogonal() * b.get_angular_velocity()) - sum;
	} else {
		return -sum;
	}
}

} // namespace

JPH::TwoBodyConstraint *JoltGrooveConstraintSettings2D::Create(JPH::Body &p_body1, JPH::Body &p_body2) const {
	return new JoltGrooveConstraint2D(p_body1, p_body2, *this);
}

JoltGrooveConstraint2D::JoltGrooveConstraint2D(JPH::Body &p_body1, JPH::Body &p_body2, const JoltGrooveConstraintSettings2D &p_settings) :
		JoltGodotConstraint2D(p_body1, p_body2, p_settings, p_settings.space),
		local_groove1(p_settings.groove1),
		local_groove2(p_settings.groove2),
		local_anchor2(p_settings.anchor2) {
	set_joint_params(p_settings.bias, p_settings.max_bias, p_settings.max_force);
}

void JoltGrooveConstraint2D::NotifyShapeChanged(const JPH::BodyID &p_body_id, JPH::Vec3Arg p_delta_com) {
	if (mBody1->GetID() == p_body_id) {
		local_groove1 -= p_delta_com;
		local_groove2 -= p_delta_com;
	} else if (mBody2->GetID() == p_body_id) {
		local_anchor2 -= p_delta_com;
	}
}

void JoltGrooveConstraint2D::SetupVelocityConstraint(float p_delta_time) {
	const JoltGodotSolverBody2D A(*mBody1);
	const JoltGodotSolverBody2D B(*mBody2);

	active = A.dynamic || B.dynamic;
	if (!active) {
		return;
	}

	const real_t p_step = static_cast<real_t>(p_delta_time);

	// calculate endpoints in worldspace
	const Vector2 ta = A.point_to_world(local_groove1);
	const Vector2 tb = A.point_to_world(local_groove2);

	// calculate axis
	const Vector2 n = -(tb - ta).orthogonal().normalized();
	const real_t d = ta.dot(n);

	xf_normal = n;
	const Vector2 anchor_b = B.point_to_world(local_anchor2);
	r2 = anchor_b - B.center_of_mass;

	// calculate tangential distance along the axis of rB
	const real_t td = anchor_b.cross(n);
	// calculate clamping factor and rB
	Vector2 groove_point;
	if (td <= ta.cross(n)) {
		clamp = 1.0f;
		groove_point = ta;
	} else if (td >= tb.cross(n)) {
		clamp = -1.0f;
		groove_point = tb;
	} else {
		clamp = 0.0f;
		groove_point = (-n.orthogonal() * -td) + n * d;
	}
	r1 = groove_point - A.center_of_mass;

	// Calculate mass tensor
	k_tensor(A, B, r1, r2, &k1, &k2);

	// compute max impulse
	jn_max = _get_max_force() * p_step;

	// calculate bias velocity
	const Vector2 delta = anchor_b - groove_point;

	gbias = (delta * -_get_bias_coefficient() * (real_t(1.0) / p_step)).limit_length(_get_max_bias());
}

void JoltGrooveConstraint2D::ResetWarmStart() {
	jn_acc = Vector2();
}

void JoltGrooveConstraint2D::WarmStartVelocityConstraint(float) {
	// Godot applies the whole impulse of the last step, whatever its step length; so does this, ignoring Jolt's ratio.
	if (!active) {
		return;
	}

	const JoltGodotSolverBody2D A(*mBody1);
	const JoltGodotSolverBody2D B(*mBody2);

	// Apply accumulated impulse.
	if (A.dynamic) {
		A.apply_impulse(-jn_acc, r1);
	}
	if (B.dynamic) {
		B.apply_impulse(jn_acc, r2);
	}
}

bool JoltGrooveConstraint2D::SolveVelocityConstraint(float) {
	if (!active) {
		return false;
	}

	const JoltGodotSolverBody2D A(*mBody1);
	const JoltGodotSolverBody2D B(*mBody2);

	// compute impulse
	const Vector2 vr = relative_velocity(A, B, _has_body2(), r1, r2);

	Vector2 j = mult_k(gbias - vr, k1, k2);
	const Vector2 jOld = jn_acc;
	j += jOld;

	jn_acc = (((clamp * j.cross(xf_normal)) > 0) ? j : j.project(xf_normal)).limit_length(jn_max);

	j = jn_acc - jOld;

	if (A.dynamic) {
		A.apply_impulse(-j, r1);
	}
	if (B.dynamic) {
		B.apply_impulse(j, r2);
	}

	return j != Vector2();
}

#ifdef JPH_DEBUG_RENDERER

void JoltGrooveConstraint2D::DrawConstraint(JPH::DebugRenderer *p_renderer) const {
	const JPH::RMat44 transform1 = mBody1->GetCenterOfMassTransform();
	p_renderer->DrawLine(transform1 * local_groove1, transform1 * local_groove2, JPH::Color::sRed);
	p_renderer->DrawMarker(mBody2->GetCenterOfMassTransform() * local_anchor2, JPH::Color::sGreen, 0.1f);
}

#endif

void JoltGrooveConstraint2D::SaveState(JPH::StateRecorder &p_stream) const {
	JoltGodotConstraint2D::SaveState(p_stream);

	p_stream.Write(jn_acc.x);
	p_stream.Write(jn_acc.y);
}

void JoltGrooveConstraint2D::RestoreState(JPH::StateRecorder &p_stream) {
	JoltGodotConstraint2D::RestoreState(p_stream);

	p_stream.Read(jn_acc.x);
	p_stream.Read(jn_acc.y);
}

JPH::Ref<JPH::ConstraintSettings> JoltGrooveConstraint2D::GetConstraintSettings() const {
	JoltGrooveConstraintSettings2D *settings = new JoltGrooveConstraintSettings2D;
	ToConstraintSettings(*settings);
	settings->groove1 = local_groove1;
	settings->groove2 = local_groove2;
	settings->anchor2 = local_anchor2;
	_to_joint_settings(settings->space, settings->bias, settings->max_bias, settings->max_force);
	return settings;
}
