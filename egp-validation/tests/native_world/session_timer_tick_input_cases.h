#pragma once

#include "core/egp_world/runtime_timers.h"
#include "standalone_cases.h"

#include <cstddef>
#include <vector>

namespace egp::native_world_test::session_timer_tick_input_cases {

using Count = FixedStep::Count;
using Rows = std::vector<TimerDelivery>;

inline bool observe(TypeRegistry &types, const TimerCheckpoint &saved, const TimerEvent &event,
		std::size_t workers, bool change) {
	// One producer writes these scalars. The coordinator reads only after join.
	Count calls = 0, tick = 0, delta = 0;
	const TickSystem probe{ Phase::Simulate, 1, [&](const TickInput &input) {
		++calls;
		tick = input.tick;
		delta = input.delta;
		return Commands{};
	}, {}, {}, {} };
	auto clock = FixedStep::from_completed(100, 1, 20);
	const auto *identity = clock.get();
	auto receiver = RuntimeTimers::restore_bounded(types, saved, clock, workers, { probe }, 1);
	if (!receiver || !receiver->runtime || clock || &receiver->runtime->clock() != identity) {
		return false;
	}
	auto &runtime = *receiver->runtime;
	const auto &timers = receiver->timers;
	const Count step = change ? 250 : 100;
	const Count deadline = change ? 32 : 50;
	// The second fork requests the same change with 99 ms already accrued.
	if ((!change && !runtime.advance(99)) || timers.change_step(runtime, 250) != change ||
			&runtime.clock() != identity || runtime.clock().duration() != step ||
			(change && !runtime.advance(249)) || runtime.clock().remainder() != step - 1 ||
			runtime.clock().completed() != 20 || calls || timers.take_due() != Rows{}) {
		return false;
	}

	for (Count next = 21; next <= deadline; ++next) {
		if (!runtime.advance(next == 21 ? 1 : step) || &runtime.clock() != identity ||
				runtime.clock().completed() != next || calls != next - 20 || tick != next || delta != step) {
			return false;
		}
		if (next == deadline) {
			return timers.take_due() == Rows{ { deadline, event } } && timers.take_due() == Rows{};
		}
		if (timers.take_due() != Rows{}) {
			return false;
		}
	}
	return false;
}

inline bool exercise(std::size_t workers) {
	const auto draft = standalone_cases::make_draft();
	const auto root = draft.id(standalone_cases::root_key);
	const auto child = draft.id(standalone_cases::child_key);
	TypeRegistry types;
	RuntimeConfig config;
	config.duration = 100;
	config.max_ticks_per_batch = 1;
	config.workers = workers;
	Standalone source;
	if (!root || !child || !types.freeze() || !source.start(draft, standalone_cases::root_key, config)) {
		return false;
	}
	const auto timers = RuntimeTimers::attach_bounded(source, 1);
	const TimerEvent event{ 1, *root, *child, 1, 11 };
	if (!timers || timers->schedule(*root, *child, 1, 11, 50) != event.id) {
		return false;
	}
	for (Count i = 0; i < 20; ++i) {
		if (!source.advance(100)) {
			return false;
		}
	}
	const auto saved = timers->capture(source);
	source.stop();
	return saved && saved->world().tick == 20 && saved->timers() == TimerSnapshot{ 20, 100, 1, { { event, 3000 } } } &&
			observe(types, *saved, event, workers, true) && observe(types, *saved, event, workers, false);
}

} // namespace egp::native_world_test::session_timer_tick_input_cases

inline bool run_session_timer_tick_input_cases() {
	namespace cases = egp::native_world_test::session_timer_tick_input_cases;
	const bool serial = cases::exercise(1);
	const bool parallel = cases::exercise(2);
	return serial && parallel;
}
