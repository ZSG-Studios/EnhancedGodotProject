#pragma once

#include "core/egp_world/runtime_restore.h"

#include <array>
#include <iostream>
#include <limits>
#include <thread>

namespace egp::native_world_test::restore_clock_cases {

using Count = FixedStep::Count;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world restore clock: " << description << '\n';
	}
	return condition;
}

inline bool at(const FixedStep &clock, Count completed, Count scheduled, Count remainder) {
	return clock.completed() == completed && clock.begun() == completed &&
			clock.scheduled() == scheduled && clock.outstanding() == scheduled - completed &&
			clock.remainder() == remainder;
}

struct Trace {
	std::optional<WorldCheckpoint> checkpoint;
	std::vector<Event> events;

	bool operator==(const Trace &) const = default;
};

inline bool check_continuation(TypeRegistry &registry, const WorldCheckpoint &saved, std::size_t workers, Trace &trace) {
	using Call = std::array<Count, 2>;
	std::array<std::vector<Call>, 2> calls;
	std::array<std::thread::id, 2> threads{};
	const auto coordinator = std::this_thread::get_id();
	auto runtime = RestoredRuntime::from_checkpoint(registry, saved, 10, 1, workers, {
		{ Phase::Simulate, 2, [&](const TickInput &input) {
			threads[1] = std::this_thread::get_id();
			calls[1].push_back({ input.tick, input.delta });
			return Commands{ Spawn{ { { input.tick * 10 + 2, 10, {} } } } };
		}, {}, {}, {} },
		{ Phase::Simulate, 1, [&](const TickInput &input) {
			threads[0] = std::this_thread::get_id();
			calls[0].push_back({ input.tick, input.delta });
			return Commands{ Spawn{ { { input.tick * 10 + 1, 10, {} } } } };
		}, {}, {}, {} },
	});
	if (!check(runtime && runtime->running() && runtime->capture() == saved &&
						at(runtime->clock(), 42, 42, 0) && runtime->clock().duration() == 10 &&
						!runtime->clock().paused() && calls[0].empty() && calls[1].empty(),
				"restore tick 42 with zero debt and no dispatch") ||
			!check(runtime->advance(9) && at(runtime->clock(), 42, 42, 9) &&
							runtime->capture() == saved && calls[0].empty() && calls[1].empty(),
					"subtick elapsed time remains pending without dispatch") ||
			!check(runtime->advance(18) && at(runtime->clock(), 43, 44, 7),
					"one tick commits while the batch cap leaves one tick and a fraction pending")) {
		return false;
	}

	const auto paused_checkpoint = runtime->capture();
	const auto paused_events = runtime->world()->events();
	const auto paused_calls = calls;
	runtime->pause();
	if (!check(runtime->advance(100) && runtime->clock().paused() && at(runtime->clock(), 43, 44, 7) &&
						runtime->capture() == paused_checkpoint && runtime->world()->events() == paused_events &&
						calls == paused_calls,
				"pause preserves pending ticks and fractional duration without dispatch")) {
		return false;
	}
	runtime->resume();
	if (!check(!runtime->clock().paused() && runtime->advance(0) && at(runtime->clock(), 44, 44, 7),
				"resume drains the pending tick without new elapsed time") ||
			!check(runtime->advance(3) && at(runtime->clock(), 45, 45, 0),
					"fractional carry dispatches the next tick")) {
		return false;
	}

	const std::vector<Call> expected_calls{ { 43, 10 }, { 44, 10 }, { 45, 10 } };
	WorldCheckpoint expected = saved;
	expected.tick = 45;
	std::vector<Event> expected_events{ { EventKind::Restored, 0, 0 } };
	for (const StableId id : { 431, 432, 441, 442, 451, 452 }) {
		expected.records.push_back({ id, 10, {} });
		expected_events.push_back({ EventKind::Created, id, 10 });
	}
	trace = { runtime->capture(), runtime->world()->events() };
	return check(calls[0] == expected_calls && calls[1] == expected_calls &&
							threads[0] != std::thread::id{} && threads[1] != std::thread::id{} &&
							threads[0] != coordinator && threads[1] != coordinator &&
							((threads[0] == threads[1]) == (workers == 1)),
				   "typed callbacks see each begun tick and duration on the requested worker count") &&
			check(trace.checkpoint == expected && trace.events == expected_events,
					"producer ID orders each tick's commits despite reversed submission");
}

