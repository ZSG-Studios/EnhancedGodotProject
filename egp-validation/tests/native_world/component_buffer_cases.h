#pragma once

#include "core/egp_world/component_buffer.h"

#include <array>
#include <iostream>
#include <limits>

namespace egp::native_world_test::component_buffer_cases {

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world component buffer: " << description << '\n';
	}
	return condition;
}

inline bool exercise() {
	const TypeDescriptor element{ 41, "test.buffer_id", 1, ValueKind::StableId };
	const TypeDescriptor vector_element{ 42, "test.buffer_vector", 1, ValueKind::Vec3 };
	TypeRegistry types;
	if (!check(types.register_type(element) == RegistrationResult::Added &&
					types.register_type(vector_element) == RegistrationResult::Added && types.freeze(),
					"freeze the typed buffer schema")) {
		return false;
	}
	World world;
	const Handle owner = world.create(10);
	const Handle other = world.create(20);
	ComponentStore store(world, types);
	ComponentBuffer buffer(world, store, element.id, 4, 6, 3);

	const std::array<ComponentValue, 3> seeded{ StableId{ 10 }, StableId{ 20 }, StableId{ 30 } };
	const std::vector<BufferSlot> initial{ { 1, seeded[0] }, { 2, seeded[1] }, { 3, seeded[2] } };
	if (!check(world.alive(owner) && world.alive(other) && buffer.revision() == 0 && buffer.size() == 0 &&
					buffer.read(other) == std::vector<BufferSlot>{} &&
					buffer.replace(owner, 0, 0, seeded) == BufferResult::Changed &&
					buffer.revision() == 1 && buffer.size() == 3 && buffer.read(owner) == initial,
					"live empty owner and first allocation expose exact slots and revision")) {
		return false;
	}
	const auto frozen_row = buffer.read(owner);
	const std::array<ComponentValue, 2> middle{ StableId{ 21 }, StableId{ 22 } };
	const std::vector<BufferSlot> grown{ initial[0], { 2, middle[0] }, { 4, middle[1] }, initial[2] };
	const BufferChange grow_change{ 2, 10, owner, 1, { initial[1] }, { grown[1], grown[2] } };
	if (!check(buffer.replace(owner, 1, 1, middle) == BufferResult::Changed &&
					buffer.revision() == 2 && buffer.size() == 4 && buffer.read(owner) == grown &&
					buffer.find(owner, 3) == ComponentValue{ StableId{ 30 } } && frozen_row == initial &&
					buffer.changes_since(1) == std::vector<BufferChange>{ grow_change },
					"range growth retains overlapping slot and untouched values across suffix shifts")) {
		return false;
	}

	const std::array<ComponentValue, 4> values{ StableId{ 10 }, StableId{ 25 }, StableId{ 22 }, StableId{ 30 } };
	const std::vector<BufferSlot> edited{ grown[0], { 2, values[1] }, grown[2], grown[3] };
	const BufferChange edit_change{ 3, 10, owner, 1, { grown[1] }, { edited[1] } };
	if (!check(buffer.replace(owner, 0, 4, values) == BufferResult::Changed &&
					buffer.revision() == 3 && buffer.size() == 4 && buffer.read(owner) == edited &&
					buffer.changes_since(2) == std::vector<BufferChange>{ edit_change },
					"equal-length edit journals only the changed interior slot")) {
		return false;
	}
	const auto first_reader = buffer.changes_since(0);
	const auto second_reader = buffer.changes_since(1);
	const BufferChange seed_change{ 1, 10, owner, 0, {}, initial };
	const std::array<ComponentValue, 1> one{ StableId{ 99 } };
	const std::array<ComponentValue, 2> mixed{ StableId{ 99 }, Vec3{ 1, 2, 3 } };
	if (!check(first_reader == std::vector<BufferChange>{ seed_change, grow_change, edit_change } &&
					second_reader == std::vector<BufferChange>{ grow_change, edit_change } &&
					buffer.replace(owner, 0, 4, values) == BufferResult::Unchanged &&
					buffer.replace(owner, 5, 0, one) == BufferResult::InvalidRange &&
					buffer.replace(owner, 3, (std::numeric_limits<std::size_t>::max)(), {}) == BufferResult::InvalidRange &&
					buffer.replace(owner, 1, 2, mixed) == BufferResult::InvalidValue &&
					buffer.replace(owner, 4, 0, one) == BufferResult::Capacity &&
					buffer.read(owner) == edited && buffer.read(other) == std::vector<BufferSlot>{} &&
					buffer.size() == 4 && buffer.revision() == 3 && buffer.changes_since(0) == first_reader &&
					buffer.changes_since(3) == std::vector<BufferChange>{} && !buffer.changes_since(4),
					"no-op, invalid range, invalid type and per-owner limit preserve values and revision history")) {
		return false;
	}

	const std::array<ComponentValue, 2> other_values{ StableId{ 60 }, StableId{ 61 } };
	const std::vector<BufferSlot> other_slots{ { 5, other_values[0] }, { 6, other_values[1] } };
	const BufferChange other_change{ 4, 20, other, 0, {}, other_slots };
	if (!check(buffer.replace(other, 0, 0, other_values) == BufferResult::Changed &&
					buffer.revision() == 4 && buffer.size() == 6 && buffer.read(other) == other_slots &&
					!buffer.changes_since(0) &&
					buffer.changes_since(1) == std::vector<BufferChange>{ grow_change, edit_change, other_change } &&
					first_reader == std::vector<BufferChange>{ seed_change, grow_change, edit_change } &&
					second_reader == std::vector<BufferChange>{ grow_change, edit_change } &&
					buffer.replace(other, 2, 0, one) == BufferResult::Capacity &&
					buffer.revision() == 4 && buffer.size() == 6 && buffer.read(other) == other_slots &&
					buffer.changes_since(3) == std::vector<BufferChange>{ other_change },
					"total limit rejects a per-owner fit; readers expire independently and prior copies survive")) {
		return false;
	}

	const std::vector<BufferSlot> shortened{ edited.front(), edited.back() };
	const BufferChange deletion{ 5, 10, owner, 1, { edited[1], edited[2] }, {} };
	if (!check(buffer.replace(owner, 1, 2, {}) == BufferResult::Changed && buffer.read(owner) == shortened &&
					buffer.size() == 4 && buffer.revision() == 5 && !buffer.find(owner, 2) && !buffer.find(owner, 4) &&
					buffer.changes_since(4) == std::vector<BufferChange>{ deletion } && world.destroy(owner),
					"range deletion preserves prefix and suffix identities before owner destruction")) {
		return false;
	}

	const Handle fresh = world.create(30);
	const BufferChange removal{ 6, 10, owner, 0, shortened, {} };
	if (!check(world.alive(fresh) && fresh.slot == owner.slot && fresh.generation != owner.generation &&
					!buffer.read(owner) && !buffer.find(owner, 1) && buffer.read(fresh) == std::vector<BufferSlot>{} &&
					buffer.replace(owner, 0, 0, one) == BufferResult::StaleOwner &&
					buffer.size() == 4 && buffer.revision() == 5 &&
					buffer.changes_since(4) == std::vector<BufferChange>{ deletion } &&
					buffer.prune_stale() == 1 && buffer.size() == 2 && buffer.revision() == 6 &&
					buffer.changes_since(5) == std::vector<BufferChange>{ removal } &&
					buffer.read(other) == other_slots && buffer.prune_stale() == 0 && buffer.revision() == 6,
					"stale owner isolation and one prune reclaim only the dead row and journal its original handle")) {
		return false;
	}
	if (!check(buffer.replace(fresh, 0, 0, values) == BufferResult::Changed && buffer.size() == 6 &&
					buffer.revision() == 7 && buffer.read(fresh) == std::vector<BufferSlot>{
						{ 7, values[0] }, { 8, values[1] }, { 9, values[2] }, { 10, values[3] } },
					"reclaimed capacity is reusable without recycling any buffer slot identity")) {
		return false;
	}

	const Snapshot unchanged_world = world.snapshot();
	const auto epoch = world.epoch();
	if (!check(world.restore(unchanged_world) && world.epoch() != epoch &&
					buffer.read(world.find(20)) == std::vector<BufferSlot>{} &&
					buffer.read(world.find(30)) == std::vector<BufferSlot>{} && !buffer.read(other) && !buffer.read(fresh) &&
					buffer.size() == 6 && buffer.revision() == 7 &&
					buffer.prune_stale() == 2 && buffer.size() == 0 && buffer.revision() == 9,
					"same-ID World restore does not adopt old-epoch rows and pruning reclaims both")) {
		return false;
	}

	ComponentBuffer vectors(world, store, vector_element.id, 1, 1, 1);
	const Handle restored = world.find(20);
	const std::array<ComponentValue, 1> finite_value{ Vec3{ 4, 5, 6 } };
	const std::array<ComponentValue, 1> nonfinite_value{ Vec3{ 4, std::numeric_limits<double>::infinity(), 6 } };
	if (!check(vectors.replace(restored, 0, 0, finite_value) == BufferResult::Changed,
					"seed a separate vector buffer to check typed finite-value validation")) {
		return false;
	}
	const auto vector_history = vectors.changes_since(0);
	return check(vectors.replace(restored, 0, 1, nonfinite_value) == BufferResult::InvalidValue &&
					vectors.read(restored) == std::vector<BufferSlot>{ { 1, finite_value[0] } } &&
					vectors.size() == 1 && vectors.revision() == 1 && vectors.changes_since(0) == vector_history,
			"nonfinite replacement leaves the complete finite value and journal intact");
}

} // namespace egp::native_world_test::component_buffer_cases

inline bool run_component_buffer_cases() {
	return egp::native_world_test::component_buffer_cases::exercise();
}
