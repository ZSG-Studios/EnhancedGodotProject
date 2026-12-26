#pragma once

#include "core/egp_world/player_action.h"
#include "player_travel_cases.h"

#include <array>
#include <cstddef>
#include <memory>
#include <vector>

namespace egp::native_world_test::player_action_schedule_cases {

using namespace documents;
using Result = PlayerActionResult;
namespace f = persistent_transfer_fixture;

inline bool schedule(std::size_t workers, bool duplicate) {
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
	const auto &roles = from->current().scene().roles;
	if (!donor || !roles || roles->nodes.size() != 2) {
		return false;
	}
	const auto ticket = donor->ticket;
	const auto actor = donor->handles[1];
	std::shared_ptr<PlayerTravel> player = PlayerTravel::bind({ 501, -37 }, publisher, *from, *to,
			levels, ticket, roles->nodes[1]);
	const auto receipt = actions.queue_enabled(player, ticket, f::marker.id, false);
	const auto marker = [&](bool enabled) {
		const auto *store = levels.components();
		return levels.world() && levels.world()->find(70) == actor && levels.world()->alive(actor) && store &&
				store->activation(actor, f::marker.id) == ComponentSwitch{ enabled } &&
				store->find(actor, f::marker.id) == ComponentValue{ StableId{ 212 } };
	};

	// Each same-phase producer writes its own slot. Read both only after the barrier.
	using Counts = std::array<unsigned, 2>;
	Counts calls{};
	Scheduler scheduler(workers);
	const auto producer = [&](std::size_t index) {
		return [&, index](const Snapshot &rows) {
			++calls[index];
			return rows == donor->checkpoint.records ? Commands{} : Commands{ Destroy{ 999 } };
		};
	};
	const std::vector<Job> valid{
		{ Phase::Simulate, 1, producer(0) },
		{ Phase::Simulate, 2, producer(1) },
	};
	if (!player || !receipt || scheduler.started() != workers || !marker(true) || !clock.advance(10) ||
			actions.run(player, *receipt, clock, scheduler, {}) != Result::Blocked ||
			clock.scheduled() != 1 || clock.begun() || clock.completed() || clock.outstanding() != 1 ||
			calls != Counts{} || !marker(true) || levels.capture() != donor->checkpoint ||
			actions.queue_enabled(player, ticket, f::marker.id, true)) {
		return false;
	}

	// Retry the original reservation without advancing time or replenishing the budget.
	if (duplicate) {
		auto invalid = valid;
		invalid[1].producer = invalid[0].producer;
		const auto failed_open = [&] {
			return calls == Counts{} && clock.scheduled() == 1 && clock.begun() == 1 &&
					clock.completed() == 0 && clock.outstanding() == 1 && !levels.capture() &&
					marker(true) && levels.world()->snapshot() == donor->checkpoint.records;
		};
		return actions.run(player, *receipt, clock, scheduler, invalid) == Result::Failed && failed_open() &&
				actions.run(player, *receipt, clock, scheduler, valid) == Result::Failed &&
				!actions.queue_enabled(player, ticket, f::marker.id, false) && failed_open();
	}

	auto expected = donor->checkpoint;
	expected.tick = 1;
	// The canonical marker column is ordered by owner 20, 40, 70, 90.
	expected.components.at(0).rows.at(2).activation = ComponentSwitch{ false };
	const auto delivered = [&] {
		return calls == Counts{ 1, 1 } && clock.scheduled() == 1 && clock.begun() == 1 &&
				clock.completed() == 1 && !clock.outstanding() && marker(false) && levels.capture() == expected;
	};
	return actions.run(player, *receipt, clock, scheduler, valid) == Result::Changed && delivered() &&
			actions.run(player, *receipt, clock, scheduler, valid) == Result::Stale && delivered();
}

} // namespace egp::native_world_test::player_action_schedule_cases

inline bool run_player_action_schedule_cases() {
	using egp::native_world_test::player_action_schedule_cases::schedule;
	const bool retry_one = schedule(1, false);
	const bool retry_two = schedule(2, false);
	const bool duplicate_one = schedule(1, true);
	const bool duplicate_two = schedule(2, true);
	return retry_one && retry_two && duplicate_one && duplicate_two;
}
