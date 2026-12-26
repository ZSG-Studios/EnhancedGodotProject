#pragma once

#include "core/egp_world/player_travel.h"
#include "player_travel_cases.h"

#include <iostream>
#include <utility>

namespace egp::native_world_test::player_binding_cases {

using namespace documents;
namespace f = persistent_transfer_fixture;

inline bool local_player_handoff() {
	const auto check = [](bool ok, const char *detail) {
		if (!ok) {
			std::cerr << "native_world player binding: " << detail << '\n';
		}
		return ok;
	};
	TypeRegistry types;
	FixedStep clock(10, 1);
	LevelTransition levels(types, clock);
	auto from = player_travel_cases::role_history(false);
	auto to = player_travel_cases::role_history(true);
	auto foreign = player_travel_cases::role_history(false);
	if (!from || !to || !foreign || !f::register_types(types)) {
		return false;
	}
	AuthoringPublisher publisher(*from, levels);
	AuthoringPublisher other(*from, levels);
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
	const auto departure = source->nodes[1];
	const auto arrival = target->nodes[1]; // Own the value across destination edits.
	LocalPlayerRecord initial{ 501, -37 };
	const auto bind = [&](const AuthoringPublisher &owner, const History &host, const SceneNodeBinding &role) {
		return PlayerTravel::bind(initial, owner, host, *to, levels, donor->ticket, role);
	};
	auto sibling = departure;
	sibling.key = f::right(f::source);
	if (!check(!bind(other, *from, departure) && !bind(publisher, *foreign, departure) &&
						!bind(publisher, *from, sibling) &&
						!PlayerTravel::bind({ 0, -37 }, publisher, *from, *to, levels, donor->ticket, departure),
				"reject wrong publisher, lookalike History, sibling path and zero local key")) {
		return false;
	}
	const PersistentSelection mapping{ { donor->refs.root, *root },
		{ { donor->refs.left, *right }, { donor->refs.right, *left } }, { f::marker.id } };
	const auto events = levels.world()->events();
	const auto old = levels.world()->find(70);
	auto peer = PlayerTravel::bind({ 502, -38 }, publisher, *from, *to, levels, donor->ticket, departure);
	const auto peer_on_donor = [&] {
		const auto actor = peer->resolve(donor->ticket);
		return f::unchanged(*donor, publisher, *from, levels) && levels.world()->events() == events &&
				actor && actor->player.key == 502 && actor->player.value == -38 &&
				actor->id == 70 && actor->handle == old && levels.world()->alive(old);
	};
	if (!check(peer && peer_on_donor(), "bind a second owner to the live donor receipt")) {
		return false;
	}
	PlayerTravel::Ticket abandoned = 0;
	{
		auto first = bind(publisher, *from, departure);
		if (!first) {
			return false;
		}
		abandoned = first->prepare(mapping, arrival, { f::cell });
		if (!check(abandoned && !first->resolve(abandoned) && !peer->resolve(abandoned) &&
							!peer->prepare(mapping, arrival, { f::cell }) && peer_on_donor(),
					"leave a real pending replacement to the preparing owner's destructor")) {
			return false;
		}
	}
	if (!check(!levels.publish(abandoned) && !levels.cancel(abandoned) && peer_on_donor(),
				"abandonment preserves the original actor and journal")) {
		return false;
	}
	auto travel = bind(publisher, *from, departure);
	initial = {};
	if (!travel) {
		return false;
	}
	const auto stable = [](LocalPlayerRecord record) {
		const auto [key, value] = record;
		return key == 501 && value == -37;
	};
	const auto actor_matches = [&](PlayerTravel::Ticket ticket, bool arrived) {
		const auto actor = travel->resolve(ticket);
		const auto *world = levels.world();
		const auto *store = levels.components();
		const auto key = arrived ? f::right(f::destination) : f::left(f::source);
		const StableId id = arrived ? 120 : 70;
		return actor && world && store && world->epoch() == ticket && stable(travel->record()) && stable(actor->player) &&
				actor->id == id && actor->handle == world->find(id) && world->alive(actor->handle) &&
				world->alive(world->find(arrived ? 140 : 40)) && world->parent(actor->handle) == world->find(arrived ? 140 : 40) &&
				!(key < actor->role.key) && !(actor->role.key < key) &&
				actor->role.identity == "traveller_actor" && actor->role.role == SceneNodeRole::behavior_player &&
				actor->role.behavior_tree && actor->role.behavior_tree->value == (arrived ? "arrival" : "departure") &&
				actor->task.value == (arrived ? "arrive_task" : "depart_task") &&
				store->find(actor->handle, f::marker.id) == ComponentValue{ StableId{ 212 } } &&
				store->activation(actor->handle, f::marker.id) == ComponentSwitch{ true };
	};
	const auto hidden = [&](PlayerTravel::Ticket ticket) {
		return !travel->resolve(ticket) && actor_matches(donor->ticket, false) &&
				f::unchanged(*donor, publisher, *from, levels) && levels.world()->events() == events &&
				levels.world()->find(120) == Handle{} && levels.world()->find(140) == Handle{} &&
				levels.world()->find(170) == Handle{};
	};
	auto same_path = mapping;
	std::swap(same_path.members[0].destination, same_path.members[1].destination);
	auto wrong_tree = arrival;
	wrong_tree.behavior_tree = departure.behavior_tree;
	if (!check(hidden(0) && !travel->prepare(same_path, arrival, { f::cell }) &&
						!travel->prepare(mapping, wrong_tree, { f::cell }) && hidden(0),
				"require the explicit cross-placement pair and destination tree")) {
		return false;
	}

	const auto cancelled = travel->prepare(mapping, arrival, { f::cell });
	if (!check(cancelled && cancelled != abandoned && hidden(abandoned) &&
						!travel->publish(abandoned) && !travel->cancel(abandoned) &&
						!peer->publish(cancelled) && !peer->cancel(cancelled) && !peer->resolve(cancelled) && peer_on_donor(),
				"fresh reservation rejects the abandoned ticket and a bound peer with the exact new ticket")) {
		return false;
	}
	if (!check(cancelled && hidden(cancelled) && !travel->cancel(donor->ticket) && !travel->publish(donor->ticket) &&
						!levels.publish(cancelled) && !levels.cancel(cancelled) && hidden(cancelled) &&
						travel->cancel(cancelled) && !travel->publish(cancelled) && hidden(cancelled),
				"only the preparing owner can release the hidden actor")) {
		return false;
	}

	const auto revision = to->revision();
	const auto pin = to->current().scene().entry;
	const auto stale = travel->prepare(mapping, arrival, { f::cell });
	if (!check(stale && stale != cancelled && hidden(stale) &&
						to->commit(revision, { Rename{ pin, Object{ 1 }, "Binding probe" } }) &&
						to->undo(to->revision()) && to->revision() == revision + 2 &&
						!travel->publish(stale) && !travel->cancel(stale) && hidden(stale),
				"undo cannot revive an older pending destination")) {
		return false;
	}

	const auto ticket = travel->prepare(mapping, arrival, { f::cell });
	if (!check(ticket && ticket != abandoned && stale != abandoned &&
						!peer->cancel(ticket) && !peer->publish(ticket) && !peer->resolve(ticket) &&
						peer_on_donor() && hidden(ticket) && levels.world()->find(70) == old,
				"foreign completion leaves the original actor and pending publication intact")) {
		return false;
	}
	if (!check(ticket && ticket != cancelled && ticket != stale && hidden(ticket) &&
						!travel->cancel(cancelled) && !travel->publish(stale) && hidden(ticket) &&
						travel->publish(ticket) && actor_matches(ticket, true) &&
						clock.begun() == 0 && clock.completed() == 0 && levels.instance() == f::destination &&
						!levels.world()->alive(old) && !publisher.resolve(*from, levels, donor->ticket) &&
						!travel->resolve(donor->ticket) && !travel->resolve(cancelled) && !travel->resolve(stale),
				"one barrier must replace the actor and preserve only the local player record")) {
		return false;
	}
	const auto image = levels.capture();
	const Snapshot rows{ { 90, 0, { -6, 0, 0 } }, { 120, 140, { 0, 0, 5 } },
		{ 140, 0, { 12, 0, 0 } }, { 170, 140, { 0, 3, 0 } } };
	const ComponentSnapshot carried{
		{ f::marker, { { 120, StableId{ 212 } }, { 140, StableId{ 101 } }, { 170, StableId{ 303 }, ComponentSwitch{ false } } } },
		{ f::link, { { 140, StableId{ 170 } }, { 170, StableId{ 120 } } } },
	};
	if (!check(image && image->records == rows && image->components == carried && image->retired_ids.empty() &&
						!image->tags && !peer->resolve(ticket) && !peer->resolve(donor->ticket) && !travel->resolve(abandoned),
				"only the publishing owner resolves the full remapped tree and carried links")) {
		return false;
	}
	for (const auto handle : donor->handles) {
		if (!check(!levels.world()->alive(handle), "retire every donor handle including reused ID 90")) {
			return false;
		}
	}
	return check(!travel->publish(ticket) && !travel->cancel(ticket) &&
					!travel->prepare(mapping, arrival, { f::cell }) && actor_matches(ticket, true),
			"completed owner remains bound to exactly one arrival");
}

} // namespace egp::native_world_test::player_binding_cases

inline bool run_player_binding_cases() {
	return egp::native_world_test::player_binding_cases::local_player_handoff();
}
