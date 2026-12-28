/**************************************************************************/
/*  jolt_pin_constraint_2d.h                                              */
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

#include "jolt_godot_constraint_2d.h"

#include "core/math/transform_2d.h"

// PinJoint2D with GodotPinJoint2D's solver (PLAN-B 5.7 and 12): the anchor held by a velocity bias with Godot's
// softness; a motor on B's angular velocity minus A's; and angular limits on the world angle of the line from body 1's
// origin to body 2's, measured from that angle at `joint_make_pin`. Motor and limits act only with a body B. They are
// solved as Chipmunk's simple motor and rotary limit, which GodotPinJoint2D took them from, without four upstream bugs
// (an intentional EGP change, see COMPAT_OVERLOADS.md): the rotation is free inside the limits; the limit's bias is
// Chipmunk's (1 - pow(error bias, dt)) / dt times the angle past it; the torque impulse is scaled by the inverse inertia
// once; and each impulse is warm-started and capped per step by the joint's max force times dt. Body 1 is A; body 2 is
// B, or Body::sFixedToWorld for a pin to the world. Jolt's HingeConstraint has none of this, so the pin is a
// constraint of its own (EConstraintSubType::User1).
class JoltPinConstraintSettings2D final : public JPH::TwoBodyConstraintSettings {
public:
	// The anchor relative to each body's centre of mass, in metres (sFixedToWorld: a world point).
	JPH::Vec3 point1 = JPH::Vec3::sZero();
	JPH::Vec3 point2 = JPH::Vec3::sZero();

	// The space whose default constraint bias applies when the joint's bias is zero, and the joint's parameters.
	const JoltSpace2D *space = nullptr;
	real_t bias = real_t(0.0);
	real_t max_bias = real_t(3.40282e38);
	real_t max_force = real_t(3.40282e38);

	real_t softness = real_t(0.0);

	// The world angle of the line from body 1's origin to body 2's at `joint_make_pin`, in radians.
	real_t initial_angle = real_t(0.0);

	bool limits_enabled = false;
	real_t limit_lower = real_t(0.0);
	real_t limit_upper = real_t(0.0);

	bool motor_enabled = false;
	real_t motor_target_velocity = real_t(0.0);

	virtual JPH::TwoBodyConstraint *Create(JPH::Body &p_body1, JPH::Body &p_body2) const override;
};

class JoltPinConstraint2D final : public JoltGodotConstraint2D {
	JPH::Vec3 local_position1 = JPH::Vec3::sZero();
	JPH::Vec3 local_position2 = JPH::Vec3::sZero();

	real_t softness = real_t(0.0);
	real_t initial_angle = real_t(0.0);
	bool limits_enabled = false;
	real_t limit_lower = real_t(0.0);
	real_t limit_upper = real_t(0.0);
	bool motor_enabled = false;
	real_t motor_target_velocity = real_t(0.0);

	// GodotPinJoint2D's members, in its units (pixels). Set by the setup each step (and the step length, which
	// Godot passes to pre_solve)...
	bool active = false;
	real_t step = real_t(0.0);
	Vector2 r1; // The anchor from each centre of mass.
	Vector2 r2;
	Transform2D M; // The inverse of the effective mass, softness included.
	Vector2 point_bias;
	real_t jn_max = real_t(0.0);
	real_t i_sum = real_t(0.0);
	real_t bias_velocity = real_t(0.0); // The limit's; zero when the angle is inside the limits.
	// ...and kept from step to step to warm-start the next: the point's impulse and the motor's and the limit's.
	Vector2 P;
	real_t motor_j_acc = real_t(0.0);
	real_t limit_j_acc = real_t(0.0);

public:
	JoltPinConstraint2D(JPH::Body &p_body1, JPH::Body &p_body2, const JoltPinConstraintSettings2D &p_settings);

	void set_limits(bool p_enabled, real_t p_lower, real_t p_upper);
	void set_motor(bool p_enabled, real_t p_target_velocity);
	void set_softness(real_t p_softness) { softness = p_softness; }
	// The anchors relative to each centre of mass, for a body whose shape changed (JoltPinJoint2D::refresh_anchors).
	void set_local_points(JPH::Vec3Arg p_point1, JPH::Vec3Arg p_point2) {
		local_position1 = p_point1;
		local_position2 = p_point2;
	}

	// The limited angle now, as GodotPinJoint2D measures it: (origin B - origin A).rotated(-initial_angle).angle().
	real_t get_line_angle() const;

	virtual JPH::EConstraintSubType GetSubType() const override { return JPH::EConstraintSubType::User1; }
	virtual void NotifyShapeChanged(const JPH::BodyID &p_body_id, JPH::Vec3Arg p_delta_com) override;
	virtual void SetupVelocityConstraint(float p_delta_time) override;
	virtual void ResetWarmStart() override;
	virtual void WarmStartVelocityConstraint(float p_warm_start_impulse_ratio) override;
	virtual bool SolveVelocityConstraint(float p_delta_time) override;
#ifdef JPH_DEBUG_RENDERER
	virtual void DrawConstraint(JPH::DebugRenderer *p_renderer) const override;
#endif
	virtual void SaveState(JPH::StateRecorder &p_stream) const override;
	virtual void RestoreState(JPH::StateRecorder &p_stream) override;
	virtual JPH::Ref<JPH::ConstraintSettings> GetConstraintSettings() const override;
	virtual JPH::Mat44 GetConstraintToBody1Matrix() const override { return JPH::Mat44::sTranslation(local_position1); }
	virtual JPH::Mat44 GetConstraintToBody2Matrix() const override { return JPH::Mat44::sTranslation(local_position2); }
};
