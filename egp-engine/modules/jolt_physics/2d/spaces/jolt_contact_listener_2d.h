/**************************************************************************/
/*  jolt_contact_listener_2d.h                                            */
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
#include "core/templates/hash_map.h"
#include "core/templates/hash_set.h"
#include "core/templates/hashfuncs.h"
#include "core/templates/local_vector.h"
#include "core/templates/self_list.h"
#include "core/templates/vector.h"

#include <Jolt/Jolt.h>

#include <Jolt/Physics/Body/Body.h>
#include <Jolt/Physics/Body/BodyID.h>
#include <Jolt/Physics/Collision/ContactListener.h>
#include <Jolt/Physics/Collision/Shape/SubShapeID.h>
#include <Jolt/Physics/Collision/Shape/SubShapeIDPair.h>
#include <Jolt/Physics/StateRecorder.h>

class JoltShapedObject2D;
class JoltSpace2D;

// Contact listener of one 2D space: contact reporting to bodies, area overlap events, one-way collision, the one-sided
// layer-mask response and the debug contacts. Collision priority is not used here: Godot's 2D solver ignores it too,
// only the motion test reads it. Contract: WP1 owns this header. WP4 owns jolt_contact_listener_2d.cpp and adds the
// ContactListener overrides (OnContactValidate/Added/Persisted/Removed) behind it.
class JoltContactListener2D final : public JPH::ContactListener {
	struct ShapePairHasher {
		static uint32_t hash(const JPH::SubShapeIDPair &p_pair) {
			uint32_t hash = hash_murmur3_one_32(p_pair.GetBody1ID().GetIndexAndSequenceNumber());
			hash = hash_murmur3_one_32(p_pair.GetSubShapeID1().GetValue(), hash);
			hash = hash_murmur3_one_32(p_pair.GetBody2ID().GetIndexAndSequenceNumber(), hash);
			hash = hash_murmur3_one_32(p_pair.GetSubShapeID2().GetValue(), hash);
			return hash_fmix32(hash);
		}
	};

	// One reported contact point in Godot units, as seen from body 1 of its manifold.
	struct Contact {
		Vector2 point1;
		Vector2 point2;
		Vector2 velocity1;
		Vector2 velocity2;
		Vector2 impulse1;
	};

	struct Manifold {
		JPH::SubShapeIDPair shape_pair;
		LocalVector<Contact> contacts;
		Vector2 normal1;
		real_t depth = real_t(0.0);
	};

	// A one-way decision taken in OnContactValidate. The pair is keyed by `_make_key`.
	struct OneWayDecision {
		JPH::SubShapeIDPair shape_pair;
		JPH::BodyID uncached_body_id;
		bool accepted = false;
	};

	// Orders one-way decisions fully by (shape pair, uncached body, accepted), so they merge in a fixed order.
	struct OneWayDecisionComparator {
		bool operator()(const OneWayDecision &p_a, const OneWayDecision &p_b) const;
	};

	// Two drawn points of one penetrating contact, with the shape pair (as Jolt gave it) they belong to.
	struct DebugContact {
		JPH::SubShapeIDPair shape_pair;
		Vector2 point1;
		Vector2 point2;
	};

	// Orders debug contacts fully by (shape pair, point 1, point 2), so the drawn list, and which points the cap drops,
	// do not depend on the worker threads.
	struct DebugContactComparator {
		bool operator()(const DebugContact &p_a, const DebugContact &p_b) const;
	};

	// How Godot treats a pair of bodies (GodotBodyPair2D::setup): a body responds to the other only when it is rigid
	// (dynamic) and its mask holds the other's layer (collide_A and collide_B). When neither side responds, the pair
	// only reports contacts if one of the bodies reports contacts (report_contacts_only), and is ignored otherwise.
	enum class PairResponse {
		IGNORE,
		REPORT_ONLY,
		COLLIDE,
	};

	// What the callbacks collect on Jolt's worker threads, merged in post_step (PLAN-B R9, the 3D pattern).
	struct ThreadLocals {
		SelfList<ThreadLocals> instances_element;

		LocalVector<Manifold> manifolds;
		LocalVector<JPH::SubShapeIDPair> area_enters;
		LocalVector<JPH::SubShapeIDPair> area_exits;
		LocalVector<OneWayDecision> one_way_decisions;
		LocalVector<DebugContact> debug_contacts;
		int out_of_plane_count = 0;

		inline static SelfList<ThreadLocals>::List instances;
		inline static BinaryMutex instances_mutex;

		ThreadLocals() :
				instances_element(this) {
			MutexLock lock(instances_mutex);
			instances.add_last(&instances_element);
		}

		~ThreadLocals() {
			MutexLock lock(instances_mutex);
			instances.remove(&instances_element);
		}
	};

	// Shape pairs (area first) that overlap, as last dispatched to the areas.
	HashSet<JPH::SubShapeIDPair, ShapePairHasher> area_overlaps;

	// One-way shape pairs touching in the last step and whether they collide. Read-only while stepping and replaced in
	// post_step (PLAN-B 5.5, R9).
	HashMap<JPH::SubShapeIDPair, bool, ShapePairHasher> one_way_pairs;

	// Manifolds whose normal pointed mostly along Z since the space was created (PLAN-B R1).
	uint64_t out_of_plane_count = 0;

	// The last arrival handed out by take_area_arrival. Rollback state.
	uint64_t last_area_arrival = 0;

