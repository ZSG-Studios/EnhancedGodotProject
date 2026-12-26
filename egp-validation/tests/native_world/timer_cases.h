#pragma once

#include "core/egp_world/timers.h"

#include <iostream>
#include <limits>
#include <vector>

namespace egp::native_world_test::timer_cases {

using Count = FixedStep::Count;
inline constexpr TimerEvent first{ 1, 1, 3, 1, 7 };
inline constexpr TimerEvent second{ 2, 2, 3, 1, 8 };
inline constexpr TimerEvent third{ 3, 1, 3, 2, 9 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world timers: " << description << '\n';
	}
	return condition;
}

inline bool bindings(World &world) {
	return world.spawn_batch({ { 1, 0, {} }, { 2, 0, {} }, { 3, 0, {} } });
}

inline bool complete(FixedStep &clock, Count elapsed, Count first_tick, Count count) {
	if (!clock.advance(elapsed)) {
		return false;
	}
	for (Count index = 0; index < count; ++index) {
		const Count tick = first_tick + index;
		if (clock.begin_tick() != tick || !clock.complete_tick(tick)) {
			return false;
		}
	}
	return true;
}

inline bool seed(TimerQueue &queue) {
	return queue.schedule(first.owner, first.target, first.version, first.cause, 3) == first.id &&
			queue.schedule(second.owner, second.target, second.version, second.cause, 1) == second.id &&
			queue.schedule(third.owner, third.target, third.version, third.cause, 3) == third.id;
}

inline bool check_expiry_and_rebase() {
	World donor;
	World destination;
	FixedStep clock(10, 3);
	FixedStep batch_clock(10, 3);
	TimerQueue queue(donor, clock);
	TimerQueue batch(donor, batch_clock);
	const std::vector<TimerEvent> empty;
	if (!check(bindings(donor) && bindings(destination) && seed(queue) && seed(batch),
				"schedule out-of-deadline-order timers on real World bindings") ||
			!check(complete(batch_clock, 30, 1, 3) &&
							batch.poll() == std::vector<TimerEvent>{ second, first, third } && batch.poll() == empty,
					"a late poll orders all expired timers by deadline then ID and consumes each once") ||
			!check(complete(clock, 10, 1, 1) && !queue.capture() && queue.schedule(1, 3, 1, 1, 1) == 0 &&
							queue.poll() == std::vector<TimerEvent>{ second } && queue.poll() == empty,
					"first committed tick requires polling before capture and expires only the earliest timer")) {
		return false;
	}

	const auto saved = queue.capture();
	const TimerSnapshot expected{ 1, 10, 3, { { first, 20 }, { third, 20 } } };
	if (!check(saved == expected && complete(clock, 20, 2, 2) &&
						queue.poll() == std::vector<TimerEvent>{ first, third },
				"source capture records remaining duration and its equal deadlines expire in ID order")) {
		return false;
	}

	auto rebased_clock = FixedStep::from_completed(7, 2, 42);
	if (!check(rebased_clock != nullptr, "create a destination clock with a different duration")) {
		return false;
	}
	auto rebased = TimerQueue::restore(destination, *rebased_clock, *saved);
	const TimerSnapshot restored{ 42, 7, 3, expected.pending };
	if (!check(rebased && rebased->capture() == restored, "restore remaining duration under a new World and tick origin")) {
		return false;
	}
	rebased_clock->pause();
	if (!check(rebased_clock->advance(100) && rebased_clock->begin_tick() == 0 &&
						rebased->poll() == empty && rebased->capture() == restored,
				"paused elapsed input consumes no simulation duration")) {
		return false;
	}
	rebased_clock->resume();
	if (!check(complete(*rebased_clock, 14, 43, 2) && rebased->poll() == empty &&
						rebased->capture() == TimerSnapshot{ 44, 7, 3, { { first, 6 }, { third, 6 } } },
				"two seven-unit steps leave six units pending") ||
			!check(complete(*rebased_clock, 7, 45, 1) &&
							rebased->poll() == std::vector<TimerEvent>{ first, third } && rebased->poll() == empty,
					"rebased timers expire once at the first completed barrier after the deadline")) {
		return false;
	}
	const auto drained = rebased->capture();
	if (!check(drained == TimerSnapshot{ 45, 7, 3, {} }, "capture contains no expired events")) {
		return false;
	}
	auto next = TimerQueue::restore(destination, *rebased_clock, *drained);
	return check(next && next->schedule(1, 3, 1, 7, 1) == 4,
			"pending-only snapshot retains the ID high-water mark after expiry");
}

