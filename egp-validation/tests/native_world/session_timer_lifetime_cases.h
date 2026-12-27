#pragma once

#include "core/egp_world/runtime_timers.h"
#include "standalone_cases.h"

#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::session_timer_lifetime_cases {

enum class Route { Control, RetireTarget, RetireOwner, Fail, FailThenDestroy };
using Deliveries = std::vector<TimerDelivery>;

inline bool closed(const RuntimeTimers &view, StableId root, StableId child) {
	return !view.schedule(root, child, 5, 15, 1) && !view.cancel(4) && !view.cancel_owner(child);
}

inline bool catch_up(TypeRegistry &types, const TimerCheckpoint &saved, std::size_t workers, Route route) {
	const auto &pending = saved.timers().pending;
	if (pending.size() != 4) {
		return false;
	}
	const auto &early = pending[0].event;
	const auto &deadline = pending[1].event;
	const auto &reverse = pending[2].event;
	const auto &later = pending[3].event;
	const auto root = early.owner, child = early.target;
	const bool fail = route == Route::Fail || route == Route::FailThenDestroy;
	const TickSystem retire{ Phase::Simulate, 1, [route, root, child, fail](const TickInput &input) {
		if (input.tick != 3 || route == Route::Control) {
			return Commands{};
		}
		// Duplicate the live root to fail the graph without retiring either endpoint.
		return fail ? Commands{ Spawn{ { { root, 0, {} } } } } : Commands{ Destroy{ child } };
	}, {}, {}, {} };

	auto clock = FixedStep::from_completed(10, 2, saved.world().tick);
	auto receiver = RuntimeTimers::restore(types, saved, clock, workers, { retire });
	if (!receiver || !receiver->runtime || clock || !receiver->runtime->world()) {
		return false;
	}
	auto &runtime = *receiver->runtime;
	const auto view = receiver->timers;
	const auto reader = view;
	const auto original = runtime.world()->find(child);
	const auto bound = view.capture(runtime);
	if (!runtime.world()->alive(original) || !bound || bound->world() != saved.world() || bound->timers() != saved.timers()) {
		return false;
	}
	// Isolate the retiring endpoint's role. Timer 4 stays pending beyond tick 3.
	if (route == Route::RetireOwner && (!view.cancel(early.id) || !view.cancel(deadline.id))) {
		return false;
	}
	if (route == Route::RetireTarget && !view.cancel(reverse.id)) {
		return false;
	}

	const bool advanced = runtime.advance(20);
	if (fail) {
		if (advanced || runtime.running() || runtime.clock().begun() != 3 || runtime.clock().completed() != 2 ||
				runtime.world() || runtime.capture() || view.capture(runtime) || runtime.advance(0) ||
				!closed(view, root, child)) {
			return false;
		}
		// Exercise both boundaries. Failure must release the live queue even
		// before destruction, and destruction must not erase unread deliveries.
		if (route == Route::FailThenDestroy) {
			receiver.reset();
		}
		const auto final = reader.take_due();
		return final == Deliveries{ { 2, early } } && !view.take_due() && !reader.take_due() &&
				closed(reader, root, child);
	}

	if (!advanced || !runtime.world() || runtime.clock().begun() != 3 || runtime.clock().completed() != 3 ||
			runtime.clock().outstanding() || runtime.clock().remainder() || !runtime.world()->alive(runtime.world()->find(root)) ||
			runtime.world()->alive(original) != (route == Route::Control)) {
		return false;
	}
	Deliveries expected;
	TimerSnapshot remaining{ 3, 10, 4, {} };
	if (route != Route::RetireOwner) {
		expected.push_back({ 2, early });
	}
	if (route == Route::Control) {
		expected.push_back({ 3, deadline });
		expected.push_back({ 3, reverse });
		remaining.pending.push_back({ later, 10 });
	}
	if ((!expected.empty() && view.capture(runtime)) || view.cancel(early.id) ||
			reader.take_due() != expected || view.take_due() != Deliveries{}) {
		return false;
	}
	const auto after = view.capture(runtime);
	if (!after || after->world().tick != 3 || after->timers() != remaining ||
			view.cancel(later.id) != (route == Route::Control)) {
		return false;
	}
	receiver.reset();
	return !reader.take_due() && !view.take_due() && closed(view, root, child);
}

inline bool exercise(std::size_t workers) {
	const auto draft = standalone_cases::make_draft();
	const auto root = draft.id(standalone_cases::root_key);
	const auto child = draft.id(standalone_cases::child_key);
	if (!root || !child || *root == *child) {
		return false;
	}
	Standalone donor;
	RuntimeConfig config;
	config.duration = 10;
	config.max_ticks_per_batch = 2;
	config.workers = workers;
	if (!donor.start(draft, standalone_cases::root_key, std::move(config))) {
		return false;
	}
	const auto timers = RuntimeTimers::attach(donor);
	if (!timers || timers->schedule(*root, *child, 1, 11, 2) != 1 ||
			timers->schedule(*root, *child, 2, 12, 3) != 2 ||
			timers->schedule(*child, *root, 3, 13, 3) != 3 ||
			timers->schedule(*child, *root, 4, 14, 4) != 4 || !donor.advance(10) ||
			timers->take_due() != Deliveries{}) {
		return false;
	}
	const auto saved = timers->capture(donor);
	donor.stop();
	const TimerSnapshot expected{ 1, 10, 4, {
		{ { 1, *root, *child, 1, 11 }, 10 }, { { 2, *root, *child, 2, 12 }, 20 },
		{ { 3, *child, *root, 3, 13 }, 20 }, { { 4, *child, *root, 4, 14 }, 30 },
	} };
	TypeRegistry types;
	if (!saved || saved->world().tick != 1 || saved->timers() != expected || !types.freeze() ||
			timers->take_due() || !closed(*timers, *root, *child)) {
		return false;
	}
	const bool control = catch_up(types, *saved, workers, Route::Control);
	const bool target = catch_up(types, *saved, workers, Route::RetireTarget);
	const bool owner = catch_up(types, *saved, workers, Route::RetireOwner);
	const bool failure = catch_up(types, *saved, workers, Route::Fail);
	const bool destroyed = catch_up(types, *saved, workers, Route::FailThenDestroy);
	return control && target && owner && failure && destroyed && saved->timers() == expected;
}

} // namespace egp::native_world_test::session_timer_lifetime_cases

inline bool run_session_timer_lifetime_cases() {
	namespace cases = egp::native_world_test::session_timer_lifetime_cases;
	const bool serial = cases::exercise(1);
	const bool parallel = cases::exercise(2);
	return serial && parallel;
}
