#pragma once

#include "core/egp_world/component_store.h"

#include <iostream>
#include <vector>

namespace egp::native_world_test {

inline bool component_check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world components: " << description << '\n';
	}
	return condition;
}

} // namespace egp::native_world_test

inline bool run_component_cases() {
	using namespace egp;
	using egp::native_world_test::component_check;

	constexpr TypeId velocity = 41;
	constexpr TypeId key = 42;
	const Vec3 low_value{ 1, 2, 3 };
	const Vec3 high_value{ 4, 5, 6 };
	const StableId key_value = 77;

	World world;
	TypeRegistry types;
	ComponentStore store(world, types);
	const Handle high = world.create(20);
	const Handle low = world.create(10);
	if (!component_check(world.alive(high) && world.alive(low) && high.slot < low.slot,
				"create the higher stable ID in the earlier slot") ||
			!component_check(types.register_type({ velocity, "test.velocity", 1, ValueKind::Vec3 }) == RegistrationResult::Added &&
							types.register_type({ key, "test.key", 1, ValueKind::StableId }) == RegistrationResult::Added,
					"register both payload kinds") ||
			!component_check(!store.insert(low, velocity, low_value) && store.snapshot(velocity).empty() && types.freeze(),
					"registry must be frozen before insertion")) {
		return false;
	}

	World other;
	const Handle foreign = other.create(20);
	const Snapshot saved = world.snapshot();
	const auto saved_hash = world.state_hash();
	if (!component_check(other.alive(foreign) && foreign.slot == high.slot && foreign.generation == high.generation &&
							!store.insert(foreign, velocity, high_value) && !store.insert({}, velocity, low_value),
					"reject an invalid handle and a foreign handle with the same slot and generation") ||
			!component_check(!store.insert(low, parent_type_id, key_value) &&
							!store.insert(low, local_position_type_id, low_value) &&
							!store.insert(low, 99, low_value) && !store.insert(low, velocity, key_value) &&
							!store.insert(low, key, low_value),
					"reject World-owned types, unknown types and payload kind mismatches") ||
			!component_check(store.insert(high, velocity, high_value) && store.insert(low, velocity, low_value) &&
							store.insert(low, key, key_value) && !store.insert(low, velocity, Vec3{}) &&
							store.find(low, velocity) == ComponentValue{ low_value } &&
							store.find(low, key) == ComponentValue{ key_value },
					"insert typed values and preserve the original value on duplicate insertion")) {
		return false;
	}

	const std::vector<ComponentRow> expected{ { 10, low, low_value }, { 20, high, high_value } };
	const auto captured = store.snapshot(velocity);
	if (!component_check(captured == expected, "iteration follows stable IDs, independent of slot and insertion order") ||
			!component_check(store.snapshot(key) == std::vector<ComponentRow>{ { 10, low, key_value } } &&
							world.snapshot() == saved && world.state_hash() == saved_hash,
					"per-type snapshots separate payloads and component insertion leaves World state intact") ||
			!component_check(store.remove(low, key) && !store.remove(low, key) &&
							!store.find(low, key) && store.snapshot(key).empty() && store.snapshot(velocity) == expected,
					"erase only the requested component and reject repeated erase") ||
			!component_check(world.destroy(high), "destroy the higher-ID component owner")) {
		return false;
	}

	const Handle replacement = world.create(30);
	if (!component_check(world.alive(replacement) && replacement.slot == high.slot &&
							replacement.generation > high.generation && !world.alive(high),
					"replacement reuses the slot under a newer generation") ||
			!component_check(!store.find(high, velocity) && !store.find(replacement, velocity) &&
							!store.insert(high, velocity, high_value) && !store.remove(high, velocity) &&
							store.snapshot(velocity) == std::vector<ComponentRow>{ { 10, low, low_value } },
					"destroyed owner is hidden before cleanup and the reused slot inherits no component") ||
			!component_check(store.insert(replacement, velocity, high_value) &&
							!store.remove(high, velocity) && store.prune_stale() == 1 && store.prune_stale() == 0 &&
							store.find(replacement, velocity) == ComponentValue{ high_value } && captured == expected,
					"cleanup reclaims only the stale row and preserves the live replacement and copied snapshot")) {
		return false;
	}

	const std::vector<ComponentRow> before_restore{ { 10, low, low_value }, { 30, replacement, high_value } };
	if (!component_check(!world.restore({ { 10, 10, {} } }) && store.snapshot(velocity) == before_restore &&
							store.prune_stale() == 0,
					"failed restore preserves both live component rows") ||
			!component_check(world.restore(saved), "restore the saved World snapshot")) {
		return false;
	}

	const Handle fresh = world.find(10);
	return component_check(world.alive(fresh) && fresh.epoch != low.epoch &&
							!store.find(low, velocity) && !store.find(fresh, velocity) &&
							!store.remove(low, velocity) && store.snapshot(velocity).empty(),
					"new epoch hides old rows even for the same stable ID") &&
			component_check(store.insert(fresh, velocity, Vec3{}) && !store.remove(low, velocity) &&
							store.prune_stale() == 1 && store.prune_stale() == 0 &&
							store.snapshot(velocity) == std::vector<ComponentRow>{ { 10, fresh, Vec3{} } } &&
							captured == expected,
					"fresh owner can replace its old row before cleanup while copied rows retain their original values");
}
