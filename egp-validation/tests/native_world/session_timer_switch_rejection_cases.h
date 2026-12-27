#pragma once

#include "core/egp_world/runtime_timers.h"
#include "standalone_cases.h"

#include <cstddef>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::session_timer_switch_rejection_cases {

using Rows = std::vector<TimerDelivery>;
inline const TypeDescriptor marker{ 41, "travel.marker", 1, ValueKind::StableId };
inline const TypeDescriptor absent{ 42, "travel.absent", 1, ValueKind::StableId };

inline TimerSwitch bind_request(const World &world, const TimerEvent &event) {
	return { { 2, event }, world.find(event.owner), world.find(event.target), marker, 212, ComponentSwitch{}, false };
}

inline std::optional<TimedReceiver> reopen(TypeRegistry &types, const TimerCheckpoint &saved,
		std::size_t workers, std::size_t capacity = 1, std::vector<TickSystem> systems = {}) {
	auto clock = FixedStep::from_completed(10, 1, 1);
	auto fork = RuntimeTimers::restore_bounded(types, saved, clock, workers, std::move(systems), capacity);
	if (!fork || clock || !fork->runtime || fork->runtime->capture() != saved.world()) {
		return std::nullopt;
	}
	return fork;
}

// The surviving root is a valid timer endpoint even after child retirement.
inline bool retained(const TimedReceiver &fork, const WorldCheckpoint &before, StableId root) {
	return fork.runtime->capture() == before && !fork.timers.capture(*fork.runtime) &&
			!fork.timers.schedule(root, root, 1, 19, 1);
}

inline bool inputs(TypeRegistry &types, const TimerCheckpoint &saved, const TimerSwitch &donor, std::size_t workers) {
	auto a = reopen(types, saved, workers);
	auto b = reopen(types, saved, workers);
	if (!a || !b) {
		return false;
	}
	const auto &event = donor.expected.event;
	auto &runtime = *a->runtime;
	const auto request = bind_request(*runtime.world(), event);
	const auto sibling = bind_request(*b->runtime->world(), event);
	auto before = saved.world();
	before.tick = 2;
	if (request.owner == donor.owner || request.target == donor.target || request.owner == sibling.owner ||
			request.target == sibling.target || !runtime.advance(10) || !b->runtime->advance(10)) {
		return false;
	}
	const auto reject = [&](const RuntimeTimers &view, const TimerSwitch &bad) {
		return view.consume_switch(runtime, bad) == SwitchResult::Rejected &&
				retained(*a, before, event.owner) && retained(*b, before, event.owner);
	};
	if (!reject(b->timers, request) || !reject(b->timers, sibling) || !reject(a->timers, donor)) {
		return false;
	}
	const auto wrong = [&](auto edit) {
		auto bad = request;
		edit(bad);
		return reject(a->timers, bad);
	};
	if (!wrong([&](auto &r) { r.owner = sibling.owner; }) ||
			!wrong([&](auto &r) { r.target = sibling.target; }) ||
			!wrong([](auto &r) { ++r.expected.tick; }) ||
			!wrong([](auto &r) { ++r.expected.event.id; }) ||
			!wrong([](auto &r) { r.expected.event.owner = r.expected.event.target; }) ||
			!wrong([](auto &r) { r.expected.event.target = r.expected.event.owner; }) ||
			!wrong([](auto &r) { ++r.expected.event.version; }) ||
			!wrong([](auto &r) { ++r.expected.event.cause; }) ||
			!wrong([](auto &r) { ++r.type.version; }) ||
			!wrong([](auto &r) { r.type.name = "travel.other"; }) ||
			!wrong([](auto &r) { r.type.kind = ValueKind::Vec3; }) ||
			!wrong([](auto &r) { r.type = absent; }) ||
			!wrong([](auto &r) { ++r.scalar; }) ||
			!wrong([](auto &r) { r.before = ComponentSwitch{ false }; }) ||
			!wrong([](auto &r) { r.before = ComponentSwitch{ false }; r.enabled = true; })) {
		return false;
	}
	runtime.pause();
	if (!runtime.clock().paused() || !reject(a->timers, request)) {
		return false;
	}
	runtime.resume();
	const auto alias = a->timers;
	return alias.consume_switch(runtime, request) == SwitchResult::Changed &&
			a->timers.take_due() == Rows{} && a->timers.schedule(event.owner, event.target, 1, 19, 1) == 2 &&
			retained(*b, before, event.owner) && b->timers.take_due() == Rows{ sibling.expected } &&
			b->timers.schedule(event.owner, event.target, 1, 19, 1) == 2;
}

enum class Route { Pair, Debt, Fraction, Historical, Suppressed, Retired, Failed };

