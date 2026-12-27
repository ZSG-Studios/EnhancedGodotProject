#pragma once

#include "character_receiver_cases.h"

#include <algorithm>
#include <cstddef>
#include <optional>
#include <vector>

namespace egp::native_world_test::character_receiver_cycle_cases {

namespace f = character_receiver_cases;
using Count = FixedStep::Count;
using Deliveries = std::vector<TimerDelivery>;
inline constexpr StableId final_actor = 60;
inline constexpr TimerEvent second_event{ 2, f::player, f::replacement, 1, 78 };

inline bool pending(const CharacterCheckpoint &pair, Count tick, const TimerEvent &event, Count remaining) {
	return f::same_record(pair.record) && pair.player == event.owner && pair.character == event.target &&
			pair.timed.world().tick == tick &&
			pair.timed.timers() == TimerSnapshot{ tick, 100, event.id, { { event, remaining } } };
}

// Each result owns its checkpoint. Handles are historical witnesses only.
inline std::optional<f::Donor> replace(TypeRegistry &types, const f::Donor &donor, std::size_t workers,
		const TimerEvent &event, Count deadline, StableId next, const std::vector<StableId> &retired) {
	if (!pending(donor.saved, deadline - 30, event, 3000)) {
		return std::nullopt;
	}
	auto receiver = CharacterReceiver::restore(types, donor.saved, f::schema, event, workers);
	if (!receiver || receiver->tick() != deadline - 30 || receiver->held()) {
		return std::nullopt;
	}
	const auto p = receiver->find(f::player), a = receiver->find(event.target), q = receiver->find(f::peer);
	if (!p.epoch || p.epoch == donor.owner.epoch || a.epoch != p.epoch || q.epoch != p.epoch ||
			a == donor.actor || q == donor.bystander) {
		return std::nullopt;
	}
	// Actor 20 sorts before peer 30, while its successor 40 sorts after it.
	std::vector<ComponentRow> opaque{ { event.target, a, f::original, f::disabled }, { f::peer, q, f::original } };
	std::sort(opaque.begin(), opaque.end(), [](const ComponentRow &x, const ComponentRow &y) { return x.id < y.id; });
	auto journal = receiver->events();
	const auto unchanged = [&] {
		return f::same_record(receiver->record()) && receiver->events() == journal &&
				receiver->find(f::player) == p && receiver->find(event.target) == a &&
				receiver->find(f::peer) == q && receiver->find(next) == Handle{} &&
				receiver->rows(41) == std::vector<ComponentRow>{ { f::player, p, event.target } } &&
				receiver->rows(42) == std::vector<ComponentRow>{ { event.target, a, f::motion } } &&
				receiver->rows(43) == opaque;
	};
	if (!unchanged()) {
		return std::nullopt;
	}
	for (Count tick = deadline - 29; tick < deadline; ++tick) {
		if (!receiver->step_one() || receiver->tick() != tick || receiver->held() || !unchanged()) {
			return std::nullopt;
		}
	}
	const auto last = receiver->capture();
	if (!last || !pending(*last, deadline - 1, event, 100) || receiver->retry_replace(next) ||
			!unchanged() || !receiver->step_one()) {
		return std::nullopt;
	}
	const auto held = [&] {
		return receiver->tick() == deadline && receiver->held() == TimerDelivery{ deadline, event } &&
				!receiver->capture() && !receiver->step_one() && receiver->tick() == deadline &&
				receiver->held() == TimerDelivery{ deadline, event } && unchanged();
	};
	if (!held() || (event == second_event && (receiver->retry_replace(f::original) || !held())) ||
			!receiver->retry_replace(next)) {
		return std::nullopt;
	}

	const auto b = receiver->find(next);
	journal.push_back({ EventKind::Created, next, f::player });
	journal.push_back({ EventKind::Destroyed, event.target, f::player });
	if (b.epoch != p.epoch || b.slot == a.slot || receiver->find(event.target) != Handle{} ||
			receiver->find(f::player) != p || receiver->find(f::peer) != q || receiver->events() != journal ||
			receiver->held() || receiver->retry_replace(80) || receiver->events() != journal ||
			receiver->step_one() || receiver->events() != journal || receiver->tick() != deadline ||
			!f::same_record(receiver->record())) {
		return std::nullopt;
	}
	const auto result = receiver->capture();
	const WorldCheckpoint expected{ deadline,
		{ { f::player, 0, { 2, 0, 0 } }, { f::peer, f::player, { 0, 0, 7 } }, { next, f::player, { 0, 3, 0 } } },
		{ { f::schema.link, { { f::player, next } } },
				{ f::schema.vector, { { next, f::motion } } },
				{ f::schema.opaque, { { f::peer, f::original }, { next, f::original, f::disabled } } } },
		retired };
	if (!result || !f::same_record(result->record) || result->player != f::player || result->character != next ||
			result->timed.world() != expected || result->timed.timers() != TimerSnapshot{ deadline, 100, event.id, {} }) {
		return std::nullopt;
	}
	return f::Donor{ *result, p, b, q };
}

inline std::optional<f::Donor> reschedule(TypeRegistry &types, const f::Donor &first, std::size_t workers) {
	const auto &pair = first.saved;
	auto clock = FixedStep::from_completed(100, 1, 50);
	auto fork = RuntimeTimers::restore_bounded(types, pair.timed, clock, workers, {}, 1);
	if (!fork || clock || !fork->runtime || fork->runtime->capture() != pair.timed.world()) {
		return std::nullopt;
	}
	const auto &world = *fork->runtime->world();
	const auto &timers = fork->timers;
	if (world.epoch() == first.owner.epoch || world.alive(first.actor) || timers.take_due() != Deliveries{} ||
			timers.schedule(pair.player, f::original, 1, 78, 50) ||
			timers.schedule(pair.player, pair.character, 1, 78, 50) != second_event.id) {
		return std::nullopt;
	}
	for (Count tick = 51; tick <= 70; ++tick) {
		if (!fork->runtime->advance(100) || fork->runtime->clock().completed() != tick || timers.take_due() != Deliveries{}) {
			return std::nullopt;
		}
	}
	const auto timed = timers.capture(*fork->runtime);
	auto expected = pair.timed.world();
	expected.tick = 70;
	if (!timed || timed->world() != expected) {
		return std::nullopt;
	}
	return f::Donor{ { pair.record, pair.player, pair.character, *timed }, world.find(pair.player),
		world.find(pair.character), world.find(f::peer) };
}

inline bool exercise(std::size_t workers) {
	TypeRegistry types;
	if (types.register_type(f::schema.link) != RegistrationResult::Added ||
			types.register_type(f::schema.vector) != RegistrationResult::Added ||
			types.register_type(f::schema.opaque) != RegistrationResult::Added || !types.freeze()) {
		return false;
	}
	const auto start = f::save(workers);
	if (!start) {
		return false;
	}
	const auto first = replace(types, *start, workers, f::event, 50, f::replacement, { f::original });
	if (!first || CharacterReceiver::restore(types, first->saved, f::schema, f::event, workers)) {
		return false;
	}
	const auto next = reschedule(types, *first, workers);
	auto stale_id = second_event;
	stale_id.id = f::event.id;
	if (!next || CharacterReceiver::restore(types, next->saved, f::schema, f::event, workers) ||
			CharacterReceiver::restore(types, next->saved, f::schema, stale_id, workers)) {
		return false;
	}
	const auto second = replace(types, *next, workers, second_event, 100, final_actor, { f::original, f::replacement });
	if (!second || CharacterReceiver::restore(types, second->saved, f::schema, second_event, workers)) {
		return false;
	}
	// Probe credit on a separate fork so the silent reopen below still starts empty.
	{
		auto probe_clock = FixedStep::from_completed(100, 1, 100);
		auto probe = RuntimeTimers::restore_bounded(types, second->saved.timed, probe_clock, workers, {}, 1);
		if (!probe || probe_clock || !probe->runtime || probe->runtime->capture() != second->saved.timed.world()) {
			return false;
		}
		const TimerEvent third{ 3, f::player, final_actor, 1, 79 };
		const auto &probe_world = *probe->runtime->world();
		const auto &timers = probe->timers;
		if (!probe_world.alive(probe_world.find(third.owner)) || !probe_world.alive(probe_world.find(third.target)) ||
				timers.schedule(third.owner, third.target, third.version, third.cause, 1) != third.id ||
				timers.cancel(second_event.id) || timers.schedule(third.owner, third.target, third.version, 80, 1) != 0) {
			return false;
		}
		const auto pending_third = timers.capture(*probe->runtime);
		if (!pending_third || pending_third->world() != second->saved.timed.world() ||
				pending_third->timers() != TimerSnapshot{ 100, 100, 3, { { third, 100 } } }) {
			return false;
		}
	}
	auto clock = FixedStep::from_completed(100, 1, 100);
	auto tail = RuntimeTimers::restore_bounded(types, second->saved.timed, clock, workers, {}, 1);
	if (!tail || clock || !tail->runtime || tail->runtime->capture() != second->saved.timed.world()) {
		return false;
	}
	const auto &world = *tail->runtime->world();
	const auto live = world.find(final_actor);
	if (world.epoch() == second->owner.epoch || world.alive(second->actor) || !world.alive(live) ||
			tail->timers.take_due() != Deliveries{} || !tail->runtime->advance(100) ||
			tail->runtime->clock().completed() != 101 || tail->timers.take_due() != Deliveries{}) {
		return false;
	}
	auto expected = second->saved.timed.world();
	expected.tick = 101;
	const auto settled = tail->timers.capture(*tail->runtime);
	return settled && settled->world() == expected && settled->timers() == TimerSnapshot{ 101, 100, 2, {} } &&
			world.find(final_actor) == live && f::same_record(second->saved.record);
}

} // namespace egp::native_world_test::character_receiver_cycle_cases

inline bool run_character_receiver_cycle_cases() {
	namespace cases = egp::native_world_test::character_receiver_cycle_cases;
	const bool serial = cases::exercise(1);
	const bool parallel = cases::exercise(2);
	return serial && parallel;
}
