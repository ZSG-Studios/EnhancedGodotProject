#pragma once

#include "core/egp_world/tick_schedule.h"

#include <array>
#include <iostream>
#include <thread>

namespace egp::native_world_test::tick_cases {

using Count = FixedStep::Count;

struct Stamp {
	Count tick;
	Count delta;
	Snapshot snapshot;

	bool operator==(const Stamp &) const = default;
};

using Trace = std::vector<Stamp>;

struct Run {
	Trace before;
	Trace dependent;
	std::array<Trace, 2> readers;
	std::vector<Snapshot> legacy;
	Snapshot final_snapshot;
	std::vector<Event> journal;
	std::uint64_t hash = 0;

	bool operator==(const Run &) const = default;
};

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world tick: " << description << '\n';
	}
	return condition;
}

inline void record(Trace &trace, const TickInput &input) {
	trace.push_back({ input.tick, input.delta, input.snapshot });
}

inline bool closed(const WorldRuntime &runtime) {
	return !runtime.running() && !runtime.world() && !runtime.clock() && !runtime.registry() && !runtime.components();
}

inline bool run_success(std::size_t workers, Run &run) {
	std::array<std::thread::id, 2> reader_threads{};
	const auto coordinator = std::this_thread::get_id();
	WorldRuntime runtime;
	RuntimeConfig config;
	config.workers = workers;
	config.duration = 10;
	config.max_ticks_per_batch = 2;
	config.systems.push_back({
		{ Phase::Publish, 20, [&](const Snapshot &snapshot) {
			run.legacy.push_back(snapshot);
			return Commands{};
		} },
		{ local_position_type_id }, {}, {},
	});

	const std::vector<TickSystem> systems{
		{ Phase::Decide, 2, [&](const TickInput &input) {
			reader_threads[1] = std::this_thread::get_id();
			record(run.readers[1], input);
			return Commands{};
		}, { local_position_type_id }, {}, {} },
		{ Phase::Prepare, 5, [&](const TickInput &input) {
			record(run.dependent, input);
			return Commands{};
		}, { local_position_type_id }, {}, { 9 } },
		{ Phase::Prepare, 9, [&](const TickInput &input) {
			record(run.before, input);
			if (input.tick == 2) {
				return Commands{ Restore{ { { 1, 0, { 9, 0, 0 } } } } };
			}
			return Commands{ Spawn{ { { input.tick, 0, { 2, 0, 0 } } } } };
		}, {}, { parent_type_id, local_position_type_id }, {} },
		{ Phase::Decide, 1, [&](const TickInput &input) {
			reader_threads[0] = std::this_thread::get_id();
			record(run.readers[0], input);
			return Commands{};
		}, { local_position_type_id }, {}, {} },
	};
	if (!check(start_tick_schedule(runtime, config, systems) && runtime.world() && runtime.clock(),
					"start typed and legacy jobs in one runtime")) {
		return false;
	}
	const auto initial_epoch = runtime.world()->epoch();
	const Snapshot first{ { 1, 0, { 2, 0, 0 } } };
	const Snapshot restored{ { 1, 0, { 9, 0, 0 } } };
	const Snapshot final{ { 1, 0, { 9, 0, 0 } }, { 3, 0, { 2, 0, 0 } } };
	if (!check(runtime.advance(9) && runtime.clock()->begun() == 0 && runtime.clock()->remainder() == 9 &&
					run.before.empty() && run.dependent.empty() && run.readers[0].empty() &&
					run.readers[1].empty() && run.legacy.empty(),
					"sub-tick elapsed time dispatches no jobs") ||
			!check(runtime.advance(26) && runtime.clock()->scheduled() == 3 && runtime.clock()->begun() == 2 &&
					runtime.clock()->completed() == 2 && runtime.clock()->outstanding() == 1 &&
					runtime.clock()->remainder() == 5 && runtime.world()->epoch() != initial_epoch &&
					runtime.world()->snapshot() == restored && run.before.size() == 2 && run.dependent.size() == 2 &&
					run.readers[0].size() == 2 && run.readers[1].size() == 2 && run.legacy.size() == 2,
					"batch limit defers tick three and tick two restores into a fresh epoch") ||
			!check(runtime.advance(0) && runtime.clock()->begun() == 3 && runtime.clock()->completed() == 3 &&
					runtime.clock()->outstanding() == 0 && runtime.clock()->remainder() == 5,
					"zero elapsed drains existing debt without losing the time remainder")) {
		return false;
	}

	run.final_snapshot = runtime.world()->snapshot();
	run.journal = runtime.world()->events();
	run.hash = runtime.world()->state_hash();
	const Trace expected_before{ { 1, 10, {} }, { 2, 10, first }, { 3, 10, restored } };
	const Trace expected_after{ { 1, 10, first }, { 2, 10, restored }, { 3, 10, final } };
	const std::vector<Event> expected_journal{
		{ EventKind::Created, 1, 0 }, { EventKind::Restored, 0, 0 }, { EventKind::Created, 3, 0 },
	};
	runtime.stop();
	return check(closed(runtime) && run.before == expected_before && run.dependent == expected_after &&
					run.readers[0] == expected_after && run.readers[1] == expected_after &&
					run.legacy == std::vector<Snapshot>{ first, restored, final },
					"all stages observe exact stamps and snapshots, including the same-phase dependency") &&
			check(run.final_snapshot == final && run.journal == expected_journal,
					"command journal and final state match the committed tick sequence") &&
			check(reader_threads[0] != std::thread::id{} && reader_threads[1] != std::thread::id{} &&
					reader_threads[0] != coordinator && reader_threads[1] != coordinator &&
					((reader_threads[0] == reader_threads[1]) == (workers == 1)),
					"the shared Decide stage ran on the requested number of actual workers");
}