inline bool blocked(TypeRegistry &types, const TimerCheckpoint &saved, const TimerEvent &event,
		std::size_t workers, Route route) {
	const TickSystem job{ Phase::Simulate, 1, [route, event](const TickInput &input) {
		if ((route == Route::Suppressed && input.tick == 2) || (route == Route::Retired && input.tick == 3)) {
			return Commands{ Destroy{ event.target } };
		}
		if (route == Route::Failed && input.tick == 3) {
			return Commands{ Spawn{ { { event.owner, 0, {} } } } };
		}
		return Commands{};
	}, {}, {}, {} };
	auto fork = reopen(types, saved, workers, route == Route::Pair ? 2 : 1, { job });
	if (!fork) {
		return false;
	}
	auto &runtime = *fork->runtime;
	const auto &view = fork->timers;
	const auto request = bind_request(*runtime.world(), event);
	Rows expected{ request.expected };
	if (route == Route::Pair) {
		if (view.schedule(event.owner, event.target, 2, 12, 1) != 2) {
			return false;
		}
		expected.push_back({ 2, { 2, event.owner, event.target, 2, 12 } });
	}
	if (!runtime.advance(route == Route::Debt ? 20 : route == Route::Fraction ? 11 : 10) ||
			runtime.clock().completed() != 2 || runtime.clock().outstanding() != (route == Route::Debt ? 1u : 0u) ||
			runtime.clock().remainder() != (route == Route::Fraction ? 1u : 0u)) {
		return false;
	}
	if (route == Route::Failed) {
		return !runtime.advance(10) && !runtime.running() && !runtime.world() &&
				view.consume_switch(runtime, request) == SwitchResult::Rejected && !view.capture(runtime) &&
				!view.schedule(event.owner, event.owner, 1, 19, 1) && view.take_due() == expected && !view.take_due();
	}
	if ((route == Route::Historical || route == Route::Retired) && !runtime.advance(10)) {
		return false;
	}
	const bool gone = route == Route::Suppressed || route == Route::Retired;
	const auto before = runtime.capture();
	const ComponentSnapshot survivor{ { marker, { { event.owner, StableId{ 313 } } } } };
	if (!before || before->tick != (route == Route::Historical || route == Route::Retired ? 3u : 2u) ||
			!runtime.world()->alive(request.owner) || runtime.world()->alive(request.target) == gone ||
			before->components != (gone ? survivor : saved.world().components)) {
		return false;
	}
	if (route == Route::Suppressed) {
		// Capture before any drain so an unread delivery cannot be hidden.
		const auto clean = view.capture(runtime);
		return clean && clean->world() == *before && clean->timers() == TimerSnapshot{ 2, 10, 1, {} } &&
				view.consume_switch(runtime, request) == SwitchResult::Rejected && runtime.capture() == before &&
				view.take_due() == Rows{} && view.schedule(event.owner, event.owner, 1, 19, 1) == 2;
	}
	const auto debt = runtime.clock().outstanding();
	const auto fraction = runtime.clock().remainder();
	return view.consume_switch(runtime, request) == SwitchResult::Rejected &&
			runtime.clock().outstanding() == debt && runtime.clock().remainder() == fraction &&
			retained(*fork, *before, event.owner) && view.take_due() == expected && view.take_due() == Rows{} &&
			view.schedule(event.owner, event.owner, 1, 19, 1) == expected.size() + 1;
}

inline bool exercise(std::size_t workers) {
	const auto draft = standalone_cases::make_draft();
	const auto root = draft.id(standalone_cases::root_key);
	const auto child = draft.id(standalone_cases::child_key);
	TypeRegistry types;
	if (!root || !child || *root == *child || types.register_type(marker) != RegistrationResult::Added ||
			types.register_type(absent) != RegistrationResult::Added || !types.freeze()) {
		return false;
	}
	RuntimeConfig config;
	config.workers = workers;
	config.duration = 10;
	config.types = { marker, absent };
	config.components = { { *root, marker.id, StableId{ 313 } }, { *child, marker.id, StableId{ 212 } } };
	Standalone source;
	if (!source.start(draft, standalone_cases::root_key, std::move(config))) {
		return false;
	}
	const auto timers = RuntimeTimers::attach_bounded(source, 1);
	const TimerEvent event{ 1, *root, *child, 1, 11 };
	if (!timers || timers->schedule(*root, *child, 1, 11, 2) != 1 || !source.advance(10)) {
		return false;
	}
	const auto saved = timers->capture(source);
	const auto donor = bind_request(*source.world(), event);
	if (!saved || saved->timers() != TimerSnapshot{ 1, 10, 1, { { event, 10 } } } || !source.advance(10)) {
		return false;
	}
	source.stop();
	if (timers->consume_switch(source, donor) != SwitchResult::Rejected || timers->capture(source) ||
			timers->take_due() != Rows{ donor.expected } || timers->take_due() || !inputs(types, *saved, donor, workers)) {
		return false;
	}
	bool passed = true;
	for (auto route : { Route::Pair, Route::Debt, Route::Fraction, Route::Historical, Route::Suppressed,
				 Route::Retired, Route::Failed }) {
		passed &= blocked(types, *saved, event, workers, route);
	}
	return passed;
}

} // namespace egp::native_world_test::session_timer_switch_rejection_cases

inline bool run_session_timer_switch_rejection_cases() {
	namespace cases = egp::native_world_test::session_timer_switch_rejection_cases;
	const bool serial = cases::exercise(1);
	const bool parallel = cases::exercise(2);
	return serial && parallel;
}
