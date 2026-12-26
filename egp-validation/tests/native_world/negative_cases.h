#pragma once

#include "core/egp_world/scheduler.h"

#include <limits>
#include <vector>

namespace egp::native_world_test {

template <typename Check>
bool check_rejected_scheduled_restore(Check check, std::size_t workers) {
	Scheduler scheduler(workers);
	World world;
	const Handle parent = world.create(1, { 2, 0, 0 });
	const auto epoch = world.epoch();
	const Snapshot retained{ { 1, 0, { 2, 0, 0 } }, { 2, 1, { 0, 3, 0 } } };
	std::vector<Event> events{ { EventKind::Created, 1, 0 }, { EventKind::Created, 2, 1 } };
	World reference;
	if (!check(scheduler.started() == workers && world.alive(parent) && reference.spawn_batch(retained),
				"start the requested workers and construct the expected Collect state")) {
		return false;
	}

	// The Restore is the sole command in Prepare. Only its composed pose is invalid.
	const Vec3 large{ std::numeric_limits<double>::max(), 0, 0 };
	const Snapshot overflowing{ { 1, 0, large }, { 2, 1, large } };
	bool restore_saw_collect = false;
	bool peer_saw_collect = false;
	bool skipped_phase_ran = false;
	const bool rejected = !scheduler.run(world, {
		{ Phase::Decide, 1, [&](const Snapshot &) {
			skipped_phase_ran = true;
			return Commands{ Destroy{ 2 } };
		} },
		{ Phase::Prepare, 2, [&](const Snapshot &view) {
			peer_saw_collect = view == retained;
			return Commands{};
		} },
		{ Phase::Prepare, 1, [&](const Snapshot &view) {
			restore_saw_collect = view == retained;
			return Commands{ Restore{ overflowing } };
		} },
		{ Phase::Collect, 1, [&](const Snapshot &) { return Commands{ Spawn{ { retained[1] } } }; } },
	});
	const Handle child = world.find(2);
	if (!check(rejected && restore_saw_collect && peer_saw_collect && !skipped_phase_ran,
				"invalid sole Restore rejects at commit and prevents Decide from dispatching") ||
			!check(world.epoch() == epoch && world.find(1) == parent && world.alive(child) &&
							world.parent(child) == parent && world.world_position(child) == Vec3{ 2, 3, 0 } &&
							world.snapshot() == retained && world.events() == events &&
							world.state_hash() == reference.state_hash(),
					"rejected Restore preserves the complete earlier phase and emits no restore event")) {
		return false;
	}

	const Snapshot corrected{ overflowing[0], { 2, 1, {} } };
	bool saw_corrected = false;
	const bool reused = scheduler.run(world, {
		{ Phase::Prepare, 1, [&](const Snapshot &) { return Commands{ Restore{ corrected } }; } },
		{ Phase::Decide, 1, [&](const Snapshot &view) {
			saw_corrected = view == corrected;
			return Commands{};
		} },
	});
	events.push_back({ EventKind::Restored, 0, 0 });
	return check(reused && saw_corrected && world.epoch() != epoch && !world.alive(parent) && !world.alive(child) &&
					world.snapshot() == corrected && world.events() == events &&
					world.parent(world.find(2)) == world.find(1) && world.world_position(world.find(2)) == large,
			"same scheduler publishes one corrected Restore and supplies its state to Decide");
}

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
			check(world.alive(world.create(3)), "a new epoch permits the previously retired stable ID") &&
			check_rejected_scheduled_restore(check, 1) && check_rejected_scheduled_restore(check, 2);
}

} // namespace egp::native_world_test
