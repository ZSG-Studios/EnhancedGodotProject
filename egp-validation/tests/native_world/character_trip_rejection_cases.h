#pragma once

#include "character_authored_donor.h"

#include <memory>
#include <optional>
#include <utility>

namespace egp::native_world_test::character_trip_rejection_cases {

namespace f = character_receiver_cases;
using namespace documents;

inline bool exercise(std::size_t workers) {
	auto donor = character_authored_donor::make(workers);
	if (!donor || !donor->applied || !donor->settled || !donor->origin) {
		return false;
	}
	auto &authored = donor->authored;
	const std::shared_ptr<History> source(std::move(authored.after));
	const std::shared_ptr<const History> destination(std::move(authored.destination));
	const auto &selection = authored.selection;
	if (!source || !destination || selection.members.size() != 2) {
		return false;
	}
	const auto &selected = authored.selected;
	const auto &arrival = authored.arrival;
	const auto &saved = *donor->settled;
	const auto same_pair = [&](const CharacterCheckpoint &pair) {
		return f::same_record(pair.record) && pair.player == saved.player && pair.character == saved.character &&
				pair.timed.world() == saved.timed.world() && pair.timed.timers() == saved.timed.timers();
	};

	auto &receiver = donor->applied;
	const auto *original = receiver.get();
	const auto player = receiver->find(f::player), actor = receiver->find(f::replacement), peer = receiver->find(f::peer);
	const auto journal = receiver->events();
	const auto intact = [&] {
		if (!receiver || receiver.get() != original) {
			return false;
		}
		const auto pair = receiver->capture();
		return pair && same_pair(*pair) && receiver->tick() == 50 && !receiver->held() &&
				receiver->events() == journal && receiver->find(f::player) == player &&
				receiver->find(f::replacement) == actor && receiver->find(f::peer) == peer &&
				receiver->find(f::original) == Handle{} && f::same_record(receiver->record());
	};
	const auto refuses = [&](const SceneNodeBinding &role, std::uint64_t revision) {
		return !CharacterTrip::begin(receiver, donor->types, *donor->origin, source, revision, role, destination) && intact();
	};

	// Restore identical authored content while advancing the real History revision.
	const auto prior = donor->source_revision;
	auto changed = saved.timed.world().records;
	if (changed.size() != 3 || changed[1].id != f::peer) {
		return false;
	}
	changed[1].local = Vec3{ 0, 0, 8 };
	const Target pose{ selection.members[1].source.key, Component::transform, Field::local, std::nullopt };
	if (!source->commit(prior, { Property{ pose, std::nullopt, Vec3{ 0, 0, 8 } } }) ||
			source->current().activation_snapshot() != changed || !refuses(selected, source->revision()) ||
			!source->undo(source->revision()) || source->current().activation_snapshot() != saved.timed.world().records ||
			source->revision() == prior || !refuses(selected, prior)) {
		return false;
	}
	const auto revision = source->revision();
	const auto wrong_selection = [&](auto edit) {
		auto candidate = selected;
		edit(candidate);
		return refuses(candidate, revision);
	};
	// The last two retain the correct key and role, forcing late binding validation.
	if (!wrong_selection([](auto &node) { node.role = SceneNodeRole::scene_root; }) ||
			!wrong_selection([&](auto &node) { node.key = authored.prior_actor.key; }) ||
			!wrong_selection([&](auto &node) { node.key = selection.members[1].source.key; }) ||
			!wrong_selection([&](auto &node) { node.key.scene = arrival.key.scene; }) ||
			!wrong_selection([&](auto &node) { node.identity = arrival.identity; }) ||
			!wrong_selection([&](auto &node) { node.behavior_tree = arrival.behavior_tree; })) {
		return false;
	}
	{
		auto sibling = character_authored_donor::make(workers);
		if (!sibling || CharacterTrip::begin(receiver, donor->types, *sibling->origin, source, revision, selected, destination) ||
				!intact() || CharacterTrip::begin(receiver, sibling->types, *donor->origin, source, revision, selected, destination) ||
				!intact()) {
			return false;
		}
	}

	auto trip = CharacterTrip::begin(receiver, donor->types, *donor->origin, source, revision, selected, destination);
	if (!trip || receiver) {
		return false;
	}
	const auto ticket = trip->ticket();
	const auto bound = trip->resolve(ticket);
	if (!ticket || ticket == actor.epoch || !bound || bound->handle.epoch != ticket) {
		return false;
	}
	const auto retained = [&] {
		const auto current = trip->resolve(ticket);
		return trip->ticket() == ticket && trip->tick() == 50 && trip->duration() == 100 &&
				trip->capture() == saved.timed.world() && same_pair(trip->origin_checkpoint()) &&
				current && current->id == f::replacement && current->handle == bound->handle &&
				f::same_record(current->player) && current->task == SceneSequenceId{ "leave" } &&
				!(current->role.key < selected.key) && !(selected.key < current->role.key) &&
				current->role.identity == selected.identity && current->role.role == selected.role &&
				current->role.behavior_tree == selected.behavior_tree;
	};
	const auto rejects = [&](auto edit) {
		auto candidate = selection;
		auto role = arrival;
		edit(candidate, role);
		return !trip->prepare(candidate, role) && retained();
	};
	if (!retained() ||
			!rejects([](auto &s, auto &) { s.members.pop_back(); }) ||
			!rejects([](auto &s, auto &) { std::swap(s.members[0].destination, s.members[1].destination); }) ||
			!rejects([](auto &s, auto &) { s.scalar_types.clear(); }) ||
			!rejects([](auto &s, auto &) { s.scalar_types = { 41 }; }) ||
			!rejects([](auto &s, auto &) { s.scalar_types.push_back(41); }) ||
			!rejects([](auto &s, auto &) { s.members[1].source.key.scene = s.root.destination.key.scene; }) ||
			!rejects([](auto &s, auto &) { s.members[1].destination.key.scene = s.root.source.key.scene; }) ||
			!rejects([](auto &s, auto &role) { role.key = s.members[1].destination.key; }) ||
			!rejects([&](auto &, auto &role) { role.behavior_tree = selected.behavior_tree; })) {
		return false;
	}
	// A real pending ticket proves no refused candidate occupied the slot.
	const auto retry = trip->prepare(selection, arrival);
	return retry && retry != ticket && !trip->resolve(retry) && retained();
}

} // namespace egp::native_world_test::character_trip_rejection_cases

inline bool run_character_trip_rejection_cases() {
	namespace cases = egp::native_world_test::character_trip_rejection_cases;
	const bool serial = cases::exercise(1);
	const bool parallel = cases::exercise(2);
	return serial && parallel;
}
