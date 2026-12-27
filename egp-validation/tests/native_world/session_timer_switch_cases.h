#pragma once

#include "session_timer_cases.h"

#include <cstddef>
#include <optional>

namespace egp::native_world_test::session_timer_switch_cases {

using session_timer_cases::duration;
using session_timer_cases::silent;

inline const TypeDescriptor marker{ 41, "travel.marker", 1, ValueKind::StableId };
inline constexpr StableId peer_value = 101;
inline constexpr StableId target_value = 212;

template <class Runtime>
std::optional<TimerCheckpoint> apply(Runtime &runtime, const RuntimeTimers &timers, const TimerEvent &event,
		const WorldCheckpoint &expected, bool before, bool enabled, bool bounded) {
	const auto *world = runtime.world();
	if (!world) {
		return std::nullopt;
	}
	const TimerSwitch request{ { 1, event }, world->find(event.owner), world->find(event.target),
		marker, target_value, ComponentSwitch{ before }, enabled };
	const auto alias = timers;
	if (!world->alive(request.owner) || !world->alive(request.target) || !runtime.advance(duration) ||
			timers.capture(runtime) || (bounded && alias.schedule(event.owner, event.target, 1, 8, 1))) {
		return std::nullopt;
	}

	const auto result = before == enabled ? SwitchResult::Unchanged : SwitchResult::Changed;
	if (alias.consume_switch(runtime, request) != result) {
		return std::nullopt;
	}
	// Observe the commit before retrying or draining through either alias.
	const auto saved = timers.capture(runtime);
	if (!saved || saved->world() != expected || saved->timers() != TimerSnapshot{ 1, duration, event.id, {} } ||
			runtime.world() != world || world->find(event.owner) != request.owner || world->find(event.target) != request.target ||
			timers.consume_switch(runtime, request) != SwitchResult::Rejected) {
		return std::nullopt;
	}
	const auto replay = alias.capture(runtime);
	if (!replay || replay->world() != expected || replay->timers() != saved->timers()) {
		return std::nullopt;
	}
	// A drain would itself reset the unread count. Check credit recovery first.
	if (bounded && (timers.schedule(event.owner, event.target, 1, 8, 1) != event.id + 1 ||
						   alias.schedule(event.owner, event.target, 1, 9, 1) || !alias.cancel(event.id + 1))) {
		return std::nullopt;
	}
	if (!silent(timers) || !silent(alias)) {
		return std::nullopt;
	}
	return saved;
}

inline bool exercise(std::size_t workers, bool before, bool enabled, bool bounded) {
	const auto draft = standalone_cases::make_draft();
	const auto owner = draft.id(standalone_cases::root_key);
	const auto target = draft.id(standalone_cases::child_key);
	if (!owner || !target || *owner >= *target) {
		return false;
	}

	Standalone donor;
	RuntimeConfig config;
	config.workers = workers;
	config.duration = duration;
	config.types = { marker };
	config.components = {
		{ *owner, marker.id, peer_value, ComponentSwitch{ !before } },
		{ *target, marker.id, target_value, ComponentSwitch{ before } },
	};
	if (!donor.start(draft, standalone_cases::root_key, config) || !donor.world()) {
		return false;
	}
	auto timers = bounded ? RuntimeTimers::attach_bounded(donor, 1) : RuntimeTimers::attach(donor);
	const TimerEvent event{ 1, *owner, *target, 1, 7 };
	if (!timers || timers->schedule(*owner, *target, event.version, event.cause, 1) != event.id) {
		return false;
	}
	const auto pending = timers->capture(donor);
	const ComponentSnapshot initial{ { marker, {
		{ *owner, peer_value, ComponentSwitch{ !before } },
		{ *target, target_value, ComponentSwitch{ before } },
	} } };
	if (!pending || pending->world().tick != 0 || pending->world().components != initial ||
			pending->timers() != TimerSnapshot{ 0, duration, event.id, { { event, duration } } }) {
		return false;
	}
	auto expected = pending->world();
	expected.tick = 1;
	expected.components.front().rows.back().activation = ComponentSwitch{ enabled };
	const auto original = donor.world()->find(*target);
	const auto live = apply(donor, *timers, event, expected, before, enabled, bounded);
	donor.stop();
	if (!live || !standalone_cases::closed(donor)) {
		return false;
	}

	TypeRegistry types;
	if (types.register_type(marker) != RegistrationResult::Added || !types.freeze()) {
		return false;
	}
	auto clock = FixedStep::from_completed(duration, 1, 0);
	auto fork = bounded ? RuntimeTimers::restore_bounded(types, *pending, clock, workers, {}, 1) :
						  RuntimeTimers::restore(types, *pending, clock, workers, {});
	if (!fork || !fork->runtime || clock || !fork->runtime->world() || fork->runtime->world()->alive(original)) {
		return false;
	}
	const auto fresh = fork->runtime->world()->find(*target);
	const auto peer = fork->runtime->world()->find(*owner);
	const auto *store = fork->runtime->components();
	if (!store || fresh.epoch == original.epoch || store->activation(fresh, marker.id) != ComponentSwitch{ before }) {
		return false;
	}
	const auto settled = apply(*fork->runtime, fork->timers, event, expected, before, enabled, bounded);
	if (!settled || settled->world() != live->world() || settled->timers() != live->timers() ||
			fork->runtime->components() != store || store->activation(fresh, marker.id) != ComponentSwitch{ enabled } ||
			store->find(fresh, marker.id) != ComponentValue{ target_value } ||
			store->activation(peer, marker.id) != ComponentSwitch{ !before } ||
			store->find(peer, marker.id) != ComponentValue{ peer_value }) {
		return false;
	}
	fork.reset();

	auto tail = session_timer_cases::restore(types, *settled, workers);
	if (!tail || !tail->runtime->world() || tail->runtime->world()->alive(fresh) ||
			!silent(tail->timers) || !tail->runtime->advance(duration) || !silent(tail->timers)) {
		return false;
	}
	expected.tick = 2;
	const auto final = tail->timers.capture(*tail->runtime);
	return final && final->world() == expected && final->timers() == TimerSnapshot{ 2, duration, event.id, {} };
}

inline bool run(std::size_t workers) {
	const bool disable = exercise(workers, true, false, true);
	const bool enable = exercise(workers, false, true, false);
	const bool unchanged = exercise(workers, false, false, true);
	return disable && enable && unchanged;
}

} // namespace egp::native_world_test::session_timer_switch_cases

inline bool run_session_timer_switch_cases() {
	const bool serial = egp::native_world_test::session_timer_switch_cases::run(1);
	const bool parallel = egp::native_world_test::session_timer_switch_cases::run(2);
	return serial && parallel;
}
