#pragma once

#include "session_timer_rate_cases.h"
#include "session_timer_rejection_cases.h"

#include <cstddef>
#include <limits>
#include <optional>
#include <vector>

namespace egp::native_world_test::session_timer_history_limit_cases {

namespace rate = session_timer_rate_cases;
namespace rejection = session_timer_rejection_cases;
using Count = FixedStep::Count;
using Rows = std::vector<TimerDelivery>;

template <typename Runtime>
inline bool full(Runtime &runtime, const RuntimeTimers &timers, const TimerEvent &event, Count step) {
	const auto before = timers.capture(runtime);
	if (!rate::pending(before, event, 1, step, 500) || timers.change_step(runtime, step == 100 ? 250 : 100) ||
			timers.schedule(event.owner, event.target, 1, 12, 1) || timers.take_due() != Rows{}) {
		return false;
	}
	const auto after = timers.capture(runtime);
	return after && after->world() == before->world() && after->timers() == before->timers();
}

template <typename Runtime>
inline bool deliver(Runtime &runtime, const RuntimeTimers &timers, const TimerEvent &event, Count step) {
	const Count ticks = 500 / step;
	if (!rate::quiet(runtime, timers, step, ticks - 1) || !runtime.advance(step) ||
			timers.schedule(event.owner, event.target, 1, 12, 1) ||
			timers.take_due() != Rows{ { 1 + ticks, event } } || timers.take_due() != Rows{} ||
			timers.schedule(event.owner, event.target, 1, 12, 1) != 2 || !timers.cancel(2)) {
		return false;
	}
	const auto image = timers.capture(runtime);
	return image && image->world().tick == 1 + ticks && image->timers() == TimerSnapshot{ 1 + ticks, step, 2, {} };
}

// Reuse the caller's exact clock after rejecting a history shorter than the image.
inline std::optional<TimedReceiver> reopen_horizon(TypeRegistry &types, const TimerCheckpoint &image,
		std::size_t limit) {
	const rejection::Baseline snapshot{ image.world(), image.timers() };
	auto timer = FixedStep::from_completed(2, 1, image.world().tick);
	if (!timer) {
		return std::nullopt;
	}
	const auto before = rejection::observe_clock(*timer);
	if (RuntimeTimers::restore_bounded_with_history(types, image, timer, 1, {}, 1, 1) ||
			!timer || rejection::observe_clock(*timer) != before || !snapshot.matches(image)) {
		return std::nullopt;
	}
	auto fork = RuntimeTimers::restore_bounded_with_history(types, image, timer, 1, {}, 1, limit);
	if (!fork || !fork->runtime || timer || rejection::observe_clock(fork->runtime->clock()) != before ||
			fork->timers.take_due() != Rows{}) {
		return std::nullopt;
	}
	const auto replay = fork->timers.capture(*fork->runtime);
	if (!replay || !snapshot.matches(*replay)) {
		return std::nullopt;
	}
	return fork;
}

inline bool exhausted(TypeRegistry &types, const TimerCheckpoint &end, const TimerEvent &event, std::size_t limit) {
	auto fork = reopen_horizon(types, end, limit);
	if (!fork) {
		return false;
	}
	auto &runtime = *fork->runtime;
	const auto &timers = fork->timers;
	const auto before = rejection::observe_clock(runtime.clock());
	if (timers.schedule(event.owner, event.target, 1, 13, 1) || timers.change_step(runtime, 1) ||
			runtime.advance(1) || !runtime.advance(0) || timers.take_due() != Rows{} ||
			rejection::observe_clock(runtime.clock()) != before) {
		return false;
	}
	const auto clean = timers.capture(runtime);
	return clean && clean->world() == end.world() && clean->timers() == end.timers();
}

inline bool terminal_history(TypeRegistry &types) {
	const auto draft = standalone_cases::make_draft();
	const auto root = draft.id(standalone_cases::root_key);
	const auto child = draft.id(standalone_cases::child_key);
	RuntimeConfig config;
	config.duration = (std::numeric_limits<Count>::max)() - 4;
	config.max_ticks_per_batch = 1;
	config.workers = 1;
	Standalone source;
	if (!root || !child || *root == *child || !source.start(draft, standalone_cases::root_key, config)) {
		return false;
	}
	const auto view = RuntimeTimers::attach_bounded_with_history(source, 1, 2);
	const TimerEvent event{ 1, *root, *child, 1, 12 };
	if (!view || !source.advance(config.duration) || !view->change_step(source, 4) ||
			view->schedule(*root, *child, 1, 12, 1) != event.id ||
			!rate::pending(view->capture(source), event, 1, 4, 4) || !view->change_step(source, 2)) {
		return false;
	}
	const auto start = view->capture(source);
	source.stop();
	if (!rate::pending(start, event, 1, 2, 4)) {
		return false;
	}
	// With room left, only the third history slot allows this change.
	auto spare = reopen_horizon(types, *start, 3);
	if (!spare || !spare->timers.change_step(*spare->runtime, 1) ||
			!rate::pending(spare->timers.capture(*spare->runtime), event, 1, 1, 4)) {
		return false;
	}
	spare.reset();
	auto fork = reopen_horizon(types, *start, 2);
	if (!fork) {
		return false;
	}
	auto &runtime = *fork->runtime;
	const auto &timers = fork->timers;
	if (timers.change_step(runtime, 1) || runtime.advance(5) ||
			!rate::pending(timers.capture(runtime), event, 1, 2, 4) ||
			!runtime.advance(2) || timers.take_due() != Rows{} ||
			!rate::pending(timers.capture(runtime), event, 2, 2, 2) ||
			!runtime.advance(2) || timers.take_due() != Rows{ { 3, event } } || timers.take_due() != Rows{}) {
		return false;
	}
	const auto end = timers.capture(runtime);
	fork.reset();
	if (!end || end->world().tick != 3 || end->timers() != TimerSnapshot{ 3, 2, event.id, {} }) {
		return false;
	}
	// No elapsed room remains, even with a spare history slot.
	const bool capped = exhausted(types, *end, event, 2);
	const bool uncapped_change = exhausted(types, *end, event, 3);
	return capped && uncapped_change;
}

inline bool recover(TypeRegistry &types, const TimerCheckpoint &saved, const TimerEvent &event) {
	const rejection::Baseline baseline{ saved.world(), saved.timers() };
	auto clock = FixedStep::from_completed(100, 1, 1);
	if (!clock) {
		return false;
	}
	const auto original = rejection::observe_clock(*clock);
	// Returning to duration 100 did not erase either same-tick change.
	if (RuntimeTimers::restore_bounded_with_history(types, saved, clock, 1, {}, 1, 1) ||
			!clock || rejection::observe_clock(*clock) != original || !baseline.matches(saved)) {
		return false;
	}
	auto exact = RuntimeTimers::restore_bounded_with_history(types, saved, clock, 1, {}, 1, 2);
	if (!exact || !exact->runtime || clock || rejection::observe_clock(exact->runtime->clock()) != original ||
			!full(*exact->runtime, exact->timers, event, 100) || !deliver(*exact->runtime, exact->timers, event, 100)) {
		return false;
	}
	exact.reset();

	auto other = FixedStep::from_completed(100, 1, 1);
	const auto *identity = other.get();
	auto extra = RuntimeTimers::restore_bounded_with_history(types, saved, other, 1, {}, 1, 3);
	if (!extra || !extra->runtime || other || &extra->runtime->clock() != identity ||
			!extra->timers.change_step(*extra->runtime, 250) || !full(*extra->runtime, extra->timers, event, 250) ||
			!deliver(*extra->runtime, extra->timers, event, 250)) {
		return false;
	}
	extra.reset();
	if (!terminal_history(types)) {
		return false;
	}

	// The original event-only restore has no inherited history ceiling.
	auto ordinary = rate::reopen(types, saved, 1);
	return ordinary && ordinary->timers.change_step(*ordinary->runtime, 250) &&
			ordinary->timers.change_step(*ordinary->runtime, 100) &&
			deliver(*ordinary->runtime, ordinary->timers, event, 100) && baseline.matches(saved);
}

inline bool exercise(std::optional<std::size_t> limit) {
	const auto draft = standalone_cases::make_draft();
	const auto owner = draft.id(standalone_cases::root_key);
	const auto target = draft.id(standalone_cases::child_key);
	RuntimeConfig config;
	config.duration = 100;
	config.max_ticks_per_batch = 1;
	config.workers = 1;
	Standalone live;
	if (!owner || !target || *owner == *target || !live.start(draft, standalone_cases::root_key, config)) {
		return false;
	}
	const auto timers = limit ? RuntimeTimers::attach_bounded_with_history(live, 1, *limit) :
								RuntimeTimers::attach_bounded(live, 1);
	const TimerEvent event{ 1, *owner, *target, 1, 11 };
	if (!timers || !live.advance(100) || timers->schedule(*owner, *target, 1, 11, 5) != event.id) {
		return false;
	}
	Count step = 100;
	for (std::size_t i = 0; i < limit.value_or(4); ++i) {
		step = step == 100 ? 250 : 100;
		if (!timers->change_step(live, step) || !rate::pending(timers->capture(live), event, 1, step, 500)) {
			return false;
		}
	}
	if (limit && !full(live, *timers, event, step)) {
		return false;
	}
	const auto saved = timers->capture(live);
	if (!rate::pending(saved, event, 1, step, 500) || !deliver(live, *timers, event, step)) {
		return false;
	}
	live.stop();
	if (limit != 2) {
		return true;
	}
	TypeRegistry types;
	return types.freeze() && recover(types, *saved, event);
}

} // namespace egp::native_world_test::session_timer_history_limit_cases

inline bool run_session_timer_history_limit_cases() {
	namespace cases = egp::native_world_test::session_timer_history_limit_cases;
	const bool zero = cases::exercise(0);
	const bool one = cases::exercise(1);
	const bool two = cases::exercise(2);
	const bool three = cases::exercise(3);
	const bool ordinary = cases::exercise(std::nullopt);
	return zero && one && two && three && ordinary;
}
