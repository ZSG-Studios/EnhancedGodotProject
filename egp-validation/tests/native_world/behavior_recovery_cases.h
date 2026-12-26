#pragma once

#include "behavior_player_cases.h"
#include "core/egp_world/standalone.h"

#include <limits>
#include <utility>

namespace egp::native_world_test::behavior_recovery_cases {

namespace fixture = behavior_player_cases;

inline bool missed_completion() {
	using Tick = BehaviorTick;
	World world;
	FixedStep clock(10, 2);
	Scheduler scheduler(1);
	const auto product = fixture::cook(false);
	if (!product || !product->get() || !world.spawn_batch(product->get()->scene) || scheduler.started() != 1) {
		return false;
	}
	const auto actor = world.find(70);
	auto missed = BehaviorPlayer::bind(world, clock, *product, actor, fixture::left);
	auto control = BehaviorPlayer::bind(world, clock, *product, world.find(20), fixture::right);
	if (!missed || !control) {
		return false;
	}

	clock.pause();
	if (!clock.advance(10) || clock.begin_tick() || clock.scheduled() ||
			missed->tick() != Tick::Rejected || missed->last_tick()) {
		return false;
	}
	clock.resume();
	const auto open = [&](FixedStep::Count expected) {
		return clock.begin_tick() == expected && scheduler.run(world, {
			{ Phase::Simulate, 1, [](const Snapshot &rows) {
				return rows.size() == 3 ? Commands{} : Commands{ Destroy{ 999 } };
			} },
		});
	};
	if (!clock.advance(20) || !open(1) || missed->tick() != Tick::Succeeded ||
			missed->tick() != Tick::Rejected || missed->last_tick() != 1 ||
			control->tick() != Tick::Succeeded || !clock.complete_tick(1) || clock.complete_tick(1)) {
		return false;
	}
	// Only a direct coordinator can acknowledge tick two without calling one player.
	if (!open(2) || control->tick() != Tick::Succeeded || !clock.complete_tick(2) ||
			missed->tick() != Tick::Rejected || missed->last_tick() != 1 || control->last_tick() != 2 ||
			BehaviorPlayer::bind(world, clock, *product, actor, fixture::left)) {
		return false;
	}
	if (!clock.advance(20)) {
		return false;
	}
	for (FixedStep::Count tick = 3; tick <= 4; ++tick) {
		if (!open(tick) || missed->retired() || missed->tick() != Tick::Rejected ||
				missed->last_tick() != 1 || control->tick() != Tick::Succeeded ||
				control->last_tick() != tick || !clock.complete_tick(tick)) {
			return false;
		}
	}
	return clock.completed() == 4 && !clock.outstanding() && world.find(70) == actor && world.alive(actor);
}

inline bool refusal_and_fresh_session() {
	const auto product = fixture::cook(false);
	RuntimeConfig empty;
	empty.duration = 1;
	empty.workers = 2;
	auto invalid = empty;
	invalid.systems = {
		{ { Phase::Prepare, 1, [](const Snapshot &) { return Commands{ Destroy{ 999 } }; } }, {}, {}, {} },
	};
	Standalone failed;
	if (!product || !failed.start_cooked_with_players(*product, std::move(invalid))) {
		return false;
	}
	const auto old = failed.player(70);
	if (!old || old->last_tick || failed.advance(1) || failed.running() || failed.player(70) ||
			failed.world() || failed.outcome() || failed.advance(0) ||
			failed.start_cooked_with_players(*product, empty) || failed.running()) {
		return false;
	}

	// A fresh coordinator runs an empty graph. Arithmetic refusal occurs before dispatch.
	Standalone fresh;
	if (!fresh.start_cooked_with_players(*product, empty) || !fresh.world() || fresh.world()->alive(old->actor)) {
		return false;
	}
	const auto actor = fresh.world()->find(70);
	const auto at = [&](FixedStep::Count tick) {
		const auto state = fresh.outcome();
		const auto player = fresh.player(70);
		return state && state->scheduled == tick && state->completed == tick &&
				!state->outstanding && !state->remainder && player && player->actor == actor &&
				player->last_tick == tick && fresh.world()->alive(actor);
	};
	return at(0) && fresh.advance(0) && at(0) && fresh.advance(1) && at(1) &&
			!fresh.advance((std::numeric_limits<FixedStep::Count>::max)()) && at(1) &&
			fresh.advance(0) && at(1) && fresh.advance(1) && at(2);
}

} // namespace egp::native_world_test::behavior_recovery_cases

inline bool run_behavior_recovery_cases() {
	namespace cases = egp::native_world_test::behavior_recovery_cases;
	const bool missed = cases::missed_completion();
	const bool recovery = cases::refusal_and_fresh_session();
	return missed && recovery;
}
