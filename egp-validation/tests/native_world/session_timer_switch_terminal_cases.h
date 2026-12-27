#pragma once

#include "session_timer_cases.h"

#include <cstddef>
#include <limits>

namespace egp::native_world_test::session_timer_switch_terminal_cases {

using session_timer_cases::silent;

inline bool reopen(TypeRegistry &types, const TimerCheckpoint &saved, const TimerSwitch &request,
		std::size_t workers, std::size_t max_changes) {
	auto clock = FixedStep::from_completed(2, 1, 2);
	const auto *identity = clock.get();
	// The completed switch must not discard the single history row.
	if (!clock || RuntimeTimers::restore_bounded_with_history(types, saved, clock, workers, {}, 1, 0) ||
			clock.get() != identity) {
		return false;
	}
	auto fork = RuntimeTimers::restore_bounded_with_history(types, saved, clock, workers, {}, 1, max_changes);
	if (!fork || !fork->runtime || clock || &fork->runtime->clock() != identity) {
		return false;
	}
	auto &runtime = *fork->runtime;
	const auto &timers = fork->timers;
	const auto *world = runtime.world();
	const auto *store = runtime.components();
	const auto &event = request.expected.event;
	if (!world || !store || world->alive(request.target)) {
		return false;
	}
	const auto target = world->find(event.target);
	const auto owner = world->find(event.owner);
	if (!world->alive(target) || !world->alive(owner) ||
			store->activation(target, request.type.id) != ComponentSwitch{ false } ||
			store->find(target, request.type.id) != ComponentValue{ request.scalar }) {
		return false;
	}
	// Valid current handles and prior state isolate the missing delivery.
	const TimerSwitch reverse{ request.expected, owner, target, request.type, request.scalar, ComponentSwitch{ false }, true };
	if (!runtime.advance(0) || timers.consume_switch(runtime, reverse) != SwitchResult::Rejected ||
			timers.schedule(event.owner, event.target, 1, 8, 1) || timers.change_step(runtime, 1) ||
			runtime.advance(1) || !silent(timers)) {
		return false;
	}
	const auto after = timers.capture(runtime);
	return after && after->world() == saved.world() && after->timers() == saved.timers();
}

inline bool elapsed_limit(std::size_t workers) {
	const auto draft = standalone_cases::make_draft();
	const auto root = draft.id(standalone_cases::root_key);
	const auto child = draft.id(standalone_cases::child_key);
	if (!root || !child || *root == *child) {
		return false;
	}
	const TypeDescriptor marker{ 41, "travel.marker", 1, ValueKind::StableId };
	const TimerEvent event{ 1, *root, *child, 1, 7 };
	RuntimeConfig config;
	config.duration = (std::numeric_limits<FixedStep::Count>::max)() - 2;
	config.max_ticks_per_batch = 1;
	config.workers = workers;
	config.types = { marker };
	config.components = { { *child, marker.id, StableId{ 212 }, ComponentSwitch{ true } } };
	Standalone source;
	if (!source.start(draft, standalone_cases::root_key, config)) {
		return false;
	}
	const auto timers = RuntimeTimers::attach_bounded_with_history(source, 1, 1);
	if (!timers || !source.advance(config.duration) || !timers->change_step(source, 2) ||
			timers->change_step(source, 1) || timers->schedule(*root, *child, 1, 7, 1) != event.id) {
		return false;
	}
	const auto pending = timers->capture(source);
	const ComponentSnapshot initial{ { marker, { { *child, StableId{ 212 }, ComponentSwitch{ true } } } } };
	if (!pending || pending->world().tick != 1 || pending->world().components != initial ||
			pending->timers() != TimerSnapshot{ 1, 2, 1, { { event, 2 } } } || !source.world()) {
		return false;
	}
	const TimerSwitch request{ { 2, event }, source.world()->find(*root), source.world()->find(*child),
		marker, 212, ComponentSwitch{ true }, false };
	if (!source.world()->alive(request.owner) || !source.world()->alive(request.target) ||
			!source.advance(2) || !standalone_cases::tick_counts(source, 2, 2, 0, 0) || timers->capture(source)) {
		return false;
	}
	const auto alias = *timers;
	if (alias.consume_switch(source, request) != SwitchResult::Changed) {
		return false;
	}
	// Capture before any drain. Check replay using the new actual switch state.
	auto expected = pending->world();
	expected.tick = 2;
	expected.components.front().rows.front().activation = ComponentSwitch{ false };
	const auto settled = timers->capture(source);
	const TimerSwitch reverse{ request.expected, request.owner, request.target, marker, 212, ComponentSwitch{ false }, true };
	if (!settled || settled->world() != expected || settled->timers() != TimerSnapshot{ 2, 2, event.id, {} } ||
			timers->consume_switch(source, request) != SwitchResult::Rejected ||
			timers->consume_switch(source, reverse) != SwitchResult::Rejected || !silent(alias) ||
			timers->schedule(*root, *child, 1, 8, 1) || timers->change_step(source, 1) ||
			source.advance(1) || !source.advance(0) || !silent(*timers)) {
		return false;
	}
	const auto final = alias.capture(source);
	if (!final || final->world() != expected || final->timers() != settled->timers()) {
		return false;
	}
	source.stop();
	TypeRegistry types;
	if (types.register_type(marker) != RegistrationResult::Added || !types.freeze()) {
		return false;
	}
	const bool full = reopen(types, *settled, request, workers, 1);
	const bool spare = reopen(types, *settled, request, workers, 2);
	return full && spare;
}

using Count = FixedStep::Count;

inline bool counts(const Standalone &runtime, Count scheduled, Count completed, Count remainder) {
	return runtime.running() && standalone_cases::tick_counts(runtime, scheduled, completed, scheduled - completed, remainder);
}

inline bool counts(const RestoredRuntime &runtime, Count scheduled, Count completed, Count remainder) {
	if (!runtime.running()) {
		return false;
	}
	const auto &clock = runtime.clock();
	return clock.duration() == 2 && clock.scheduled() == scheduled && clock.begun() == completed &&
			clock.completed() == completed && clock.outstanding() == scheduled - completed && clock.remainder() == remainder;
}

template <class Runtime>
bool ordinal_trace(Runtime &runtime, const RuntimeTimers &timers, const TimerEvent &event) {
	constexpr Count maximum = (std::numeric_limits<Count>::max)();
	// One tick per batch. Leave one ordinal free and half an interval pending.
	if (!runtime.advance(maximum) || !counts(runtime, maximum / 2, 1, 1) || !silent(timers) ||
			!runtime.advance(maximum - 1) || !counts(runtime, maximum - 1, 2, 1)) {
		return false;
	}
	// A whole interval would strand the fraction. Refusal must preserve tick 2's delivery.
	if (runtime.advance(2) || !counts(runtime, maximum - 1, 2, 1)) {
		return false;
	}
	const auto due = timers.take_due();
	if (!due || due->size() != 1 || due->front() != TimerDelivery{ 2, event } || !silent(timers)) {
		return false;
	}
	// Exactly one unit completes the interval. At saturation only drain existing debt.
	return runtime.advance(1) && counts(runtime, maximum, 3, 0) && silent(timers) &&
			!runtime.advance(1) && counts(runtime, maximum, 3, 0) &&
			runtime.advance(0) && counts(runtime, maximum, 4, 0) && silent(timers);
}

inline bool ordinal_limit(std::size_t workers) {
	const auto draft = standalone_cases::make_draft();
	const auto root = draft.id(standalone_cases::root_key);
	const auto child = draft.id(standalone_cases::child_key);
	if (!root || !child || *root == *child) {
		return false;
	}
	RuntimeConfig config;
	config.duration = 2;
	config.max_ticks_per_batch = 1;
	config.workers = workers;
	Standalone source;
	if (!source.start(draft, standalone_cases::root_key, config) || !source.world()) {
		return false;
	}
	const auto timers = RuntimeTimers::attach_bounded(source, 1);
	const TimerEvent event{ 1, *root, *child, 1, 7 };
	if (!timers || timers->schedule(*root, *child, event.version, event.cause, 2) != event.id) {
		return false;
	}
	const auto saved = timers->capture(source);
	const auto owner = source.world()->find(*root);
	const auto target = source.world()->find(*child);
	if (!saved || saved->world().tick != 0 || saved->timers() != TimerSnapshot{ 0, 2, 1, { { event, 4 } } } ||
			!source.world()->alive(owner) || !source.world()->alive(target)) {
		return false;
	}
	const bool live = ordinal_trace(source, *timers, event);
	source.stop();

	TypeRegistry types;
	if (!types.freeze()) {
		return false;
	}
	auto clock = FixedStep::from_completed(2, 1, 0);
	const auto *identity = clock.get();
	auto fork = RuntimeTimers::restore_bounded(types, *saved, clock, workers, {}, 1);
	if (!fork || !fork->runtime || clock || &fork->runtime->clock() != identity) {
		return false;
	}
	const auto *world = fork->runtime->world();
	if (!world || world->alive(owner) || world->alive(target) ||
			!world->alive(world->find(*root)) || !world->alive(world->find(*child))) {
		return false;
	}
	const bool restored = ordinal_trace(*fork->runtime, fork->timers, event);
	return live && restored;
}

inline bool exercise(std::size_t workers) {
	const bool elapsed = elapsed_limit(workers);
	const bool ordinal = ordinal_limit(workers);
	return elapsed && ordinal;
}

} // namespace egp::native_world_test::session_timer_switch_terminal_cases

inline bool run_session_timer_switch_terminal_cases() {
	namespace cases = egp::native_world_test::session_timer_switch_terminal_cases;
	const bool serial = cases::exercise(1);
	const bool parallel = cases::exercise(2);
	return serial && parallel;
}
