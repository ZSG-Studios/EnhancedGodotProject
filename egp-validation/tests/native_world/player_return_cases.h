#pragma once

#include "core/egp_world/player_travel.h"
#include "player_travel_cases.h"

#include <array>
#include <iostream>

namespace egp::native_world_test::player_return_cases {

using namespace documents;
namespace f = persistent_transfer_fixture;

inline bool round_trip() {
	TypeRegistry types;
	FixedStep clock(10, 1);
	LevelTransition levels(types, clock);
	auto from = player_travel_cases::role_history(false);
	auto to = player_travel_cases::role_history(true);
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
	const auto &departure = source->nodes[1];
	const auto &arrival = target->nodes[1];
	const auto &refs = donor->refs;
	const PersistentSelection outward{ { refs.root, *root },
		{ { refs.left, *right }, { refs.right, *left } }, { f::marker.id } };
	const PersistentSelection reverse{ { *root, refs.root },
		{ { *right, refs.left }, { *left, refs.right } }, { f::marker.id } };

	const auto at = [&](const PlayerTravel &owner, PlayerTravel::Ticket ticket, bool away, Handle expected) {
		const auto actor = owner.resolve(ticket);
		const auto *world = levels.world();
		const auto key = away ? f::right(f::destination) : f::left(f::source);
		const StableId id = away ? 120 : 70;
		return actor && world && levels.instance() == (away ? f::destination : f::source) &&
				world->epoch() == ticket && world->alive(expected) && world->find(id) == expected &&
				actor->handle == expected && actor->id == id && actor->player.key == 501 && actor->player.value == -37 &&
				owner.record().key == 501 && owner.record().value == -37 &&
				world->parent(expected) == world->find(away ? 140 : 40) &&
				!(key < actor->role.key) && !(actor->role.key < key) &&
				actor->role.identity == "traveller_actor" && actor->role.role == SceneNodeRole::behavior_player &&
				actor->role.behavior_tree && actor->role.behavior_tree->value == (away ? "arrival" : "departure") &&
				actor->task.value == (away ? "arrive_task" : "depart_task");
	};
	const auto retired = [&](const std::array<Handle, 4> &handles) {
		for (const auto handle : handles) {
			if (levels.world()->alive(handle)) {
				return false;
			}
		}
		return true;
	};

	const auto a = donor->ticket;
	const auto original = levels.world()->find(70);
	auto outbound = PlayerTravel::bind({ 501, -37 }, publisher, *from, *to, levels, a, departure);
	if (!outbound || !at(*outbound, a, false, original) || outbound->bind_next(a, *from)) {
		return false;
	}
	const auto b = outbound->prepare(outward, arrival, { f::cell });
	if (!b || b == a || outbound->bind_next(b, *from) || outbound->resolve(b) ||
			!f::unchanged(*donor, publisher, *from, levels) || !outbound->publish(b) ||
			!levels.world() || outbound->resolve(a) || publisher.resolve(*from, levels, a) ||
			outbound->bind_next(a, *from) || !retired(donor->handles)) {
		return false;
	}
	const std::array<Handle, 4> interim{ levels.world()->find(120), levels.world()->find(140),
		levels.world()->find(170), levels.world()->find(90) };
	const auto image = levels.capture();
	const ComponentSnapshot carried{
		{ f::marker, { { 120, StableId{ 212 } }, { 140, StableId{ 101 } }, { 170, StableId{ 303 }, ComponentSwitch{ false } } } },
		{ f::link, { { 140, StableId{ 170 } }, { 170, StableId{ 120 } } } },
	};
	if (!image || image->components != carried || !at(*outbound, b, true, interim[0])) {
		return false;
	}
	// Both borrowers are destroyed before outbound, which owns B's publisher.
	auto back = outbound->bind_next(b, *from);
	auto peer = outbound->bind_next(b, *from);
	const auto still_away = [&] {
		if (!at(*outbound, b, true, interim[0]) || !at(*back, b, true, interim[0]) ||
				!at(*peer, b, true, interim[0]) || levels.capture() != image) {
			return false;
		}
		for (const auto handle : interim) {
			if (!levels.world()->alive(handle)) {
				return false;
			}
		}
		return true;
	};
	if (!back || !peer || !still_away()) {
		return false;
	}
	const auto c = back->prepare(reverse, departure, { f::cell });
	if (!c || c == a || c == b || back->resolve(c) || peer->resolve(c) ||
			peer->prepare(reverse, departure, { f::cell }) || peer->publish(c) || peer->cancel(c) ||
			!still_away() || !back->publish(c) || !levels.world()) {
		return false;
	}

	const auto home = levels.world()->find(70);
	const auto final_image = levels.capture();
	return home != original && home != interim[0] && retired(donor->handles) && retired(interim) &&
			!publisher.resolve(*from, levels, a) && !publisher.resolve(*from, levels, c) &&
			!outbound->resolve(a) && !outbound->resolve(b) && !outbound->resolve(c) &&
			!outbound->bind_next(b, *from) && !back->resolve(a) && !back->resolve(b) &&
			!peer->resolve(b) && !peer->resolve(c) && !peer->prepare(reverse, departure, { f::cell }) &&
			!peer->publish(c) && !peer->cancel(c) && !back->publish(c) &&
			at(*back, c, false, home) && final_image && final_image->records == f::expected_rows(f::Layout::Donor) &&
			final_image->components == f::expected_components(f::Payload::Carried) &&
			final_image->retired_ids.empty() && !final_image->tags && !clock.begun() && !clock.completed();
}

} // namespace egp::native_world_test::player_return_cases

inline bool run_player_return_cases() {
	if (!egp::native_world_test::player_return_cases::round_trip()) {
		std::cerr << "native_world player return: barrier, actor or carried state mismatch\n";
		return false;
	}
	return true;
}
