#pragma once

#include "character_trip_cases.h"

#include <cstddef>
#include <memory>
#include <optional>
#include <utility>

namespace egp::native_world_test::character_trip_history_cases {

namespace f = character_receiver_cases;
using character_trip_cases::matches;

enum class EditSide { Source, Destination };

inline bool exercise(std::size_t workers, EditSide edit) {
	using namespace documents;
	auto donor = character_authored_donor::make(workers);
	if (!donor || !donor->origin || !donor->applied || !donor->settled) {
		return false;
	}
	auto &authored = donor->authored;
	const std::shared_ptr<History> source(std::move(authored.after));
	const std::shared_ptr<History> destination(std::move(authored.destination));
	const auto &selection = authored.selection;
	if (!source || !destination || selection.members.size() != 2) {
		return false;
	}
	auto trip = CharacterTrip::begin(donor->applied, donor->types, *donor->origin, source,
			source->revision(), authored.selected, destination);
	if (!trip || donor->applied) {
		return false;
	}
	const auto active = trip->ticket();
	const auto actor = trip->resolve(active);
	const auto &saved = *donor->settled;
	const auto lineage = [&] {
		const auto pair = trip->origin_checkpoint();
		return trip->tick() == 50 && trip->duration() == 100 && f::same_record(pair.record) &&
				pair.player == saved.player && pair.character == saved.character &&
				pair.timed.world() == saved.timed.world() && pair.timed.timers() == saved.timed.timers();
	};
	const auto physical = [&] {
		return trip->ticket() == active && trip->capture() == saved.timed.world() && lineage();
	};
	if (!active || !actor || !matches(*actor, active, false) || !physical()) {
		return false;
	}
	const auto staged = trip->prepare(selection, authored.arrival);
	if (!staged || staged == active || trip->resolve(staged) || !physical()) {
		return false;
	}

	// Change only the peer pose. Both actor keys and all mappings remain valid.
	auto &history = edit == EditSide::Source ? *source : *destination;
	const auto &peer = edit == EditSide::Source ? selection.members[1].source : selection.members[1].destination;
	const auto revision = history.revision();
	auto rows = history.current().activation_snapshot();
	if (!rows || rows->size() != 3 || rows->at(1).id != peer.id || peer.id != (edit == EditSide::Source ? 30u : 130u)) {
		return false;
	}
	const Target pose{ peer.key, Component::transform, Field::local, std::nullopt };
	const Vec3 moved{ 0, 0, 17 };
	if (rows->at(1).local == moved || !history.commit(revision, { Property{ pose, std::nullopt, moved } }) ||
			history.revision() == revision) {
		return false;
	}
	rows->at(1).local = moved;
	if (history.current().activation_snapshot() != rows || !physical() || trip->resolve(staged)) {
		return false;
	}

	if (edit == EditSide::Source) {
		// The level is still resident, but the old publisher no longer represents this History.
		if (trip->resolve(active) || trip->publish(staged) || trip->cancel(staged) || trip->publish(staged) ||
				trip->resolve(staged) || trip->resolve(active) || !physical() ||
				source->current().activation_snapshot() == saved.timed.world().records) {
			return false;
		}
		// Undo restores identical rows without reviving the original publication revision.
		return source->undo(source->revision()) && source->revision() != revision &&
				source->current().activation_snapshot() == saved.timed.world().records &&
				!trip->resolve(active) && !trip->prepare(selection, authored.arrival) && physical();
	}

	const auto retained = [&] {
		const auto current = trip->resolve(active);
		return physical() && current && matches(*current, active, false) && current->handle == actor->handle;
	};
	if (!retained() || trip->publish(staged) || trip->cancel(staged) || trip->publish(staged) ||
			trip->resolve(staged) || !retained()) {
		return false;
	}
	auto fresh = selection;
	const auto refresh = [&](PersistentBinding &binding) {
		const auto ref = capture_authoring_reference(destination->current(), binding.destination.key);
		if (!ref) {
			return false;
		}
		binding.destination = *ref;
		return true;
	};
	if (!refresh(fresh.root) || !refresh(fresh.members[0]) || !refresh(fresh.members[1])) {
		return false;
	}
	const auto retry = trip->prepare(fresh, authored.arrival);
	if (!retry || retry == staged || retry == active || trip->resolve(retry) ||
			trip->cancel(staged) || trip->publish(staged) || !retained() || !trip->publish(retry)) {
		return false;
	}
	const WorldCheckpoint expected{ 50, *rows,
		{ { f::schema.link, { { 110, StableId{ 140 } } } },
				{ f::schema.vector, { { 140, f::motion } } },
				{ f::schema.opaque, { { 130, f::original }, { 140, f::original, f::disabled } } } },
		{} };
	const auto arrival = trip->resolve(retry);
	return trip->ticket() == retry && arrival && matches(*arrival, retry, true) &&
			arrival->handle != actor->handle && !trip->resolve(active) && !trip->resolve(staged) &&
			trip->capture() == expected && destination->current().activation_snapshot() == rows && lineage();
}

} // namespace egp::native_world_test::character_trip_history_cases

inline bool run_character_trip_history_cases() {
	namespace cases = egp::native_world_test::character_trip_history_cases;
	const bool destination_serial = cases::exercise(1, cases::EditSide::Destination);
	const bool destination_parallel = cases::exercise(2, cases::EditSide::Destination);
	const bool source_serial = cases::exercise(1, cases::EditSide::Source);
	const bool source_parallel = cases::exercise(2, cases::EditSide::Source);
	return destination_serial && destination_parallel && source_serial && source_parallel;
}
