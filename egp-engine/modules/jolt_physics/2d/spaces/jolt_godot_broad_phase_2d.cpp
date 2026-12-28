/**************************************************************************/
/*  jolt_godot_broad_phase_2d.cpp                                         */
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

#include "jolt_godot_broad_phase_2d.h"

#include "../objects/jolt_shaped_object_2d.h"

#include "core/templates/hash_map.h"

#include <Jolt/Jolt.h>

#include <Jolt/Physics/StateRecorder.h>

namespace {

// Counts above these are not a record of a real space; restore_state rejects them before allocating.
constexpr uint32_t MAX_RECORDED_COUNT = 1u << 24;

void write_rect(JPH::StateRecorder &p_stream, const Rect2 &p_rect) {
	p_stream.Write(p_rect.position.x);
	p_stream.Write(p_rect.position.y);
	p_stream.Write(p_rect.size.x);
	p_stream.Write(p_rect.size.y);
}

void read_rect(JPH::StateRecorder &p_stream, Rect2 &r_rect) {
	p_stream.Read(r_rect.position.x);
	p_stream.Read(r_rect.position.y);
	p_stream.Read(r_rect.size.x);
	p_stream.Read(r_rect.size.y);
}

void write_point(JPH::StateRecorder &p_stream, const Vector2 &p_point) {
	p_stream.Write(p_point.x);
	p_stream.Write(p_point.y);
}

void read_point(JPH::StateRecorder &p_stream, Vector2 &r_point) {
	p_stream.Read(r_point.x);
	p_stream.Read(r_point.y);
}

void write_ids(JPH::StateRecorder &p_stream, const LocalVector<uint32_t, uint32_t> &p_ids) {
	p_stream.Write(p_ids.size());
	for (const uint32_t id : p_ids) {
		p_stream.Write(id);
	}
}

bool read_ids(JPH::StateRecorder &p_stream, uint32_t p_limit, LocalVector<uint32_t, uint32_t> &r_ids) {
	uint32_t count = 0;
	p_stream.Read(count);
	if (count > p_limit) {
		return false;
	}
	r_ids.resize(count);
	for (uint32_t &id : r_ids) {
		p_stream.Read(id);
		if (id >= p_limit) {
			return false;
		}
	}
	return true;
}

// Which slots of a pool are in use: every slot not on its free list.
template <typename POOL>
LocalVector<bool> pool_slots_in_use(const POOL &p_pool) {
	LocalVector<bool> in_use;
	in_use.resize(p_pool.reserved_size());
	for (bool &slot : in_use) {
		slot = true;
	}
	for (const uint32_t id : p_pool.get_freelist()) {
		in_use[id] = false;
	}
	return in_use;
}

template <typename POOL>
LocalVector<bool> write_pool_layout(JPH::StateRecorder &p_stream, const POOL &p_pool) {
	p_stream.Write(p_pool.reserved_size());
	write_ids(p_stream, p_pool.get_freelist());
	return pool_slots_in_use(p_pool);
}

template <typename POOL>
bool read_pool_layout(JPH::StateRecorder &p_stream, POOL &r_pool, LocalVector<bool> &r_in_use) {
	uint32_t reserved = 0;
	p_stream.Read(reserved);
	if (reserved > MAX_RECORDED_COUNT) {
		return false;
	}

	LocalVector<uint32_t, uint32_t> freelist;
	if (!read_ids(p_stream, reserved, freelist)) {
		return false;
	}

	// A slot on the free list twice would make the pool's count wrong and hand the slot out twice: reject it before the
	// pool is touched. read_ids has checked that every id is below the reserved size.
	LocalVector<bool> in_use;
	in_use.resize(reserved);
	for (bool &slot : in_use) {
		slot = true;
	}
	for (const uint32_t id : freelist) {
		if (!in_use[id]) {
			return false;
		}
		in_use[id] = false;
	}

	if (!r_pool.restore_layout(reserved, freelist)) {
		return false;
	}
	r_in_use = std::move(in_use);
	return true;
}

bool same_slots(const LocalVector<bool> &p_a, const LocalVector<bool> &p_b) {
	if (p_a.size() != p_b.size()) {
		return false;
	}
	for (uint32_t i = 0; i < p_a.size(); i++) {
		if (p_a[i] != p_b[i]) {
			return false;
		}
	}
	return true;
}

uint32_t object_key(const JoltShapedObject2D *p_object) {
	return p_object->get_jolt_id().GetIndexAndSequenceNumber();
}

} // namespace

