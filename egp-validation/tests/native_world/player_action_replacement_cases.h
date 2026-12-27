#pragma once

#include "core/egp_world/player_action.h"
#include "player_travel_cases.h"

#include <memory>
#include <utility>
#include <vector>

namespace egp::native_world_test::player_action_replacement_cases {

using namespace documents;
namespace f = persistent_transfer_fixture;
using Result = PlayerActionResult;

// Keep the actor, role, task and placement identical. Only the host and
// authored root position distinguish this intermediate level from home.
inline std::unique_ptr<History> away_level(const SceneRoles &roles) {
	const auto base = f::make_history(f::Layout::Destination);
	if (!base) {
		return {};
	}
	auto scene = base->current().scene();
	scene.roles = roles;
	for (auto &node : scene.roles->nodes) {
		node.key.scene = scene.instance;
	}
	const auto host = scene.instance;
	const Target offset{ f::right(host), Component::transform, Field::local, {} };
	auto draft = Draft::rehydrate(std::move(scene),
			{ { f::root(host), 40 }, { f::left(host), 70 }, { f::right(host), 20 }, { f::excluded(host), 90 } },
			{ { offset, { 0, 0, 5 } } }, 100);
	if (!draft) {
		return {};
	}
	return std::make_unique<History>(std::move(*draft));
}

inline bool exercise(bool replace) {
	TypeRegistry types;
	FixedStep clock(10, 1);
	PlayerActions actions(types, clock);
	auto &levels = actions.levels();
	auto home = player_travel_cases::role_history(false);
	if (!home || !home->current().scene().roles || home->current().scene().roles->nodes.size() != 2 ||
			!f::register_types(types)) {
		return false;
	}
	auto away = away_level(*home->current().scene().roles);
	if (!away || !away->current().scene().roles || away->current().scene().roles->nodes.size() != 2) {
		return false;
	}
	const auto departure = home->current().scene().roles->nodes[1];
	const auto arrival = away->current().scene().roles->nodes[1];
	AuthoringPublisher publisher(*home, levels);
	const auto donor = f::publish_donor(publisher, *home, levels);
	const auto dest = f::bindings(*away);
	if (!donor || !dest) {
		return false;
	}
	const auto &src = donor->refs;
	const PersistentSelection out{ { src.root, dest->root },
		{ { src.left, dest->left }, { src.right, dest->right } }, { f::marker.id } };
	const PersistentSelection reverse{ { dest->root, src.root },
		{ { dest->left, src.left }, { dest->right, src.right } }, { f::marker.id } };
	const auto a = donor->ticket;
	std::shared_ptr<PlayerTravel> issuer = PlayerTravel::bind({ 501, -37 }, publisher, *home, *away, levels, a, departure);
	const auto old = actions.queue_enabled(issuer, a, f::marker.id, false);
	if (!issuer || !old || !clock.advance(10)) {
		return false;
	}
	unsigned calls = 0;
	Scheduler scheduler(1);
	const std::vector<Job> jobs{
		{ Phase::Simulate, 1, [&](const Snapshot &rows) {
			++calls;
			return rows == donor->checkpoint.records ? Commands{} : Commands{ Destroy{ 999 } };
		} },
	};
	const auto untouched = [&] {
		return calls == 0 && clock.begun() == 0 && clock.completed() == 0 && clock.outstanding() == 1;
	};
	const auto cancelled = issuer->prepare(out, arrival, { f::cell });
	if (!cancelled || actions.run(issuer, *old, clock, scheduler, jobs) != Result::Blocked ||
			!issuer->cancel(cancelled) || !untouched() || !f::unchanged(*donor, publisher, *home, levels)) {
		return false;
	}
	const auto stale = issuer->prepare(out, arrival, { f::cell });
	const auto revision = away->revision();
	const auto pin = away->current().scene().entry;
	if (!stale || stale == cancelled || !away->commit(revision, { Rename{ pin, Object{ 1 }, "Probe" } }) ||
			!away->undo(away->revision()) || away->revision() != revision + 2 || issuer->publish(stale) ||
			issuer->cancel(stale) || !untouched() || !f::unchanged(*donor, publisher, *home, levels) ||
			actions.queue_enabled(issuer, a, f::marker.id, true)) {
		return false;
	}
	const auto delivered = [&](WorldCheckpoint expected) {
		expected.tick = 1;
		auto &marker = expected.components.front().rows.at(2);
		if (marker.owner != 70) {
			return false;
		}
		marker.activation = ComponentSwitch{ false };
		return calls == 1 && clock.completed() == 1 && !clock.outstanding() && levels.capture() == expected;
	};
	if (!replace) {
		return actions.run(issuer, *old, clock, scheduler, jobs) == Result::Changed &&
				actions.run(issuer, *old, clock, scheduler, jobs) == Result::Stale &&
				delivered(donor->checkpoint);
	}

	// Never replace or consume the queued request between publications.
	const auto b = issuer->prepare(out, arrival, { f::cell });
	if (!b || b == a || !issuer->publish(b)) {
		return false;
	}
	const auto middle = issuer->resolve(b);
	std::shared_ptr<PlayerTravel> back = issuer->bind_next(b, *home);
	if (!middle || !back || !levels.world() || middle->id != 70 || middle->role.identity != departure.identity ||
			middle->role.role != departure.role || middle->role.behavior_tree != departure.behavior_tree ||
			middle->task.value != "depart_task" || middle->player.key != 501 || middle->player.value != -37 ||
			middle->handle != levels.world()->find(70) || levels.world()->alive(donor->handles[1])) {
		return false;
	}
	const auto c = back->prepare(reverse, departure, { f::cell });
	if (!c || c == a || c == b || !back->publish(c)) {
		return false;
	}
	const auto actor = back->resolve(c);
	const auto *world = levels.world();
	const WorldCheckpoint expected{ 0, donor->checkpoint.records, f::expected_components(f::Payload::Carried) };
	if (!actor || !world || actor->id != 70 || actor->handle != world->find(70) || actor->handle.epoch != c ||
			actor->player.key != 501 || actor->player.value != -37 || actor->role.key < departure.key ||
			departure.key < actor->role.key || actor->role.identity != departure.identity ||
			actor->role.role != departure.role || actor->role.behavior_tree != departure.behavior_tree ||
			actor->task.value != "depart_task" || world->alive(donor->handles[1]) || world->alive(middle->handle) ||
			levels.capture() != expected || !untouched()) {
		return false;
	}
	// Original issuer, live request, same due tick and stable ID. The old
	// epoch alone must suffice to reject before the scheduler sees any job.
	if (actions.run(issuer, *old, clock, scheduler, jobs) != Result::Stale ||
			actions.run(back, *old, clock, scheduler, jobs) != Result::Stale || !untouched() ||
			levels.capture() != expected) {
		return false;
	}
	const auto fresh = actions.queue_enabled(back, c, f::marker.id, false);
	return fresh && actions.run(back, *fresh, clock, scheduler, jobs) == Result::Changed &&
			actions.run(back, *fresh, clock, scheduler, jobs) == Result::Stale &&
			delivered(expected);
}

} // namespace egp::native_world_test::player_action_replacement_cases

inline bool run_player_action_replacement_cases() {
	const bool preserved = egp::native_world_test::player_action_replacement_cases::exercise(false);
	const bool replaced = egp::native_world_test::player_action_replacement_cases::exercise(true);
	return preserved && replaced;
}
