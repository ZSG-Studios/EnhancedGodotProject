#pragma once

#include "core/egp_world/scheduler.h"

#include <array>
#include <atomic>
#include <cstdio>
#include <memory>
#include <stdexcept>
#include <vector>

namespace egp::native_world_test::shutdown_cases {

inline bool exercise(std::size_t workers, bool explicit_stop) {
	World world;
	const auto epoch = world.epoch();
	const auto unchanged = [&] {
		return world.epoch() == epoch && world.snapshot().empty() && world.events().empty();
	};
	using Counts = std::array<unsigned, 10>;
	Counts calls{};
	constexpr Counts recovered{ 1, 1, 1, 0, 1, 1, 1, 0, 1, 1 };
	bool requested = false;
	bool rejected_job_ran = false;
	auto exits = std::make_shared<std::atomic<unsigned>>(0);

	// Adjacent sorted slots throw on distinct workers with two threads.
	// With one thread the second failure must still be visited.
	auto fail = [&](std::size_t slot) -> Commands {
		struct ExitProbe {
			std::shared_ptr<std::atomic<unsigned>> count;
			~ExitProbe() { ++*count; }
		};
		thread_local ExitProbe probe{ exits };
		++calls[slot];
		throw std::runtime_error("shutdown fixture producer failure");
	};
	// Keep both sets of callbacks alive so a stale dispatch is observable.
	const std::vector<Job> first{
		{ Phase::Prepare, 3, [&](const Snapshot &) {
			++calls[2];
			return Commands{ Spawn{ { { 9, 0, {} } } } };
		} },
		{ Phase::Prepare, 2, [&](const Snapshot &) { return fail(1); } },
		{ Phase::Prepare, 1, [&](const Snapshot &) { return fail(0); } },
		{ Phase::Finish, 4, [&](const Snapshot &) {
			++calls[3];
			return Commands{};
		} },
	};
	// Fail the last sorted slot this time. Both earlier commands are
	// independently valid and must be discarded with the failed phase.
	const std::vector<Job> second{
		{ Phase::Prepare, 3, [&](const Snapshot &) { return fail(6); } },
		{ Phase::Prepare, 1, [&](const Snapshot &) {
			++calls[4];
			return Commands{ Spawn{ { { 10, 0, {} } } } };
		} },
		{ Phase::Prepare, 2, [&](const Snapshot &) {
			++calls[5];
			return Commands{ Spawn{ { { 11, 0, {} } } } };
		} },
		{ Phase::Finish, 4, [&](const Snapshot &) {
			++calls[7];
			return Commands{};
		} },
	};
	// Only the coordinator may stop after the barrier. An observer
	// records a request without waiting on, or calling into, the pool.
	const Snapshot expected{ { 7, 0, {} } };
	const std::vector<Job> recovery{
		{ Phase::Collect, 1, [&](const Snapshot &) {
			++calls[8];
			return Commands{ Spawn{ expected } };
		} },
		{ Phase::Publish, 2, [&](const Snapshot &view) {
			++calls[9];
			requested = view == expected;
			return Commands{};
		} },
	};

	{
		Scheduler pool(workers);
		if (pool.started() != workers || pool.joined() || !pool.run(world, {})) {
			return false;
		}

		if (pool.run(world, first) || calls != Counts{ 1, 1, 1, 0 } || !unchanged() || exits->load() != 0) {
			return false;
		}

		if (pool.run(world, second) || calls != Counts{ 1, 1, 1, 0, 1, 1, 1, 0 } ||
				!unchanged() || pool.joined() || exits->load() != 0) {
			return false;
		}

		if (!pool.run(world, recovery) || calls != recovered || !requested || !pool.run(world, {}) ||
				world.epoch() != epoch || world.snapshot() != expected ||
				world.events() != std::vector<Event>{ { EventKind::Created, 7, 0 } } || pool.joined()) {
			return false;
		}

		if (explicit_stop) {
			pool.stop();
			if (pool.joined() != workers || exits->load() != workers) {
				return false;
			}
			pool.stop();
			if (pool.joined() != workers || pool.run(world, {}) ||
					pool.run(world, { { Phase::Collect, 1, [&](const Snapshot &) {
						rejected_job_ran = true;
						return Commands{ Destroy{ 7 } };
					} } }) ||
					rejected_job_ran || world.snapshot() != expected) {
				return false;
			}
		}
	}
	// Also prove destruction alone completed thread-local teardown.
	return exits->load() == workers && calls == recovered;
}

} // namespace egp::native_world_test::shutdown_cases

inline bool run_shutdown_cases() {
	for (std::size_t workers : { 1u, 2u }) {
		for (bool explicit_stop : { false, true }) {
			if (!egp::native_world_test::shutdown_cases::exercise(workers, explicit_stop)) {
				std::fprintf(stderr, "shutdown failed (workers=%zu, explicit_stop=%d)\n", workers, int(explicit_stop));
				return false;
			}
		}
	}
	return true;
}