template <typename T>
bool JoltGodotBroadPhase2D::UserPairTestFunction<T>::user_pair_check(const T *p_a, const T *p_b) {
	// GodotCollisionObject2D::interacts_with; collision exceptions do not matter to the broad phase.
	return (p_a->get_collision_layer() & p_b->get_collision_mask()) != 0 || (p_b->get_collision_layer() & p_a->get_collision_mask()) != 0;
}

void *JoltGodotBroadPhase2D::_pair_callback(void *p_self, uint32_t p_a, JoltShapedObject2D *p_object_a, int /*p_subindex_a*/, uint32_t p_b, JoltShapedObject2D *p_object_b, int /*p_subindex_b*/) {
	// GodotSpace2D::_broadphase_pair counts every pair and returns its pair data, never null.
	JoltGodotBroadPhase2D *self = static_cast<JoltGodotBroadPhase2D *>(p_self);
	self->pair_count++;
	self->_add_partner(p_a, p_b, p_object_b);
	self->_add_partner(p_b, p_a, p_object_a);
	return self;
}

void JoltGodotBroadPhase2D::_unpair_callback(void *p_self, uint32_t p_a, JoltShapedObject2D * /*p_object_a*/, int /*p_subindex_a*/, uint32_t p_b, JoltShapedObject2D * /*p_object_b*/, int /*p_subindex_b*/, void *p_pair_data) {
	// GodotSpace2D::_broadphase_unpair.
	JoltGodotBroadPhase2D *self = static_cast<JoltGodotBroadPhase2D *>(p_self);
	self->_remove_partner(p_a, p_b);
	self->_remove_partner(p_b, p_a);

	if (p_pair_data == nullptr) {
		return;
	}

	self->pair_count--;
}

void JoltGodotBroadPhase2D::_add_partner(uint32_t p_handle, uint32_t p_other, JoltShapedObject2D *p_other_object) {
	if (p_handle >= partners_by_handle.size()) {
		partners_by_handle.resize(p_handle + 1);
	}
	partners_by_handle[p_handle].push_back({ p_other, p_other_object });
}

void JoltGodotBroadPhase2D::_remove_partner(uint32_t p_handle, uint32_t p_other) {
	ERR_FAIL_UNSIGNED_INDEX(p_handle, partners_by_handle.size());
	LocalVector<Partner> &partners = partners_by_handle[p_handle];
	for (uint32_t i = 0; i < partners.size(); i++) {
		if (partners[i].handle == p_other) {
			partners.remove_at_unordered(i);
			return;
		}
	}
}

JoltGodotBroadPhase2D::JoltGodotBroadPhase2D() {
	bvh.set_pair_callback(_pair_callback, this);
	bvh.set_unpair_callback(_unpair_callback, this);
}

uint32_t JoltGodotBroadPhase2D::create(JoltShapedObject2D *p_object, int p_subindex, const Rect2 &p_rect, bool p_static) {
	const uint32_t tree_id = p_static ? TREE_STATIC : TREE_DYNAMIC;
	const uint32_t tree_collision_mask = p_static ? TREE_FLAG_DYNAMIC : (TREE_FLAG_STATIC | TREE_FLAG_DYNAMIC);
	return bvh.create(p_object, true, tree_id, tree_collision_mask, p_rect, p_subindex) + 1;
}

void JoltGodotBroadPhase2D::move(uint32_t p_id, const Rect2 &p_rect) {
	ERR_FAIL_COND(p_id == 0);
	bvh.move(p_id - 1, p_rect);
}

void JoltGodotBroadPhase2D::set_static(uint32_t p_id, bool p_static) {
	ERR_FAIL_COND(p_id == 0);
	const uint32_t tree_id = p_static ? TREE_STATIC : TREE_DYNAMIC;
	const uint32_t tree_collision_mask = p_static ? TREE_FLAG_DYNAMIC : (TREE_FLAG_STATIC | TREE_FLAG_DYNAMIC);
	bvh.set_tree(p_id - 1, tree_id, tree_collision_mask, false);
}

void JoltGodotBroadPhase2D::remove(uint32_t p_id) {
	ERR_FAIL_COND(p_id == 0);
	bvh.erase(p_id - 1);
}

void JoltGodotBroadPhase2D::update() {
	bvh.update();
}

void JoltGodotBroadPhase2D::recheck_pairs(uint32_t p_id) {
	ERR_FAIL_COND(p_id == 0);
	// A full check of the item against its layers, as set_tree does when an item's pairing state changes.
	bvh.force_collision_check(p_id - 1);
}

