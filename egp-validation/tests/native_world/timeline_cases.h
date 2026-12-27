#pragma once

#include "core/egp_world/step_timeline.h"

#include <iostream>
#include <limits>
#include <vector>

namespace egp::native_world_test::timeline_cases {

using Count = StepTimeline::Count;
inline const std::vector<TimerEvent> no_events;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world timeline: " << description << '\n';
	}
	return condition;
}

inline bool complete(StepTimeline &timeline, Count elapsed, Count first, Count count) {
	if (!timeline.advance(elapsed)) {
		return false;
	}
	for (Count index = 0; index < count; ++index) {
		const Count tick = first + index;
		if (timeline.begin_tick() != tick || !timeline.complete_tick(tick)) {
			return false;
		}
	}
	return timeline.begin_tick() == 0;
}

inline bool check_five_seconds() {
	World world;
	StepTimeline control(world, 100, 64);
	const TimerEvent first{ 1, 1, 3, 1, 7 };
	const TimerEvent earlier{ 2, 1, 3, 1, 8 };
	const TimerEvent tied{ 3, 1, 3, 1, 9 };
	const std::vector<TimerEvent> order{ earlier, first, tied };
	if (!check(world.spawn_batch({ { 1, 0, {} }, { 3, 0, {} } }) && control.valid() &&
						control.schedule(1, 3, 1, 7, 5000) == 1 &&
						control.schedule(1, 3, 1, 8, 4999) == 2 &&
						control.schedule(1, 3, 1, 9, 5000) == 3,
				"schedule three active deadlines in integer milliseconds") ||
			!check(complete(control, 2000, 1, 20) && control.poll() == no_events,
					"advance exactly two seconds at the initial step without firing")) {
		return false;
	}
	const auto saved = control.capture();
	const TimerSnapshot pending{ 20, 100, 3, { { earlier, 2999 }, { first, 3000 }, { tied, 3000 } } };
	if (!check(saved == TimelineSnapshot{ pending, 2000, false, {} }, "capture exact pending durations and tick identity")) {
		return false;
	}

	auto changed = StepTimeline::restore(world, 64, *saved);
	if (!check(changed && changed->capture() == saved, "restore the pending events into an independent timeline")) {
		return false;
	}
	changed->pause();
	const std::vector<StepChange> history{ { 20, 2000, 100, 250 } };
	const TimelineSnapshot paused{ { 20, 250, 3, pending.pending }, 2000, true, history };
	if (!check(changed->change_step(250) && changed->capture() == paused &&
						complete(*changed, 9000, 21, 0) && changed->poll() == no_events && changed->capture() == paused,
				"paused rate change preserves pending events and elapsed input does not advance simulation") ||
			!check(!changed->change_step(0) && !changed->change_step(250) && changed->capture() == paused,
					"zero and unchanged rates preserve the current clock, pending events and change history")) {
		return false;
	}

	auto inconsistent = paused;
	++inconsistent.changes.front().simulated;
	if (!check(!StepTimeline::restore(world, 64, inconsistent) && changed->capture() == paused,
				"a history with an inconsistent elapsed total is rejected without touching the live timeline")) {
		return false;
	}

	changed->resume();
	const TimelineSnapshot before_due{
		{ 31, 250, 3, { { earlier, 249 }, { first, 250 }, { tied, 250 } } }, 4750, false, history
	};
	return check(complete(*changed, 2750, 21, 11) && changed->poll() == no_events &&
							changed->capture() == before_due,
				   "at 4750 milliseconds every deadline is still pending") &&
			check(complete(*changed, 250, 32, 1) && changed->simulated() == 5000 &&
							changed->clock().completed() == 32 && changed->poll() == order &&
							changed->poll() == no_events,
					"the first barrier at five seconds delivers exact deadline and ID order once") &&
			check(complete(control, 3000, 21, 30) && control.simulated() == 5000 &&
							control.clock().completed() == 50 && control.poll() == order && control.poll() == no_events,
					"the unchanged-rate control delivers the same events at five seconds under a different tick");
}

inline bool check_pending_rate_rejection() {
	World world;
	StepTimeline timeline(world, 10, 1);
	return check(complete(timeline, 25, 1, 1) && timeline.poll() == no_events &&
							timeline.clock().outstanding() == 1 && timeline.clock().remainder() == 5 &&
							!timeline.change_step(20) && !timeline.capture() &&
							timeline.clock().duration() == 10 && timeline.clock().outstanding() == 1 &&
							timeline.clock().remainder() == 5 && timeline.changes().empty(),
				   "rate change rejects pending debt without losing elapsed input") &&
			check(complete(timeline, 0, 2, 1) && timeline.poll() == no_events &&
							timeline.clock().outstanding() == 0 && timeline.clock().remainder() == 5 &&
							!timeline.change_step(20) && timeline.clock().duration() == 10 &&
							timeline.clock().remainder() == 5 && timeline.changes().empty(),
					"rate change also rejects a nonzero remainder after draining debt") &&
			check(complete(timeline, 5, 3, 1) && timeline.poll() == no_events && timeline.change_step(20) &&
							timeline.capture() == TimelineSnapshot{ { 3, 20, 0, {} }, 30, false, { { 3, 30, 10, 20 } } },
					"the same rate change succeeds after the fraction is consumed and the tick is polled");
}