	JoltSpace2D *space = nullptr;

	// Debug contacts in pixels, filled while stepping when the editor or a game asks for them.
	LocalVector<Vector2> debug_contacts;
	int max_debug_contacts = 0;
	int debug_contact_count = 0;

	static ThreadLocals &_get_thread_locals() {
		thread_local ThreadLocals tl;
		return tl;
	}

	// The pair ordered by body id, the order Jolt uses for OnContactAdded and OnContactRemoved.
	static JPH::SubShapeIDPair _make_key(const JPH::BodyID &p_body_id1, const JPH::SubShapeID &p_sub_shape_id1, const JPH::BodyID &p_body_id2, const JPH::SubShapeID &p_sub_shape_id2);

	// The response of a pair of bodies, neither of them an area (see PairResponse).
	static PairResponse _get_pair_response(const JPH::Body &p_jolt_body1, const JPH::Body &p_jolt_body2);

	// Whether manifold A is kept over manifold B of the same shape pair: the deeper one, and on equal depth the first in
	// a full order of their contents, so the choice does not depend on the worker threads.
	static bool _is_preferred_manifold(const Manifold &p_a, const Manifold &p_b);

	virtual JPH::ValidateResult OnContactValidate(const JPH::Body &p_body1, const JPH::Body &p_body2, JPH::RVec3Arg p_base_offset, const JPH::CollideShapeResult &p_collision_result) override;
	virtual void OnContactAdded(const JPH::Body &p_body1, const JPH::Body &p_body2, const JPH::ContactManifold &p_manifold, JPH::ContactSettings &p_settings) override;
	virtual void OnContactPersisted(const JPH::Body &p_body1, const JPH::Body &p_body2, const JPH::ContactManifold &p_manifold, JPH::ContactSettings &p_settings) override;
	virtual void OnContactRemoved(const JPH::SubShapeIDPair &p_shape_pair) override;

	void _on_contact(const JPH::Body &p_body1, const JPH::Body &p_body2, const JPH::ContactManifold &p_manifold, JPH::ContactSettings &p_settings);

	bool _try_override_collision_response(const JPH::Body &p_jolt_body1, const JPH::Body &p_jolt_body2, PairResponse p_response, JPH::ContactSettings &p_settings);
	bool _try_apply_surface_velocities(const JPH::Body &p_jolt_body1, const JPH::Body &p_jolt_body2, JPH::ContactSettings &p_settings);
	bool _try_add_contacts(const JPH::Body &p_jolt_body1, const JPH::Body &p_jolt_body2, const JPH::ContactManifold &p_manifold, const JPH::ContactSettings &p_settings, bool p_report_only);
	bool _try_add_debug_contacts(const JPH::Body &p_jolt_body1, const JPH::Body &p_jolt_body2, const JPH::ContactManifold &p_manifold);
	bool _try_evaluate_area_overlap(const JPH::Body &p_jolt_body1, const JPH::Body &p_jolt_body2, const JPH::SubShapeID &p_shape_id1, const JPH::SubShapeID &p_shape_id2);
	void _try_remove_area_overlap(const JPH::SubShapeIDPair &p_shape_pair);

	bool _have_shapes_changed(const JoltShapedObject2D &p_object) const;
	void _evaluate_area_overlap(bool p_can_monitor, const JoltShapedObject2D &p_area, const JoltShapedObject2D &p_other, const JPH::SubShapeIDPair &p_shape_pair);

	void _flush_contacts();
	void _flush_area_events();
	void _flush_one_way_pairs();
	void _flush_debug_contacts_and_counters();

	void _dispatch_area_enter(const JPH::SubShapeIDPair &p_shape_pair);
	void _dispatch_area_exit(const JPH::SubShapeIDPair &p_shape_pair);

public:
	explicit JoltContactListener2D(JoltSpace2D *p_space) :
			space(p_space) {}

	JoltContactListener2D(const JoltContactListener2D &) = delete;
	JoltContactListener2D &operator=(const JoltContactListener2D &) = delete;

	JoltSpace2D *get_space() const { return space; }

	// Called by the space around Jolt's update.
	void pre_step();
	void post_step();

	Vector<Vector2> get_debug_contacts() const;
	int get_debug_contact_count() const { return debug_contact_count; }
	int get_max_debug_contacts() const { return max_debug_contacts; }
	void set_max_debug_contacts(int p_count);

	// Whether the one-way shape pair was accepted as colliding in the last step, so motion queries (WP5) treat one-way
	// shapes the same way the solver did (PLAN-B 5.5).
	bool is_one_way_pair_accepted(const JPH::BodyID &p_body_id1, const JPH::SubShapeID &p_sub_shape_id1, const JPH::BodyID &p_body_id2, const JPH::SubShapeID &p_sub_shape_id2) const;

	// The next arrival of an area in a body's area list, increasing within the space (JoltArea2D::get_body_arrival).
	// Called between steps and from post_step, on one thread.
	uint64_t take_area_arrival() { return ++last_area_arrival; }

	// Rollback (WP6): the area overlap set, the one-way decisions and the last area arrival, by Jolt ids only and in a
	// fixed order. Called between steps only (also between a step and flush_queries); restoring dispatches and queues
	// no area events.
	void save_rollback_state(JPH::StateRecorder &p_recorder) const;
	bool restore_rollback_state(JPH::StateRecorder &p_recorder);
};