void JoltGodotBroadPhase2D::append_paired_objects(uint32_t p_id, LocalVector<JoltShapedObject2D *> &r_objects) const {
	ERR_FAIL_COND(p_id == 0);
	if (p_id - 1 >= partners_by_handle.size()) {
		return;
	}
	for (const Partner &partner : partners_by_handle[p_id - 1]) {
		r_objects.push_back(partner.object);
	}
}

void JoltGodotBroadPhase2D::save_state(JPH::StateRecorder &p_stream, const LocalVector<JoltShapedObject2D *> &p_objects) const {
	// The objects and their shapes' aabb_cache, disabled shapes included: the next growth depends on it.
	p_stream.Write(p_objects.size());
	for (const JoltShapedObject2D *object : p_objects) {
		p_stream.Write(object_key(object));
		const int shape_count = object->get_shape_count();
		p_stream.Write(shape_count);
		for (int i = 0; i < shape_count; i++) {
			write_rect(p_stream, object->get_shape_godot_aabb(i));
			p_stream.Write(object->get_shape_broad_phase_id(i));
		}
	}

	BVH::StateTree tree;
	LocalVector<BVHHandle> changed_items;
	uint32_t tick = 0;
	bvh.state_save(tree, changed_items, tick);

	for (const uint32_t root : tree._root_node_id) {
		p_stream.Write(root);
	}

	const LocalVector<bool> refs_in_use = write_pool_layout(p_stream, tree._refs);
	for (uint32_t i = 0; i < refs_in_use.size(); i++) {
		if (refs_in_use[i]) {
			p_stream.Write(tree._refs[i].tnode_id);
			p_stream.Write(tree._refs[i].item_id);
		}
	}

	const LocalVector<bool> extra_in_use = write_pool_layout(p_stream, tree._extra);
	for (uint32_t i = 0; i < extra_in_use.size(); i++) {
		if (extra_in_use[i]) {
			const auto &extra = tree._extra[i];
			p_stream.Write(extra.tree_id);
			p_stream.Write(extra.tree_collision_mask);
			p_stream.Write(extra.last_updated_tick);
			p_stream.Write(extra.subindex);
			p_stream.Write(object_key(extra.userdata));
			p_stream.Write(extra.active_ref_id);
		}
	}

	const LocalVector<bool> pairs_in_use = write_pool_layout(p_stream, tree._pairs);
	for (uint32_t i = 0; i < pairs_in_use.size(); i++) {
		if (pairs_in_use[i]) {
			const auto &pairs = tree._pairs[i];
			write_rect(p_stream, pairs.expanded_aabb);
			p_stream.Write(pairs.extended_pairs.size());
			for (const auto &link : pairs.extended_pairs) {
				p_stream.Write(link.handle.id());
				p_stream.Write(link.userdata != nullptr);
			}
		}
	}

	const LocalVector<bool> nodes_in_use = write_pool_layout(p_stream, tree._nodes);
	for (uint32_t i = 0; i < nodes_in_use.size(); i++) {
		if (nodes_in_use[i]) {
			const auto &node = tree._nodes[i];
			write_point(p_stream, node.aabb.min);
			write_point(p_stream, node.aabb.neg_max);
			p_stream.Write(node.num_children);
			p_stream.Write(node.parent_id);
			p_stream.Write(node.height);
			for (int32_t child = 0; child < node.num_children; child++) {
				p_stream.Write(node.children[child]);
			}
		}
	}

	// Leaf 0 is never used (leaf ids are stored negated); its contents are undefined.
	const LocalVector<bool> leaves_in_use = write_pool_layout(p_stream, tree._leaves);
	for (uint32_t i = 1; i < leaves_in_use.size(); i++) {
		if (leaves_in_use[i]) {
			const auto &leaf = tree._leaves[i];
			p_stream.Write(leaf.num_items);
			p_stream.Write(leaf.is_dirty());
			for (uint32_t item = 0; item < leaf.num_items; item++) {
				p_stream.Write(leaf.get_item_ref_id(item));
				write_point(p_stream, leaf.get_aabb(item).min);
				write_point(p_stream, leaf.get_aabb(item).neg_max);
			}
		}
	}

	write_ids(p_stream, tree._active_refs);
	p_stream.Write(tree._current_active_ref);

	p_stream.Write(changed_items.size());
	for (const BVHHandle &handle : changed_items) {
		p_stream.Write(handle.id());
	}
	p_stream.Write(tick);
}

