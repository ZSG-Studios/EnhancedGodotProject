/**************************************************************************/
/*  jolt_pin_constraint_2d.cpp                                            */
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

#include "jolt_pin_constraint_2d.h"

#include "../misc/jolt_2d_units.h"
#include "../misc/jolt_math_2d.h"

#include "core/math/math_funcs.h"

#include <Jolt/Physics/Body/Body.h>
#include <Jolt/Physics/StateRecorder.h>

#ifdef JPH_DEBUG_RENDERER
#include <Jolt/Renderer/DebugRenderer.h>
#endif

// The solver below is GodotPinJoint2D's setup, pre_solve and solve (godot_joints_2d.cpp at upstream 1cf49f46f), in
// Godot's units, with its motor and limit solved as Chipmunk's, without upstream's four bugs (see the
// header). Setup runs in SetupVelocityConstraint, pre_solve in WarmStartVelocityConstraint and solve in each velocity
// step.

namespace {

// godot_joints_2d.cpp's custom_cross.
Vector2 custom_cross(const Vector2 &p_vec, real_t p_other) {
	return Vector2(p_other * p_vec.y, -p_other * p_vec.x);
}

} // namespace

JPH::TwoBodyConstraint *JoltPinConstraintSettings2D::Create(JPH::Body &p_body1, JPH::Body &p_body2) const {
	return new JoltPinConstraint2D(p_body1, p_body2, *this);
}

JoltPinConstraint2D::JoltPinConstraint2D(JPH::Body &p_body1, JPH::Body &p_body2, const JoltPinConstraintSettings2D &p_settings) :
		JoltGodotConstraint2D(p_body1, p_body2, p_settings, p_settings.space),
		local_position1(p_settings.point1),
		local_position2(p_settings.point2),
		softness(p_settings.softness),
		initial_angle(p_settings.initial_angle),
		limits_enabled(p_settings.limits_enabled),
		limit_lower(p_settings.limit_lower),
		limit_upper(p_settings.limit_upper),
		motor_enabled(p_settings.motor_enabled),
		motor_target_velocity(p_settings.motor_target_velocity) {
	set_joint_params(p_settings.bias, p_settings.max_bias, p_settings.max_force);
}

void JoltPinConstraint2D::set_limits(bool p_enabled, real_t p_lower, real_t p_upper) {
	limits_enabled = p_enabled;
	limit_lower = p_lower;
	limit_upper = p_upper;
}

void JoltPinConstraint2D::set_motor(bool p_enabled, real_t p_target_velocity) {
	motor_enabled = p_enabled;
	motor_target_velocity = p_target_velocity;
}

real_t JoltPinConstraint2D::get_line_angle() const {
	const JPH::Vec3 line = JPH::Vec3(mBody2->GetPosition() - mBody1->GetPosition());
	const Vector2 diff_vector(static_cast<real_t>(line.GetX()), static_cast<real_t>(line.GetY()));
	return JoltMath2D::angle(JoltMath2D::rotated(diff_vector, -initial_angle));
}

void JoltPinConstraint2D::NotifyShapeChanged(const JPH::BodyID &p_body_id, JPH::Vec3Arg p_delta_com) {
	if (mBody1->GetID() == p_body_id) {
		local_position1 -= p_delta_com;
	} else if (mBody2->GetID() == p_body_id) {
		local_position2 -= p_delta_com;
	}
}

