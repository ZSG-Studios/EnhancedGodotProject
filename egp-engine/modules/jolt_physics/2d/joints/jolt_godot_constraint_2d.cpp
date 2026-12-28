/**************************************************************************/
/*  jolt_godot_constraint_2d.cpp                                          */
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

#include "jolt_godot_constraint_2d.h"

#include "../misc/jolt_2d_units.h"
#include "../spaces/jolt_space_2d.h"

#include <Jolt/Physics/Body/Body.h>

JoltGodotSolverBody2D::JoltGodotSolverBody2D(JPH::Body &p_body) :
		body(&p_body),
		dynamic(p_body.IsDynamic()) {
	const float k = JoltUnits2D::pixels_per_meter();
	const JPH::Vec3 position = JPH::Vec3(p_body.GetPosition());
	const JPH::Vec3 center = JPH::Vec3(p_body.GetCenterOfMassPosition());
	origin = Vector2(static_cast<real_t>(position.GetX() * k), static_cast<real_t>(position.GetY() * k));
	center_of_mass = Vector2(static_cast<real_t>(center.GetX() * k), static_cast<real_t>(center.GetY() * k));

	if (dynamic) {
		const JPH::MotionProperties *motion = p_body.GetMotionProperties();
		inv_mass = static_cast<real_t>(motion->GetInverseMass());
		// About Z in kg^-1 m^-2; in kg^-1 px^-2 it is divided by k squared. Zero when the rotation is locked.
		const float inv_inertia_z = motion->MultiplyWorldSpaceInverseInertiaByVector(p_body.GetRotation(), JPH::Vec3::sAxisZ()).GetZ();
		inv_inertia = static_cast<real_t>(inv_inertia_z / (k * k));
	}
}

Vector2 JoltGodotSolverBody2D::point_to_world(JPH::Vec3Arg p_local_com_point) const {
	const float k = JoltUnits2D::pixels_per_meter();
	const JPH::Vec3 offset = body->GetRotation() * p_local_com_point;
	return center_of_mass + Vector2(static_cast<real_t>(offset.GetX() * k), static_cast<real_t>(offset.GetY() * k));
}

Vector2 JoltGodotSolverBody2D::get_linear_velocity() const {
	const float k = JoltUnits2D::pixels_per_meter();
	const JPH::Vec3 velocity = body->GetLinearVelocity();
	return Vector2(static_cast<real_t>(velocity.GetX() * k), static_cast<real_t>(velocity.GetY() * k));
}

real_t JoltGodotSolverBody2D::get_angular_velocity() const {
	return static_cast<real_t>(body->GetAngularVelocity().GetZ());
}

void JoltGodotSolverBody2D::apply_impulse(const Vector2 &p_impulse, const Vector2 &p_offset) const {
	// Only a dynamic body has velocities the solver may change; for the others Godot's inverse mass and inertia are zero,
	// so its impulse would change nothing.
	if (!dynamic) {
		return;
	}
	JPH::MotionProperties *motion = body->GetMotionProperties();

	// GodotBody2D: linear_velocity += impulse * inv_mass; angular_velocity += inv_inertia * offset.cross(impulse).
	const float k = JoltUnits2D::pixels_per_meter();
	const Vector2 velocity_change = p_impulse * inv_mass;
	motion->AddLinearVelocityStep(JPH::Vec3(static_cast<float>(velocity_change.x) / k, static_cast<float>(velocity_change.y) / k, 0.0f));
	motion->AddAngularVelocityStep(JPH::Vec3(0.0f, 0.0f, static_cast<float>(inv_inertia * p_offset.cross(p_impulse))));
}

void JoltGodotSolverBody2D::apply_torque_impulse(real_t p_torque) const {
	// Only a dynamic body has velocities the solver may change; for the others Godot's inverse mass and inertia are zero,
	// so its impulse would change nothing.
	if (!dynamic) {
		return;
	}
	JPH::MotionProperties *motion = body->GetMotionProperties();

	motion->AddAngularVelocityStep(JPH::Vec3(0.0f, 0.0f, static_cast<float>(inv_inertia * p_torque)));
}

JoltGodotConstraint2D::JoltGodotConstraint2D(JPH::Body &p_body1, JPH::Body &p_body2, const JPH::TwoBodyConstraintSettings &p_settings, const JoltSpace2D *p_space) :
		JPH::TwoBodyConstraint(p_body1, p_body2, p_settings),
		space(p_space) {
}

void JoltGodotConstraint2D::set_joint_params(real_t p_bias, real_t p_max_bias, real_t p_max_force) {
	bias = p_bias;
	max_bias = p_max_bias;
	max_force = p_max_force;
}

real_t JoltGodotConstraint2D::_get_bias_coefficient() const {
	if (bias != real_t(0.0) || space == nullptr) {
		return bias;
	}
	return space->get_constraint_default_bias();
}

void JoltGodotConstraint2D::_to_joint_settings(const JoltSpace2D *&r_space, real_t &r_bias, real_t &r_max_bias, real_t &r_max_force) const {
	r_space = space;
	r_bias = bias;
	r_max_bias = max_bias;
	r_max_force = max_force;
}
