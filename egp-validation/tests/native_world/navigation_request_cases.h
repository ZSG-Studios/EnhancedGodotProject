#pragma once

#include "cell_cases.h"
#include "core/egp_world/behavior_sequence_state.h"
#include "core/egp_world/navigation_request.h"

#include <algorithm>
#include <initializer_list>
#include <iostream>
#include <utility>

namespace egp::native_world_test::navigation_request_cases {

using namespace documents;
namespace cells = cell_cases;
using Finish = NavigationFinish;
using Event = SequenceEvent;
using Status = SequenceStatus;

inline bool trace_is(const BehaviorSequence &player, std::initializer_list<SequenceTrace> expected) {
	const auto actual = player.trace();
	return std::equal(actual.begin(), actual.end(), expected.begin(), expected.end());
}

inline bool query_is(const NavigationRequest::Ticket &ticket, Handle actor, Handle target) {
	const auto query = ticket.query();
	// The two placements coincide. Position alone cannot identify the target.
	return query && query->actor == actor && query->target == target && actor != target &&
			query->tick == 1 && query->start == Vec3{ 2, 3, 0 } && query->goal == Vec3{ 2, 3, 0 };
}

inline bool same_slot(TypeRegistry &types, FixedStep &clock, const LevelResume &saved) {
	// Isolate the target unload from the sequence fork. Do not advance time.
	LevelTransition fork(types, clock);
	const auto launch = fork.prepare_resume(saved);
	if (!launch || !fork.publish(launch) || !fork.world() || !fork.cells()) {
		return false;
	}
	const auto &world = *fork.world();
	const auto actor = world.find(cells::west_child);
	const auto east_target = world.find(cells::east_child);
	NavigationRequest slot(fork);
	const auto first = slot.issue(actor, east_target);
	if (!first || !query_is(*first, actor, east_target) || !slot.pending() ||
			slot.finish(*first) != Finish::Completed || slot.pending()) {
		return false;
	}

	// All query fields are identical. Only the issuance distinguishes tickets.
	const auto second = slot.issue(actor, east_target);
	if (!second || !query_is(*second, actor, east_target) || !query_is(*first, actor, east_target) ||
			slot.finish(*first) != Finish::Stale || !slot.pending() || slot.cancel(*first) || !slot.pending() ||
			slot.finish(*second) != Finish::Completed || slot.pending() || slot.finish(*second) != Finish::Stale) {
		return false;
	}

	// A stale finish must not reconcile the new ticket even after target loss.
	const auto lost = slot.issue(actor, east_target);
	return lost && query_is(*lost, actor, east_target) && slot.pending() && fork.cells()->deactivate(cells::east) &&
			!world.alive(east_target) && !fork.cells()->member(cells::east_child) && world.alive(actor) &&
			slot.finish(*second) == Finish::Stale && slot.pending() && !slot.cancel(*second) && slot.pending() &&
			slot.finish(*lost) == Finish::Cancelled && !slot.pending() && !slot.reconcile() &&
			slot.finish(*lost) == Finish::Stale && !slot.cancel(*lost) &&
			clock.begun() == 1 && clock.completed() == 1 && !clock.outstanding();
}

inline bool disconnect_and_restore() {
	auto scene = cells::fixture_scene();
	const auto pin = scene.entry;
	const Key root{ cells::instance, { Placement{ 1 } }, Object{ 1 } };
	const Key agent{ cells::instance, { Placement{ 1 } }, Object{ 2 } };
	const SceneTreeId tree{ "seek" };
	const SceneSequenceId start{ "start" }, leaf{ "leaf" };
	scene.roles = SceneRoles{
		{ { root, "west", SceneNodeRole::scene_root, {} },
			{ agent, "agent", SceneNodeRole::behavior_player, tree } },
		{ { tree, start, {}, {} } },
		{ { start, { leaf.value }, {} }, { leaf, {}, {} } },
	};
	const History history(Draft(std::move(scene), cells::west_root));
	const auto product = cook_entry(history, CookSelection(history, history.revision(), pin, cells::instance,
			root, cells::west_root, { { root, cells::west_root }, { agent, cells::west_child } }));
	TypeRegistry types;
	FixedStep clock(10, 1);
	LevelTransition levels(types, clock);
	if (!product || !types.freeze()) {
		return false;
	}
	const auto launch = levels.prepare(history.current(), { cells::west, cells::east });
	if (!launch || !levels.publish(launch) || !levels.world() || !levels.cells()) {
		return false;
	}
	auto &world = *levels.world();
	auto &controller = *levels.cells();
	const auto actor = world.find(cells::west_child);
	const auto target = world.find(cells::east_child);
	auto player = BehaviorSequence::bind(world, clock, *product, actor, agent, 1, target);
	NavigationRequest requests(levels);
	const SequenceTrace entered{ 1, Event::Entered, "start", 0 };
	if (!player || !clock.advance(10) || clock.begin_tick() != 1 || player->tick() != Status::Running ||
			!clock.complete_tick(1) || !trace_is(*player, { entered })) {
		return false;
	}
	const auto state = BehaviorSequenceState::capture(*player);
	const auto saved = levels.capture_resume();
	const auto q1 = requests.issue(actor, target);
	if (!state || !saved || state->tick() != 1 || saved->tick() != 1 || !q1 || !query_is(*q1, actor, target) ||
			!requests.pending() || requests.issue(actor, target) || !clock.advance(10) || clock.begin_tick() != 2 ||
			requests.finish(*q1) != Finish::Blocked || !requests.pending()) {
		return false;
	}

	// The coordinator reconciles after structural work. Only the sequence emits an exit.
	const SequenceTrace cancelled{ 2, Event::Cancelled, "start", 0 };
	if (!controller.deactivate(cells::east) || controller.member(cells::east_child) || world.alive(target) ||
			!world.alive(actor) || !requests.reconcile() || requests.reconcile() || requests.pending() ||
			requests.finish(*q1) != Finish::Stale || player->tick() != Status::Cancelled ||
			!clock.complete_tick(2) || player->cancel() || BehaviorSequenceState::capture(*player) ||
			!trace_is(*player, { entered, cancelled })) {
		return false;
	}
	const auto reload = controller.prepare(cells::east);
	if (!reload || !controller.activate(reload)) {
		return false;
	}
	const auto replacement = world.find(cells::east_child);
	auto restored_clock = FixedStep::from_completed(10, 1, saved->tick());
	if (!restored_clock || !world.alive(replacement) || replacement.epoch != target.epoch ||
			world.alive(target) || world.find(cells::west_child) != actor || requests.issue(actor, target) ||
			requests.finish(*q1) != Finish::Stale || requests.pending() || !query_is(*q1, actor, target) ||
			state->resume(world, *restored_clock, *product, actor, agent, replacement) ||
			!clock.advance(10) || clock.begin_tick() != 3 || player->tick() != Status::Rejected ||
			!clock.complete_tick(3) || player->status() != Status::Cancelled || !trace_is(*player, { entered, cancelled })) {
		return false;
	}

	if (!same_slot(types, *restored_clock, *saved)) {
		return false;
	}

	// Restore the running fork, never the cancelled invocation or its pending work.
	LevelTransition restored(types, *restored_clock);
	const auto ticket = restored.prepare_resume(*saved);
	if (!ticket || !restored.publish(ticket) || !restored.world() || !restored.cells()) {
		return false;
	}
	const auto &fresh = *restored.world();
	const auto next_actor = fresh.find(cells::west_child);
	const auto next_target = fresh.find(cells::east_child);
	NavigationRequest next(restored);
	if (fresh.epoch() <= world.epoch() || fresh.alive(actor) || fresh.alive(target) || fresh.alive(replacement) ||
			!restored.cells()->active(cells::west) || !restored.cells()->active(cells::east) ||
			next.pending() || next.issue(actor, next_target) || next.issue(next_actor, target) ||
			state->resume(fresh, *restored_clock, *product, next_actor, agent, target)) {
		return false;
	}
	auto resumed = state->resume(fresh, *restored_clock, *product, next_actor, agent, next_target);
	if (!resumed || resumed->status() != Status::Running || resumed->actor() != next_actor) {
		return false;
	}
	const auto q2 = next.issue(next_actor, next_target);
	if (!q2 || !query_is(*q2, next_actor, next_target) || next.finish(*q1) != Finish::Stale ||
			next.cancel(*q1) || next.finish(*q1) != Finish::Stale || !next.pending() ||
			!trace_is(*resumed, { entered }) || !restored_clock->advance(10) || restored_clock->begin_tick() != 2 ||
			next.reconcile() || resumed->tick() != Status::Succeeded || !restored_clock->complete_tick(2)) {
		return false;
	}
	return next.cancel(*q2) && !next.pending() && next.finish(*q2) == Finish::Stale &&
			!next.cancel(*q2) && !resumed->cancel() && resumed->tick() == Status::Rejected &&
			trace_is(*resumed, { entered, { 2, Event::Entered, "leaf", 1 },
					{ 2, Event::Succeeded, "leaf", 1 }, { 2, Event::Succeeded, "start", 0 } });
}

} // namespace egp::native_world_test::navigation_request_cases

inline bool run_navigation_request_cases() {
	if (!egp::native_world_test::navigation_request_cases::disconnect_and_restore()) {
		std::cerr << "native_world navigation request: cell loss, cancellation or restored ticket mismatch\n";
		return false;
	}
	return true;
}
