/**************************************************************************/
/*  jolt_godot_constraint_2d.h                                            */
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

#include <Jolt/Physics/Constraints/TwoBodyConstraint.h>

class JoltSpace2D;

// A Jolt body seen in Godot's 2D units (pixels, kg px^2), for the joints that run Godot's own solver math. Values are
// read from the Jolt body when made; velocities are read and changed on the body itself.
struct JoltGodotSolverBody2D {
	JPH::Body *body = nullptr;
	// GodotBody2D's `mode > BODY_MODE_KINEMATIC`. Only a dynamic body is moved by an impulse.
	bool dynamic = false;
	// GodotBody2D::get_inv_mass and get_inv_inertia: zero unless dynamic, and the inertia zero when it cannot rotate.
	real_t inv_mass = real_t(0.0);
	real_t inv_inertia = real_t(0.0);
	// World positions in pixels: the body origin (GodotBody2D's transform origin) and its centre of mass.
	Vector2 origin;
	Vector2 center_of_mass;

	explicit JoltGodotSolverBody2D(JPH::Body &p_body);

	// A point given relative to the body's centre of mass in Jolt (metres, body frame) as a world point in pixels.
	Vector2 point_to_world(JPH::Vec3Arg p_local_com_point) const;

	Vector2 get_linear_velocity() const;
	real_t get_angular_velocity() const;

	// GodotBody2D::apply_impulse with `p_offset` from the centre of mass, and apply_torque_impulse. They do nothing to a
	// body that is not dynamic, whose inverse mass and inertia Godot sets to zero.
	void apply_impulse(const Vector2 &p_impulse, const Vector2 &p_offset) const;
	void apply_torque_impulse(real_t p_torque) const;
};

// Base of the 2D joints that GodotJoint2D's bias, max bias and max force act on: the pin and the groove. Godot solves
// them in its own velocity solver: a velocity bias of `bias` / dt times the error (the space's default constraint bias
// when `bias` is zero), limited by `max_bias`, with the impulse limited by `max_force` dt. Jolt's constraints use one
// Baumgarte factor for all of them and have no force limit, so these run Godot's math in Jolt's velocity steps and
// do nothing in its position steps.
class JoltGodotConstraint2D : public JPH::TwoBodyConstraint {
	const JoltSpace2D *space = nullptr;

	real_t bias = real_t(0.0);
	real_t max_bias = real_t(3.40282e38);
	real_t max_force = real_t(3.40282e38);

protected:
	// GodotJoint2D::get_bias() == 0 ? space->get_constraint_bias() : get_bias().
	real_t _get_bias_coefficient() const;
	real_t _get_max_bias() const { return max_bias; }
	real_t _get_max_force() const { return max_force; }

	bool _has_body2() const { return mBody2 != &JPH::Body::sFixedToWorld; }

	// For GetConstraintSettings.
	void _to_joint_settings(const JoltSpace2D *&r_space, real_t &r_bias, real_t &r_max_bias, real_t &r_max_force) const;

public:
	JoltGodotConstraint2D(JPH::Body &p_body1, JPH::Body &p_body2, const JPH::TwoBodyConstraintSettings &p_settings, const JoltSpace2D *p_space);

	void set_joint_params(real_t p_bias, real_t p_max_bias, real_t p_max_force);

	// Godot has no position step: the bias velocity is all its error correction.
	virtual bool SolvePositionConstraint(float, float) override { return false; }
};
