#pragma once

#include "character_trip_cases.h"

#include <cstddef>
#include <limits>
#include <memory>
#include <utility>
#include <vector>

namespace egp::native_world_test::character_arrival_horizon_setup {

namespace f = character_receiver_cases;
enum class Path { Exhausted, Constant, Insufficient, ExactFit };
inline constexpr FixedStep::Count interval = (std::numeric_limits<FixedStep::Count>::max)();

// Keep this owner alive through destruction of any later arrival.
struct Setup {
	TypeRegistry types;
	std::unique_ptr<CharacterTrip> trip;
};

inline std::unique_ptr<Setup> make(std::size_t workers, Path path) {
	const FixedStep::Count base = path == Path::ExactFit ? 1 : 0;
	const FixedStep::Count due = base + 1;
	constexpr FixedStep::Count half = (interval - 1) / 2;
	const FixedStep::Count duration = path == Path::ExactFit ? half : (path == Path::Insufficient ? half + 1 : interval);
	auto input = character_authored_source::make();
	if (!input || input->selection.members.size() != 2) {
		return {};
	}
	auto result = std::make_unique<Setup>();
	auto &types = result->types;
	if (types.register_type(f::schema.link) != RegistrationResult::Added ||
			types.register_type(f::schema.vector) != RegistrationResult::Added ||
			types.register_type(f::schema.opaque) != RegistrationResult::Added || !types.freeze()) {
		return {};
	}

	const auto &root = input->selection.root.source;
	const auto &actor = input->prior_actor;
	const auto peer = input->selection.members[1].source.id;
	const auto fresh = input->after->current().id(input->selected.key);
	if (root.id != f::player || actor.id != f::original || peer != f::peer || fresh != f::replacement) {
		return {};
	}

	std::unique_ptr<CharacterOrigin> origin;
	std::unique_ptr<CharacterReceiver> receiver;
	{
		Standalone source;
		RuntimeConfig config;
		const FixedStep::Count initial = path == Path::Constant ? interval : 1;
		config.duration = initial;
		config.max_ticks_per_batch = 1;
		config.workers = workers;
		config.types = { f::schema.link, f::schema.vector, f::schema.opaque };
		config.components = {
			{ root.id, f::schema.link.id, actor.id },
			{ actor.id, f::schema.vector.id, f::motion },
			{ actor.id, f::schema.opaque.id, actor.id, f::disabled },
			{ peer, f::schema.opaque.id, actor.id },
		};
		origin = CharacterOrigin::start(source, *input->before, root, actor, std::move(config));
		if (!origin) {
			return {};
		}
		const auto timers = RuntimeTimers::attach_bounded(source, 1);
		if (!timers) {
			return {};
		}
		const auto start = timers->capture(source);
		if (!start || start->world().tick != 0 || start->timers() != TimerSnapshot{ 0, initial, 0, {} }) {
			return {};
		}
		// Spend the odd unit first so exactly two full durations remain.
		auto expected_world = start->world();
		expected_world.tick = base;
		if (path == Path::ExactFit) {
			if (!source.advance(1)) {
				return {};
			}
			const auto stepped = timers->capture(source);
			if (!stepped || stepped->world() != expected_world || stepped->timers() != TimerSnapshot{ 1, 1, 0, {} }) {
				return {};
			}
		}
		// Constant alone has no elapsed-time anchor.
		if (path != Path::Constant && !timers->change_step(source, duration)) {
			return {};
		}
		if (timers->schedule(root.id, actor.id, f::event.version, f::event.cause, 1) != f::event.id) {
			return {};
		}
		const auto pending = timers->capture(source);
		if (!pending || pending->world() != expected_world ||
				pending->timers() != TimerSnapshot{ base, duration, 1, { { f::event, duration } } }) {
			return {};
		}
		receiver = origin->reopen(source, *timers, types, f::record, f::schema, f::event, workers);
		if (!receiver || receiver->tick() != base || receiver->held()) {
			return {};
		}
		const auto reopened = receiver->capture();
		if (!reopened || reopened->timed.world() != pending->world() || reopened->timed.timers() != pending->timers()) {
			return {};
		}
	}

	if (!receiver->step_one() || receiver->tick() != due || receiver->held() != TimerDelivery{ due, f::event } ||
			!receiver->retry_replace(*fresh) || receiver->held()) {
		return {};
	}
	const auto settled = receiver->capture();
	if (!settled || !f::same_record(settled->record) || settled->player != root.id || settled->character != *fresh ||
			settled->timed.timers() != TimerSnapshot{ due, duration, 1, {} } || settled->timed.world().tick != due ||
			settled->timed.world().retired_ids != std::vector<StableId>{ actor.id } ||
			input->after->current().activation_snapshot() != settled->timed.world().records) {
		return {};
	}

	std::shared_ptr<documents::History> after(std::move(input->after));
	std::shared_ptr<documents::History> destination(std::move(input->destination));
	auto &trip = result->trip;
	trip = CharacterTrip::begin(receiver, types, *origin, after, after->revision(), input->selected, destination);
	if (!trip || receiver || !trip->ticket() || trip->capture() != settled->timed.world()) {
		return {};
	}
	const auto source_ticket = trip->ticket();
	const auto ticket = trip->prepare(input->selection, input->arrival);
	if (!ticket || ticket == source_ticket || trip->resolve(ticket) || !trip->publish(ticket) ||
			trip->ticket() != ticket || trip->resolve(source_ticket) || trip->tick() != due || trip->duration() != duration) {
		return {};
	}
	const auto arrival = trip->resolve(ticket);
	const auto history = trip->origin_checkpoint();
	const WorldCheckpoint expected{ due,
		{ { 110, 0, { 12, 0, 0 } }, { 130, 110, { 0, 0, 9 } }, { 140, 110, { 0, 5, 0 } } },
		{ { f::schema.link, { { 110, StableId{ 140 } } } },
				{ f::schema.vector, { { 140, f::motion } } },
				{ f::schema.opaque, { { 130, f::original }, { 140, f::original, f::disabled } } } },
		{} };
	if (!arrival || !character_trip_cases::matches(*arrival, ticket, true) || trip->capture() != expected ||
			history.timed.world() != settled->timed.world() || history.timed.timers() != settled->timed.timers() ||
			history.player != root.id || history.character != *fresh || !f::same_record(history.record)) {
		return {};
	}
	return result;
}

} // namespace egp::native_world_test::character_arrival_horizon_setup
