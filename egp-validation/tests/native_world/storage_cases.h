#pragma once

#include "core/egp_world/world.h"

#include <cstdint>
#include <iostream>
#include <vector>

namespace egp::native_world_test::storage {

inline bool check(bool passed, const char *description) {
	std::cout << "native_world_storage: " << description << ": " << (passed ? "PASS" : "FAIL") << '\n';
	return passed;
}

inline bool detached_snapshot_survives_source() {
	const Snapshot expected{ { 4, 0, { 7, 3, 2 } }, { 9, 4, { 0, 0, 5 } }, { 20, 0, { 7, 0, 2 } } };
	const Snapshot after_destroy{ { 4, 0, { 7, 3, 2 } }, { 30, 0, { -3, 0, 0 } } };
	World receiver;
	const Handle receiver_original = receiver.create(30, { 90, 0, 0 });
	if (!check(receiver.alive(receiver_original), "seed the receiving World before restore")) {
		return false;
	}
	Snapshot saved;
	Handle old_parent;
	Handle old_branch;
	Handle old_leaf;
	std::uint64_t saved_hash = 0;
	{
		World source;
		if (!check(source.spawn_batch({ { 9, 4, { 0, 0, 5 } }, { 4, 20, { 0, 3, 0 } }, { 20, 0, { 7, 0, 2 } } }),
					"out-of-order records with smaller child IDs create a complete hierarchy")) {
			return false;
		}
		old_parent = source.find(20);
		old_branch = source.find(4);
		old_leaf = source.find(9);
		const std::vector<Event> attached_events{
			{ EventKind::Created, 20, 0 }, { EventKind::Created, 4, 20 }, { EventKind::Created, 9, 4 }
		};
		if (!check(source.events() == attached_events && source.children(old_parent) == std::vector<Handle>{ old_branch } &&
							source.children(old_branch) == std::vector<Handle>{ old_leaf } &&
							source.world_position(old_branch) == Vec3{ 7, 3, 2 } &&
							source.world_position(old_leaf) == Vec3{ 7, 3, 7 },
					"creation events are parent-first and both hierarchy links compose") ||
				!check(source.reparent(old_branch, {}, Preserve::World), "detach a branch with a live descendant")) {
			return false;
		}
		saved = source.snapshot();
		saved_hash = source.state_hash();
		if (!check(saved == expected && source.children(old_parent).empty() && source.parent(old_branch) == Handle{} &&
							source.parent(old_leaf) == old_branch && source.world_position(old_branch) == Vec3{ 7, 3, 2 } &&
							source.world_position(old_leaf) == Vec3{ 7, 3, 7 },
					"detachment preserves both world poses and changes the branch local pose") ||
				!check(source.destroy(old_parent) && source.destroy(old_leaf), "delete the former parent and the descendant")) {
			return false;
		}
		const Handle replacement = source.create(30, { -3, 0, 0 });
		if (!check(source.snapshot() == after_destroy && source.size() == 2 && source.state_hash() != saved_hash &&
							replacement.slot == old_leaf.slot && replacement.generation > old_leaf.generation &&
							!source.alive(old_parent) && !source.alive(old_leaf) && saved == expected,
					"deletion and slot reuse leave the saved detached records intact")) {
			return false;
		}
	}

	if (!check(saved == expected && receiver.restore(saved), "restore the detached snapshot after destroying its source World")) {
		return false;
	}
	const Handle restored_parent = receiver.find(20);
	const Handle restored_branch = receiver.find(4);
	const Handle restored_leaf = receiver.find(9);
	const std::vector<Event> expected_events{ { EventKind::Created, 30, 0 }, { EventKind::Restored, 0, 0 } };
	std::cout << "native_world_storage: detached source_hash=" << saved_hash
			  << " restored_hash=" << receiver.state_hash() << '\n';
	return check(receiver.size() == 3 && receiver.snapshot() == expected && receiver.state_hash() == saved_hash &&
							receiver.events() == expected_events && receiver.id(restored_parent) == 20 &&
							receiver.id(restored_branch) == 4 && receiver.id(restored_leaf) == 9 &&
							receiver.parent(restored_branch) == Handle{} && receiver.children(restored_parent).empty() &&
							receiver.children(restored_branch) == std::vector<Handle>{ restored_leaf } &&
							receiver.parent(restored_leaf) == restored_branch &&
							receiver.world_position(restored_branch) == Vec3{ 7, 3, 2 } &&
							receiver.world_position(restored_leaf) == Vec3{ 7, 3, 7 },
					"fresh storage resolves exact stable IDs, links, poses, journal and logical hash") &&
			check(!receiver.alive(old_parent) && !receiver.alive(old_branch) && !receiver.alive(old_leaf) &&
							!receiver.alive(receiver_original) && receiver.find(30) == Handle{},
					"neither source handles nor overwritten receiver handles resolve in the restored World");
}

inline bool deletion_and_retired_identity() {
	World world;
	const Handle parent = world.create(10, { 6, 0, 0 });
	const Handle leaf = world.create(11, { 0, 2, 0 }, parent);
	const Snapshot attached{ { 10, 0, { 6, 0, 0 } }, { 11, 10, { 0, 2, 0 } } };
	const auto epoch = world.epoch();
	const auto attached_hash = world.state_hash();
	const auto attached_events = world.events();
	if (!check(world.alive(parent) && world.alive(leaf), "seed the deletion and retirement scenario") ||
			!check(!world.destroy(parent) && world.snapshot() == attached && world.epoch() == epoch &&
							world.state_hash() == attached_hash && world.events() == attached_events &&
							world.children(parent) == std::vector<Handle>{ leaf } && world.parent(leaf) == parent &&
							world.world_position(leaf) == Vec3{ 6, 2, 0 },
					"refusing to delete a live parent leaves the whole branch and journal unchanged") ||
			!check(world.destroy(leaf), "delete a leaf with a live parent")) {
		return false;
	}

	const Snapshot remaining{ { 10, 0, { 6, 0, 0 } } };
	const auto remaining_hash = world.state_hash();
	const std::vector<Event> after_delete{
		{ EventKind::Created, 10, 0 }, { EventKind::Created, 11, 10 }, { EventKind::Destroyed, 11, 10 }
	};
	if (!check(world.snapshot() == remaining && world.size() == 1 && remaining_hash != attached_hash &&
							world.events() == after_delete && world.children(parent).empty() &&
							world.find(11) == Handle{} && !world.alive(leaf) && !world.world_position(leaf),
					"successful deletion removes the parent link and reports the former parent once") ||
			!check(world.create(11, {}, parent) == Handle{} && world.snapshot() == remaining &&
							world.epoch() == epoch && world.state_hash() == remaining_hash && world.events() == after_delete,
					"retired stable ID cannot be reissued in the same epoch") ||
			!check(world.restore(remaining), "restore the same live records into a new epoch")) {
		return false;
	}

	const Handle parent_now = world.find(10);
	auto after_restore = after_delete;
	after_restore.push_back({ EventKind::Restored, 0, 0 });
	if (!check(world.epoch() != epoch && world.id(parent_now) == 10 && !world.alive(parent) &&
							!world.alive(leaf) && world.find(11) == Handle{} &&
							world.snapshot() == remaining && world.state_hash() == remaining_hash &&
							world.events() == after_restore,
					"equal logical state after restore excludes the old epoch and retired-ID history")) {
		return false;
	}

	const Handle leaf_now = world.create(11, { 0, 2, 0 }, parent_now);
	after_restore.push_back({ EventKind::Created, 11, 10 });
	return check(world.id(leaf_now) == 11 && world.parent(leaf_now) == parent_now &&
							world.children(parent_now) == std::vector<Handle>{ leaf_now } &&
							world.world_position(leaf_now) == Vec3{ 6, 2, 0 } && !world.alive(leaf) &&
							world.snapshot() == attached && world.state_hash() == attached_hash &&
							world.events() == after_restore,
					"a new epoch can issue the retired ID without reviving its stale handle");
}

} // namespace egp::native_world_test::storage

inline bool run_storage_cases() {
	const bool detached = egp::native_world_test::storage::detached_snapshot_survives_source();
	const bool deletion = egp::native_world_test::storage::deletion_and_retired_identity();
	return detached && deletion;
}
