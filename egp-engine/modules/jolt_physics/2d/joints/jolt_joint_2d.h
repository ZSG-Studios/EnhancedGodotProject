/**************************************************************************/
/*  jolt_joint_2d.h                                                       */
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
#include "core/string/ustring.h"
#include "core/templates/rid.h"
#include "servers/physics_2d/physics_server_2d_enums.h"

#include <Jolt/Jolt.h>

#include <Jolt/Physics/Constraints/Constraint.h>

class JoltBody2D;
class JoltSpace2D;

// Base of the 2D joints. A freshly created joint RID holds this empty base (type JOINT_TYPE_MAX) until one of the
// joint_make_* calls replaces it. Contract: WP1 owns this header. WP3 owns the joint .cpp files.
// Anchors are global positions in pixels when given, and stored in each body's local frame.
class JoltJoint2D {
protected:
	JPH::Ref<JPH::Constraint> jolt_ref;

	JoltBody2D *body_a = nullptr;
	JoltBody2D *body_b = nullptr;

	RID rid;

	// PS2DE::JointParam values. Pin and groove apply bias, max_bias and max_force as Godot does (JoltGodotConstraint2D);
	// the damped spring ignores them, as Godot's does (PLAN-B 5.8).
	real_t bias = real_t(0.0);
	real_t max_bias = real_t(3.40282e38);
	real_t max_force = real_t(3.40282e38);

	bool collision_disabled = true;

	void _wake_up_bodies();

	String _bodies_to_string() const;

public:
	JoltJoint2D() = default;
	JoltJoint2D(const JoltJoint2D &p_old_joint, JoltBody2D *p_body_a, JoltBody2D *p_body_b);
	JoltJoint2D(const JoltJoint2D &) = delete;
	JoltJoint2D &operator=(const JoltJoint2D &) = delete;
	virtual ~JoltJoint2D();

	virtual PS2DE::JointType get_type() const { return PS2DE::JOINT_TYPE_MAX; }

	RID get_rid() const { return rid; }
	void set_rid(const RID &p_rid) { rid = p_rid; }

	JoltSpace2D *get_space() const;

	JPH::Constraint *get_jolt_ref() const { return jolt_ref; }

	JoltBody2D *get_body_a() const { return body_a; }
	JoltBody2D *get_body_b() const { return body_b; }

	real_t get_param(PS2DE::JointParam p_param) const;
	void set_param(PS2DE::JointParam p_param, real_t p_value);

	bool is_collision_disabled() const { return collision_disabled; }
	void set_collision_disabled(bool p_disabled);

	// Removes the Jolt constraint from its space; `rebuild` creates it again from the stored anchors.
	void destroy();

	// One of the joint's bodies is being freed (called from ~JoltBody2D, after the body left its space). The joint drops
	// its constraint, leaves the other body's joint list and forgets both bodies: it stays a valid, inactive joint until
	// its RID is made again or freed. rebuild() must do nothing while body_a is null.
	void body_freed(JoltBody2D *p_body);

	virtual void rebuild() {}

	// A body's shape changed (its centre of mass, scale or skew), including when a rollback restore rebuilds it: the
	// existing Jolt constraint takes body-local points recomputed from the stored anchors. Like Godot, whose joints read
	// the bodies each step, the joint keeps its constraint and solver state: it is not remade, so a restore keeps what
	// Jolt's RestoreState put back. It wakes nothing itself; outside a restore JoltBody2D::_shapes_committed wakes the
	// rigid partners, as Godot's wakeup_neighbours does. Does nothing without a constraint. Until a joint overrides
	// it, it is remade.
	virtual void refresh_anchors() { rebuild(); }
};
