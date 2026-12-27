#pragma once

#include "core/egp_world/structural_batch.h"

#include <array>
#include <cstdint>
#include <vector>

namespace egp::native_world_test::character_replacement_slots_cases {

struct Slot {
	std::uint32_t index;
	std::uint32_t generation;
};

inline bool exercise(std::uint32_t limit, bool spares, bool reused_character, std::array<Slot, 4> expected) {
	TypeRegistry types;
	if (types.register_type({ 41, "character.link", 1, ValueKind::StableId }) != RegistrationResult::Added ||
			types.register_type({ 42, "character.offset", 1, ValueKind::Vec3 }) != RegistrationResult::Added ||
			types.register_type({ 43, "character.number", 1, ValueKind::StableId }) != RegistrationResult::Added ||
			!types.freeze()) {
		return false;
	}
	World world(limit);
	ComponentStore store(world, types);
	const auto epoch = world.epoch();
	const Handle player = world.create(10);
	if (reused_character && !world.destroy(world.create(19))) {
		return false;
	}
	const Handle old = world.create(20, {}, player);
	const Vec3 offset{ 1, 2, 3 };
	if (player != Handle{ epoch, 0, 1 } || old != Handle{ epoch, 1, reused_character ? 2u : 1u } ||
			!store.insert(player, 41, StableId{ 20 }) || !store.insert(old, 42, offset) ||
			!store.insert(old, 43, StableId{ 20 }, ComponentSwitch{ false })) {
		return false;
	}
	if (spares) {
		const Handle first = world.create(21);
		const Handle second = world.create(22);
		if (first != Handle{ epoch, 2, 1 } || second != Handle{ epoch, 3, 1 } ||
				!world.destroy(first) || !world.destroy(second)) {
			return false;
		}
	}

	const LeafReplacement request{ player, old, 30, 41, { 42, 43 }, { 43 }, LeafParticipants::WorldAndComponentsOnly };
	auto expected_events = world.events();
	expected_events.push_back({ EventKind::Created, 30, 10 });
	expected_events.push_back({ EventKind::Destroyed, 20, 10 });
	const Handle fresh = StructuralCommit::replace_leaf(world, store, request);
	if (world.events() != expected_events) {
		return false;
	}
	const auto ownership_intact = [&]() {
		return world.epoch() == epoch && world.find(30) == fresh && !world.alive(old) && world.id(old) == 0 &&
				world.find(20) == Handle{} && !store.find(old, 42) && !store.activation(old, 43) &&
				store.snapshot(41) == std::vector<ComponentRow>{ { 10, player, StableId{ 30 } } } &&
				store.snapshot(42) == std::vector<ComponentRow>{ { 30, fresh, offset } } &&
				store.snapshot(43) == std::vector<ComponentRow>{ { 30, fresh, StableId{ 20 }, ComponentSwitch{ false } } } &&
				store.prune_stale() == 0;
	};
	if (fresh != Handle{ epoch, expected[0].index, expected[0].generation } || !ownership_intact()) {
		return false;
	}
	for (std::size_t i = 1; i < expected.size(); ++i) {
		const Handle next = world.create(39 + i);
		if (next != Handle{ epoch, expected[i].index, expected[i].generation } || world.id(next) != 39 + i ||
				store.find(next, 42) || store.activation(next, 43) || world.destroy(old) ||
				store.insert(old, 42, offset) || !ownership_intact()) {
			return false;
		}
	}

	// A bare World checkpoint retains ID reservations but invalidates every store binding.
	if (!world.restore_checkpoint(world.snapshot(), world.retired_ids()) || world.epoch() == epoch) {
		return false;
	}
	const Handle restored_player = world.find(10);
	const Handle restored_character = world.find(30);
	return restored_player == Handle{ world.epoch(), player.slot, player.generation } &&
			world.alive(restored_character) && !world.alive(player) && !world.alive(fresh) && !world.alive(old) &&
			!world.destroy(fresh) && world.create(20) == Handle{} && !store.find(restored_player, 41) &&
			!store.find(restored_character, 42) && !store.activation(restored_character, 43) &&
			store.prune_stale() == 3 && store.prune_stale() == 0;
}

} // namespace egp::native_world_test::character_replacement_slots_cases

inline bool run_character_replacement_slots_cases() {
	using egp::native_world_test::character_replacement_slots_cases::exercise;
	// Each row names the replacement followed by three ordinary spawns, in allocation order.
	const bool empty = exercise(2, false, false, { { { 2, 1 }, { 1, 2 }, { 3, 1 }, { 4, 1 } } });
	const bool populated = exercise(2, true, false, { { { 3, 2 }, { 1, 2 }, { 2, 2 }, { 4, 1 } } });
	const bool exhausted = exercise(2, true, true, { { { 3, 2 }, { 2, 2 }, { 4, 1 }, { 5, 1 } } });
	const bool single = exercise(1, false, false, { { { 2, 1 }, { 3, 1 }, { 4, 1 }, { 5, 1 } } });
	const bool retired_spares = exercise(1, true, false, { { { 4, 1 }, { 5, 1 }, { 6, 1 }, { 7, 1 } } });
	return empty && populated && exhausted && single && retired_spares;
}
