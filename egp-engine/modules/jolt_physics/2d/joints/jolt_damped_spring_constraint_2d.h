/**************************************************************************/
/*  jolt_damped_spring_constraint_2d.h                                    */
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

// DampedSpringJoint2D with GodotDampedSpringJoint2D's solver (PLAN-B 5.7 and 12), which is Chipmunk's damped spring:
// each step the spring's impulse stiffness (rest length - distance) dt along the line between the anchors, then in
// each iteration a damping impulse that removes 1 - exp(-damping dt k) of the relative speed along it, k being the
// inverse effective mass. The joint's bias, max bias and max force do nothing, as in Godot. Body 2 is
// Body::sFixedToWorld when the joint has no body B (Godot needs one). A constraint of its own
// (EConstraintSubType::User3): Jolt's spring is an implicit spring-damper, which gives other motion.
class JoltDampedSpringConstraintSettings2D final : public JPH::TwoBodyConstraintSettings {
public:
	// The anchors relative to each body's centre of mass, in metres (sFixedToWorld: a world point).
	JPH::Vec3 point1 = JPH::Vec3::sZero();
	JPH::Vec3 point2 = JPH::Vec3::sZero();

	// In Godot's units: pixels, and force per pixel and per pixel per second.
	real_t rest_length = real_t(0.0);
	real_t stiffness = real_t(20.0);
	real_t damping = real_t(1.5);

	virtual JPH::TwoBodyConstraint *Create(JPH::Body &p_body1, JPH::Body &p_body2) const override;
};

class JoltDampedSpringConstraint2D final : public JoltGodotConstraint2D {
	JPH::Vec3 local_position1 = JPH::Vec3::sZero();
	JPH::Vec3 local_position2 = JPH::Vec3::sZero();

	real_t rest_length = real_t(0.0);
	real_t stiffness = real_t(20.0);
	real_t damping = real_t(1.5);

	// GodotDampedSpringJoint2D's members, in its units (pixels), set by the setup each step.
	bool active = false;
	Vector2 r1; // The anchors from each centre of mass.
	Vector2 r2;
	Vector2 n;
	real_t n_mass = real_t(0.0);
	real_t target_vrn = real_t(0.0);
	real_t v_coef = real_t(0.0);
	Vector2 j; // The spring's impulse this step.

public:
	JoltDampedSpringConstraint2D(JPH::Body &p_body1, JPH::Body &p_body2, const JoltDampedSpringConstraintSettings2D &p_settings);

	void set_spring(real_t p_rest_length, real_t p_stiffness, real_t p_damping);
	// The anchors relative to each centre of mass, for a body whose shape changed (JoltDampedSpringJoint2D::refresh_anchors).
	void set_local_points(JPH::Vec3Arg p_point1, JPH::Vec3Arg p_point2) {
		local_position1 = p_point1;
		local_position2 = p_point2;
	}

	virtual JPH::EConstraintSubType GetSubType() const override { return JPH::EConstraintSubType::User3; }
	virtual void NotifyShapeChanged(const JPH::BodyID &p_body_id, JPH::Vec3Arg p_delta_com) override;
	virtual void SetupVelocityConstraint(float p_delta_time) override;
	virtual void ResetWarmStart() override {}
	virtual void WarmStartVelocityConstraint(float p_warm_start_impulse_ratio) override;
	virtual bool SolveVelocityConstraint(float p_delta_time) override;
#ifdef JPH_DEBUG_RENDERER
	virtual void DrawConstraint(JPH::DebugRenderer *p_renderer) const override;
#endif
	virtual JPH::Ref<JPH::ConstraintSettings> GetConstraintSettings() const override;
	virtual JPH::Mat44 GetConstraintToBody1Matrix() const override { return JPH::Mat44::sTranslation(local_position1); }
	virtual JPH::Mat44 GetConstraintToBody2Matrix() const override { return JPH::Mat44::sTranslation(local_position2); }
};
