/**************************************************************************/
/*  jolt_space_2d.h                                                       */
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
#include "core/os/mutex.h"
#include "core/templates/local_vector.h"
#include "core/templates/rid.h"
#include "core/templates/self_list.h"
#include "core/templates/vector.h"
#include "servers/physics_2d/physics_server_2d_enums.h"

#include "jolt_godot_broad_phase_2d.h"

#include <Jolt/Jolt.h>

#include <Jolt/Core/JobSystem.h>
#include <Jolt/Core/TempAllocator.h>
#include <Jolt/Physics/Body/BodyInterface.h>
#include <Jolt/Physics/Collision/BroadPhase/BroadPhaseQuery.h>
#include <Jolt/Physics/Collision/NarrowPhaseQuery.h>
#include <Jolt/Physics/Constraints/Constraint.h>
#include <Jolt/Physics/PhysicsSystem.h>

class JoltArea2D;
class JoltBody2D;
class JoltBodyActivationListener2D;
class JoltContactListener2D;
class JoltJoint2D;
class JoltLayers;
class JoltObject2D;
class JoltPhysicsDirectSpaceState2D;
class JoltPhysicsServer2D;
class JoltShapedObject2D;

// One Godot 2D space: one JPH::PhysicsSystem (PLAN-B D8). Owned by WP1.
class JoltSpace2D {
	Mutex pending_objects_mutex;
	Mutex body_call_queries_mutex;

	SelfList<JoltBody2D>::List body_call_queries_list;
	SelfList<JoltArea2D>::List area_call_queries_list;
	SelfList<JoltShapedObject2D>::List shapes_changed_list;
	SelfList<JoltShapedObject2D>::List needs_optimization_list;
	// Objects whose cached Jolt pairs are dropped at the next step (JoltShapedObject2D::invalidate_contact_cache).
	SelfList<JoltShapedObject2D>::List contact_cache_invalid_list;
	bool restore_rebuilt_shape = false;

	// Bodies waiting to join Jolt, each list in the order the bodies joined the space; a body that falls asleep or wakes
	// moves to the end of the other list. flush_pending_objects() adds the sleeping list, then the awake one. The order is
	// not RID creation order, but the same calls give the same order every run (PLAN-B D9).
	LocalVector<JPH::BodyID> pending_objects_sleeping;
	LocalVector<JPH::BodyID> pending_objects_awake;

	RID rid;

	// The server that made this space. Its direct space state (queries) reaches the server through it; each object keeps
	// its own `server`. Neither uses the static singleton, which is the newest server when tests keep more than one alive.
	JoltPhysicsServer2D *server = nullptr;
	JPH::JobSystem *job_system = nullptr;
	JPH::TempAllocator *temp_allocator = nullptr;
	JoltLayers *layers = nullptr;
	JoltContactListener2D *contact_listener = nullptr;

	// Godot's broad phase, for sleep islands and the collision pair count (PLAN-B 7).
	JoltGodotBroadPhase2D godot_broad_phase;
	JoltBodyActivationListener2D *body_activation_listener = nullptr;
	JPH::PhysicsSystem *physics_system = nullptr;
	JoltPhysicsDirectSpaceState2D *direct_state = nullptr;
	JoltArea2D *default_area = nullptr;

	// Godot's space parameters in Godot's units, read from physics/2d/* when the space is made, as GodotSpace2D does
	// (PLAN-B 7). The Jolt settings derived from them are kept in step by set_param().
	real_t contact_recycle_radius = real_t(1.0);
	// Stored and read back only. GodotBodyPair2D keeps a separated contact up to this distance for reuse but never solves
	// it (it is active only with depth > 0); Jolt has no separated contacts to keep, as its speculative distance is 0.
	real_t contact_max_separation = real_t(1.5);
	real_t contact_bias = real_t(0.8);
	real_t constraint_default_bias = real_t(0.2);
	real_t linear_sleep_threshold = real_t(2.0);
	real_t angular_sleep_threshold = real_t(8.0 * Math::PI / 180.0);
	real_t time_to_sleep = real_t(0.5);

	float last_step = 0.0f;

	uint64_t plane_correction_count = 0;

	uint16_t default_area_changed_count = 0;

	bool active = false;
	bool stepping = false;

	void _pre_step(float p_step);
	void _post_step(float p_step);

	// Puts active bodies back on the z = 0 plane and removes rotation about X/Y (PLAN-B D5).
	void _enforce_plane();

	// Godot's sleep rule (GodotStep2D::_check_suspend): an island of bodies sleeps when every rigid body in it has been
	// still for time_to_sleep, and wakes when any one has not. Jolt's own sleeping is off (PLAN-B 7).
	void _update_sleep(float p_step);

	void _update_physics_settings(const JPH::PhysicsSettings &p_settings);

public:
	explicit JoltSpace2D(JoltPhysicsServer2D *p_server, JPH::JobSystem *p_job_system, JPH::TempAllocator *p_temp_allocator);
	JoltSpace2D(const JoltSpace2D &) = delete;
	JoltSpace2D &operator=(const JoltSpace2D &) = delete;
	~JoltSpace2D();

	JoltPhysicsServer2D *get_server() const { return server; }

	void step(float p_step);

	void call_queries();

	RID get_rid() const { return rid; }
	void set_rid(const RID &p_rid) { rid = p_rid; }

	bool is_active() const { return active; }
	void set_active(bool p_active) { active = p_active; }

	bool is_stepping() const { return stepping; }

