#pragma once

#include "character_trip_cases.h"
#include "core/egp_world/character_arrival.h"

#include <cstddef>
#include <initializer_list>
#include <memory>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::character_arrival_cases {

namespace f = character_receiver_cases;
using character_trip_cases::matches;

enum class Scenario { Continue, EditBeforeTake, EditBeforeStep };

inline bool clean(const ArrivalState &state, std::size_t workers, FixedStep::Count tick, bool attached) {
	return state.scheduled == tick && state.begun == tick && state.completed == tick && state.duration == 100 &&
			!state.outstanding && !state.remainder && !state.paused && state.started == workers &&
			!state.joined && state.completion_attached == attached;
}

inline bool exercise(std::size_t workers, Scenario scenario) {
	using namespace documents;
	auto donor = character_authored_donor::make(workers);
	if (!donor || !donor->origin || !donor->initial || !donor->settled || !donor->applied) {
		return false;
	}
	auto &authored = donor->authored;
	std::shared_ptr<History> source(std::move(authored.after));
	std::shared_ptr<History> destination(std::move(authored.destination));
	const auto &initial = *donor->initial;
	const auto &saved = *donor->settled;
	const auto lineage = [&](const CharacterCheckpoint &pair) {
		return f::same_record(pair.record) && pair.player == f::player && pair.character == f::replacement &&
				pair.timed.world() == saved.timed.world() && pair.timed.world().retired_ids == std::vector<StableId>{ 20 } &&
				pair.timed.timers() == saved.timed.timers() && pair.timed.timers() == TimerSnapshot{ 50, 100, 1, {} } &&
				initial.saved.timed.timers() == TimerSnapshot{ 20, 100, 1, { { f::event, 3000 } } };
	};
	const auto old_root = donor->applied->find(10), old_peer = donor->applied->find(30), old_actor = donor->applied->find(40);
	auto trip = CharacterTrip::begin(donor->applied, donor->types, *donor->origin, source,
			donor->source_revision, authored.selected, destination);
	if (!trip || donor->applied || !source || !destination || authored.selection.members.size() != 2) {
		return false;
	}
	const auto before = CharacterArrival::inspect(*trip);
	const auto departure = trip->ticket();
	const auto original = trip->resolve(departure);
	if (!clean(before, workers, 50, true) || !before.same_owners(before) || !original ||
			!matches(*original, departure, false) || trip->capture() != saved.timed.world() ||
			!lineage(trip->origin_checkpoint())) {
		return false;
	}

	// A stale History may already have hidden the actor. Compare the physical
	// barrier and the exact availability on both sides of every refusal.
	const auto refused = [&](CharacterTrip::Ticket supplied, TypeRegistry &types) {
		const auto *owner = trip.get();
		const auto ticket = trip->ticket();
		const auto actor = trip->resolve(ticket);
		const auto image = trip->capture();
		if (!image || CharacterArrival::continue_arrival(trip, supplied, types) || trip.get() != owner ||
				trip->ticket() != ticket || CharacterArrival::inspect(*trip) != before ||
				trip->capture() != image || !lineage(trip->origin_checkpoint())) {
			return false;
		}
		const auto retained = trip->resolve(ticket);
		return actor ? retained && retained->handle == actor->handle && matches(*retained, ticket, ticket != departure)
					 : !retained;
	};
	if (!refused(departure, donor->types)) {
		return false;
	}
	const auto cancelled = trip->prepare(authored.selection, authored.arrival);
	if (!cancelled || trip->resolve(cancelled) || !refused(cancelled, donor->types) ||
			!refused(departure, donor->types) || !trip->cancel(cancelled) || !refused(cancelled, donor->types)) {
		return false;
	}
	const auto retained = trip->resolve(departure);
	if (!retained || retained->handle != original->handle || trip->capture() != saved.timed.world()) {
		return false;
	}
	const auto published = trip->prepare(authored.selection, authored.arrival);
	if (!published || published == cancelled || published == departure || trip->resolve(published) ||
			!trip->publish(published) || trip->ticket() != published || trip->resolve(departure) || trip->resolve(cancelled)) {
		return false;
	}
	const auto live = trip->resolve(published);
	WorldCheckpoint expected{ 50,
		{ { 110, 0, { 12, 0, 0 } }, { 130, 110, { 0, 0, 9 } }, { 140, 110, { 0, 5, 0 } } },
		{ { f::schema.link, { { 110, StableId{ 140 } } } },
				{ f::schema.vector, { { 140, f::motion } } },
				{ f::schema.opaque, { { 130, f::original }, { 140, f::original, f::disabled } } } },
		{} };
	if (!live || !matches(*live, published, true) || trip->capture() != expected ||
			CharacterArrival::inspect(*trip) != before || !lineage(trip->origin_checkpoint())) {
		return false;
	}

	const auto revision = destination->revision();
	const auto edit = [&] {
		const auto &peer = authored.selection.members[1].destination;
		const Target local{ peer.key, Component::transform, Field::local, std::nullopt };
		auto changed = expected.records;
		changed[1].local = { 0, 0, 17 };
		return peer.id == 130 && destination->commit(revision, { Property{ local, std::nullopt, changed[1].local } }) &&
				destination->revision() != revision && destination->current().activation_snapshot() == changed;
	};
	const auto undo = [&] {
		return destination->undo(destination->revision()) && destination->revision() != revision &&
				destination->current().activation_snapshot() == expected.records;
	};
	if (scenario == Scenario::EditBeforeTake) {
		const auto stale = [&] {
			return trip->ticket() == published && !trip->resolve(published) && trip->capture() == expected &&
					refused(published, donor->types);
		};
		return edit() && stale() && undo() && stale();
	}

	TypeRegistry foreign;
	if (foreign.register_type(f::schema.link) != RegistrationResult::Added ||
			foreign.register_type(f::schema.vector) != RegistrationResult::Added ||
			foreign.register_type(f::schema.opaque) != RegistrationResult::Added || !foreign.freeze() ||
			!refused(0, donor->types) || !refused(departure, donor->types) || !refused(cancelled, donor->types) ||
			!refused(published, foreign)) {
		return false;
	}
	const auto retry_actor = trip->resolve(published);
	if (!retry_actor || retry_actor->handle != live->handle || trip->capture() != expected ||
			trip->resolve(departure) || trip->resolve(cancelled)) {
		return false;
	}
	// Retry the same live owner. No clock, queue or pool is built here.
	auto arrival = CharacterArrival::continue_arrival(trip, published, donor->types);
	if (!arrival || trip || CharacterArrival::continue_arrival(trip, published, donor->types)) {
		return false;
	}
	source.reset();
	authored.before.reset();
	donor->origin.reset();
	const auto root = arrival->find(110), peer = arrival->find(130), actor = arrival->find(140);
	const auto visible = [&] {
		const auto state = arrival->state();
		const auto binding = arrival->actor();
		return before.same_owners(state) && clean(state, workers, expected.tick, false) &&
				arrival->capture() == expected && lineage(arrival->origin_checkpoint()) &&
				binding && matches(*binding, actor.epoch, true) && binding->handle == actor &&
				arrival->alive(root) && arrival->alive(peer) && arrival->alive(actor) &&
				arrival->find(110) == root && arrival->find(130) == peer && arrival->find(140) == actor &&
				arrival->rows(41) == std::vector<ComponentRow>{ { 110, root, StableId{ 140 } } } &&
				arrival->rows(42) == std::vector<ComponentRow>{ { 140, actor, f::motion } } &&
				arrival->rows(43) == std::vector<ComponentRow>{ { 130, peer, f::original }, { 140, actor, f::original, f::disabled } };
	};
	if (!actor.epoch || root.epoch != actor.epoch || peer.epoch != actor.epoch || actor.epoch == published ||
			actor.epoch == cancelled || actor.epoch == departure || actor.epoch == old_actor.epoch ||
			actor.epoch == initial.owner.epoch || arrival->observation() || !visible()) {
		return false;
	}
	for (const auto old : { initial.owner, initial.actor, initial.bystander, old_root, old_peer, old_actor, original->handle, live->handle }) {
		if (arrival->alive(old)) {
			return false;
		}
	}
	for (const auto id : { 10, 20, 30, 40 }) {
		if (arrival->find(id) != Handle{}) {
			return false;
		}
	}

	if (scenario == Scenario::EditBeforeStep) {
		const auto ready = arrival->state();
		const auto blocked = [&] {
			return !arrival->step_one() && arrival->state() == ready && !arrival->observation() &&
					!arrival->actor() && !arrival->capture() && !arrival->alive(actor) &&
					arrival->find(140) == Handle{} && arrival->rows(41).empty() && lineage(arrival->origin_checkpoint());
		};
		return edit() && blocked() && undo() && blocked();
	}
	destination.reset();
	if (!arrival->step_one()) {
		return false;
	}
	expected.tick = 51;
	const auto observed = [&] {
		const auto trace = arrival->observation();
		return trace && trace->count == 1 && trace->tick == 51 && trace->delta == 100 &&
				trace->records == expected.records && visible();
	};
	return observed() && !arrival->step_one() && observed();
}

} // namespace egp::native_world_test::character_arrival_cases

inline bool run_character_arrival_cases() {
	namespace cases = egp::native_world_test::character_arrival_cases;
	using cases::Scenario;
	const bool serial = cases::exercise(1, Scenario::Continue);
	const bool parallel = cases::exercise(2, Scenario::Continue);
	const bool before_serial = cases::exercise(1, Scenario::EditBeforeTake);
	const bool before_parallel = cases::exercise(2, Scenario::EditBeforeTake);
	const bool after_serial = cases::exercise(1, Scenario::EditBeforeStep);
	const bool after_parallel = cases::exercise(2, Scenario::EditBeforeStep);
	return serial && parallel && before_serial && before_parallel && after_serial && after_parallel;
}
