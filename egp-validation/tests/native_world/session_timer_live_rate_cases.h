#pragma once

#include "core/egp_world/runtime_timers.h"
#include "standalone_cases.h"

#include <cstddef>
#include <vector>

namespace egp::native_world_test::session_timer_live_rate_cases {

using Count = FixedStep::Count;
using Rows = std::vector<TimerDelivery>;

inline bool exercise(std::size_t workers) {
	using standalone_cases::tick_counts;
	const auto draft = standalone_cases::make_draft();
	const auto root = draft.id(standalone_cases::root_key);
	const auto child = draft.id(standalone_cases::child_key);
	RuntimeConfig config;
	config.workers = workers;
	config.duration = 100;
	config.max_ticks_per_batch = 1;
	Standalone live, peer;
	if (!root || !child || *root == *child || !live.start(draft, standalone_cases::root_key, config) ||
			!peer.start(draft, standalone_cases::root_key, config)) {
		return false;
	}
	const auto timers = RuntimeTimers::attach_bounded(live, 1);
	const auto other = RuntimeTimers::attach_bounded(peer, 1);
	const TimerEvent event{ 1, *root, *child, 1, 11 };
	if (!timers || !other || timers->schedule(*root, *child, 1, 11, 50) != 1 ||
			other->schedule(*root, *child, 1, 11, 50) != 1) {
		return false;
	}
	const auto pending = [&](Count tick, Count step, Count remaining) {
		const auto image = timers->capture(live);
		return image && image->world().tick == tick && tick_counts(live, tick, tick, 0, 0) &&
				image->timers() == TimerSnapshot{ tick, step, 1, { { event, remaining } } };
	};

	// Equal clock values and deadlines do not make the two owners interchangeable.
	for (Count tick = 1; tick <= 20; ++tick) {
		if (!live.advance(100) || !peer.advance(100)) {
			return false;
		}
	}
	const auto before = other->capture(peer);
	if (!before || before->timers() != TimerSnapshot{ 20, 100, 1, { { event, 3000 } } } ||
			other->change_step(live, 250) || !pending(20, 100, 3000)) {
		return false;
	}
	const auto after = other->capture(peer);
	if (!after || after->timers() != before->timers() || !tick_counts(peer, 20, 20, 0, 0)) {
		return false;
	}
	peer.stop();
	if (other->change_step(live, 250) || !pending(20, 100, 3000) ||
			!timers->change_step(live, 250) || !pending(20, 250, 3000)) {
		return false;
	}

	// Tick 21 must take a full 250 ms. A fractional refusal cannot retime it.
	if (!live.advance(249) || !tick_counts(live, 20, 20, 0, 249) || timers->change_step(live, 100) ||
			!tick_counts(live, 20, 20, 0, 249) || timers->take_due() != Rows{} ||
			!live.advance(1) || !pending(21, 250, 2750)) {
		return false;
	}
	// The one-tick batch leaves tick 23 owed at the changed rate.
	if (!live.advance(500) || !tick_counts(live, 23, 22, 1, 0) || timers->change_step(live, 100) ||
			!tick_counts(live, 23, 22, 1, 0) || !live.advance(0) || !pending(23, 250, 2250)) {
		return false;
	}
	for (Count tick = 24; tick <= 31; ++tick) {
		if (!live.advance(250) || timers->take_due() != Rows{}) {
			return false;
		}
	}
	if (!pending(31, 250, 250) || !live.advance(249) || !tick_counts(live, 31, 31, 0, 249) ||
			timers->take_due() != Rows{} || !live.advance(1) || !tick_counts(live, 32, 32, 0, 0)) {
		return false;
	}

	// Keep the sole delivery unread through another live tick. Only draining
	// may free its credit, and refused admissions must not advance the ID.
	const auto reader = *timers;
	if (timers->capture(live) || timers->change_step(live, 100) || !tick_counts(live, 32, 32, 0, 0) ||
			timers->schedule(*root, *child, 1, 12, 1) || !live.advance(250) ||
			!tick_counts(live, 33, 33, 0, 0) || reader.schedule(*root, *child, 1, 12, 1) ||
			reader.take_due() != Rows{ { 32, event } } || timers->take_due() != Rows{} ||
			timers->schedule(*root, *child, 1, 12, 1) != 2 || !reader.cancel(2)) {
		return false;
	}
	return timers->change_step(live, 100) && live.advance(100) && tick_counts(live, 34, 34, 0, 0) &&
			reader.take_due() == Rows{};
}

} // namespace egp::native_world_test::session_timer_live_rate_cases

inline bool run_session_timer_live_rate_cases() {
	namespace cases = egp::native_world_test::session_timer_live_rate_cases;
	const bool serial = cases::exercise(1);
	const bool parallel = cases::exercise(2);
	return serial && parallel;
}