void JoltPinConstraint2D::SetupVelocityConstraint(float p_delta_time) {
	const JoltGodotSolverBody2D A(*mBody1);
	const JoltGodotSolverBody2D B(*mBody2);
	const bool has_b = _has_body2();

	active = A.dynamic || B.dynamic;
	if (!active) {
		return;
	}

	const real_t p_step = static_cast<real_t>(p_delta_time);
	step = p_step;

	const Vector2 gA = A.point_to_world(local_position1);
	const Vector2 gB = B.point_to_world(local_position2);
	r1 = gA - A.center_of_mass;
	r2 = gB - B.center_of_mass;

	Transform2D K1;
	K1[0].x = A.inv_mass + B.inv_mass;
	K1[1].x = 0.0f;
	K1[0].y = 0.0f;
	K1[1].y = A.inv_mass + B.inv_mass;

	Transform2D K2;
	K2[0].x = A.inv_inertia * r1.y * r1.y;
	K2[1].x = -A.inv_inertia * r1.x * r1.y;
	K2[0].y = -A.inv_inertia * r1.x * r1.y;
	K2[1].y = A.inv_inertia * r1.x * r1.x;

	Transform2D K;
	K[0] = K1[0] + K2[0];
	K[1] = K1[1] + K2[1];

	if (has_b) {
		Transform2D K3;
		K3[0].x = B.inv_inertia * r2.y * r2.y;
		K3[1].x = -B.inv_inertia * r2.x * r2.y;
		K3[0].y = -B.inv_inertia * r2.x * r2.y;
		K3[1].y = B.inv_inertia * r2.x * r2.x;

		K[0] += K3[0];
		K[1] += K3[1];
	}

	K[0].x += softness;
	K[1].y += softness;

	M = K.affine_inverse();

	const Vector2 delta = gB - gA;

	point_bias = delta * -_get_bias_coefficient() * (real_t(1.0) / p_step);

	// Compute max impulse.
	jn_max = _get_max_force() * p_step;
}

void JoltPinConstraint2D::ResetWarmStart() {
	P = Vector2();
	motor_j_acc = real_t(0.0);
	limit_j_acc = real_t(0.0);
}

void JoltPinConstraint2D::WarmStartVelocityConstraint(float p_warm_start_impulse_ratio) {
	if (!active) {
		return;
	}

	const JoltGodotSolverBody2D A(*mBody1);
	const JoltGodotSolverBody2D B(*mBody2);
	const bool has_b = _has_body2();

	// Apply accumulated impulse. Godot applies the point's whole impulse of the last step, whatever its step length.
	if (A.dynamic) {
		A.apply_impulse(-P, r1);
	}
	if (has_b && B.dynamic) {
		B.apply_impulse(P, r2);
	}

	real_t i_sum_local = A.inv_inertia;
	if (has_b) {
		i_sum_local += B.inv_inertia;
	}
	// Upstream divides by zero here when neither body can rotate, and its solve can then write NaN into their angular
	// velocities. Neither body can turn, so no angular impulse is solved instead (an intentional EGP change).
	i_sum = i_sum_local != real_t(0.0) ? real_t(1.0) / i_sum_local : real_t(0.0);

	// Chipmunk's rotary limit (cpRotaryLimitJoint preStep): a bias only past a limit, and no impulse kept from the
	// last step when inside them. Upstream's bias is (-1 - pow(error_bias, dt)) where Chipmunk's is 1 - pow(...).
	bias_velocity = real_t(0.0);
	if (limits_enabled && has_b) {
		const real_t dist = get_line_angle();
		real_t pdist = 0.0f;
		if (dist > limit_upper) {
			pdist = dist - limit_upper;
		} else if (dist < limit_lower) {
			pdist = dist - limit_lower;
		}
		const real_t error_bias = static_cast<real_t>(JoltMath2D::pow(1.0 - 0.15, 60.0));
		// Calculate bias velocity.
		const real_t bias_coefficient = real_t(1.0) - static_cast<real_t>(JoltMath2D::pow(static_cast<double>(error_bias), static_cast<double>(step)));
		bias_velocity = CLAMP(bias_coefficient * pdist / step, -_get_max_bias(), _get_max_bias());
	}
	if (bias_velocity == real_t(0.0)) {
		limit_j_acc = real_t(0.0);
	}
	if (!motor_enabled || !has_b) {
		motor_j_acc = real_t(0.0);
	}

	// Chipmunk's applyCachedImpulse for both, scaled to the step length as Chipmunk's dt_coef. The torque impulse is
	// scaled by the inverse inertia once, in apply_torque_impulse (upstream scales it twice).
	const real_t ratio = static_cast<real_t>(p_warm_start_impulse_ratio);
	motor_j_acc *= ratio;
	limit_j_acc *= ratio;
	const real_t cached = motor_j_acc + limit_j_acc;
	if (cached != real_t(0.0)) {
		A.apply_torque_impulse(-cached);
		B.apply_torque_impulse(cached);
	}
}

