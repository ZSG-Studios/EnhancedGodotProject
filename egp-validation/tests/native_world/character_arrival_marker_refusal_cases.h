#pragma once

#include "character_arrival_cases.h"

#include <cstddef>
#include <memory>
#include <utility>
#include <vector>

namespace egp::native_world_test::character_arrival_marker_refusal_cases {

namespace f = character_receiver_cases;

inline bool exercise(std::size_t workers) {
	using namespace documents;
	auto input = character_authored_source::make();
	if (!input || input->selection.members.size() != 2) {
		return false;
	}
	const auto player = capture_authoring_reference(input->before->current(), input->selection.root.source.key);
	const auto fresh = input->after->current().id(input->selected.key);
	if (!player || player->id != f::player || input->prior_actor.id != f::original || fresh != f::replacement) {
		return false;
	}

	// The registry outlives every receiver, trip and arrival.
	TypeRegistry types;
	if (types.register_type(f::schema.link) != RegistrationResult::Added ||
			types.register_type(f::schema.vector) != RegistrationResult::Added ||
			types.register_type(f::schema.opaque) != RegistrationResult::Added || !types.freeze()) {
		return false;
	}
	std::unique_ptr<CharacterOrigin> origin;
	std::unique_ptr<CharacterReceiver> receiver;
	{
		Standalone source;
		RuntimeConfig config;
		config.duration = 100;
		config.max_ticks_per_batch = 1;
		config.workers = workers;
		config.types = { f::schema.link, f::schema.vector, f::schema.opaque };
		// Same scalar, opposite switches. Only the peer could change on enable.
		config.components = {
			{ f::player, 41, f::original },
			{ f::original, 42, f::motion },
			{ f::original, 43, f::original, ComponentSwitch{ true } },
			{ f::peer, 43, f::original, f::disabled },
		};
		origin = CharacterOrigin::start(source, *input->before, *player, input->prior_actor, std::move(config));
		if (!origin) {
			return false;
		}
		const auto timers = RuntimeTimers::attach_bounded(source, 1);
		if (!timers || timers->schedule(f::player, f::original, f::event.version, f::event.cause, 50) != f::event.id) {
			return false;
		}
		for (unsigned tick = 1; tick <= 20; ++tick) {
			if (!source.advance(100) || timers->take_due() != std::vector<TimerDelivery>{}) {
				return false;
			}
		}
		receiver = origin->reopen(source, *timers, types, f::record, f::schema, f::event, workers);
	}
	if (!receiver || receiver->tick() != 20) {
		return false;
	}
	const auto pending = receiver->capture();
	if (!pending || pending->timed.timers() != TimerSnapshot{ 20, 100, 1, { { f::event, 3000 } } } ||
			receiver->rows(43) != std::vector<ComponentRow>{
					{ f::original, receiver->find(f::original), f::original },
					{ f::peer, receiver->find(f::peer), f::original, f::disabled } }) {
		return false;
	}
	for (FixedStep::Count tick = 21; tick <= 50; ++tick) {
		if (!receiver->step_one() || receiver->tick() != tick || (tick < 50 && receiver->held())) {
			return false;
		}
	}
	if (receiver->held() != TimerDelivery{ 50, f::event } || !receiver->retry_replace(*fresh)) {
		return false;
	}
	const auto saved = receiver->capture();
	if (!saved || saved->timed.world().tick != 50 || saved->timed.world().retired_ids != std::vector<StableId>{ f::original } ||
			saved->timed.timers() != TimerSnapshot{ 50, 100, 1, {} } ||
			receiver->rows(43) != std::vector<ComponentRow>{
					{ f::peer, receiver->find(f::peer), f::original, f::disabled },
					{ *fresh, receiver->find(*fresh), f::original } }) {
		return false;
	}

	std::shared_ptr<History> after(std::move(input->after)), destination(std::move(input->destination));
	auto trip = CharacterTrip::begin(receiver, types, *origin, after, after->revision(), input->selected, destination);
	if (!trip || receiver || trip->capture() != saved->timed.world()) {
		return false;
	}
	const auto ticket = trip->prepare(input->selection, input->arrival);
	if (!ticket || !trip->publish(ticket)) {
		return false;
	}
	const auto published = trip->resolve(ticket);
	const auto before = CharacterArrival::inspect(*trip);
	WorldCheckpoint expected{ 50,
		{ { 110, 0, { 12, 0, 0 } }, { 130, 110, { 0, 0, 9 } }, { 140, 110, { 0, 5, 0 } } },
		{ { f::schema.link, { { 110, StableId{ 140 } } } },
				{ f::schema.vector, { { 140, f::motion } } },
				{ f::schema.opaque, { { 130, f::original, f::disabled }, { 140, f::original } } } },
		{} };
	if (!published || !character_trip_cases::matches(*published, ticket, true) || trip->capture() != expected ||
			!character_arrival_cases::clean(before, workers, 50, true)) {
		return false;
	}
	auto arrival = CharacterArrival::continue_arrival(trip, ticket, types);
	if (!arrival || trip || arrival->capture() != expected || arrival->observation() || !arrival->step_one()) {
		return false;
	}
	expected.tick = 51;
	const auto state = arrival->state();
	const auto root = arrival->find(110), peer = arrival->find(130), actor = arrival->find(140);
	const auto current = arrival->actor();
	if (!current || !character_trip_cases::matches(*current, actor.epoch, true) || current->handle != actor ||
			actor.epoch == ticket || !before.same_owners(state) || !character_arrival_cases::clean(state, workers, 51, false)) {
		return false;
	}
	const auto unchanged = [&] {
		const auto trace = arrival->observation();
		const auto live = arrival->actor();
		const auto pair = arrival->origin_checkpoint();
		return arrival->state() == state && trace && trace->count == 1 && trace->tick == 51 && trace->delta == 100 &&
				trace->records == expected.records && arrival->capture() == expected &&
				live && live->handle == actor && character_trip_cases::matches(*live, actor.epoch, true) &&
				arrival->alive(root) && arrival->alive(peer) && arrival->alive(actor) && !arrival->alive(published->handle) &&
				arrival->find(110) == root && arrival->find(130) == peer && arrival->find(140) == actor &&
				arrival->rows(43) == std::vector<ComponentRow>{ { 130, peer, f::original, f::disabled }, { 140, actor, f::original } } &&
				f::same_record(pair.record) && pair.player == f::player && pair.character == *fresh &&
				pair.timed.world() == saved->timed.world() && pair.timed.timers() == saved->timed.timers();
	};
	// First request ever on this arrival. Neither a replay nor a stale request.
	return unchanged() && arrival->enable_actor_marker(*current) == SwitchResult::Rejected &&
			unchanged() && !arrival->step_one() && unchanged();
}

} // namespace egp::native_world_test::character_arrival_marker_refusal_cases

inline bool run_character_arrival_marker_refusal_cases() {
	namespace cases = egp::native_world_test::character_arrival_marker_refusal_cases;
	const bool serial = cases::exercise(1);
	const bool parallel = cases::exercise(2);
	return serial && parallel;
}
