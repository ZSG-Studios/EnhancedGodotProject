#pragma once

#include "core/egp_world/persistent_transfer.h"
#include "persistent_transfer_fixture.h"

#include <iostream>
#include <memory>
#include <utility>

namespace egp::native_world_test::player_travel_cases {

using namespace documents;
namespace f = persistent_transfer_fixture;

inline std::unique_ptr<History> role_history(bool arrival) {
	const auto base = f::make_history(arrival ? f::Layout::Destination : f::Layout::Donor);
	if (!base) {
		return {};
	}
	auto scene = base->current().scene();
	const auto host = scene.instance;
	const SceneTreeId tree{ arrival ? "arrival" : "departure" };
	const SceneSequenceId task{ arrival ? "arrive_task" : "depart_task" };
	scene.roles = SceneRoles{
		{
			{ f::root(host), "traveller", SceneNodeRole::scene_root, {} },
			{ arrival ? f::right(host) : f::left(host), "traveller_actor", SceneNodeRole::behavior_player, tree },
		},
		{ { tree, task, {}, {} } },
		{ { task, {}, {} } },
	};
	const Target offset{ f::right(host), Component::transform, Field::local, {} };
	auto draft = Draft::rehydrate(std::move(scene),
			{ { f::root(host), arrival ? 140 : 40 }, { f::left(host), arrival ? 170 : 70 },
					{ f::right(host), arrival ? 120 : 20 }, { f::excluded(host), 90 } },
			{ { offset, { 0, 0, 5 } } }, 170);
	if (!draft) {
		return {};
	}
	return std::make_unique<History>(std::move(*draft));
}

// Read both bindings from the published host. Resolve their actual keys
// against the live level before following the actor's component and tree.
inline bool live_actor(const AuthoringPublication &live, bool arrival) {
	const auto &draft = live.host.current();
	const auto &roles = draft.scene().roles;
	const auto *world = live.levels.world();
	const auto *store = live.levels.components();
	if (!world || !store || world->epoch() != live.ticket || !roles || roles->nodes.size() != 2 ||
			roles->trees.size() != 1 || roles->sequences.size() != 1) {
		return false;
	}
	const auto &root = roles->nodes[0];
	const auto &actor = roles->nodes[1];
	const auto &tree = roles->trees.front();
	const auto &task = roles->sequences.front();
	const auto host = arrival ? f::destination : f::source;
	const auto resolve_handle = [&](const Key &key, const Key &expected, StableId id) -> Handle {
		const auto ref = capture_authoring_reference(draft, key);
		if (!ref || ref->id != id || key < expected || expected < key) {
			return {};
		}
		const auto view = observe_authoring_availability(live, *ref);
		if (!view || resolve_authoring_reference(live.host, *ref, *view) != ReferenceDecision::Resolved) {
			return {};
		}
		return world->find(ref->id);
	};
	if (root.role != SceneNodeRole::scene_root || root.behavior_tree || root.identity != "traveller" ||
			actor.role != SceneNodeRole::behavior_player || actor.identity != "traveller_actor" ||
			actor.behavior_tree != tree.identity || tree.identity.value != (arrival ? "arrival" : "departure") ||
			tree.root_task != task.identity || task.identity.value != (arrival ? "arrive_task" : "depart_task")) {
		return false;
	}
	const auto parent = resolve_handle(root.key, f::root(host), arrival ? 140 : 40);
	const auto player = resolve_handle(actor.key, arrival ? f::right(host) : f::left(host), arrival ? 120 : 70);
	return world->alive(parent) && world->parent(parent) == Handle{} && world->alive(player) &&
			world->parent(player) == parent && store->find(player, f::marker.id) == ComponentValue{ StableId{ 212 } } &&
			store->activation(player, f::marker.id) == ComponentSwitch{ true };
}

inline bool player_role_follows_explicit_mapping() {
	TypeRegistry types;
	FixedStep clock(10, 1);
	LevelTransition levels(types, clock);
	auto from = role_history(false);
	auto to = role_history(true);
	if (!from || !to || !f::register_types(types)) {
		return false;
	}
	AuthoringPublisher publisher(*from, levels);
	const auto donor = f::publish_donor(publisher, *from, levels);
	if (!donor) {
		return false;
	}
	{
		const auto departure = publisher.resolve(*from, levels, donor->ticket);
		if (!departure || !live_actor(*departure, false)) {
			return false;
		}
	}

	// The sibling paths and labels exist in both levels. Only the explicit
	// correspondence sends the edited actor to the opposite placement.
	const auto root = capture_authoring_reference(to->current(), f::root(f::destination));
	const auto left = capture_authoring_reference(to->current(), f::left(f::destination));
	const auto right = capture_authoring_reference(to->current(), f::right(f::destination));
	if (!root || !left || !right) {
		return false;
	}
	const PersistentSelection selection{ { donor->refs.root, *root },
		{ { donor->refs.left, *right }, { donor->refs.right, *left } }, { f::marker.id } };
	PersistentTransfer transfer(publisher, *from, *to, levels);
	const auto ticket = transfer.prepare(donor->ticket, selection, { f::cell });
	if (!ticket || ticket == donor->ticket || transfer.resolve(ticket) || !f::unchanged(*donor, publisher, *from, levels) ||
			!transfer.publish(ticket) || publisher.resolve(*from, levels, donor->ticket)) {
		return false;
	}
	const auto arrival = transfer.resolve(ticket);
	if (!arrival || &arrival->host != to.get() || arrival->ticket != ticket || !live_actor(*arrival, true)) {
		return false;
	}
	const auto image = levels.capture();
	const Snapshot rows{ { 90, 0, { -6, 0, 0 } }, { 120, 140, { 0, 0, 5 } },
		{ 140, 0, { 12, 0, 0 } }, { 170, 140, { 0, 3, 0 } } };
	const ComponentSnapshot carried{
		{ f::marker, { { 120, StableId{ 212 } }, { 140, StableId{ 101 } }, { 170, StableId{ 303 }, ComponentSwitch{ false } } } },
		{ f::link, { { 140, StableId{ 170 } }, { 170, StableId{ 120 } } } },
	};
	if (!image || image->records != rows || image->components != carried || !image->retired_ids.empty() || image->tags) {
		return false;
	}
	for (const auto old : donor->handles) {
		if (levels.world()->alive(old)) {
			return false;
		}
	}
	return true;
}

} // namespace egp::native_world_test::player_travel_cases

inline bool run_player_travel_cases() {
	if (!egp::native_world_test::player_travel_cases::player_role_follows_explicit_mapping()) {
		std::cerr << "native_world player travel: explicit sibling transfer or arrival role mismatch\n";
		return false;
	}
	return true;
}
