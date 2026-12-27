#pragma once

#include "session_timer_rate_cases.h"

#include <limits>
#include <optional>
#include <vector>

namespace egp::native_world_test::session_timer_terminal_cases {

namespace rate = session_timer_rate_cases;
using Count = FixedStep::Count;
using Rows = std::vector<TimerDelivery>;

inline bool settled(const Standalone &session, Count tick) {
	return session.running() && standalone_cases::tick_counts(session, tick, tick, 0, 0);
}

inline bool settled(const RestoredRuntime &session, Count tick) {
	const auto &clock = session.clock();
	return session.running() && !clock.paused() && clock.scheduled() == tick && clock.begun() == tick &&
			clock.completed() == tick && !clock.outstanding() && !clock.remainder();
}

template <typename Runtime>
inline bool unchanged(Runtime &session, const RuntimeTimers &timers, const TimerCheckpoint &expected) {
	const auto image = timers.capture(session);
	return image && settled(session, expected.world().tick) && image->world() == expected.world() &&
			image->timers() == expected.timers() && timers.take_due() == Rows{};
}

template <typename Runtime>
inline std::optional<TimerCheckpoint> finish(Runtime &session, const RuntimeTimers &timers,
		const TimerCheckpoint &start, const TimerEvent &event) {
	// Three units fit the elapsed counter, but the trailing unit could never complete a step.
	if (!unchanged(session, timers, start) || session.advance(3) || !unchanged(session, timers, start)) {
		return std::nullopt;
	}
	if (!session.advance(2) || !settled(session, 2) || timers.capture(session) ||
			timers.take_due() != Rows{ { 2, event } } || timers.take_due() != Rows{}) {
		return std::nullopt;
	}
	const auto delivered = timers.capture(session);
	if (!delivered || delivered->world().tick != 2 || delivered->timers() != TimerSnapshot{ 2, 2, event.id, {} } ||
			!timers.change_step(session, 1) || !settled(session, 2) || !session.advance(1) ||
			!settled(session, 3) || timers.take_due() != Rows{}) {
		return std::nullopt;
	}
	const auto end = timers.capture(session);
	if (!end || end->world().tick != 3 || end->timers() != TimerSnapshot{ 3, 1, event.id, {} } ||
			session.advance(1) || !unchanged(session, timers, *end)) {
		return std::nullopt;
	}
	return end;
}

inline bool exhausted(TypeRegistry &types, const TimerCheckpoint &end, const TimerEvent &event) {
	auto tail = rate::reopen(types, end, 1);
	if (!tail) {
		return false;
	}
	auto &runtime = *tail->runtime;
	const auto &timers = tail->timers;
	return unchanged(runtime, timers, end) && !runtime.advance(1) && !timers.change_step(runtime, 2) &&
			!timers.schedule(event.owner, event.target, 1, 12, 1) && runtime.advance(0) &&
			unchanged(runtime, timers, end);
}

inline bool run() {
	const auto draft = standalone_cases::make_draft();
	const auto owner = draft.id(standalone_cases::root_key);
	const auto target = draft.id(standalone_cases::child_key);
	TypeRegistry types;
	RuntimeConfig config;
	config.duration = (std::numeric_limits<Count>::max)() - 3;
	config.max_ticks_per_batch = 1;
	config.workers = 1;
	Standalone live;
	if (!owner || !target || *owner == *target || !types.freeze() ||
			!live.start(draft, standalone_cases::root_key, config)) {
		return false;
	}
	const auto timers = RuntimeTimers::attach_bounded(live, 1);
	const TimerEvent event{ 1, *owner, *target, 1, 11 };
	if (!timers || !live.advance(config.duration) || !settled(live, 1) || !timers->change_step(live, 1) ||
			timers->schedule(*owner, *target, 1, 11, 2) != event.id ||
			!rate::pending(timers->capture(live), event, 1, 1, 2) || !timers->change_step(live, 2)) {
		return false;
	}
	const auto start = timers->capture(live);
	if (!rate::pending(start, event, 1, 2, 2)) {
		return false;
	}
	const auto live_end = finish(live, *timers, *start, event);
	live.stop();
	auto fork = rate::reopen(types, *start, 1);
	if (!fork) {
		return false;
	}
	const auto restored_end = finish(*fork->runtime, fork->timers, *start, event);
	fork.reset();
	const bool live_clean = live_end && exhausted(types, *live_end, event);
	const bool restored_clean = restored_end && exhausted(types, *restored_end, event);
	return live_clean && restored_clean && live_end->world() == restored_end->world() &&
			live_end->timers() == restored_end->timers();
}

} // namespace egp::native_world_test::session_timer_terminal_cases

inline bool run_session_timer_terminal_cases() {
	return egp::native_world_test::session_timer_terminal_cases::run();
}
