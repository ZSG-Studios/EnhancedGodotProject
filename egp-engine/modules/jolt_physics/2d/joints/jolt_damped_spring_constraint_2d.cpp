/**************************************************************************/
/*  jolt_damped_spring_constraint_2d.cpp                                  */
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

#include "jolt_damped_spring_constraint_2d.h"

#include "../misc/jolt_math_2d.h"

#include "core/math/math_funcs.h"

#include <Jolt/Physics/Body/Body.h>

#ifdef JPH_DEBUG_RENDERER
#include <Jolt/Renderer/DebugRenderer.h>
#endif

// The solver below is GodotDampedSpringJoint2D's setup, pre_solve and solve (godot_joints_2d.cpp at upstream
// 1cf49f46f), line for line, in Godot's units. Setup runs in SetupVelocityConstraint, pre_solve (the spring's impulse)
// in WarmStartVelocityConstraint and solve (the damping) in each velocity step. Offsets are from the centres of mass,
// which Godot subtracts where it uses them. Nothing is kept from step to step, so there is no state to save.

namespace {

// godot_joints_2d.cpp's k_scalar.
real_t k_scalar(const JoltGodotSolverBody2D &a, const JoltGodotSolverBody2D &b, bool p_has_b, const Vector2 &r1, const Vector2 &r2, const Vector2 &n) {
	real_t value = real_t(0.0);

	{
		value += a.inv_mass;
		real_t rcn = r1.cross(n);
		value += a.inv_inertia * rcn * rcn;
	}

	if (p_has_b) {
		value += b.inv_mass;
		real_t rcn = r2.cross(n);
		value += b.inv_inertia * rcn * rcn;
	}

	return value;
}

// godot_joints_2d.cpp's normal_relative_velocity.
real_t normal_relative_velocity(const JoltGodotSolverBody2D &a, const JoltGodotSolverBody2D &b, bool p_has_b, const Vector2 &r1, const Vector2 &r2, const Vector2 &n) {
	Vector2 sum = a.get_linear_velocity() - r1.orthogonal() * a.get_angular_velocity();
	if (p_has_b) {
		return ((b.get_linear_velocity() - r2.orthogonal() * b.get_angular_velocity()) - sum).dot(n);
	} else {
		return (-sum).dot(n);
	}
}

} // namespace

JPH::TwoBodyConstraint *JoltDampedSpringConstraintSettings2D::Create(JPH::Body &p_body1, JPH::Body &p_body2) const {
	return new JoltDampedSpringConstraint2D(p_body1, p_body2, *this);
}

JoltDampedSpringConstraint2D::JoltDampedSpringConstraint2D(JPH::Body &p_body1, JPH::Body &p_body2, const JoltDampedSpringConstraintSettings2D &p_settings) :
		JoltGodotConstraint2D(p_body1, p_body2, p_settings, nullptr),
		local_position1(p_settings.point1),
		local_position2(p_settings.point2),
		rest_length(p_settings.rest_length),
		stiffness(p_settings.stiffness),
		damping(p_settings.damping) {
}

void JoltDampedSpringConstraint2D::set_spring(real_t p_rest_length, real_t p_stiffness, real_t p_damping) {
	rest_length = p_rest_length;
	stiffness = p_stiffness;
	damping = p_damping;
}

void JoltDampedSpringConstraint2D::NotifyShapeChanged(const JPH::BodyID &p_body_id, JPH::Vec3Arg p_delta_com) {
	if (mBody1->GetID() == p_body_id) {
		local_position1 -= p_delta_com;
	} else if (mBody2->GetID() == p_body_id) {
		local_position2 -= p_delta_com;
	}
}

void JoltDampedSpringConstraint2D::SetupVelocityConstraint(float p_delta_time) {
	const JoltGodotSolverBody2D A(*mBody1);
	const JoltGodotSolverBody2D B(*mBody2);

	active = A.dynamic || B.dynamic;
	if (!active) {
		return;
	}

	const real_t p_step = static_cast<real_t>(p_delta_time);

	const Vector2 anchor_a = A.point_to_world(local_position1);
	const Vector2 anchor_b = B.point_to_world(local_position2);
	r1 = anchor_a - A.center_of_mass;
	r2 = anchor_b - B.center_of_mass;

	const Vector2 delta = anchor_b - anchor_a;
	const real_t dist = delta.length();

	if (dist != real_t(0.0)) {
		n = delta / dist;
	} else {
		n = Vector2();
	}

	const real_t k = k_scalar(A, B, _has_body2(), r1, r2, n);
	n_mass = 1.0f / k;

	target_vrn = 0.0f;
	v_coef = 1.0f - static_cast<real_t>(JoltMath2D::exp(static_cast<double>(-damping * (p_step)*k)));

	// Calculate spring force.
	const real_t f_spring = (rest_length - dist) * stiffness;
	j = n * f_spring * (p_step);
}

void JoltDampedSpringConstraint2D::WarmStartVelocityConstraint(float) {
	if (!active) {
		return;
	}

	const JoltGodotSolverBody2D A(*mBody1);
	const JoltGodotSolverBody2D B(*mBody2);

	// Apply spring force.
	if (A.dynamic) {
		A.apply_impulse(-j, r1);
	}
	if (B.dynamic) {
		B.apply_impulse(j, r2);
	}
}

bool JoltDampedSpringConstraint2D::SolveVelocityConstraint(float) {
	if (!active) {
		return false;
	}

	const JoltGodotSolverBody2D A(*mBody1);
	const JoltGodotSolverBody2D B(*mBody2);

	// compute relative velocity
	const real_t vrn = normal_relative_velocity(A, B, _has_body2(), r1, r2, n) - target_vrn;

	// compute velocity loss from drag
	const real_t v_damp = -vrn * v_coef;
	target_vrn = vrn + v_damp;
	const Vector2 j_new = n * v_damp * n_mass;

	if (A.dynamic) {
		A.apply_impulse(-j_new, r1);
	}
	if (B.dynamic) {
		B.apply_impulse(j_new, r2);
	}

	// Jolt ends a step's velocity iterations as soon as no constraint reports an impulse. An iteration after a damping
	// one applies none (see above), yet Godot goes on and damps again in the next, so an active spring keeps them going.
	return true;
}

#ifdef JPH_DEBUG_RENDERER

void JoltDampedSpringConstraint2D::DrawConstraint(JPH::DebugRenderer *p_renderer) const {
	p_renderer->DrawLine(mBody1->GetCenterOfMassTransform() * local_position1, mBody2->GetCenterOfMassTransform() * local_position2, JPH::Color::sGreen);
}

#endif

JPH::Ref<JPH::ConstraintSettings> JoltDampedSpringConstraint2D::GetConstraintSettings() const {
	JoltDampedSpringConstraintSettings2D *settings = new JoltDampedSpringConstraintSettings2D;
	ToConstraintSettings(*settings);
	settings->point1 = local_position1;
	settings->point2 = local_position2;
	settings->rest_length = rest_length;
	settings->stiffness = stiffness;
	settings->damping = damping;
	return settings;
}
