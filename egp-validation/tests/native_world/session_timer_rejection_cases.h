#pragma once

#include "core/egp_world/runtime_timers.h"
#include "standalone_cases.h"

#include <memory>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::session_timer_rejection_cases {

namespace fixture = standalone_cases;

struct ClockImage {
	const FixedStep *identity;
	FixedStep::Count duration, scheduled, begun, completed, outstanding, remainder;
	bool valid, paused;

	bool operator==(const ClockImage &) const = default;
};

inline ClockImage observe_clock(const FixedStep &clock) {
	return { &clock, clock.duration(), clock.scheduled(), clock.begun(), clock.completed(),
		clock.outstanding(), clock.remainder(), clock.valid(), clock.paused() };
}

// Copy both values, not another reference to the opaque checkpoint's shared image.
struct Baseline {
	WorldCheckpoint world;
	TimerSnapshot timers;

	bool matches(const TimerCheckpoint &saved) const {
		return saved.world() == world && saved.timers() == timers;
	}
};

inline bool refused(TypeRegistry &registry, const TimerCheckpoint &saved, const Baseline &baseline,
		std::unique_ptr<FixedStep> &clock, std::vector<TickSystem> systems = {},
		std::optional<TagPolicy> policy = std::nullopt) {
	if (!clock || !baseline.matches(saved)) {
		return false;
	}
	const auto before = observe_clock(*clock);
	auto rejected = RuntimeTimers::restore(registry, saved, clock, 1, std::move(systems), std::move(policy));
	return !rejected && clock && observe_clock(*clock) == before && baseline.matches(saved);
}

inline bool retry(TypeRegistry &registry, const TimerCheckpoint &saved, const Baseline &baseline,
		std::unique_ptr<FixedStep> &clock) {
	if (!clock) {
		return false;
	}
	const auto before = observe_clock(*clock);
	auto receiver = RuntimeTimers::restore(registry, saved, clock, 1, {});
	if (!receiver || !receiver->runtime || clock || observe_clock(receiver->runtime->clock()) != before) {
		return false;
	}
	const auto replay = receiver->timers.capture(*receiver->runtime);
	return replay && baseline.matches(*replay) && baseline.matches(saved);
}

inline bool exercise() {
	const auto draft = fixture::make_draft();
	const auto owner = draft.id(fixture::root_key), target = draft.id(fixture::child_key);
	RuntimeConfig config;
	config.duration = 10;
	config.max_ticks_per_batch = 1;
	config.workers = 1;
	Standalone source, twin;
	if (!owner || !target || *owner == *target || !source.start(draft, fixture::root_key, config) ||
			!twin.start(draft, fixture::root_key, config)) {
		return false;
	}
	auto timers = RuntimeTimers::attach(source);
	auto other = RuntimeTimers::attach(twin);
	const TimerEvent event{ 1, *owner, *target, 3, 17 };
	if (!timers || !other || timers->schedule(*owner, *target, 3, 17, 4) != event.id ||
			other->schedule(*owner, *target, 3, 17, 4) != event.id ||
			!source.advance(10) || !twin.advance(10) || !source.world() || !twin.world() ||
			source.world()->epoch() == twin.world()->epoch()) {
		return false;
	}
	const auto saved = timers->capture(source);
	const auto equivalent = other->capture(twin);
	if (!saved || !equivalent || saved->world().tick != 1 || saved->world().tags ||
			saved->timers() != TimerSnapshot{ 1, 10, 1, { { event, 30 } } }) {
		return false;
	}
	const Baseline first{ saved->world(), saved->timers() };
	if (!first.matches(*equivalent) || timers->capture(twin) || other->capture(source)) {
		return false;
	}
	TypeRegistry registry;
	if (!registry.freeze()) {
		return false;
	}
	auto wrong_rate = FixedStep::from_completed(11, 1, 1);
	auto ahead = FixedStep::from_completed(10, 1, 2);
	auto dirty = FixedStep::from_completed(10, 1, 1);
	if (!refused(registry, *saved, first, wrong_rate) || !refused(registry, *saved, first, ahead) ||
			!dirty || !dirty->advance(4) || dirty->remainder() != 4 || !refused(registry, *saved, first, dirty) ||
			!dirty->advance(6) || dirty->outstanding() != 1 || dirty->remainder() != 0 ||
			!refused(registry, *saved, first, dirty) || dirty->begin_tick() != 2 ||
			!refused(registry, *saved, first, dirty)) {
		return false;
	}

	// Fraction and debt cannot be discarded. Match both clocks to a genuine next save.
	if (!source.advance(10) || !dirty->complete_tick(2)) {
		return false;
	}
	const auto later = timers->capture(source);
	if (!later || later->world().tick != 2 || later->timers() != TimerSnapshot{ 2, 10, 1, { { event, 20 } } }) {
		return false;
	}
	const Baseline second{ later->world(), later->timers() };
	if (!retry(registry, *later, second, dirty) || !retry(registry, *later, second, ahead)) {
		return false;
	}

	auto clock = FixedStep::from_completed(10, 1, 1);
	if (!clock) {
		return false;
	}
	clock->pause();
	if (!refused(registry, *saved, first, clock)) {
		return false;
	}
	clock->resume();
	// Engaged empty policy conflicts with absent tags. Missing producer fails after private timer bind.
	if (!refused(registry, *saved, first, clock, {}, TagPolicy{}) ||
			!refused(registry, *saved, first, clock, { TickSystem{ Phase::Simulate, 1, {}, {}, {}, {} } })) {
		return false;
	}
	const auto before = observe_clock(*clock);
	auto receiver = RuntimeTimers::restore(registry, *saved, clock, 1, {});
	if (!receiver || !receiver->runtime || clock || observe_clock(receiver->runtime->clock()) != before ||
			!receiver->runtime->world() || receiver->runtime->world()->epoch() == twin.world()->epoch() ||
			receiver->timers.capture(twin) || other->capture(*receiver->runtime)) {
		return false;
	}
	auto fork_clock = FixedStep::from_completed(10, 1, 1);
	auto fork = RuntimeTimers::restore(registry, *saved, fork_clock, 1, {});
	if (!fork || !fork->runtime || fork_clock || !fork->runtime->world() ||
			fork->runtime->world()->epoch() == receiver->runtime->world()->epoch() ||
			fork->timers.capture(*receiver->runtime) || receiver->timers.capture(*fork->runtime)) {
		return false;
	}
	const auto fork_image = fork->timers.capture(*fork->runtime);
	const auto local = receiver->timers.capture(*receiver->runtime);
	const auto sibling = other->capture(twin);
	return fork_image && first.matches(*fork_image) && local && sibling && first.matches(*local) && first.matches(*sibling) &&
			first.matches(*saved) && first.matches(*equivalent) && second.matches(*later);
}

} // namespace egp::native_world_test::session_timer_rejection_cases

inline bool run_session_timer_rejection_cases() {
	return egp::native_world_test::session_timer_rejection_cases::exercise();
}
