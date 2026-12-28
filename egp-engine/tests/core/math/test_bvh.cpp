/**************************************************************************/
/*  test_bvh.cpp                                                          */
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

#include "tests/test_macros.h"

TEST_FORCE_LINK(test_bvh)

#include "core/math/bvh.h"

namespace TestBVH {

// BVH_Manager compiles its pairing and cull-filter calls whatever USE_PAIRS is, and the default BVH_Dummy*
// functions do not match those calls, so every user supplies its own (as the physics and rendering trees do).
template <typename T>
class TestPairFunction {
public:
	static bool user_pair_check(const T *, const T *) { return true; }
};

template <typename T>
class TestCullFunction {
public:
	static bool user_cull_check(const T *, const T *) { return true; }
};

typedef BVH_Manager<int, 1, false, 32, TestPairFunction<int>, TestCullFunction<int>> TestBVHManager;

// Four items per leaf, so a tree passes 65536 nodes with fewer items. Four is the smallest leaf size on the general
// split path of _split_leaf_sort_groups_simple.
typedef BVH_Manager<int, 1, false, 4, TestPairFunction<int>, TestCullFunction<int>> TestSmallLeafBVHManager;

// Two items per leaf, which takes the separate split branch for leaves of fewer than four items.
typedef BVH_Manager<int, 1, false, 2, TestPairFunction<int>, TestCullFunction<int>> TestTinyLeafBVHManager;

template <typename TManager>
static int cull_box(TManager &p_bvh, const Vector3 &p_position, int **r_results, int p_max) {
	return p_bvh.cull_aabb(AABB(p_position - Vector3(0.5, 0.5, 0.5), Vector3(2, 2, 2)), r_results, p_max, nullptr);
}

// Walks the tree from the root. Every child id must name a node in the pool whose parent is the node that holds it,
// and the walk must reach every node in use. Returns false when the root id is outside the pool, so the caller stops.
template <typename TStateTree>
static bool check_tree_links(TStateTree &p_tree) {
	const uint32_t reserved = p_tree._nodes.reserved_size();
	const uint32_t root = p_tree._root_node_id[0];
	REQUIRE_OR_RETURN_VALUE(root < reserved, "The root id is in the pool.", false);
	CHECK(p_tree._nodes[root].parent_id == BVHCommon::INVALID);
	uint32_t bad_links = 0;
	uint32_t visited = 0;
	LocalVector<uint32_t> pending;
	pending.push_back(root);
	while (!pending.is_empty()) {
		const uint32_t node_id = pending[pending.size() - 1];
		pending.resize(pending.size() - 1);
		visited++;
		const auto &node = p_tree._nodes[node_id];
		if (node.is_leaf()) {
			continue;
		}
		for (int32_t n = 0; n < node.num_children; n++) {
			const uint32_t child_id = node.children[n];
			if (child_id >= reserved || p_tree._nodes[child_id].parent_id != node_id) {
				bad_links++;
				continue;
			}
			pending.push_back(child_id);
		}
	}
	CHECK(bad_links == 0);
	CHECK(visited == p_tree._nodes.used_size());
	return true;
}

TEST_CASE("[BVH] state_restore returns the tree to the state state_save took") {
	TestBVHManager bvh;
	int a = 1;
	int b = 2;
	int c = 3;
	const BVHHandle handle_a = bvh.create(&a, true, 0, 1, AABB(Vector3(0, 0, 0), Vector3(1, 1, 1)));
	const BVHHandle handle_b = bvh.create(&b, true, 0, 1, AABB(Vector3(10, 0, 0), Vector3(1, 1, 1)));
	bvh.update();

	TestBVHManager::StateTree saved_tree;
	LocalVector<BVHHandle> saved_changed_items;
	uint32_t saved_tick = 0;
	bvh.state_save(saved_tree, saved_changed_items, saved_tick);

	bvh.move(handle_a, AABB(Vector3(20, 0, 0), Vector3(1, 1, 1)));
	bvh.erase(handle_b);
	bvh.create(&c, true, 0, 1, AABB(Vector3(0, 0, 0), Vector3(1, 1, 1)));
	bvh.update();

	int *results[4] = {};
	REQUIRE_OR_RETURN(cull_box(bvh, Vector3(0, 0, 0), results, 4) == 1, "The query found exactly one item.");
	CHECK(results[0] == &c);

	bvh.state_restore(std::move(saved_tree), saved_changed_items, saved_tick);

	REQUIRE_OR_RETURN(cull_box(bvh, Vector3(0, 0, 0), results, 4) == 1, "The query found exactly one item.");
	CHECK(results[0] == &a);
	REQUIRE_OR_RETURN(cull_box(bvh, Vector3(10, 0, 0), results, 4) == 1, "The query found exactly one item.");
	CHECK(results[0] == &b);
	CHECK(cull_box(bvh, Vector3(20, 0, 0), results, 4) == 0);
	CHECK(bvh.get(handle_a) == &a);
	CHECK(bvh.get(handle_b) == &b);

	// The restored tree keeps working: a later move is found where it went.
	bvh.move(handle_b, AABB(Vector3(30, 0, 0), Vector3(1, 1, 1)));
	bvh.update();
	CHECK(cull_box(bvh, Vector3(10, 0, 0), results, 4) == 0);
	REQUIRE_OR_RETURN(cull_box(bvh, Vector3(30, 0, 0), results, 4) == 1, "The query found exactly one item.");
	CHECK(results[0] == &b);
}

TEST_CASE("[BVH] A tree with more than 65536 nodes keeps every parent and child link") {
	// Node ids are uint32_t. A child id stored in fewer bits loses its high bits once the tree passes 65536 nodes.
	constexpr int GRID = 64;
	constexpr int ITEM_COUNT = GRID * GRID * 32;

	TestSmallLeafBVHManager bvh;
	LocalVector<int> items;
	items.resize(ITEM_COUNT);
	LocalVector<Vector3> positions;
	positions.resize(ITEM_COUNT);
	for (int i = 0; i < ITEM_COUNT; i++) {
		items[i] = i;
		// Unit boxes two units apart, so a query box around one item reaches no other.
		positions[i] = Vector3(static_cast<real_t>((i % GRID) * 2), static_cast<real_t>(((i / GRID) % GRID) * 2), static_cast<real_t>((i / (GRID * GRID)) * 2));
		bvh.create(&items[i], true, 0, 1, AABB(positions[i], Vector3(1, 1, 1)));
	}
	bvh.update();

	TestSmallLeafBVHManager::StateTree tree;
	LocalVector<BVHHandle> changed_items;
	uint32_t tick = 0;
	bvh.state_save(tree, changed_items, tick);
	REQUIRE_OR_RETURN(tree._nodes.used_size() > 65536u, "The tree has the expected number of nodes.");
	if (!check_tree_links(tree)) {
		return;
	}

	// The last items added are found where they were placed.
	int *results[4] = {};
	for (int i = ITEM_COUNT - 4; i < ITEM_COUNT; i++) {
		REQUIRE_OR_RETURN(cull_box(bvh, positions[i], results, 4) == 1, "The query found exactly one item.");
		CHECK(results[0] == &items[i]);
	}
}

TEST_CASE("[BVH] Leaves of two items split and keep every item findable") {
	// 64 items in leaves of two force many splits through the branch for leaves of fewer than four items.
	constexpr int ITEM_COUNT = 64;

	TestTinyLeafBVHManager bvh;
	LocalVector<int> items;
	items.resize(ITEM_COUNT);
	LocalVector<Vector3> positions;
	positions.resize(ITEM_COUNT);
	for (int i = 0; i < ITEM_COUNT; i++) {
		items[i] = i;
		positions[i] = Vector3(static_cast<real_t>((i % 4) * 2), static_cast<real_t>(((i / 4) % 4) * 2), static_cast<real_t>((i / 16) * 2));
		bvh.create(&items[i], true, 0, 1, AABB(positions[i], Vector3(1, 1, 1)));
	}
	bvh.update();

	TestTinyLeafBVHManager::StateTree tree;
	LocalVector<BVHHandle> changed_items;
	uint32_t tick = 0;
	bvh.state_save(tree, changed_items, tick);
	// Two items per leaf: 64 items need at least 32 leaves under internal nodes.
	REQUIRE_OR_RETURN(tree._nodes.used_size() >= 63u, "The tree has the expected number of nodes.");
	if (!check_tree_links(tree)) {
		return;
	}

	int *results[4] = {};
	for (int i = 0; i < ITEM_COUNT; i++) {
		REQUIRE_OR_RETURN(cull_box(bvh, positions[i], results, 4) == 1, "The query found exactly one item.");
		CHECK(results[0] == &items[i]);
	}
}

} // namespace TestBVH