	// A rollback restore rebuilt an object's shape after Jolt's state was restored, so that state must be applied again.
	void mark_restore_rebuilt_shape() { restore_rebuilt_shape = true; }
	bool take_restore_rebuilt_shape() {
		const bool rebuilt = restore_rebuilt_shape;
		restore_rebuilt_shape = false;
		return rebuilt;
	}

	// Values in Godot units (pixels, seconds, radians).
	real_t get_param(PS2DE::SpaceParameter p_param) const;
	void set_param(PS2DE::SpaceParameter p_param, real_t p_value);

	JPH::PhysicsSystem &get_physics_system() const { return *physics_system; }

	JPH::TempAllocator &get_temp_allocator() const { return *temp_allocator; }

	JPH::BodyInterface &get_body_iface();
	const JPH::BodyInterface &get_body_iface() const;
	const JPH::BodyLockInterface &get_lock_iface() const;

	const JPH::BroadPhaseQuery &get_broad_phase_query() const;
	const JPH::NarrowPhaseQuery &get_narrow_phase_query() const;

	JPH::ObjectLayer map_to_object_layer(JPH::BroadPhaseLayer p_broad_phase_layer, uint32_t p_collision_layer, uint32_t p_collision_mask);
	void map_from_object_layer(JPH::ObjectLayer p_object_layer, JPH::BroadPhaseLayer &r_broad_phase_layer, uint32_t &r_collision_layer, uint32_t &r_collision_mask) const;

	JPH::Body *try_get_jolt_body(const JPH::BodyID &p_body_id) const;
	JoltObject2D *try_get_object(const JPH::BodyID &p_body_id) const;
	JoltShapedObject2D *try_get_shaped(const JPH::BodyID &p_body_id) const;
	JoltBody2D *try_get_body(const JPH::BodyID &p_body_id) const;
	JoltArea2D *try_get_area(const JPH::BodyID &p_body_id) const;

	JoltPhysicsDirectSpaceState2D *get_direct_state();

	JoltContactListener2D *get_contact_listener() const { return contact_listener; }

	JoltArea2D *get_default_area() const { return default_area; }
	void set_default_area(JoltArea2D *p_area) { default_area = p_area; }

	void increment_default_area_changed_count() { default_area_changed_count++; }
	uint16_t get_default_area_changed_count() const { return default_area_changed_count; }

	float get_last_step() const { return last_step; }

	// Jolt's Baumgarte factor that corrects the same share of an error per step as a Godot bias does: Godot corrects
	// bias * error in one step, Jolt corrects baumgarte * error in each of its position steps.
	float get_baumgarte(real_t p_godot_bias) const;
	real_t get_constraint_default_bias() const { return constraint_default_bias; }

	JoltGodotBroadPhase2D &get_godot_broad_phase() { return godot_broad_phase; }
	const JoltGodotBroadPhase2D &get_godot_broad_phase() const { return godot_broad_phase; }

	// The Godot broad phase in the rollback record (JoltGodotBroadPhase2D::save_state): restore it after the objects.
	void save_godot_broad_phase_state(JPH::StateRecorder &p_stream) const;
	bool restore_godot_broad_phase_state(JPH::StateRecorder &p_stream);
	// The shapes' broad-phase rects alone, restored before the objects: a shape they rebuild weighs its parts by these
	// rects (JoltShapedObject2D::calculate_center_of_mass_local).
	void save_godot_shape_rects(JPH::StateRecorder &p_stream) const;
	bool restore_godot_shape_rects(JPH::StateRecorder &p_stream);

	// Number of drift corrections made by `_enforce_plane` since the space was created (tests read it).
	uint64_t get_plane_correction_count() const { return plane_correction_count; }

	JPH::Body *add_object(const JoltObject2D &p_object, const JPH::BodyCreationSettings &p_settings, bool p_sleeping = false);
	void remove_object(const JPH::BodyID &p_jolt_id);
	void flush_pending_objects();

	void set_is_object_sleeping(const JPH::BodyID &p_jolt_id, bool p_enable);
	// Whether a body added since the last step, and not yet in Jolt's system, joins it asleep.
	bool is_object_pending_sleeping(const JPH::BodyID &p_jolt_id);

	void enqueue_call_queries(SelfList<JoltBody2D> *p_body);
	void enqueue_call_queries(SelfList<JoltArea2D> *p_area);
	void dequeue_call_queries(SelfList<JoltBody2D> *p_body);
	void dequeue_call_queries(SelfList<JoltArea2D> *p_area);

	void enqueue_shapes_changed(SelfList<JoltShapedObject2D> *p_object);
	void dequeue_shapes_changed(SelfList<JoltShapedObject2D> *p_object);

	void enqueue_needs_optimization(SelfList<JoltShapedObject2D> *p_object);
	void dequeue_needs_optimization(SelfList<JoltShapedObject2D> *p_object);

	void enqueue_contact_cache_invalidation(SelfList<JoltShapedObject2D> *p_object);
	void dequeue_contact_cache_invalidation(SelfList<JoltShapedObject2D> *p_object);

	void add_joint(JPH::Constraint *p_jolt_ref);
	void add_joint(JoltJoint2D *p_joint);
	void remove_joint(JPH::Constraint *p_jolt_ref);
	void remove_joint(JoltJoint2D *p_joint);

	// Debug contacts and process counters, from the contact listener (WP4). Points in pixels.
	Vector<Vector2> get_debug_contacts() const;
	int get_debug_contact_count() const;
	void set_max_debug_contacts(int p_count);

	int get_active_body_count() const;
	int get_collision_pair_count() const;
};
