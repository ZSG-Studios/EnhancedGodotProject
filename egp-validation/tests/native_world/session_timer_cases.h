#pragma once

#include "core/egp_world/runtime_restore.h"
#include "core/egp_world/runtime_timers.h"

#include "standalone_cases.h"

#include <memory>
#include <optional>
#include <vector>

namespace egp::native_world_test::session_timer_cases {

using standalone_cases::check;
using standalone_cases::tick_counts;

inline constexpr FixedStep::Count duration = 10;
inline constexpr FixedStep::Count batch_limit = 1;
inline constexpr FixedStep::Count due_tick = 3;

inline bool silent(const RuntimeTimers &timers) {
	const auto due = timers.take_due();
	return due && due->empty();
}

inline bool expected_delivery(const std::vector<TimerDelivery> &rows, const TimerEvent &first,
		const TimerEvent &last) {
	return rows.size() == 2 && rows[0].tick == due_tick && rows[0].event == first &&
			rows[1].tick == due_tick && rows[1].event == last;
}

inline bool at(const RestoredRuntime &runtime, FixedStep::Count completed, FixedStep::Count scheduled,
		FixedStep::Count remainder) {
	const auto &clock = runtime.clock();
	return clock.duration() == duration && clock.completed() == completed && clock.begun() == completed &&
			clock.scheduled() == scheduled && clock.outstanding() == scheduled - completed &&
			clock.remainder() == remainder;
}

inline std::optional<TimedReceiver> restore(TypeRegistry &registry, const TimerCheckpoint &saved,
		std::size_t workers) {
	auto clock = FixedStep::from_completed(duration, batch_limit, saved.world().tick);
	const auto *identity = clock.get();
	auto receiver = RuntimeTimers::restore(registry, saved, clock, workers, {}, std::nullopt);
	if (!receiver || !receiver->runtime || clock || &receiver->runtime->clock() != identity) {
		return std::nullopt;
	}
	return receiver;
}

inline bool exercise(std::size_t workers) {
	const auto draft = standalone_cases::make_draft();
	const auto owner = draft.id(standalone_cases::root_key);
	const auto target = draft.id(standalone_cases::child_key);
	if (!check(owner && target && *owner != *target, workers, "resolve distinct timer owner and target")) {
		return false;
	}

	Standalone donor;
	RuntimeConfig config;
	config.duration = duration;
	config.max_ticks_per_batch = batch_limit;
	config.workers = workers;
	if (!check(donor.start(draft, standalone_cases::root_key, config), workers, "start timer donor")) {
		return false;
	}
	auto timers = RuntimeTimers::attach(donor);
	if (!check(timers.has_value(), workers, "attach real timer owner before the first advance")) {
		return false;
	}

	const TimerEvent first{ 1, *owner, *target, 1, 7 };
	const TimerEvent last{ 3, *owner, *target, 2, 9 };
	const auto old_target = donor.world()->find(*target);
	if (!check(donor.world()->alive(old_target) &&
						timers->schedule(*owner, *target, first.version, first.cause, 3) == first.id &&
						timers->schedule(*owner, *target, 1, 8, 2) == 2 &&
						timers->schedule(*owner, *target, last.version, last.cause, 3) == last.id &&
						timers->cancel(2) && !timers->cancel(2), workers, "cancel only the earlier-deadline neighbor") ||
			!check(donor.advance(10) && tick_counts(donor, 1, 1, 0, 0) && silent(*timers),
					workers, "first donor tick produces no timer delivery")) {
		return false;
	}

	const auto pending = timers->capture(donor);
	const TimerSnapshot expected_pending{ 1, duration, 3, { { first, 20 }, { last, 20 } } };
	if (!check(pending && pending->world().tick == 1 && pending->timers() == expected_pending,
				workers, "checkpoint owns two pending values and excludes the cancelled timer") ||
			!check(donor.advance(10) && tick_counts(donor, 2, 2, 0, 0) && silent(*timers) &&
							donor.advance(10) && tick_counts(donor, 3, 3, 0, 0),
					workers, "uninterrupted control reaches the shared deadline without earlier delivery")) {
		return false;
	}
	if (!check(!timers->capture(donor), workers, "clean checkpoint refuses unread deliveries")) {
		return false;
	}
	const auto control = timers->take_due();
	if (!check(control && expected_delivery(*control, first, last) && silent(*timers),
				workers, "uninterrupted control delivers each ID once in order")) {
		return false;
	}
	const auto control_world = donor.world()->snapshot();
	const auto control_hash = donor.world()->state_hash();
	donor.stop();
	if (!check(standalone_cases::closed(donor) && !timers->take_due(), workers, "donor stop closes its weak timer view")) {
		return false;
	}

	TypeRegistry registry;
	if (!check(registry.freeze(), workers, "freeze receiver schema")) {
		return false;
	}
	auto receiver = restore(registry, *pending, workers);
	if (!check(receiver && receiver->runtime->world(), workers, "restore pending image after donor shutdown")) {
		return false;
	}
	auto &runtime = *receiver->runtime;
	auto &view = receiver->timers;
	const auto fresh_target = runtime.world()->find(*target);
	if (!check(fresh_target.epoch != old_target.epoch && runtime.world()->alive(fresh_target) &&
						!runtime.world()->alive(old_target) && at(runtime, 1, 1, 0) && silent(view),
				workers, "restore binds fresh target without dispatching")) {
		return false;
	}

	runtime.pause();
	if (!check(runtime.advance(100) && runtime.clock().paused() && at(runtime, 1, 1, 0) && silent(view),
				workers, "paused elapsed cannot schedule or publish timers")) {
		return false;
	}
	runtime.resume();
	if (!check(runtime.advance(25) && at(runtime, 2, 3, 5) && silent(view),
				workers, "tick two stays silent with tick three scheduled but outstanding") ||
			!check(runtime.advance(0) && at(runtime, 3, 3, 5), workers, "zero elapsed drains exactly the due tick")) {
		return false;
	}
	const auto reader = view;
	const auto delivered = reader.take_due();
	if (!check(delivered && expected_delivery(*delivered, first, last) && silent(view) &&
						runtime.world()->snapshot() == control_world && runtime.world()->state_hash() == control_hash,
				workers, "restored delivery matches uninterrupted order and final World")) {
		return false;
	}

	if (!check(runtime.advance(0) && at(runtime, 3, 3, 5) && silent(view) &&
						runtime.advance(5) && at(runtime, 4, 4, 0) && silent(view),
				workers, "zero elapsed and the following completed tick do not replay deliveries")) {
		return false;
	}
	const auto settled = view.capture(runtime);
	if (!check(settled && settled->world().tick == 4 &&
						settled->timers() == TimerSnapshot{ 4, duration, 3, {} },
				workers, "post-delivery checkpoint is empty and preserves the ID watermark")) {
		return false;
	}
	receiver.reset();

	auto tail = restore(registry, *settled, workers);
	return check(tail && tail->runtime->world() && !tail->runtime->world()->alive(fresh_target) &&
							tail->runtime->world()->alive(tail->runtime->world()->find(*target)) &&
							at(*tail->runtime, 4, 4, 0) && silent(tail->timers) &&
							tail->runtime->advance(0) && at(*tail->runtime, 4, 4, 0) && silent(tail->timers) &&
							tail->runtime->advance(10) && at(*tail->runtime, 5, 5, 0) && silent(tail->timers),
			workers, "fresh post-delivery receiver has a silent tail");
}

} // namespace egp::native_world_test::session_timer_cases

inline bool run_session_timer_cases() {
	const bool serial = egp::native_world_test::session_timer_cases::exercise(1);
	const bool parallel = egp::native_world_test::session_timer_cases::exercise(2);
	return serial && parallel;
}
