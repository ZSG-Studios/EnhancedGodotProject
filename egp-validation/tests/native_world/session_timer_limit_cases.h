#pragma once

#include "core/egp_world/runtime_timers.h"
#include "standalone_cases.h"

#include <optional>
#include <vector>

namespace egp::native_world_test::session_timer_limit_cases {

namespace fixture = standalone_cases;

// Both owners begin at completed tick 1 with IDs 1 and 2 pending.
template <typename Runtime>
inline bool exercise_limit(Runtime &runtime, const RuntimeTimers &timers, StableId owner, StableId target,
		TypeRegistry &registry) {
	const auto shared = timers;
	if (timers.schedule(owner, target, 1, 13, 2) != 0 || !shared.cancel(2) || timers.cancel(2) ||
			timers.schedule(owner, target, 1, 13, 2) != 3) {
		return false;
	}
	const TimerEvent early{ 1, owner, target, 1, 11 };
	const TimerEvent late{ 3, owner, target, 1, 13 };
	const auto refilled = shared.capture(runtime);
	if (!refilled || refilled->timers() != TimerSnapshot{ 1, 10, 3, { { early, 10 }, { late, 20 } } }) {
		return false;
	}

	// P=1,U=1 and then P=0,U=2. Neither expiration nor a silent tick returns credit.
	if (!runtime.advance(10) || shared.cancel(1) || timers.capture(runtime) ||
			shared.schedule(owner, target, 1, 14, 1) != 0 ||
			!runtime.advance(10) || timers.cancel(3) || shared.schedule(owner, target, 1, 14, 1) != 0 ||
			!runtime.advance(10) || shared.capture(runtime) || timers.schedule(owner, target, 1, 14, 1) != 0) {
		return false;
	}
	const auto due = shared.take_due();
	if (!due || *due != std::vector<TimerDelivery>{ { 2, early }, { 3, late } } ||
			timers.schedule(owner, target, 1, 14, 1) != 4 || shared.schedule(owner, target, 1, 15, 2) != 5) {
		return false;
	}
	const auto drained = timers.take_due();
	if (!drained || !drained->empty() || shared.schedule(owner, target, 1, 16, 1) != 0 ||
			!timers.cancel(4) || !shared.cancel(5)) {
		return false;
	}
	const auto empty = timers.capture(runtime);
	if (!empty || empty->world().tick != 4 || empty->timers() != TimerSnapshot{ 4, 10, 5, {} }) {
		return false;
	}

	// A receiver budgets rows, not the historical ID high-water mark.
	auto clock = FixedStep::from_completed(10, 1, 4);
	auto narrow = RuntimeTimers::restore_bounded(registry, *empty, clock, 1, {}, 1);
	if (!narrow || !narrow->runtime || clock || narrow->timers.schedule(owner, target, 1, 16, 1) != 6 ||
			narrow->timers.schedule(owner, target, 1, 17, 1) != 0 || !narrow->runtime->advance(10)) {
		return false;
	}
	const auto last = narrow->timers.take_due();
	return last && *last == std::vector<TimerDelivery>{ { 5, { 6, owner, target, 1, 16 } } } &&
			empty->timers() == TimerSnapshot{ 4, 10, 5, {} };
}

inline bool run() {
	const auto draft = fixture::make_draft();
	const auto owner = draft.id(fixture::root_key), target = draft.id(fixture::child_key);
	TypeRegistry registry;
	RuntimeConfig config;
	config.duration = 10;
	config.max_ticks_per_batch = 1;
	config.workers = 1;
	Standalone source;
	if (!owner || !target || *owner == *target || !registry.freeze() ||
			!source.start(draft, fixture::root_key, config) || RuntimeTimers::attach_bounded(source, 0)) {
		return false;
	}
	const auto timers = RuntimeTimers::attach_bounded(source, 2);
	if (!timers || timers->schedule(*owner, *target, 1, 11, 2) != 1 ||
			timers->schedule(*owner, *target, 1, 12, 3) != 2 || !source.advance(10)) {
		return false;
	}
	const auto saved = timers->capture(source);
	const TimerSnapshot initial{ 1, 10, 2, {
		{ { 1, *owner, *target, 1, 11 }, 10 },
		{ { 2, *owner, *target, 1, 12 }, 20 },
	} };
	if (!saved || saved->world().tick != 1 || saved->timers() != initial) {
		return false;
	}
	const auto image = saved->world();
	const bool live = exercise_limit(source, *timers, *owner, *target, registry);
	source.stop();

	auto clock = FixedStep::from_completed(10, 1, 1);
	const auto *identity = clock.get();
	if (!clock || RuntimeTimers::restore_bounded(registry, *saved, clock, 1, {}, 1) ||
			clock.get() != identity || !clock->valid() || clock->duration() != 10 || clock->paused() ||
			clock->scheduled() != 1 || clock->begun() != 1 || clock->completed() != 1 ||
			clock->outstanding() != 0 || clock->remainder() != 0 ||
			saved->world() != image || saved->timers() != initial) {
		return false;
	}
	auto receiver = RuntimeTimers::restore_bounded(registry, *saved, clock, 1, {}, 2);
	if (!receiver || !receiver->runtime || clock || &receiver->runtime->clock() != identity) {
		return false;
	}
	const auto accepted = receiver->timers.capture(*receiver->runtime);
	if (!accepted || accepted->world() != image || accepted->timers() != initial) {
		return false;
	}
	const bool recovered = exercise_limit(*receiver->runtime, receiver->timers, *owner, *target, registry);
	return live && recovered && saved->world() == image && saved->timers() == initial;
}

} // namespace egp::native_world_test::session_timer_limit_cases

inline bool run_session_timer_limit_cases() {
	return egp::native_world_test::session_timer_limit_cases::run();
}