inline bool check_overflow() {
	const Count maximum = (std::numeric_limits<Count>::max)();
	World world;
	StepTimeline invalid(world, 0, 1);
	if (!check(world.alive(world.create(1)) && !invalid.valid() && !invalid.advance(1) && !invalid.capture(),
				"zero duration cannot start a valid timeline")) {
		return false;
	}
	const TimelineSnapshot seed{ { maximum - 1, 1, 0, {} }, maximum - 1, false, {} };
	auto timeline = StepTimeline::restore(world, 1, seed);
	const TimerEvent due{ 1, 1, 1, 1, 7 };
	const TimelineSnapshot before{ { maximum - 1, 1, 1, { { due, 1 } } }, maximum - 1, false, {} };
	if (!check(timeline && !timeline->schedule(1, 1, 1, 7, 2) &&
						timeline->schedule(1, 1, 1, 7, 1) == 1 && timeline->capture() == before,
				"overflowing deadline leaves the last legal deadline and first ID available") ||
			!check(!timeline->change_step(2) && !timeline->advance(2) && timeline->capture() == before,
					"unreachable observation barrier and elapsed overflow preserve the captured timeline") ||
			!check(timeline->advance(1) && !timeline->advance(1) && timeline->clock().outstanding() == 1 &&
							timeline->begin_tick() == maximum && !timeline->change_step(2) &&
							timeline->complete_tick(maximum),
					"overflow with outstanding work and rate changes in flight preserve the final legal tick")) {
		return false;
	}
	const TimelineSnapshot endpoint{ { maximum, 1, 1, {} }, maximum, false, {} };
	return check(timeline->poll() == std::vector<TimerEvent>{ due } && timeline->poll() == no_events &&
							!timeline->advance(1) && timeline->capture() == endpoint,
			"the final deadline fires once without wrapping simulated duration or tick identity");
}

inline bool check_empty_queue_horizon() {
	const Count maximum = (std::numeric_limits<Count>::max)();
	World world;
	StepTimeline timeline(world, maximum - 1, 1);
	const TimelineSnapshot before{ { 1, maximum - 1, 0, {} }, maximum - 1, false, {} };
	if (!check(complete(timeline, maximum - 1, 1, 1) && timeline.poll() == no_events &&
						timeline.capture() == before,
				"settle an empty timeline with exactly one unit left")) {
		return false;
	}
	if (!check(!timeline.change_step(2) && timeline.capture() == before && timeline.changes().empty(),
				"an empty queue refuses a step that cannot complete and keeps its original history")) {
		return false;
	}

	const TimelineSnapshot retried{ { 1, 1, 0, {} }, maximum - 1, false,
		{ { 1, maximum - 1, maximum - 1, 1 } } };
	const TimelineSnapshot exhausted{ { 2, 1, 0, {} }, maximum, false, retried.changes };
	return check(timeline.change_step(1) && timeline.capture() == retried &&
							complete(timeline, 1, 2, 1) && timeline.poll() == no_events &&
							timeline.valid() && timeline.capture() == exhausted,
				   "retry at the last reachable step and capture exact exhausted history");
}

inline bool check_final_fraction_rejection() {
	const Count maximum = (std::numeric_limits<Count>::max)();
	World world;
	StepTimeline timeline(world, maximum - 3, 1);
	const TimelineSnapshot before{ { 1, 2, 0, {} }, maximum - 3, false,
		{ { 1, maximum - 3, maximum - 3, 2 } } };
	if (!check(complete(timeline, maximum - 3, 1, 1) && timeline.poll() == no_events &&
						timeline.change_step(2) && timeline.capture() == before,
				"settle at a legal two-unit rate with three units left") ||
			!check(!timeline.advance(3) && timeline.capture() == before && timeline.poll() == no_events,
					"a final fractional advance refuses before changing a clean capture")) {
		return false;
	}

	if (!check(timeline.advance(1) && timeline.begin_tick() == 0 && timeline.clock().remainder() == 1 &&
						!timeline.advance(2) && timeline.clock().remainder() == 1 &&
						timeline.clock().completed() == 1 && timeline.clock().outstanding() == 0 &&
						timeline.clock().duration() == 2 && timeline.simulated() == maximum - 3 &&
						timeline.changes() == before.changes && !timeline.capture() &&
						timeline.poll() == no_events,
				"preserve a recoverable fraction when a later input would strand it")) {
		return false;
	}

	const TimelineSnapshot settled{ { 2, 2, 0, {} }, maximum - 1, false, before.changes };
	const TimelineSnapshot exhausted{ { 3, 1, 0, {} }, maximum, false,
		{ { 1, maximum - 3, maximum - 3, 2 }, { 2, maximum - 1, 2, 1 } } };
	if (!check(complete(timeline, 1, 2, 1) && timeline.poll() == no_events &&
						timeline.capture() == settled,
				"retry only enough elapsed input to settle at the last two-unit barrier") ||
			!check(timeline.change_step(1) && complete(timeline, 1, 3, 1) && timeline.poll() == no_events &&
							timeline.valid() && timeline.capture() == exhausted,
					"a final one-unit step reaches the horizon with a valid capture")) {
		return false;
	}

	auto reopened = StepTimeline::restore(world, 1, exhausted);
	return check(reopened && reopened->valid() && reopened->capture() == exhausted &&
							!reopened->advance(1) && !reopened->change_step(2) && reopened->begin_tick() == 0 &&
							reopened->poll() == no_events && reopened->capture() == exhausted,
				   "reopen the exhausted capture without permitting a successor or altering history");
}

} // namespace egp::native_world_test::timeline_cases

inline bool run_timeline_cases() {
	using namespace egp::native_world_test::timeline_cases;
	const bool original = check_five_seconds() && check_pending_rate_rejection() && check_overflow();
	const bool empty_queue = check_empty_queue_horizon();
	const bool final_fraction = check_final_fraction_rejection();
	return original && empty_queue && final_fraction;
}
