#pragma once

#include "core/egp_world/world.h"

#include <limits>
#include <vector>

namespace egp::native_world_test {

template <typename Check>
bool check_negative_cases(Check check) {
	World world;
	const Handle parent = world.create(1, { 2, 0, 0 });
	const Handle child = world.create(2, { 0, 3, 0 }, parent);
	const Handle removed = world.create(3);
	if (!check(world.alive(parent) && world.alive(child) && world.destroy(removed),
				"set up negative cases with a live branch and a freed slot")) {
		return false;
	}

	const Snapshot before = world.snapshot();
	const std::vector<Event> events = world.events();
	const auto epoch = world.epoch();
	const auto hash = world.state_hash();
	const auto unchanged = [&] {
		return world.snapshot() == before && world.events() == events && world.epoch() == epoch &&
				world.state_hash() == hash && world.find(1) == parent && world.find(2) == child &&
				world.alive(parent) && world.alive(child) && !world.alive(removed) && world.find(3) == Handle{} &&
				world.children(parent) == std::vector<Handle>{ child } && world.parent(child) == parent &&
				world.world_position(child) == Vec3{ 2, 3, 0 };
	};

	if (!check(world.create(2, { 9, 0, 0 }) == Handle{} && unchanged(),
				"duplicate live ID leaves the existing branch intact") ||
			!check(!world.spawn_batch({ { 4, 1, {} }, { 4, 0, {} } }) && unchanged(),
					"duplicate ID in a spawn batch publishes nothing") ||
			!check(!world.spawn_batch({ { 4, 1, {} }, { 5, 99, {} } }) && unchanged(),
					"missing batch parent rolls back the valid record and its live parent link") ||
			!check(world.create(3) == Handle{} && unchanged(),
					"retired stable ID cannot be reused within the same epoch")) {
		return false;
	}

	const double infinity = std::numeric_limits<double>::infinity();
	if (!check(!world.restore({ { 4, 0, {} }, { 5, 1, {} } }) && unchanged(),
				"restore requires parents in the replacement snapshot even when they are currently live") ||
			!check(!world.restore({ { 4, 0, {} }, { 4, 0, {} } }) && unchanged(),
					"restore with duplicate IDs leaves the original epoch and branch intact") ||
			!check(!world.restore({ { 4, 0, {} }, { 5, 6, {} }, { 6, 5, {} } }) && unchanged(),
					"restore with a separate cyclic branch publishes nothing") ||
			!check(!world.restore({ { 4, 0, {} }, { 5, 4, { infinity, 0, 0 } } }) && unchanged(),
					"restore with a nonfinite translation publishes nothing")) {
		return false;
	}

	if (!check(world.spawn_batch({ { 4, 1, { 0, 0, 4 } }, { 5, 4, { 0, 0, 5 } } }),
				"retry corrected batch with the same IDs")) {
		return false;
	}
	const Handle replacement = world.find(4);
	const Handle descendant = world.find(5);
	const Snapshot committed = world.snapshot();
	const std::vector<Event> committed_events = world.events();
	const auto committed_hash = world.state_hash();
	if (!check(world.alive(replacement) && replacement.slot == removed.slot &&
						replacement.generation > removed.generation && world.alive(descendant) &&
						world.parent(replacement) == parent && world.parent(descendant) == replacement &&
						world.world_position(descendant) == Vec3{ 2, 0, 9 },
				"corrected batch reuses the freed slot and commits both links and poses") ||
			!check(!world.destroy(removed) && !world.reparent(child, removed, Preserve::Local) &&
							world.snapshot() == committed && world.events() == committed_events &&
							world.epoch() == epoch && world.state_hash() == committed_hash && world.alive(replacement) &&
							world.parent(child) == parent && world.world_position(child) == Vec3{ 2, 3, 0 },
					"stale handle cannot destroy the replacement or accept a child") ||
			!check(world.restore(before), "valid restore succeeds after rejected replacements")) {
		return false;
	}

	const Handle restored_parent = world.find(1);
	return check(world.epoch() != epoch && world.alive(restored_parent) &&
						restored_parent.slot == parent.slot && restored_parent.generation == parent.generation &&
						!world.alive(parent) && world.snapshot() == before && world.state_hash() == hash,
				"restore invalidates the old parent handle even with the same slot and generation") &&
			check(world.alive(world.create(3)), "a new epoch permits the previously retired stable ID");
}

} // namespace egp::native_world_test
