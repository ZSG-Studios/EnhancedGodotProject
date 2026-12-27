#pragma once

#include "character_authored_donor.h"

#include <cstddef>
#include <memory>
#include <utility>
#include <vector>

namespace egp::native_world_test::character_trip_cases {

namespace f = character_receiver_cases;

inline bool matches(const documents::PlayerActor &actor, CharacterTrip::Ticket ticket, bool arrived) {
	using namespace documents;
	const Key key{ Instance{ arrived ? 19u : 9u }, {}, Object{ arrived ? 12u : 4u } };
	const auto &role = actor.role;
	return f::same_record(actor.player) && actor.handle.epoch == ticket && actor.id == (arrived ? 140u : 40u) &&
			!(role.key < key) && !(key < role.key) && role.role == SceneNodeRole::behavior_player &&
			role.identity == (arrived ? "arrival_actor" : "new_actor") && role.behavior_tree &&
			role.behavior_tree->value == (arrived ? "arrival" : "departure") &&
			actor.task.value == (arrived ? "enter" : "leave");
}

inline bool root_role(const documents::History &history, const documents::AuthoringReference &root, bool arrived) {
	const auto &draft = history.current();
	const auto &roles = draft.scene().roles;
	if (!roles || roles->nodes.size() != 2 || roles->trees.size() != 1 || roles->sequences.size() != 1) {
		return false;
	}
	const auto &node = roles->nodes.front();
	return node.role == documents::SceneNodeRole::scene_root && !node.behavior_tree &&
			node.identity == (arrived ? "destination_root" : "player_root") &&
			!(node.key < root.key) && !(root.key < node.key) && draft.id(node.key) == root.id &&
			root.id == (arrived ? 110u : 10u);
}

inline bool exercise(std::size_t workers) {
	auto donor = character_authored_donor::make(workers);
	if (!donor || !donor->applied || !donor->origin || !donor->settled || !donor->initial) {
		return false;
	}
	auto &authored = donor->authored;
	std::shared_ptr<documents::History> after(std::move(authored.after));
	std::shared_ptr<documents::History> destination(std::move(authored.destination));
	const auto &saved = *donor->settled;
	const auto replaced = donor->applied->find(f::replacement);
	const auto startup = donor->initial->owner.epoch;
	if (!after || !destination || !root_role(*after, authored.selection.root.source, false) ||
			!root_role(*destination, authored.selection.root.destination, true) ||
			donor->startup.floor != 30 || after->current().high_water() != 40 ||
			destination->current().high_water() != 140 || after->current().id(donor->startup.actor.key) ||
			after->current().id(authored.selected.key) != f::replacement || !replaced.epoch ||
			saved.timed.world().retired_ids != std::vector<StableId>{ f::original }) {
		return false;
	}

	auto trip = CharacterTrip::begin(donor->applied, donor->types, *donor->origin, after,
			donor->source_revision, authored.selected, destination);
	if (!trip || donor->applied) {
		return false;
	}
	// No external History or CharacterOrigin owner participates in the trip.
	after.reset();
	destination.reset();
	donor->origin.reset();
	authored.before.reset();
	const auto source = trip->ticket();
	const auto departure = trip->resolve(source);
	if (!source || source == startup || source == replaced.epoch || !departure ||
			!matches(*departure, source, false) || departure->handle == replaced) {
		return false;
	}
	const auto lineage = [&] {
		const auto origin = trip->origin_checkpoint();
		return trip->tick() == 50 && trip->duration() == 100 && f::same_record(origin.record) &&
				origin.player == f::player && origin.character == f::replacement &&
				origin.timed.world() == saved.timed.world() && origin.timed.timers() == saved.timed.timers() &&
				origin.timed.timers() == TimerSnapshot{ 50, 100, 1, {} };
	};
	const auto retained = [&] {
		const auto actor = trip->resolve(source);
		return lineage() && trip->ticket() == source && actor && matches(*actor, source, false) &&
				actor->handle == departure->handle && trip->capture() == saved.timed.world();
	};
	if (!retained()) {
		return false;
	}

	const auto first = trip->prepare(authored.selection, authored.arrival);
	if (!first || first == source || trip->resolve(first) || !retained() ||
			trip->publish(source) || trip->cancel(source) || !retained() ||
			!trip->cancel(first) || trip->resolve(first) || trip->publish(first) || !retained()) {
		return false;
	}
	const auto retry = trip->prepare(authored.selection, authored.arrival);
	if (!retry || retry == first || retry == source || retry == startup || retry == replaced.epoch ||
			trip->resolve(retry) || trip->cancel(first) || trip->publish(first) || !retained() ||
			!trip->publish(retry)) {
		return false;
	}

	// Destination poses come from its authoring revision. Only the link is
	// remapped. Both numeric payloads remain 20 with distinct activation.
	const WorldCheckpoint expected{ 50,
		{ { 110, 0, { 12, 0, 0 } }, { 130, 110, { 0, 0, 9 } }, { 140, 110, { 0, 5, 0 } } },
		{ { f::schema.link, { { 110, StableId{ 140 } } } },
				{ f::schema.vector, { { 140, f::motion } } },
				{ f::schema.opaque, { { 130, f::original }, { 140, f::original, f::disabled } } } },
		{} };
	const auto arrival = trip->resolve(retry);
	if (!arrival || !matches(*arrival, retry, true) || arrival->handle == departure->handle ||
			trip->ticket() != retry || trip->resolve(source) || trip->resolve(first) ||
			trip->capture() != expected || !lineage()) {
		return false;
	}
	if (trip->publish(retry) || trip->cancel(retry) || trip->prepare(authored.selection, authored.arrival)) {
		return false;
	}
	const auto final_actor = trip->resolve(retry);
	return final_actor && matches(*final_actor, retry, true) && final_actor->handle == arrival->handle &&
			trip->ticket() == retry && !trip->resolve(source) && !trip->resolve(first) &&
			trip->capture() == expected && lineage();
}

} // namespace egp::native_world_test::character_trip_cases

inline bool run_character_trip_cases() {
	namespace cases = egp::native_world_test::character_trip_cases;
	const bool serial = cases::exercise(1);
	const bool parallel = cases::exercise(2);
	return serial && parallel;
}
