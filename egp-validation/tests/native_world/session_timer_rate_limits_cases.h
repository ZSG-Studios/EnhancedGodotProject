#pragma once

#include "core/egp_world/runtime_timers.h"
#include "standalone_cases.h"

#include <limits>
#include <vector>

namespace egp::native_world_test::session_timer_rate_limits_cases {

using Count = FixedStep::Count;
using Rows = std::vector<TimerDelivery>;
inline constexpr Count maximum = (std::numeric_limits<Count>::max)();

inline bool counts(const Standalone &session, Count scheduled, Count completed, Count remainder) {
	return standalone_cases::tick_counts(session, scheduled, completed, scheduled - completed, remainder);
}

inline bool counts(const RestoredRuntime &session, Count scheduled, Count completed, Count remainder) {
	const auto &clock = session.clock();
	return session.running() && clock.duration() == 4 && clock.scheduled() == scheduled &&
			clock.begun() == completed && clock.completed() == completed &&
			clock.outstanding() == scheduled - completed && clock.remainder() == remainder;
}

template <typename Runtime>
inline bool exercise(Runtime &session, const RuntimeTimers &timers, const TimerEvent &event) {
	const auto original = timers.capture(session);
	if (!original || original->world().tick != 1 ||
			original->timers() != TimerSnapshot{ 1, 4, 1, { { event, 12 } } }) {
		return false;
	}
	const auto unchanged = [&]() {
		const auto image = timers.capture(session);
		return counts(session, 1, 1, 0) && image && image->world() == original->world() &&
				image->timers() == original->timers();
	};

	// One free credit. Multiplication would wrap to 4. A delay of four
	// ticks fits the product but exceeds the remaining 12 units.
	if (timers.schedule(event.owner, event.target, 1, 12, maximum / 4 + 2) || !unchanged() ||
			timers.schedule(event.owner, event.target, 1, 12, 4) || !unchanged()) {
		return false;
	}
	// Five fits once, but the pending deadline would be observed after
	// three such steps, beyond the horizon. Keep the exact old deadline.
	if (timers.change_step(session, 5) || !unchanged() || session.advance(13) || !unchanged() ||
			timers.schedule(event.owner, event.target, 1, 12, 1) != 2 || !timers.cancel(2)) {
		return false;
	}

	// Eleven admitted units leave one whole step owed and three partial
	// units. Ignoring either would incorrectly allow two more units.
	if (!session.advance(11) || !counts(session, 3, 2, 3) || timers.take_due() != Rows{} ||
			session.advance(2) || !counts(session, 3, 2, 3) || timers.take_due() != Rows{} ||
			!session.advance(0) || !counts(session, 3, 3, 3) || timers.take_due() != Rows{} ||
			!session.advance(1) || !counts(session, 4, 4, 0) ||
			timers.take_due() != Rows{ { 4, event } } || timers.take_due() != Rows{}) {
		return false;
	}
	if (session.advance(1) || timers.change_step(session, 1) ||
			timers.schedule(event.owner, event.target, 1, 13, 1) || !counts(session, 4, 4, 0)) {
		return false;
	}
	const auto end = timers.capture(session);
	return end && end->world().tick == 4 && end->timers() == TimerSnapshot{ 4, 4, 2, {} };
}

inline bool run() {
	const auto draft = standalone_cases::make_draft();
	const auto owner = draft.id(standalone_cases::root_key);
	const auto target = draft.id(standalone_cases::child_key);
	TypeRegistry types;
	RuntimeConfig config;
	config.duration = maximum - 12;
	config.max_ticks_per_batch = 1;
	config.workers = 1;
	Standalone live;
	if (!owner || !target || *owner == *target || !types.freeze() ||
			!live.start(draft, standalone_cases::root_key, config)) {
		return false;
	}
	const auto timers = RuntimeTimers::attach_bounded(live, 2);
	const TimerEvent event{ 1, *owner, *target, 1, 11 };
	if (!timers || !live.advance(maximum - 12) || !timers->change_step(live, 4) ||
			timers->change_step(live, 13) || !counts(live, 1, 1, 0) ||
			timers->schedule(*owner, *target, 1, 11, 3) != 1) {
		return false;
	}
	const auto saved = timers->capture(live);
	if (!saved || !exercise(live, *timers, event)) {
		return false;
	}
	live.stop();

	// Reconstructing time as tick * current step would incorrectly grant
	// a fresh horizon here. The saved rate boundary must survive reopen.
	auto clock = FixedStep::from_completed(4, 1, 1);
	const auto *identity = clock.get();
	auto receiver = RuntimeTimers::restore_bounded(types, *saved, clock, 1, {}, 2);
	return receiver && receiver->runtime && !clock && &receiver->runtime->clock() == identity &&
			exercise(*receiver->runtime, receiver->timers, event);
}

} // namespace egp::native_world_test::session_timer_rate_limits_cases

inline bool run_session_timer_rate_limits_cases() {
	return egp::native_world_test::session_timer_rate_limits_cases::run();
}