inline bool check_cancellation_and_bindings() {
	World world;
	FixedStep clock(10, 3);
	TimerQueue queue(world, clock);
	if (!check(bindings(world) && seed(queue), "seed cancellation and destruction cases")) {
		return false;
	}
	clock.pause();
	const std::vector<TimerEvent> empty;
	if (!check(queue.cancel(1) && !queue.cancel(1) && queue.cancel_owner(1) == 1 && queue.cancel_owner(1) == 0 &&
						queue.capture() == TimerSnapshot{ 0, 10, 3, { { second, 10 } } } &&
						world.destroy(world.find(1)),
				"individual cancellation and owner teardown work while paused and preserve other owners") ||
			!check(queue.schedule(1, 3, 1, 7, 1) == 0 && queue.schedule(2, 3, 1, 7, 1) == 4 &&
							world.destroy(world.find(3)) && queue.capture() == TimerSnapshot{ 0, 10, 4, {} },
					"missing owners reject admission and a destroyed target removes bindings from capture")) {
		return false;
	}
	clock.resume();
	if (!check(complete(clock, 10, 1, 1) && queue.poll() == empty &&
						queue.capture() == TimerSnapshot{ 1, 10, 4, {} },
				"stale bindings produce no expiry events when due")) {
		return false;
	}
	const auto snapshot = world.snapshot();
	return check(world.restore(snapshot) && !queue.poll() && !queue.capture() &&
							!queue.cancel(4) && queue.schedule(2, 2, 1, 7, 1) == 0,
			"external World epoch change invalidates a queue even when stable IDs survive");
}

inline bool check_rejections() {
	const Count maximum = (std::numeric_limits<Count>::max)();
	World world;
	auto clock = FixedStep::from_completed(2, 1, maximum - 1);
	if (!check(bindings(world) && clock, "seed a clock one step before maximum tick")) {
		return false;
	}
	TimerQueue queue(world, *clock);
	const TimerSnapshot initial{ maximum - 1, 2, 0, {} };
	if (!check(queue.schedule(1, 3, 1, 7, 0) == 0 && queue.schedule(1, 3, 1, 7, maximum) == 0 &&
						queue.schedule(1, 3, 1, 7, 2) == 0 && queue.schedule(1, 3, 0, 7, 1) == 0 &&
						queue.schedule(1, 3, 1, 0, 1) == 0 && queue.capture() == initial,
				"invalid fields, delay multiplication overflow and an unrepresentable deadline consume no ID") ||
			!check(queue.schedule(1, 3, 1, 7, 1) == 1, "the last representable deadline remains admissible")) {
		return false;
	}

	const TimerSnapshot valid{ maximum - 1, 2, 1, { { first, 2 } } };
	auto bad = valid;
	bad.pending[0].event.target = 99;
	if (!check(!TimerQueue::restore(world, *clock, bad) && queue.capture() == valid,
				"restore with a missing target leaves the live queue intact")) {
		return false;
	}
	bad = valid;
	bad.pending.push_back(bad.pending.front());
	if (!check(!TimerQueue::restore(world, *clock, bad) && queue.capture() == valid,
				"restore rejects duplicate pending IDs without changing the source") ||
			!check(clock->advance(2) && clock->begin_tick() == maximum &&
							!queue.capture() && !queue.poll() && !queue.cancel(1) &&
							queue.cancel_owner(1) == 0 && queue.schedule(1, 3, 1, 7, 1) == 0 &&
							!TimerQueue::restore(world, *clock, valid),
					"in-flight clock rejects timer operations without consuming the pending event")) {
		return false;
	}
	return check(clock->complete_tick(maximum) && queue.poll() == std::vector<TimerEvent>{ first } &&
							queue.schedule(1, 3, 1, 7, 1) == 0 &&
							queue.capture() == TimerSnapshot{ maximum, 2, 1, {} },
			"timer expires exactly once at maximum tick and future deadlines are rejected");
}

} // namespace egp::native_world_test::timer_cases

inline bool run_timer_cases() {
	using namespace egp::native_world_test::timer_cases;
	return check_expiry_and_rebase() && check_cancellation_and_bindings() && check_rejections();
}
