#pragma once

#include "player_travel_cases.h"
#include "core/egp_world/player_action.h"

#include <memory>
#include <vector>

namespace egp::native_world_test::player_action_lifetime_cases {

using namespace documents;
using Result = PlayerActionResult;
namespace f = persistent_transfer_fixture;

enum class Scenario { CopiedSuccessor, ReleasedPredecessor, ElapsedDue };

inline bool ready(const FixedStep &clock, FixedStep::Count completed) {
	return clock.valid() && clock.duration() == 10 && !clock.paused() &&
			clock.begun() == completed && clock.completed() == completed &&
			clock.scheduled() == completed + 1 && clock.outstanding() == 1 && !clock.remainder();
}

inline bool exercise(Scenario scenario) {
	TypeRegistry types;
	FixedStep clock(10, 1);
	PlayerActions actions(types, clock);
	auto &levels = actions.levels();
	const auto from = player_travel_cases::role_history(false);
	const auto to = player_travel_cases::role_history(true);
	if (!from || !to || !f::register_types(types)) {
		return false;
	}
	AuthoringPublisher publisher(*from, levels);
	const auto donor = f::publish_donor(publisher, *from, levels);
	const auto root = capture_authoring_reference(to->current(), f::root(f::destination));
	const auto left = capture_authoring_reference(to->current(), f::left(f::destination));
	const auto right = capture_authoring_reference(to->current(), f::right(f::destination));
	const auto &source = from->current().scene().roles;
	const auto &target = to->current().scene().roles;
	if (!donor || !root || !left || !right || !source || !target ||
			source->nodes.size() != 2 || target->nodes.size() != 2) {
		return false;
	}
	const auto &refs = donor->refs;
	const PersistentSelection outward{ { refs.root, *root },
		{ { refs.left, *right }, { refs.right, *left } }, { f::marker.id } };
	std::shared_ptr<PlayerTravel> predecessor = PlayerTravel::bind({ 501, -37 }, publisher, *from, *to,
			levels, donor->ticket, source->nodes[1]);
	if (!predecessor) {
		return false;
	}
	const auto ticket = predecessor->prepare(outward, target->nodes[1], { f::cell });
	if (!ticket || !predecessor->publish(ticket) || !levels.world() || !levels.components()) {
		return false;
	}
	std::shared_ptr<PlayerTravel> peer = predecessor->bind_next(ticket, *from);
	const auto actor = levels.world()->find(120);
	const auto resolves = [&](const PlayerTravel &owner) {
		const auto live = owner.resolve(ticket);
		return live && live->id == 120 && live->handle == actor && live->player.key == 501 &&
				live->player.value == -37 && levels.world()->alive(actor);
	};
	// Give the competitor a second present, registered component on the same actor.
	if (!peer || !resolves(*predecessor) || !resolves(*peer) ||
			!levels.components()->insert(actor, f::link.id, StableId{ 90 })) {
		return false;
	}
	auto expected = levels.capture();
	if (!expected || expected->tick || expected->components.size() != 2 ||
			expected->components[0].type.id != f::marker.id || expected->components[0].rows.empty() ||
			expected->components[0].rows.front() != ComponentRecord{ 120, StableId{ 212 } } ||
			levels.components()->activation(actor, f::link.id) != ComponentSwitch{ true }) {
		return false;
	}

	// Reverse declaration order. Each stage has a single writer and joins
	// before the next stage. Workers only compare their supplied snapshots.
	std::vector<Phase> observed;
	Scheduler scheduler(2);
	std::vector<Job> jobs;
	for (const Phase phase : { Phase::Publish, Phase::Collect }) {
		jobs.push_back({ phase, phase == Phase::Collect ? 2u : 1u,
				[phase, rows = expected->records, &observed](const Snapshot &view) {
					observed.push_back(phase);
					return view == rows ? Commands{} : Commands{ Destroy{ 999 } };
				} });
	}
	const auto intact = [&] {
		return ready(clock, expected->tick) && levels.capture() == expected && resolves(*peer) &&
				observed.size() == 2 * expected->tick;
	};
	const auto delivered = [&] {
		++expected->tick;
		expected->components[0].rows.front().activation = ComponentSwitch{ false };
		return clock.completed() == expected->tick && clock.begun() == expected->tick && !clock.outstanding() &&
				levels.capture() == expected && resolves(*peer) && observed.size() == 2 * expected->tick &&
				observed[observed.size() - 2] == Phase::Collect && observed.back() == Phase::Publish;
	};
	const std::weak_ptr<PlayerTravel> prior = predecessor;
	if (scenario == Scenario::CopiedSuccessor) {
		std::shared_ptr<PlayerTravel> issuer = predecessor->bind_next(ticket, *from);
		const auto receipt = actions.queue_enabled(issuer, ticket, f::marker.id, false);
		if (!issuer || !receipt) {
			return false;
		}
		const auto copy = issuer;
		issuer.reset();
		predecessor.reset();
		FixedStep unrelated(10, 1);
		if (!prior.expired() || !resolves(*copy) || !clock.advance(10) || !unrelated.advance(10) ||
				!ready(unrelated, 0) || !intact() || actions.queue_enabled(peer, ticket, f::marker.id, true) ||
				actions.queue_enabled(peer, ticket, f::link.id, false) ||
				actions.run(peer, *receipt, clock, scheduler, jobs) != Result::Stale ||
				actions.run(copy, *receipt, unrelated, scheduler, jobs) != Result::Blocked ||
				actions.run(copy, *receipt, clock, scheduler, {}) != Result::Blocked ||
				!ready(unrelated, 0) || !intact()) {
			return false;
		}
		return actions.run(copy, *receipt, clock, scheduler, jobs) == Result::Changed &&
				actions.run(copy, *receipt, clock, scheduler, jobs) == Result::Stale &&
				ready(unrelated, 0) && delivered();
	}

	const auto old = actions.queue_enabled(predecessor, ticket, f::marker.id, false);
	if (!old || actions.queue_enabled(peer, ticket, f::marker.id, false) || !clock.advance(10) || !intact()) {
		return false;
	}
	if (scenario == Scenario::ElapsedDue) {
		// Complete the reserved tick independently while its issuer remains live.
		if (clock.begin_tick() != 1 || !scheduler.run(*levels.world(), jobs) || !clock.complete_tick(1) ||
				observed != std::vector<Phase>{ Phase::Collect, Phase::Publish }) {
			return false;
		}
		expected->tick = 1;
		if (!clock.advance(10) || !resolves(*predecessor) || !intact() ||
				actions.run(predecessor, *old, clock, scheduler, jobs) != Result::Stale || !intact()) {
			return false;
		}
	} else {
		predecessor.reset();
		if (!prior.expired() || !intact()) {
			return false;
		}
	}

	const auto fresh = actions.queue_enabled(peer, ticket, f::marker.id, false);
	return fresh && actions.run(predecessor ? predecessor : peer, *old, clock, scheduler, jobs) == Result::Stale &&
			!actions.queue_enabled(peer, ticket, f::link.id, false) && intact() &&
			actions.run(peer, *fresh, clock, scheduler, jobs) == Result::Changed &&
			actions.run(peer, *fresh, clock, scheduler, jobs) == Result::Stale && delivered();
}

} // namespace egp::native_world_test::player_action_lifetime_cases

inline bool run_player_action_lifetime_cases() {
	namespace cases = egp::native_world_test::player_action_lifetime_cases;
	const bool copied = cases::exercise(cases::Scenario::CopiedSuccessor);
	const bool released = cases::exercise(cases::Scenario::ReleasedPredecessor);
	const bool elapsed = cases::exercise(cases::Scenario::ElapsedDue);
	return copied && released && elapsed;
}
