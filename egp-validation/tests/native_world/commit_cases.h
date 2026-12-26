#pragma once

#include "core/egp_world/scheduler.h"
#include "core/egp_world/system_graph.h"

#include <array>
#include <cstdio>
#include <stdexcept>

namespace egp::native_world_test::commit_cases {

inline const Snapshot initial_records{ { 1, 0, { 2, 0, 0 } }, { 2, 1, { 0, 3, 0 } } };
inline const std::vector<Event> initial_events{ { EventKind::Created, 1, 0 }, { EventKind::Created, 2, 1 } };
inline const Record prefix{ 10, 0, { 0, 0, 5 } };
inline const Record tail{ 11, 0, { 0, 0, 6 } };
inline const Record marker{ 12, 0, { 0, 0, 7 } };

struct Branch {
	World world;
	const Handle parent = world.create(1, { 2, 0, 0 });
	const Handle child = world.create(2, { 0, 3, 0 }, parent);
	const std::uint64_t epoch = world.epoch();

	bool intact() const {
		return world.epoch() == epoch && world.alive(parent) && world.alive(child) &&
				world.find(1) == parent && world.find(2) == child &&
				world.parent(child) == parent && world.children(parent) == std::vector<Handle>{ child } &&
				world.local_position(child) == Vec3{ 0, 3, 0 } && world.world_position(child) == Vec3{ 2, 3, 0 };
	}
};

inline bool expect(bool condition, std::size_t workers, const char *description) {
	if (!condition) {
		std::fprintf(stderr, "native_world commit cases (%zu workers): %s\n", workers, description);
	}
	return condition;
}

inline bool check_command_rejection(Scheduler &scheduler, std::size_t workers, bool split) {
	Branch branch;
	std::array<unsigned, 3> calls{};
	std::array<bool, 2> saw_initial{};
	const Reparent missing_parent{ 2, 99, Preserve::World };
	// Submit producers out of order so the committed prefix depends on producer order.
	std::vector<Job> jobs{ { Phase::Decide, 1, [&](const Snapshot &) {
		++calls[2];
		return Commands{ Spawn{ { marker } } };
	} } };
	if (split) {
		jobs.push_back({ Phase::Prepare, 2, [&](const Snapshot &view) {
			++calls[1];
			saw_initial[1] = view == initial_records;
			return Commands{ missing_parent, Spawn{ { tail } } };
		} });
	}
	jobs.push_back({ Phase::Prepare, 1, [&](const Snapshot &view) {
		++calls[0];
		saw_initial[0] = view == initial_records;
		if (split) {
			return Commands{ Spawn{ { prefix } } };
		}
		return Commands{ Spawn{ { prefix } }, missing_parent, Spawn{ { tail } } };
	} });

	const Snapshot retained{ initial_records[0], initial_records[1], prefix };
	std::vector<Event> events = initial_events;
	events.push_back({ EventKind::Created, prefix.id, 0 });
	if (!expect(!scheduler.run(branch.world, jobs), workers, "missing nonzero reparent target must reject the command") ||
			!expect(calls == std::array<unsigned, 3>{ 1, split ? 1u : 0u, 0 } &&
							saw_initial == std::array<bool, 2>{ true, split },
					workers, "each Prepare producer sees the initial snapshot; Decide is skipped") ||
			!expect(branch.intact() && branch.world.snapshot() == retained && branch.world.events() == events,
					workers, "rejection keeps exactly the committed prefix and the original attached branch")) {
		return false;
	}

	const Record moved_child{ 2, prefix.id, { 2, 3, -5 } };
	const Snapshot prepared{ initial_records[0], moved_child, prefix, tail };
	const Snapshot retried{ initial_records[0], moved_child, prefix, tail, marker };
	bool saw_retained = false;
	bool saw_prepared = false;
	const bool reused = scheduler.run(branch.world, {
		{ Phase::Prepare, 1, [&](const Snapshot &view) {
			saw_retained = view == retained;
			return Commands{ Reparent{ 2, prefix.id, Preserve::World }, Spawn{ { tail } } };
		} },
		{ Phase::Decide, 1, [&](const Snapshot &view) {
			saw_prepared = view == prepared;
			return Commands{ Spawn{ { marker } } };
		} },
	});
	events.push_back({ EventKind::Reparented, 2, prefix.id });
	events.push_back({ EventKind::Created, tail.id, 0 });
	events.push_back({ EventKind::Created, marker.id, 0 });
	return expect(reused && saw_retained && saw_prepared && branch.world.snapshot() == retried &&
					branch.world.events() == events && branch.world.parent(branch.child) == branch.world.find(prefix.id) &&
					branch.world.children(branch.parent).empty() && branch.world.world_position(branch.child) == Vec3{ 2, 3, 0 },
			workers, "corrected retry publishes the tail and later phase exactly once, with world pose preserved");
}

inline bool check_producer_failure(Scheduler &scheduler, std::size_t workers) {
	Branch branch;
	const Snapshot retained{ initial_records[0], initial_records[1], prefix };
	std::array<unsigned, 4> calls{};
	std::array<bool, 3> saw_expected{};
	const bool failed = !scheduler.run(branch.world, {
		{ Phase::Prepare, 2, [&](const Snapshot &view) -> Commands {
			++calls[2];
			saw_expected[2] = view == retained;
			throw std::runtime_error("intentional commit-case producer failure");
		} },
		{ Phase::Decide, 1, [&](const Snapshot &) {
			++calls[3];
			return Commands{ Spawn{ { marker } } };
		} },
		{ Phase::Prepare, 1, [&](const Snapshot &view) {
			++calls[1];
			saw_expected[1] = view == retained;
			return Commands{ Reparent{ 2, 0, Preserve::World }, Spawn{ { tail } } };
		} },
		{ Phase::Collect, 1, [&](const Snapshot &view) {
			++calls[0];
			saw_expected[0] = view == initial_records;
			return Commands{ Spawn{ { prefix } } };
		} },
	});
	std::vector<Event> events = initial_events;
	events.push_back({ EventKind::Created, prefix.id, 0 });
	if (!expect(failed && calls == std::array<unsigned, 4>{ 1, 1, 1, 0 } &&
						saw_expected == std::array<bool, 3>{ true, true, true },
				workers, "producer exception allows the failed phase to finish but skips Decide") ||
			!expect(branch.intact() && branch.world.snapshot() == retained && branch.world.events() == events,
					workers, "producer failure discards even earlier-ordered peer commands and keeps Collect")) {
		return false;
	}

	const Snapshot prepared{ initial_records[0], initial_records[1], prefix, tail };
	const Snapshot complete{ initial_records[0], initial_records[1], prefix, tail, marker };
	std::array<bool, 2> saw_recovery{};
	const bool reused = scheduler.run(branch.world, {
		{ Phase::Prepare, 1, [&](const Snapshot &view) {
			saw_recovery[0] = view == retained;
			return Commands{ Spawn{ { tail } } };
		} },
		{ Phase::Decide, 1, [&](const Snapshot &view) {
			saw_recovery[1] = view == prepared;
			return Commands{ Spawn{ { marker } } };
		} },
	});
	events.push_back({ EventKind::Created, tail.id, 0 });
	events.push_back({ EventKind::Created, marker.id, 0 });
	return expect(reused && saw_recovery == std::array<bool, 2>{ true, true } && branch.intact() &&
					branch.world.snapshot() == complete && branch.world.events() == events,
			workers, "same pool commits a fresh Prepare and Decide after producer failure");
}

inline bool check_empty_and_invalid(Scheduler &scheduler, std::size_t workers) {
	Branch branch;
	const auto hash = branch.world.state_hash();
	const auto unchanged = [&] {
		return branch.intact() && branch.world.snapshot() == initial_records &&
				branch.world.events() == initial_events && branch.world.state_hash() == hash;
	};
	if (!expect(scheduler.run(branch.world, {}) && unchanged(), workers, "empty submission leaves World unchanged")) {
		return false;
	}
	std::array<unsigned, 3> empty_calls{};
	std::array<bool, 3> saw_initial{};
	const auto empty_producer = [&](std::size_t index) {
		return [&, index](const Snapshot &view) {
			++empty_calls[index];
			saw_initial[index] = view == initial_records;
			return Commands{};
		};
	};
	const bool empty_ok = scheduler.run(branch.world, {
		{ Phase::Prepare, 1, empty_producer(0) },
		{ Phase::Prepare, 2, empty_producer(1) },
		{ Phase::Decide, 1, empty_producer(2) },
	});
	if (!expect(empty_ok && empty_calls == std::array<unsigned, 3>{ 1, 1, 1 } &&
						saw_initial == std::array<bool, 3>{ true, true, true } && unchanged(),
				workers, "empty-output barrier reaches Decide without changing events, snapshot or hash")) {
		return false;
	}

	unsigned later_calls = 0;
	const bool atomic_rejection = !scheduler.run(branch.world, {
		{ Phase::Prepare, 1, [](const Snapshot &) {
			return Commands{ Spawn{ { prefix, { tail.id, 99, tail.local } } } };
		} },
		{ Phase::Decide, 1, [&](const Snapshot &) {
			++later_calls;
			return Commands{ Spawn{ { marker } } };
		} },
	});
	if (!expect(atomic_rejection && later_calls == 0 && unchanged(),
				workers, "a rejected multi-record Spawn publishes neither record and skips Decide")) {
		return false;
	}

	std::array<unsigned, 2> invalid_calls{};
	const Job valid{ Phase::Collect, 1, [&](const Snapshot &) {
		++invalid_calls[0];
		return Commands{ Spawn{ { prefix } } };
	} };
	const Job later{ Phase::Prepare, 1, [&](const Snapshot &) {
		++invalid_calls[1];
		return Commands{ Spawn{ { tail } } };
	} };
	const bool rejected_duplicate = !scheduler.run(branch.world, { valid, later, later });
	const bool rejected_empty_callback = !scheduler.run(branch.world, { valid, Job{ Phase::Prepare, 1, {} } });
	return expect(rejected_duplicate && rejected_empty_callback && invalid_calls == std::array<unsigned, 2>{ 0, 0 } &&
					unchanged(), workers, "malformed jobs are rejected before any callback or write");
}

inline bool check_restore_stages(Scheduler &scheduler, std::size_t workers, bool restore_first, bool second_restore) {
	Branch branch;
	const auto hash = branch.world.state_hash();
	const Snapshot replacement{ { 1, 0, { 7, 0, 0 } }, { 2, 1, { 0, 4, 0 } } };
	const Snapshot detached{ replacement[0], { 2, 0, { 7, 4, 0 } } };
	TypeRegistry registry;
	if (!expect(registry.freeze(), workers, "freeze restore graph schema")) {
		return false;
	}

	// Structural commands are checked at the scheduler barrier. No component
	// access conflict should reject this graph before both callbacks run.
	const std::uint64_t restore_id = restore_first ? 10 : 20;
	const std::uint64_t peer_id = restore_first ? 20 : 10;
	bool retry = false;
	std::array<unsigned, 4> calls{};
	std::array<bool, 4> views{};
	const SystemGraph graph(registry, {
		{ { Phase::Decide, 40, [&](const Snapshot &view) {
			++calls[3];
			views[3] = view == detached;
			return Commands{};
		} }, {}, {}, {} },
		// A smaller producer ID cannot put this reader ahead of its dependencies.
		{ { Phase::Prepare, 1, [&](const Snapshot &view) {
			++calls[2];
			views[2] = view == replacement;
			return Commands{ Reparent{ 2, 0, Preserve::World } };
		} }, {}, {}, { restore_id, peer_id } },
		{ { Phase::Prepare, peer_id, [&](const Snapshot &view) {
			++calls[1];
			views[1] = view == initial_records;
			if (retry) {
				return Commands{};
			}
			return second_restore ? Commands{ Restore{ initial_records } } : Commands{ Destroy{ 2 } };
		} }, {}, {}, {} },
		{ { Phase::Prepare, restore_id, [&](const Snapshot &view) {
			++calls[0];
			views[0] = view == initial_records;
			return Commands{ Restore{ replacement } };
		} }, {}, {}, {} },
	});
	const auto &stages = graph.stages();
	if (!expect(graph.status() == GraphStatus::Ready && stages.size() == 3 &&
						stages[0].size() == 2 && stages[0][0].producer == 10 && stages[0][1].producer == 20 &&
						stages[1].size() == 1 && stages[1][0].producer == 1 &&
						stages[2].size() == 1 && stages[2][0].producer == 40,
				workers, "restore graph orders peers, same-phase dependent, then Decide") ||
			!expect(!graph.run(branch.world, scheduler) && calls == std::array<unsigned, 4>{ 1, 1, 0, 0 } &&
							views[0] && views[1], workers, "mixed restore rejects after both peers and skips later stages") ||
			!expect(branch.intact() && branch.world.snapshot() == initial_records &&
							branch.world.events() == initial_events && branch.world.state_hash() == hash,
					workers, "mixed restore cannot mutate original or replacement IDs in either order")) {
		return false;
	}

	// Reuse the graph and pool directly. WorldRuntime closes on a failed dispatch.
	retry = true;
	views = {};
	std::vector<Event> expected = initial_events;
	expected.push_back({ EventKind::Restored, 0, 0 });
	expected.push_back({ EventKind::Reparented, 2, 0 });
	return expect(graph.run(branch.world, scheduler) && calls == std::array<unsigned, 4>{ 2, 2, 1, 1 } &&
							views == std::array<bool, 4>{ true, true, true, true },
				   workers, "next graph tick publishes restore to Prepare dependent and detach to Decide") &&
			expect(branch.world.epoch() != branch.epoch && !branch.world.alive(branch.parent) &&
							!branch.world.alive(branch.child) && branch.world.snapshot() == detached &&
							branch.world.world_position(branch.world.find(2)) == Vec3{ 7, 4, 0 } &&
							branch.world.events() == expected,
					workers, "next tick restores once and only a fresh dependent mutates the replacement");
}

inline bool run(std::size_t workers) {
	Scheduler scheduler(workers);
	return expect(scheduler.started() == workers, workers, "requested native worker count starts") &&
			check_empty_and_invalid(scheduler, workers) &&
			check_command_rejection(scheduler, workers, false) &&
			check_command_rejection(scheduler, workers, true) &&
			check_producer_failure(scheduler, workers) &&
			check_restore_stages(scheduler, workers, true, false) &&
			check_restore_stages(scheduler, workers, false, false) &&
			check_restore_stages(scheduler, workers, true, true);
}

} // namespace egp::native_world_test::commit_cases

inline bool run_commit_cases() {
	const bool serial = egp::native_world_test::commit_cases::run(1);
	const bool parallel = egp::native_world_test::commit_cases::run(2);
	return serial && parallel;
}