inline bool check_terminal_failure(std::size_t workers, Commands invalid, const char *description) {
	Trace before;
	Trace after;
	WorldRuntime runtime;
	RuntimeConfig config;
	config.workers = workers;
	config.duration = 10;
	config.max_ticks_per_batch = 2;
	const std::vector<TickSystem> systems{
		{ Phase::Prepare, 1, [&](const TickInput &input) {
			record(before, input);
			if (input.tick == 2) {
				return invalid;
			}
			return Commands{ Spawn{ { { input.tick, 0, { 2, 0, 0 } } } } };
		}, {}, { local_position_type_id }, {} },
		{ Phase::Prepare, 2, [&](const TickInput &input) {
			record(after, input);
			return Commands{};
		}, { local_position_type_id }, {}, { 1 } },
	};
	const Snapshot first{ { 1, 0, { 2, 0, 0 } } };
	return check(start_tick_schedule(runtime, config, systems) && runtime.advance(9) && before.empty() && after.empty(),
				   "start the failure case without dispatching a partial tick") &&
			check(!runtime.advance(26) && closed(runtime) && !runtime.advance(0) &&
					before == Trace{ { 1, 10, {} }, { 2, 10, first } } &&
					after == Trace{ { 1, 10, first } }, description);
}

inline bool check_invalid_start() {
	std::size_t calls = 0;
	const TickSystem typed{ Phase::Prepare, 1, [&](const TickInput &) {
		++calls;
		return Commands{};
	}, {}, {}, {} };
	WorldRuntime missing_callback;
	WorldRuntime duplicate;
	WorldRuntime invalid_duration;
	RuntimeConfig duplicate_config;
	duplicate_config.systems.push_back({
		{ Phase::Publish, 1, [&](const Snapshot &) {
			++calls;
			return Commands{};
		} },
		{}, {}, {},
	});
	RuntimeConfig no_step;
	no_step.duration = 0;
	return check(!start_tick_schedule(missing_callback, {}, { TickSystem{ Phase::Prepare, 1, {}, {}, {}, {} } }) &&
					closed(missing_callback) && !missing_callback.advance(10), "missing typed callback rejects startup") &&
			check(!start_tick_schedule(duplicate, duplicate_config, { typed }) && closed(duplicate) && !duplicate.advance(10),
					"duplicate producer across typed and legacy declarations rejects startup") &&
			check(!start_tick_schedule(invalid_duration, no_step, { typed }) &&
					closed(invalid_duration) && !invalid_duration.advance(10) && calls == 0,
					"zero configured delta rejects startup before callbacks");
}

} // namespace egp::native_world_test::tick_cases

inline bool run_tick_cases() {
	using namespace egp::native_world_test::tick_cases;
	Run serial;
	Run parallel;
	const egp::Commands refused{ egp::Destroy{ 99 } };
	const egp::Commands mixed{
		egp::Restore{ { { 1, 0, { 9, 0, 0 } } } },
		egp::Spawn{ { { 2, 0, { 2, 0, 0 } } } },
	};
	return run_success(1, serial) && run_success(2, parallel) &&
			check(serial == parallel, "one and two workers yield identical traces, snapshots, journals and hashes") &&
			check_terminal_failure(1, refused, "one worker closes on command refusal before any later stage or retry") &&
			check_terminal_failure(2, refused, "two workers close on command refusal before any later stage or retry") &&
			check_terminal_failure(1, mixed, "one worker rejects a mixed restore stage before any later stage or retry") &&
			check_terminal_failure(2, mixed, "two workers reject a mixed restore stage before any later stage or retry") &&
			check_invalid_start();
}
