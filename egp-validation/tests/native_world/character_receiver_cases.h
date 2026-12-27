#pragma once

#include "core/egp_world/character_receiver.h"
#include "core/egp_world/standalone.h"

#include <cstddef>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::character_receiver_cases {

inline constexpr StableId player = 10, original = 20, peer = 30, replacement = 40;
inline constexpr documents::LocalPlayerRecord record{ 501, -37 };
inline constexpr TimerEvent event{ 1, player, original, 1, 77 };
inline constexpr Vec3 motion{ 4, -2, 1 };
inline constexpr ComponentSwitch disabled{ false };
inline const CharacterSchema schema{
	{ 41, "player.character", 1, ValueKind::StableId },
	{ 42, "character.motion", 1, ValueKind::Vec3 },
	{ 43, "character.number", 1, ValueKind::StableId },
};

inline bool same_record(documents::LocalPlayerRecord value) {
	return value.key == record.key && value.value == record.value;
}

struct Donor {
	CharacterCheckpoint saved;
	Handle owner;
	Handle actor;
	Handle bystander;
};

// Return only the owned pair and historical handles. The source and timer
// view leave scope before the caller starts the receiver.
inline std::optional<Donor> save(std::size_t workers) {
	using namespace documents;
	const Pin pin{ Doc{ 1 }, 1 };
	const Instance instance{ 9 };
	const Key root{ instance, {}, Object{ 1 } }, actor{ instance, {}, Object{ 2 } }, other{ instance, {}, Object{ 3 } };
	Scene scene{ pin, instance, { { pin, {
		{ root.object, {}, { 2, 0, 0 }, "Player" },
		{ actor.object, root.object, { 0, 3, 0 }, "Character" },
		{ other.object, root.object, { 0, 0, 7 }, "Peer" },
	}, {} } } };
	auto draft = Draft::rehydrate(std::move(scene), { { root, player }, { actor, original }, { other, peer } }, {}, peer);
	RuntimeConfig config;
	config.duration = 100;
	config.max_ticks_per_batch = 1;
	config.workers = workers;
	config.types = { schema.link, schema.vector, schema.opaque };
	config.components = {
		{ player, schema.link.id, original },
		{ original, schema.vector.id, motion },
		{ original, schema.opaque.id, original, disabled },
		{ peer, schema.opaque.id, original },
	};
	Standalone source;
	if (!draft || !source.start(*draft, root, std::move(config))) {
		return std::nullopt;
	}
	const auto timers = RuntimeTimers::attach_bounded(source, 1);
	if (!timers || timers->schedule(player, original, 1, 77, 50) != event.id) {
		return std::nullopt;
	}
	for (FixedStep::Count tick = 1; tick <= 20; ++tick) {
		if (!source.advance(100) || timers->take_due() != std::vector<TimerDelivery>{}) {
			return std::nullopt;
		}
	}
	const auto timed = timers->capture(source);
	if (!timed || timed->world().tick != 20 || timed->timers() != TimerSnapshot{ 20, 100, 1, { { event, 3000 } } }) {
		return std::nullopt;
	}
	return Donor{ { record, player, original, *timed }, source.world()->find(player),
		source.world()->find(original), source.world()->find(peer) };
}

inline bool reopen(TypeRegistry &types, const CharacterCheckpoint &saved, Handle previous, std::size_t workers) {
	auto clock = FixedStep::from_completed(100, 1, 50);
	auto tail = RuntimeTimers::restore_bounded(types, saved.timed, clock, workers, {}, 1);
	if (!tail || clock || !tail->runtime || tail->runtime->capture() != saved.timed.world()) {
		return false;
	}
	auto &runtime = *tail->runtime;
	const auto *world = runtime.world();
	const auto current = world->find(saved.character);
	if (world->epoch() == previous.epoch || world->alive(previous) || !world->alive(current) || world->find(original) != Handle{} ||
			world->parent(current) != world->find(saved.player) || !runtime.advance(100) ||
			runtime.clock().completed() != 51 || tail->timers.take_due() != std::vector<TimerDelivery>{}) {
		return false;
	}
	auto expected = saved.timed.world();
	expected.tick = 51;
	const auto settled = tail->timers.capture(runtime);
	return settled && settled->world() == expected && settled->timers() == TimerSnapshot{ 51, 100, 1, {} } &&
			runtime.world()->find(replacement) == current && same_record(saved.record);
}