bool JoltPinConstraint2D::SolveVelocityConstraint(float) {
	if (!active) {
		return false;
	}

	const JoltGodotSolverBody2D A(*mBody1);
	const JoltGodotSolverBody2D B(*mBody2);
	const bool has_b = _has_body2();

	bool applied = false;

	if (has_b && i_sum != real_t(0.0)) {
		// Each impulse is capped per step: max force times dt (upstream keeps one impulse over the joint's life).
		const real_t j_max = jn_max;

		// Chipmunk's simple motor (cpSimpleMotor applyImpulse), driving B's angular velocity minus A's to the target.
		if (motor_enabled) {
			const real_t wr = B.get_angular_velocity() - A.get_angular_velocity() - motor_target_velocity;
			real_t j = -wr * i_sum;
			const real_t j_old = motor_j_acc;
			motor_j_acc = CLAMP(j_old + j, -j_max, j_max);
			j = motor_j_acc - j_old;
			A.apply_torque_impulse(-j);
			B.apply_torque_impulse(j);
			applied |= j != real_t(0.0);
		}

		// Chipmunk's rotary limit (cpRotaryLimitJoint applyImpulse): nothing inside the limits, where upstream holds the
		// relative rotation, and past one an impulse that only pushes back.
		if (bias_velocity != real_t(0.0)) {
			const real_t wr = B.get_angular_velocity() - A.get_angular_velocity();
			real_t j = -(bias_velocity + wr) * i_sum;
			const real_t j_old = limit_j_acc;
			if (bias_velocity < real_t(0.0)) {
				limit_j_acc = CLAMP(j_old + j, real_t(0.0), j_max);
			} else {
				limit_j_acc = CLAMP(j_old + j, -j_max, real_t(0.0));
			}
			j = limit_j_acc - j_old;
			A.apply_torque_impulse(-j);
			B.apply_torque_impulse(j);
			applied |= j != real_t(0.0);
		}
	}

	// GodotPinJoint2D's point, after the angular impulses as in its solve.
	const Vector2 vA = A.get_linear_velocity() - custom_cross(r1, A.get_angular_velocity());

	Vector2 rel_vel;
	if (has_b) {
		rel_vel = B.get_linear_velocity() - custom_cross(r2, B.get_angular_velocity()) - vA;
	} else {
		rel_vel = -vA;
	}

	const Vector2 impulse = M.basis_xform(point_bias - rel_vel - Vector2(softness, softness) * P);

	if (A.dynamic) {
		A.apply_impulse(-impulse, r1);
	}
	if (has_b && B.dynamic) {
		B.apply_impulse(impulse, r2);
	}

	P += impulse;

	return applied || impulse != Vector2();
}

#ifdef JPH_DEBUG_RENDERER

void JoltPinConstraint2D::DrawConstraint(JPH::DebugRenderer *p_renderer) const {
	p_renderer->DrawMarker(mBody1->GetCenterOfMassTransform() * local_position1, JPH::Color::sRed, 0.1f);
	p_renderer->DrawMarker(mBody2->GetCenterOfMassTransform() * local_position2, JPH::Color::sGreen, 0.1f);
}

#endif

void JoltPinConstraint2D::SaveState(JPH::StateRecorder &p_stream) const {
	JoltGodotConstraint2D::SaveState(p_stream);

	p_stream.Write(P.x);
	p_stream.Write(P.y);
	p_stream.Write(motor_j_acc);
	p_stream.Write(limit_j_acc);
}

void JoltPinConstraint2D::RestoreState(JPH::StateRecorder &p_stream) {
	JoltGodotConstraint2D::RestoreState(p_stream);

	p_stream.Read(P.x);
	p_stream.Read(P.y);
	p_stream.Read(motor_j_acc);
	p_stream.Read(limit_j_acc);
}

JPH::Ref<JPH::ConstraintSettings> JoltPinConstraint2D::GetConstraintSettings() const {
	JoltPinConstraintSettings2D *settings = new JoltPinConstraintSettings2D;
	ToConstraintSettings(*settings);
	settings->point1 = local_position1;
	settings->point2 = local_position2;
	_to_joint_settings(settings->space, settings->bias, settings->max_bias, settings->max_force);
	settings->softness = softness;
	settings->initial_angle = initial_angle;
	settings->limits_enabled = limits_enabled;
	settings->limit_lower = limit_lower;
	settings->limit_upper = limit_upper;
	settings->motor_enabled = motor_enabled;
	settings->motor_target_velocity = motor_target_velocity;
	return settings;
}
