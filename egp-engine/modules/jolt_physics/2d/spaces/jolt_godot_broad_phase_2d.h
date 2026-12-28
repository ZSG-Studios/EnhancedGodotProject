/**************************************************************************/
/*  jolt_godot_broad_phase_2d.h                                           */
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

#include "core/math/bvh.h"
#include "core/math/rect2.h"
#include "core/math/vector2.h"
#include "core/templates/local_vector.h"

namespace JPH {
class StateRecorder;
} // namespace JPH

class JoltShapedObject2D;

// Godot's 2D broad phase: GodotBroadPhase2DBVH (upstream 1cf49f46f) on the engine's own BVH_Manager, with the same
// template arguments, trees, masks and calls, so node bounds, 128-item leaves, the pairing margin and its hysteresis are
// Godot's. It decides what Godot exposes from its broad phase: which bodies share a sleep island (every pair links two
// bodies, whether their shapes touch or not) and the collision pair count (PLAN-B 7). Jolt's own broad phase still finds
// the contacts. Items are created, moved and removed where GodotCollisionObject2D does it, one per enabled shape, with
// the shape index as subindex.
//
// One intended difference (COMPAT_OVERLOADS.md): a layer or mask change rechecks the object's pairs at once. Godot only
// moved its items, so stale pairs stayed and new ones waited for a move.
class JoltGodotBroadPhase2D {
	// GodotBroadPhase2DBVH::UserPairTestFunction: GodotCollisionObject2D::interacts_with.
	template <typename T>
	class UserPairTestFunction {
	public:
		static bool user_pair_check(const T *p_a, const T *p_b);
	};

	template <typename T>
	class UserCullTestFunction {
	public:
		static bool user_cull_check(const T * /*p_a*/, const T * /*p_b*/) { return true; }
	};

	enum Tree {
		TREE_STATIC = 0,
		TREE_DYNAMIC = 1,
	};

	enum TreeFlag {
		TREE_FLAG_STATIC = 1 << TREE_STATIC,
		TREE_FLAG_DYNAMIC = 1 << TREE_DYNAMIC,
	};

	typedef BVH_Manager<JoltShapedObject2D, 2, true, 128, UserPairTestFunction<JoltShapedObject2D>, UserCullTestFunction<JoltShapedObject2D>, Rect2, Vector2> BVH;

	BVH bvh;

	// GodotSpace2D::collision_pairs.
	uint32_t pair_count = 0;

	// Each item's partners, kept by the pair callbacks (and rebuilt by a restore) so island lookups need no lock or copy
	// of the tree.
	struct Partner {
		uint32_t handle = 0;
		JoltShapedObject2D *object = nullptr;
	};
	LocalVector<LocalVector<Partner>> partners_by_handle;

	void _add_partner(uint32_t p_handle, uint32_t p_other, JoltShapedObject2D *p_other_object);
	void _remove_partner(uint32_t p_handle, uint32_t p_other);

	static void *_pair_callback(void *p_self, uint32_t p_a, JoltShapedObject2D *p_object_a, int p_subindex_a, uint32_t p_b, JoltShapedObject2D *p_object_b, int p_subindex_b);
	static void _unpair_callback(void *p_self, uint32_t p_a, JoltShapedObject2D *p_object_a, int p_subindex_a, uint32_t p_b, JoltShapedObject2D *p_object_b, int p_subindex_b, void *p_pair_data);

public:
	JoltGodotBroadPhase2D();
	JoltGodotBroadPhase2D(const JoltGodotBroadPhase2D &) = delete;
	JoltGodotBroadPhase2D &operator=(const JoltGodotBroadPhase2D &) = delete;

	// GodotBroadPhase2DBVH. Ids start at 1; 0 is no item.
	uint32_t create(JoltShapedObject2D *p_object, int p_subindex, const Rect2 &p_rect, bool p_static);
	void move(uint32_t p_id, const Rect2 &p_rect);
	void set_static(uint32_t p_id, bool p_static);
	void remove(uint32_t p_id);
	void update();

	// Drops the item's pairs its layers no longer allow and makes the ones they now allow (see the class comment).
	void recheck_pairs(uint32_t p_id);

	// The objects the item is paired with, once per pair.
	void append_paired_objects(uint32_t p_id, LocalVector<JoltShapedObject2D *> &r_objects) const;

	// Every pair, body and area pairs alike, as GodotSpace2D counts collision_pairs.
	uint32_t get_pair_count() const { return pair_count; }

	// The whole tree and pairing state, written field by field with objects named by BodyID, so equal states give equal
	// bytes. p_objects are every shaped object in the space, in BodyID order; their shapes' aabb_cache, disabled ones
	// included, is saved with it. restore_state changes nothing and returns false unless the record names exactly
	// p_objects with the shapes they have now.
	void save_state(JPH::StateRecorder &p_stream, const LocalVector<JoltShapedObject2D *> &p_objects) const;
	bool restore_state(JPH::StateRecorder &p_stream, const LocalVector<JoltShapedObject2D *> &p_objects);
};