inline bool check_overflow(TypeRegistry &registry, WorldCheckpoint saved) {
	const Count maximum = (std::numeric_limits<Count>::max)();
	saved.tick = maximum - 1;
	std::vector<Count> ticks;
	auto runtime = RestoredRuntime::from_checkpoint(registry, saved, 2, 1, 1, {
		{ Phase::Simulate, 1, [&](const TickInput &input) {
			ticks.push_back(input.tick);
			return Commands{};
		}, {}, {}, {} },
	});
	if (!check(runtime && runtime->advance(1) && at(runtime->clock(), maximum - 1, maximum - 1, 1) &&
						runtime->capture() == saved && ticks.empty(),
				"carry one elapsed unit near the maximum tick")) {
		return false;
	}
	const auto events = runtime->world()->events();
	const auto handle = runtime->world()->find(10);
	const auto unchanged = [&](Count tick, Count remainder) {
		return runtime->running() && at(runtime->clock(), tick, tick, remainder) &&
				runtime->capture() == saved && runtime->world()->events() == events &&
				runtime->world()->find(10) == handle && runtime->world()->alive(handle);
	};
	if (!check(!runtime->advance(3) && unchanged(maximum - 1, 1) && ticks.empty(),
				"overflow from a whole tick plus carry preserves the existing fraction and live state")) {
		return false;
	}
	saved.tick = maximum;
	return check(runtime->advance(1) && unchanged(maximum, 0) && ticks == std::vector<Count>{ maximum },
				   "last legal tick commits exactly once and can be captured") &&
			check(!runtime->advance(2) && unchanged(maximum, 0) && ticks == std::vector<Count>{ maximum },
					"a whole tick beyond the maximum is rejected without dispatch") &&
			check(runtime->advance(1) && unchanged(maximum, 1) &&
							!runtime->advance(1) && unchanged(maximum, 1) && ticks == std::vector<Count>{ maximum },
					"fractional carry beyond the maximum is rejected without losing the fraction");
}

} // namespace egp::native_world_test::restore_clock_cases

inline bool run_restore_clock_cases() {
	using namespace egp;
	using namespace egp::native_world_test::restore_clock_cases;
	const TypeDescriptor type{ 41, "test.key", 1, ValueKind::StableId };
	TypeRegistry registry;
	const WorldCheckpoint saved{ 42, { { 10, 0, {} } }, { { type, { { 10, StableId{ 77 } } } } } };
	if (!check(registry.register_type(type) == RegistrationResult::Added && registry.freeze(),
				"freeze the checkpoint schema")) {
		return false;
	}
	auto mismatched = FixedStep::from_completed(10, 1, 41);
	if (!check(mismatched && mismatched->advance(9), "seed a mismatched clock with pending duration")) {
		return false;
	}
	mismatched->pause();
	const auto *original = mismatched.get();
	Trace serial;
	Trace parallel;
	return check(!RestoredRuntime::create(registry, saved, mismatched, 1, {}) &&
							mismatched.get() == original && at(*mismatched, 41, 41, 9) && mismatched->paused(),
				   "rejected clock handoff keeps caller ownership and all pending state") &&
			check(!RestoredRuntime::from_checkpoint(registry, saved, 0, 1, 1, {}) &&
							!RestoredRuntime::from_checkpoint(registry, saved, 10, 0, 1, {}),
					"zero step or batch cap cannot restore a checkpoint") &&
			check_continuation(registry, saved, 1, serial) && check_continuation(registry, saved, 2, parallel) &&
			check(serial == parallel, "one and two workers produce the same checkpoint and event journal") &&
			check_overflow(registry, saved);
}
