#pragma once

#include "core/egp_world/runtime_timers.h"
#include "standalone_cases.h"

#include <cstddef>
#include <optional>
#include <vector>

namespace egp::native_world_test::session_timer_rate_cases {

using Count = FixedStep::Count;
using Rows = std::vector<TimerDelivery>;

inline bool pending(const std::optional<TimerCheckpoint> &image, const TimerEvent &event,
		Count tick, Count step, Count remaining) {
	return image && image->world().tick == tick &&
			image->timers() == TimerSnapshot{ tick, step, event.id, { { event, remaining } } };
}

template <typename Runtime>
inline bool quiet(Runtime &runtime, const RuntimeTimers &timers, Count step, Count ticks) {
	for (Count i = 0; i < ticks; ++i) {
		if (!runtime.advance(step) || timers.take_due() != Rows{}) {
			return false;
		}
	}
	return true;
}

inline std::optional<TimedReceiver> reopen(TypeRegistry &types, const TimerCheckpoint &image, std::size_t workers) {
	auto clock = FixedStep::from_completed(image.timers().duration, 1, image.world().tick);
	const auto *identity = clock.get();
	auto receiver = RuntimeTimers::restore_bounded(types, image, clock, workers, {}, 1);
	if (!receiver || !receiver->runtime || clock || &receiver->runtime->clock() != identity ||
			receiver->timers.take_due() != Rows{}) {
		return std::nullopt;
	}
	const auto replay = receiver->timers.capture(*receiver->runtime);
	if (!replay || replay->world() != image.world() || replay->timers() != image.timers()) {
		return std::nullopt;
	}
	return receiver;
}

// Resume one step before the deadline, then reopen the settled branch.
inline bool finish(TypeRegistry &types, const TimerCheckpoint &image, const TimerEvent &event,
		Count tick, Count step, std::size_t workers) {
	auto receiver = reopen(types, image, workers);
	if (!receiver || !receiver->runtime->advance(step - 1) || receiver->timers.take_due() != Rows{} ||
			!receiver->runtime->advance(1) || receiver->timers.capture(*receiver->runtime) ||
			receiver->timers.take_due() != Rows{ { tick, event } } || receiver->timers.take_due() != Rows{}) {
		return false;
	}
	const auto settled = receiver->timers.capture(*receiver->runtime);
	receiver.reset();
	if (!settled || settled->world().tick != tick || settled->timers() != TimerSnapshot{ tick, step, event.id, {} }) {
		return false;
	}
	auto tail = reopen(types, *settled, workers);
	return tail && quiet(*tail->runtime, tail->timers, step, 2);
}

inline bool exercise(std::size_t workers) {
	using standalone_cases::tick_counts;
	const auto draft = standalone_cases::make_draft();
	const auto root = draft.id(standalone_cases::root_key);
	const auto child = draft.id(standalone_cases::child_key);
	TypeRegistry types;
	RuntimeConfig config;
	config.duration = 100;
	config.max_ticks_per_batch = 1;
	config.workers = workers;
	Standalone source;
	if (!root || !child || *root == *child || !types.freeze() ||
			!source.start(draft, standalone_cases::root_key, config)) {
		return false;
	}
	const auto timers = RuntimeTimers::attach_bounded(source, 1);
	const TimerEvent event{ 1, *root, *child, 1, 11 };
	if (!timers || timers->schedule(*root, *child, 1, 11, 50) != event.id) {
		return false;
	}

	// Isolate whole debt from fractional debt. A refusal must retain each.
	if (!source.advance(200) || !tick_counts(source, 2, 1, 1, 0) || timers->change_step(source, 250) ||
			!tick_counts(source, 2, 1, 1, 0) || !source.advance(0) ||
			!pending(timers->capture(source), event, 2, 100, 4800) ||
			!source.advance(50) || !tick_counts(source, 2, 2, 0, 50) || timers->change_step(source, 250) ||
			!tick_counts(source, 2, 2, 0, 50) || !source.advance(50) ||
			!pending(timers->capture(source), event, 3, 100, 4700) || !quiet(source, *timers, 100, 17)) {
		return false;
	}
	const auto saved = timers->capture(source);
	if (!pending(saved, event, 20, 100, 3000) || timers->change_step(source, 0) ||
			timers->change_step(source, 100) || !timers->change_step(source, 250) ||
			!pending(timers->capture(source), event, 20, 250, 3000) ||
			timers->schedule(*root, *child, 1, 12, 1) || !quiet(source, *timers, 250, 11)) {
		return false;
	}
	const auto fast_forward = timers->capture(source);
	source.stop();
	if (!pending(fast_forward, event, 31, 250, 250) || !finish(types, *fast_forward, event, 32, 250, workers)) {
		return false;
	}

	// The same saved 2000 ms must also deliver at 5000 ms without a rate change.
	auto control = reopen(types, *saved, workers);
	if (!control || !quiet(*control->runtime, control->timers, 100, 29) ||
			!control->runtime->advance(100) || control->timers.take_due() != Rows{ { 50, event } }) {
		return false;
	}
	control.reset();

	// 3000 is not divisible by 400. Preserve the final 200 ms across both changes.
	auto fork = reopen(types, *saved, workers);
	if (!fork) {
		return false;
	}
	const auto *identity = &fork->runtime->clock();
	if (timers->change_step(*fork->runtime, 400) || !fork->timers.change_step(*fork->runtime, 400) ||
			&fork->runtime->clock() != identity || identity->duration() != 400 ||
			!quiet(*fork->runtime, fork->timers, 400, 7) ||
			!pending(fork->timers.capture(*fork->runtime), event, 27, 400, 200) ||
			!fork->timers.change_step(*fork->runtime, 100) || &fork->runtime->clock() != identity ||
			identity->duration() != 100 || !pending(fork->timers.capture(*fork->runtime), event, 27, 100, 200) ||
			!quiet(*fork->runtime, fork->timers, 100, 1)) {
		return false;
	}
	const auto last = fork->timers.capture(*fork->runtime);
	fork.reset();
	return pending(last, event, 28, 100, 100) && finish(types, *last, event, 29, 100, workers) &&
			pending(saved, event, 20, 100, 3000);
}

} // namespace egp::native_world_test::session_timer_rate_cases

inline bool run_session_timer_rate_cases() {
	namespace cases = egp::native_world_test::session_timer_rate_cases;
	const bool serial = cases::exercise(1);
	const bool parallel = cases::exercise(2);
	return serial && parallel;
}
