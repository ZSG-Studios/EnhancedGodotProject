/**************************************************************************/
/*  jolt_groove_constraint_2d.h                                           */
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

// GrooveJoint2D with GodotGrooveJoint2D's solver (PLAN-B 5.7 and 12): body 2's anchor slides along the groove on body
// 1 and stops at its ends, held by a velocity bias limited by the joint's max bias, with the impulse limited by its max
// force; body 2 rotates freely. Body 2 is Body::sFixedToWorld when the joint has no body B (Godot needs one). A
// constraint of its own (EConstraintSubType::User2): Jolt's constraints have neither limit.
class JoltGrooveConstraintSettings2D final : public JPH::TwoBodyConstraintSettings {
public:
	// The groove's ends relative to body 1's centre of mass, and the anchor relative to body 2's (sFixedToWorld: a
	// world point), in metres.
	JPH::Vec3 groove1 = JPH::Vec3::sZero();
	JPH::Vec3 groove2 = JPH::Vec3::sZero();
	JPH::Vec3 anchor2 = JPH::Vec3::sZero();

	// The space whose default constraint bias applies when the joint's bias is zero, and the joint's parameters.
	const JoltSpace2D *space = nullptr;
	real_t bias = real_t(0.0);
	real_t max_bias = real_t(3.40282e38);
	real_t max_force = real_t(3.40282e38);

	virtual JPH::TwoBodyConstraint *Create(JPH::Body &p_body1, JPH::Body &p_body2) const override;
};

class JoltGrooveConstraint2D final : public JoltGodotConstraint2D {
	JPH::Vec3 local_groove1 = JPH::Vec3::sZero();
	JPH::Vec3 local_groove2 = JPH::Vec3::sZero();
	JPH::Vec3 local_anchor2 = JPH::Vec3::sZero();

	// GodotGrooveJoint2D's members, in its units (pixels). Set by the setup each step...
	bool active = false;
	Vector2 r1; // The anchor's point on the groove and the anchor, from each centre of mass.
	Vector2 r2;
	Vector2 xf_normal;
	real_t clamp = real_t(0.0);
	Vector2 k1;
	Vector2 k2;
	real_t jn_max = real_t(0.0);
	Vector2 gbias;
	// ...and kept from step to step: the impulse.
	Vector2 jn_acc;

public:
	JoltGrooveConstraint2D(JPH::Body &p_body1, JPH::Body &p_body2, const JoltGrooveConstraintSettings2D &p_settings);

	// The groove's ends and the anchor relative to each centre of mass, for a body whose shape changed
	// (JoltGrooveJoint2D::refresh_anchors).
	void set_local_points(JPH::Vec3Arg p_groove1, JPH::Vec3Arg p_groove2, JPH::Vec3Arg p_anchor2) {
		local_groove1 = p_groove1;
		local_groove2 = p_groove2;
		local_anchor2 = p_anchor2;
	}

	virtual JPH::EConstraintSubType GetSubType() const override { return JPH::EConstraintSubType::User2; }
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
	virtual JPH::Mat44 GetConstraintToBody1Matrix() const override { return JPH::Mat44::sTranslation(local_groove1); }
	virtual JPH::Mat44 GetConstraintToBody2Matrix() const override { return JPH::Mat44::sTranslation(local_anchor2); }
};