inline bool exercise(std::size_t workers) {
	TypeRegistry types;
	if (types.register_type(schema.link) != RegistrationResult::Added ||
			types.register_type(schema.vector) != RegistrationResult::Added ||
			types.register_type(schema.opaque) != RegistrationResult::Added || !types.freeze()) {
		return false;
	}
	const auto donor = save(workers);
	if (!donor) {
		return false;
	}
	auto receiver = CharacterReceiver::restore(types, donor->saved, schema, event, workers);
	if (!receiver || receiver->tick() != 20 || receiver->held()) {
		return false;
	}
	const auto p = receiver->find(player), a = receiver->find(original), q = receiver->find(peer);
	if (!donor->owner.epoch || donor->actor.epoch != donor->owner.epoch || donor->bystander.epoch != donor->owner.epoch ||
			!p.epoch || p.epoch != a.epoch || p.epoch != q.epoch || p.epoch == donor->owner.epoch ||
			a == donor->actor || q == donor->bystander) {
		return false;
	}
	auto journal = receiver->events();
	const auto unchanged = [&] {
		return same_record(receiver->record()) && receiver->events() == journal &&
				receiver->find(player) == p && receiver->find(original) == a && receiver->find(peer) == q &&
				receiver->find(replacement) == Handle{} &&
				receiver->rows(41) == std::vector<ComponentRow>{ { player, p, original } } &&
				receiver->rows(42) == std::vector<ComponentRow>{ { original, a, motion } } &&
				receiver->rows(43) == std::vector<ComponentRow>{ { original, a, original, disabled }, { peer, q, original } };
	};
	for (FixedStep::Count tick = 21; tick <= 49; ++tick) {
		if (!receiver->step_one() || receiver->tick() != tick || receiver->held() || !unchanged()) {
			return false;
		}
	}
	const auto last = receiver->capture();
	if (!last || last->player != player || last->character != original || !same_record(last->record) ||
			last->timed.world().tick != 49 || last->timed.timers() != TimerSnapshot{ 49, 100, 1, { { event, 100 } } } ||
			receiver->retry_replace(replacement) || !receiver->step_one()) {
		return false;
	}
	const auto blocked = [&] {
		return receiver->held() == TimerDelivery{ 50, event } && !receiver->capture() && !receiver->step_one() &&
				receiver->tick() == 50 && receiver->held() == TimerDelivery{ 50, event } && unchanged();
	};
	if (!blocked() || receiver->retry_replace(peer) || !blocked() || !receiver->retry_replace(replacement)) {
		return false;
	}

	const auto b = receiver->find(replacement);
	journal.push_back({ EventKind::Created, replacement, player });
	journal.push_back({ EventKind::Destroyed, original, player });
	if (b.epoch != p.epoch || b.slot == a.slot || receiver->held() || receiver->retry_replace(50) ||
			receiver->step_one() || receiver->tick() != 50 || !same_record(receiver->record()) ||
			receiver->find(original) != Handle{} || receiver->find(player) != p || receiver->find(peer) != q ||
			receiver->events() != journal || receiver->rows(41) != std::vector<ComponentRow>{ { player, p, replacement } } ||
			receiver->rows(42) != std::vector<ComponentRow>{ { replacement, b, motion } } ||
			receiver->rows(43) != std::vector<ComponentRow>{ { peer, q, original }, { replacement, b, original, disabled } }) {
		return false;
	}
	const auto applied = receiver->capture();
	receiver.reset();
	const WorldCheckpoint expected{ 50,
		{ { player, 0, { 2, 0, 0 } }, { peer, player, { 0, 0, 7 } }, { replacement, player, { 0, 3, 0 } } },
		{ { schema.link, { { player, replacement } } },
				{ schema.vector, { { replacement, motion } } },
				{ schema.opaque, { { peer, original }, { replacement, original, disabled } } } },
		{ original } };
	return applied && same_record(applied->record) && applied->player == player && applied->character == replacement &&
			applied->timed.world() == expected && applied->timed.timers() == TimerSnapshot{ 50, 100, 1, {} } &&
			reopen(types, *applied, b, workers);
}

} // namespace egp::native_world_test::character_receiver_cases

inline bool run_character_receiver_cases() {
	namespace cases = egp::native_world_test::character_receiver_cases;
	const bool serial = cases::exercise(1);
	const bool parallel = cases::exercise(2);
	return serial && parallel;
}
