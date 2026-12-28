/**************************************************************************/
/*  jolt_object_2d.h                                                      */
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
#include "core/object/object_id.h"
#include "core/string/ustring.h"
#include "core/templates/rid.h"

#include <Jolt/Jolt.h>

#include <Jolt/Physics/Body/Body.h>
#include <Jolt/Physics/Collision/BroadPhase/BroadPhaseLayer.h>
#include <Jolt/Physics/Collision/ObjectLayer.h>
#include <Jolt/Physics/StateRecorder.h>

class JoltArea2D;
class JoltBody2D;
class JoltPhysicsServer2D;
class JoltShapedObject2D;
class JoltSpace2D;

// Base of every 2D physics object (bodies and areas). Owned by WP1. The Jolt body's user data points to this object.
class JoltObject2D {
public:
	enum ObjectType : char {
		OBJECT_TYPE_INVALID,
		OBJECT_TYPE_BODY,
		OBJECT_TYPE_AREA,
	};

protected:
	// The server that made this object (set by it at creation), which this object uses instead of the static singleton.
	JoltPhysicsServer2D *server = nullptr;

	RID rid;
	ObjectID instance_id;
	ObjectID canvas_instance_id;
	JoltSpace2D *space = nullptr;
	JPH::Body *jolt_body = nullptr;

	uint32_t collision_layer = 1;
	uint32_t collision_mask = 1;

	ObjectType object_type = OBJECT_TYPE_INVALID;

	bool pickable = false;

	virtual JPH::BroadPhaseLayer _get_broad_phase_layer() const = 0;
	virtual JPH::ObjectLayer _get_object_layer() const = 0;

	virtual void _add_to_space() = 0;
	virtual void _remove_from_space();

	void _reset_space();

	void _update_object_layer();

	// Call when anything that decides whether a pair collides changes (layer, mask, mode, exceptions, contact reporting).
	// Jolt replays a cached pair result while the bodies stay put, without asking the filters again.
	// p_wake false leaves sleeping bodies asleep, for changes after which Godot wakes nothing.
	void _pair_filter_changed(bool p_wake = true);

	virtual void _collision_layer_changed();
	virtual void _collision_mask_changed();
	// Called on every layer or mask set, after the value is stored (see set_collision_layer).
	virtual void _collision_filter_set() {}

	// Set while a rollback restore rebuilds this object's shape for its saved scale and skew. The restored Jolt state
	// already holds the snapshot's contacts and sleep, so _pair_filter_changed leaves them alone.
	bool restoring_shape = false;

	virtual void _space_changing() {}
	virtual void _space_changed() {}

public:
	explicit JoltObject2D(ObjectType p_object_type);
	virtual ~JoltObject2D() = 0;

	JoltPhysicsServer2D *get_server() const { return server; }
	void set_server(JoltPhysicsServer2D *p_server) { server = p_server; }

	ObjectType get_type() const { return object_type; }

	bool is_body() const { return object_type == OBJECT_TYPE_BODY; }
	bool is_area() const { return object_type == OBJECT_TYPE_AREA; }

	JoltShapedObject2D *as_shaped();
	const JoltShapedObject2D *as_shaped() const;

	JoltBody2D *as_body();
	const JoltBody2D *as_body() const;

	JoltArea2D *as_area();
	const JoltArea2D *as_area() const;

	RID get_rid() const { return rid; }
	void set_rid(const RID &p_rid) { rid = p_rid; }

	ObjectID get_instance_id() const { return instance_id; }
	void set_instance_id(ObjectID p_id) { instance_id = p_id; }

	ObjectID get_canvas_instance_id() const { return canvas_instance_id; }
	void set_canvas_instance_id(ObjectID p_id) { canvas_instance_id = p_id; }

	JPH::Body *get_jolt_body() const { return jolt_body; }
	JPH::BodyID get_jolt_id() const { return jolt_body->GetID(); }

	JoltSpace2D *get_space() const { return space; }
	void set_space(JoltSpace2D *p_space);
	bool in_space() const { return space != nullptr && jolt_body != nullptr; }

	uint32_t get_collision_layer() const { return collision_layer; }
	void set_collision_layer(uint32_t p_layer);

	uint32_t get_collision_mask() const { return collision_mask; }
	void set_collision_mask(uint32_t p_mask);

	// Velocity of the material point at a global position, in pixels per second.
	virtual Vector2 get_velocity_at_position(const Vector2 &p_position) const = 0;

	bool is_pickable() const { return pickable; }
	void set_pickable(bool p_enabled) { pickable = p_enabled; }

	// Godot's one-sided rule: this object's mask contains the other's layer (PLAN-B 6.2).
	bool can_collide_with(const JoltObject2D &p_other) const;
	bool can_interact_with(const JoltObject2D &p_other) const;

	virtual bool can_interact_with(const JoltBody2D &p_other) const = 0;
	virtual bool can_interact_with(const JoltArea2D &p_other) const = 0;

	virtual bool reports_contacts() const = 0;

	virtual void pre_step(float) {}

	// EGP rollback (PLAN-B 6.9, WP6): adapter state Jolt's SaveState does not hold. Called only between steps, never
	// while stepping or running callbacks. Refer to other objects by JPH::BodyID and SubShapeID only (never RID, ObjectID
	// or pointers: the bytes feed the cross-platform state hash), write in a fixed order, and fire nothing on restore.
	virtual void save_rollback_state(JPH::StateRecorder &) const {}
	virtual bool restore_rollback_state(JPH::StateRecorder &) { return true; }

	String to_string() const;
};