bool JoltGodotBroadPhase2D::restore_state(JPH::StateRecorder &p_stream, const LocalVector<JoltShapedObject2D *> &p_objects) {
	// Everything is read and checked into a new tree first; the space changes only once the whole record is valid.
	uint32_t object_count = 0;
	p_stream.Read(object_count);
	if (object_count != p_objects.size()) {
		return false;
	}

	HashMap<uint32_t, JoltShapedObject2D *> objects_by_key;
	LocalVector<Rect2> shape_aabbs;
	LocalVector<uint32_t> shape_ids;
	for (JoltShapedObject2D *object : p_objects) {
		uint32_t key = 0;
		int shape_count = 0;
		p_stream.Read(key);
		p_stream.Read(shape_count);
		if (key != object_key(object) || shape_count != object->get_shape_count()) {
			return false;
		}
		objects_by_key.insert(key, object);

		for (int i = 0; i < shape_count; i++) {
			Rect2 aabb;
			uint32_t id = 0;
			read_rect(p_stream, aabb);
			p_stream.Read(id);
			shape_aabbs.push_back(aabb);
			shape_ids.push_back(id);
		}
	}

	BVH::StateTree tree;

	for (uint32_t &root : tree._root_node_id) {
		p_stream.Read(root);
	}

	LocalVector<bool> refs_in_use;
	if (!read_pool_layout(p_stream, tree._refs, refs_in_use)) {
		return false;
	}
	for (uint32_t i = 0; i < refs_in_use.size(); i++) {
		if (refs_in_use[i]) {
			p_stream.Read(tree._refs[i].tnode_id);
			p_stream.Read(tree._refs[i].item_id);
		}
	}

	LocalVector<bool> extra_in_use;
	if (!read_pool_layout(p_stream, tree._extra, extra_in_use) || !same_slots(extra_in_use, refs_in_use)) {
		return false;
	}
	for (uint32_t i = 0; i < extra_in_use.size(); i++) {
		if (!extra_in_use[i]) {
			continue;
		}
		auto &extra = tree._extra[i];
		uint32_t key = 0;
		p_stream.Read(extra.tree_id);
		p_stream.Read(extra.tree_collision_mask);
		p_stream.Read(extra.last_updated_tick);
		p_stream.Read(extra.subindex);
		p_stream.Read(key);
		p_stream.Read(extra.active_ref_id);

		JoltShapedObject2D *const *object = objects_by_key.getptr(key);
		if (object == nullptr || extra.tree_id > static_cast<uint32_t>(TREE_DYNAMIC) || extra.subindex < 0 || extra.subindex >= (*object)->get_shape_count()) {
			return false;
		}
		extra.userdata = *object;
	}

	LocalVector<bool> pairs_in_use;
	if (!read_pool_layout(p_stream, tree._pairs, pairs_in_use) || !same_slots(pairs_in_use, refs_in_use)) {
		return false;
	}
	uint32_t link_count = 0;
	for (uint32_t i = 0; i < pairs_in_use.size(); i++) {
		if (!pairs_in_use[i]) {
			continue;
		}
		auto &pairs = tree._pairs[i];
		uint32_t count = 0;
		read_rect(p_stream, pairs.expanded_aabb);
		p_stream.Read(count);
		if (count > refs_in_use.size()) {
			return false;
		}
		pairs.extended_pairs.clear();
		pairs.num_pairs = 0;
		for (uint32_t link = 0; link < count; link++) {
			uint32_t handle_id = 0;
			bool has_data = false;
			p_stream.Read(handle_id);
			p_stream.Read(has_data);
			if (handle_id >= refs_in_use.size() || !refs_in_use[handle_id]) {
				return false;
			}
			BVHHandle handle;
			handle.set_id(handle_id);
			pairs.add_pair_to(handle, has_data ? this : nullptr);
			link_count += has_data ? 1 : 0;
		}
	}

	LocalVector<bool> nodes_in_use;
	if (!read_pool_layout(p_stream, tree._nodes, nodes_in_use)) {
		return false;
	}
	for (uint32_t i = 0; i < nodes_in_use.size(); i++) {
		if (!nodes_in_use[i]) {
			continue;
		}
		auto &node = tree._nodes[i];
		read_point(p_stream, node.aabb.min);
		read_point(p_stream, node.aabb.neg_max);
		p_stream.Read(node.num_children);
		p_stream.Read(node.parent_id);
		p_stream.Read(node.height);
		if (node.num_children > 2) {
			return false;
		}
		for (int32_t child = 0; child < node.num_children; child++) {
			p_stream.Read(node.children[child]);
			if (node.children[child] >= nodes_in_use.size()) {
				return false;
			}
		}
	}

	LocalVector<bool> leaves_in_use;
	if (!read_pool_layout(p_stream, tree._leaves, leaves_in_use) || leaves_in_use.is_empty()) {
		return false;
	}
	for (uint32_t i = 1; i < leaves_in_use.size(); i++) {
		if (!leaves_in_use[i]) {
			continue;
		}
		auto &leaf = tree._leaves[i];
		bool dirty = false;
		p_stream.Read(leaf.num_items);
		p_stream.Read(dirty);
		leaf.set_dirty(dirty);
		if (leaf.num_items > 128) {
			return false;
		}
		for (uint32_t item = 0; item < leaf.num_items; item++) {
			p_stream.Read(leaf.get_item_ref_id(item));
			read_point(p_stream, leaf.get_aabb(item).min);
			read_point(p_stream, leaf.get_aabb(item).neg_max);
			if (leaf.get_item_ref_id(item) >= refs_in_use.size()) {
				return false;
			}
		}
	}

	if (!read_ids(p_stream, refs_in_use.size(), tree._active_refs)) {
		return false;
	}
	p_stream.Read(tree._current_active_ref);

	uint32_t changed_count = 0;
	p_stream.Read(changed_count);
	if (changed_count > refs_in_use.size()) {
		return false;
	}
	LocalVector<BVHHandle> changed_items;
	changed_items.resize(changed_count);
	for (BVHHandle &handle : changed_items) {
		uint32_t handle_id = 0;
		p_stream.Read(handle_id);
		if (handle_id >= refs_in_use.size() || !refs_in_use[handle_id]) {
			return false;
		}
		handle.set_id(handle_id);
	}
	uint32_t tick = 0;
	p_stream.Read(tick);

	for (uint32_t root : tree._root_node_id) {
		if (root != BVHCommon::INVALID && (root >= nodes_in_use.size() || !nodes_in_use[root])) {
			return false;
		}
	}

	// Every link between nodes, leaves and items must stay inside the restored pools.
	for (uint32_t i = 0; i < nodes_in_use.size(); i++) {
		const auto &node = tree._nodes[i];
		if (nodes_in_use[i] && node.is_leaf() && (static_cast<uint32_t>(node.get_leaf_id()) >= leaves_in_use.size() || !leaves_in_use[node.get_leaf_id()])) {
			return false;
		}
	}
	for (uint32_t i = 0; i < refs_in_use.size(); i++) {
		const auto &ref = tree._refs[i];
		if (refs_in_use[i] && ref.is_active() && (ref.tnode_id >= nodes_in_use.size() || !nodes_in_use[ref.tnode_id] || ref.item_id >= 128)) {
			return false;
		}
	}

	// Each recorded shape id must name the item that holds that shape, and every item must be named by its shape.
	uint32_t shape_index = 0;
	uint32_t named_items = 0;
	for (const JoltShapedObject2D *object : p_objects) {
		for (int i = 0; i < object->get_shape_count(); i++, shape_index++) {
			const uint32_t id = shape_ids[shape_index];
			if (id == 0) {
				continue;
			}
			if (id > extra_in_use.size() || !extra_in_use[id - 1] || tree._extra[id - 1].userdata != object || tree._extra[id - 1].subindex != i || object->is_shape_disabled(i)) {
				return false;
			}
			named_items++;
		}
	}
	uint32_t item_count = 0;
	for (const bool in_use : extra_in_use) {
		item_count += in_use ? 1 : 0;
	}
	if (named_items != item_count || (link_count % 2) != 0) {
		return false;
	}

	LocalVector<LocalVector<Partner>> partners;
	partners.resize(pairs_in_use.size());
	for (uint32_t i = 0; i < pairs_in_use.size(); i++) {
		if (pairs_in_use[i]) {
			for (const auto &link : tree._pairs[i].extended_pairs) {
				partners[i].push_back({ link.handle.id(), tree._extra[link.handle.id()].userdata });
			}
		}
	}

	bvh.state_restore(std::move(tree), changed_items, tick);
	partners_by_handle = std::move(partners);
	pair_count = link_count / 2;

	shape_index = 0;
	for (JoltShapedObject2D *object : p_objects) {
		for (int i = 0; i < object->get_shape_count(); i++, shape_index++) {
			object->set_shape_godot_aabb(i, shape_aabbs[shape_index]);
			object->set_shape_broad_phase_id(i, shape_ids[shape_index]);
		}
	}

	return true;
}
