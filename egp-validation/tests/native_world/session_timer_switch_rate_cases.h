#pragma once

#include "session_timer_cases.h"

#include <cstddef>

namespace egp::native_world_test::session_timer_switch_rate_cases {

using session_timer_cases::silent;

inline bool exercise(std::size_t workers) {
	const auto draft = standalone_cases::make_draft();
	const auto root = draft.id(standalone_cases::root_key);
	const auto child = draft.id(standalone_cases::child_key);
	if (!root || !child || *root == *child) {
		return false;
	}

	const TypeDescriptor marker{ 41, "travel.marker", 1, ValueKind::StableId };
	const TimerEvent event{ 1, *root, *child, 1, 7 };
	RuntimeConfig config;
	config.duration = 10;
	config.workers = workers;
	config.types = { marker };
	config.components = { { *child, marker.id, StableId{ 212 } } };
	Standalone donor;
	if (!donor.start(draft, standalone_cases::root_key, config)) {
		return false;
	}
	const auto source = RuntimeTimers::attach_bounded(donor, 1);
	if (!source || source->schedule(*root, *child, event.version, event.cause, 2) != event.id ||
			!donor.advance(10) || !silent(*source)) {
		return false;
	}
	const auto saved = source->capture(donor);
	donor.stop();
	const ComponentSnapshot initial{ { marker, { { *child, StableId{ 212 }, ComponentSwitch{ true } } } } };
	if (!saved || saved->world().tick != 1 || saved->world().components != initial ||
			saved->timers() != TimerSnapshot{ 1, 10, 1, { { event, 10 } } }) {
		return false;
	}

	TypeRegistry types;
	if (types.register_type(marker) != RegistrationResult::Added || !types.freeze()) {
		return false;
	}
	auto clock = FixedStep::from_completed(10, 1, 1);
	auto receiver = RuntimeTimers::restore_bounded(types, *saved, clock, workers, {}, 1);
	if (!receiver || !receiver->runtime || clock || !receiver->runtime->world()) {
		return false;
	}
	auto &runtime = *receiver->runtime;
	const auto &view = receiver->timers;
	const auto alias = view;
	const auto *original_clock = &runtime.clock();
	const TimerSwitch request{ { 3, event }, runtime.world()->find(*root), runtime.world()->find(*child),
		marker, 212, ComponentSwitch{ true }, false };
	auto old_deadline = request;
	old_deadline.expected.tick = 2;

	// Ten remaining units now require two completed steps instead of one.
	if (!view.change_step(runtime, 5) || &runtime.clock() != original_clock || runtime.clock().duration() != 5 ||
			!runtime.advance(5) || !silent(alias)) {
		return false;
	}
	auto expected = saved->world();
	expected.tick = 2;
	const auto early = view.capture(runtime);
	if (!early || early->world() != expected || early->timers() != TimerSnapshot{ 2, 5, 1, { { event, 5 } } } ||
			!runtime.advance(5)) {
		return false;
	}

	expected.tick = 3;
	const auto retained = [&] {
		return runtime.clock().duration() == 5 && runtime.clock().completed() == 3 &&
				runtime.capture() == expected && !alias.capture(runtime) && !alias.schedule(*root, *child, 1, 8, 1);
	};
	if (!retained() || view.change_step(runtime, 10) || !retained() ||
			view.consume_switch(runtime, old_deadline) != SwitchResult::Rejected || !retained() ||
			alias.consume_switch(runtime, request) != SwitchResult::Changed) {
		return false;
	}
	// Check the paired image before a drain could hide an unread event.
	expected.components.front().rows.front().activation = ComponentSwitch{ false };
	const auto settled = view.capture(runtime);
	if (!settled || settled->world() != expected || settled->timers() != TimerSnapshot{ 3, 5, 1, {} } ||
			view.consume_switch(runtime, request) != SwitchResult::Rejected || runtime.capture() != expected ||
			!silent(alias)) {
		return false;
	}
	receiver.reset();

	// The ordinary Session restore helper uses duration ten. Reopen at the saved five.
	auto next = FixedStep::from_completed(5, 1, 3);
	auto tail = RuntimeTimers::restore_bounded(types, *settled, next, workers, {}, 1);
	if (!tail || !tail->runtime || next || !tail->runtime->world() || tail->runtime->world()->alive(request.target) ||
			tail->runtime->capture() != expected || !silent(tail->timers) ||
			!tail->runtime->advance(5) || !silent(tail->timers)) {
		return false;
	}
	expected.tick = 4;
	const auto after = tail->timers.capture(*tail->runtime);
	return after && after->world() == expected && after->timers() == TimerSnapshot{ 4, 5, 1, {} };
}

} // namespace egp::native_world_test::session_timer_switch_rate_cases

inline bool run_session_timer_switch_rate_cases() {
	namespace cases = egp::native_world_test::session_timer_switch_rate_cases;
	const bool serial = cases::exercise(1);
	const bool parallel = cases::exercise(2);
	return serial && parallel;
}
