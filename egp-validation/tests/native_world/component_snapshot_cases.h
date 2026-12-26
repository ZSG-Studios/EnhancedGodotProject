#pragma once

#include "core/egp_world/component_snapshot.h"

#include <algorithm>
#include <iostream>

namespace egp::native_world_test {

inline bool component_snapshot_check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world component snapshot: " << description << '\n';
	}
	return condition;
}

inline bool check_component_snapshot_schema_conflict(const ComponentSnapshot &saved) {
	World world;
	const Handle low = world.create(10);
	const Handle high = world.create(20);
	TypeRegistry types;
	ComponentState state(world, types);
	constexpr StableId sentinel = 91;
	if (!component_snapshot_check(world.alive(low) && world.alive(high) &&
							types.register_type(saved[0].type) == RegistrationResult::Added &&
							types.register_type({ 42, "test.key", 2, ValueKind::StableId }) == RegistrationResult::Added &&
							types.freeze() && state.store().insert(low, 42, sentinel),
				"set up a different registry version with an existing component")) {
		return false;
	}

	const ComponentStore *active = &state.store();
	const auto before = state.capture();
	return component_snapshot_check(!state.restore(saved) && &state.store() == active && state.capture() == before &&
							state.store().find(low, 42) == ComponentValue{ sentinel } &&
							!state.store().find(low, 41) && !state.store().find(high, 41),
			"reject a later schema conflict without publishing earlier rows or losing the sentinel");
}

} // namespace egp::native_world_test

inline bool run_component_snapshot_cases() {
	using namespace egp;
	using egp::native_world_test::component_snapshot_check;

	const TypeDescriptor velocity{ 41, "test.velocity", 1, ValueKind::Vec3 };
	const TypeDescriptor key{ 42, "test.key", 1, ValueKind::StableId };
	const Vec3 low_value{ 1, 2, 3 };
	const Vec3 high_value{ 4, 5, 6 };
	const StableId key_value = 77;

	World world;
	const Handle high = world.create(20);
	const Handle low = world.create(10, { 2, 0, 0 });
	TypeRegistry types;
	ComponentState state(world, types);
	const ComponentSnapshot empty;
	if (!component_snapshot_check(world.alive(high) && world.alive(low) &&
							types.register_type(key) == RegistrationResult::Added &&
							types.register_type(velocity) == RegistrationResult::Added,
				"set up entities and component types in descending ID order") ||
			!component_snapshot_check(!state.capture() && !state.restore(empty) &&
							types.freeze() && state.capture() == empty,
					"freeze enables restore and an engaged empty capture") ||
			!component_snapshot_check(state.store().insert(low, key.id, key_value) &&
							state.store().insert(high, velocity.id, high_value) &&
							state.store().insert(low, velocity.id, low_value),
					"insert both value kinds in noncanonical order")) {
		return false;
	}

	const ComponentSnapshot expected{
		{ velocity, { { 10, low_value }, { 20, high_value } } },
		{ key, { { 10, key_value } } },
	};
	const Snapshot world_saved = world.snapshot();
	const auto captured = state.capture();
	if (!component_snapshot_check(captured == expected, "capture orders columns by type and rows by stable owner ID") ||
			!component_snapshot_check(state.store().remove(low, key.id) && world.destroy(high) &&
							state.capture() == ComponentSnapshot{ { velocity, { { 10, low_value } } } } && captured == expected,
					"subsequent capture omits erased and stale rows while the original capture retains both")) {
		return false;
	}

	if (!component_snapshot_check(world.restore(world_saved), "restore the World before restoring its components")) {
		return false;
	}
	const Handle fresh_low = world.find(10);
	const Handle fresh_high = world.find(20);
	const auto restored_epoch = world.epoch();
	const auto restored_hash = world.state_hash();
	const auto restored_events = world.events();
	const auto same_world = [&] {
		return world.epoch() == restored_epoch && world.state_hash() == restored_hash &&
				world.events() == restored_events && world.snapshot() == world_saved &&
				world.find(10) == fresh_low && world.find(20) == fresh_high;
	};

	ComponentSnapshot unordered = *captured;
	std::ranges::reverse(unordered.front().rows);
	std::ranges::reverse(unordered);
	if (!component_snapshot_check(world.alive(fresh_low) && world.alive(fresh_high) &&
							restored_epoch != low.epoch && !world.alive(low) && !world.alive(high) && state.capture() == empty,
					"World restore moves owners to a new epoch before component rebinding") ||
			!component_snapshot_check(state.restore(unordered) && state.capture() == expected && same_world() &&
							state.store().find(fresh_low, velocity.id) == ComponentValue{ low_value } &&
							state.store().find(fresh_high, velocity.id) == ComponentValue{ high_value } &&
							state.store().find(fresh_low, key.id) == ComponentValue{ key_value } &&
							!state.store().find(low, velocity.id) && !state.store().find(high, velocity.id),
					"unordered restore rebinds exact values to fresh handles and recaptures canonically")) {
		return false;
	}

	const ComponentStore *active = &state.store();
	const auto rejects = [&](auto change, const char *description) {
		ComponentSnapshot invalid = *captured;
		invalid.front().rows.front().value = Vec3{ 9, 8, 7 };
		change(invalid);
		return component_snapshot_check(!state.restore(invalid) && &state.store() == active &&
						state.capture() == expected && same_world(),
				description);
	};

	if (!rejects([](auto &snapshot) { snapshot.back().rows.front().owner = 999; }, "missing owner leaves active store intact") ||
			!rejects([](auto &snapshot) { snapshot.back().rows.front().owner = 0; }, "zero owner leaves active store intact") ||
			!rejects([](auto &snapshot) { snapshot.back().rows.front().value = Vec3{}; }, "wrong payload kind leaves active store intact") ||
			!rejects([](auto &snapshot) { ++snapshot.back().type.version; }, "changed schema version leaves active store intact") ||
			!rejects([](auto &snapshot) { snapshot.back().type.name = "test.changed"; }, "changed schema name leaves active store intact") ||
			!rejects([](auto &snapshot) { snapshot.back().type.kind = ValueKind::Vec3; }, "changed schema kind leaves active store intact") ||
			!rejects([](auto &snapshot) { snapshot.back().type.id = 99; }, "unknown type leaves active store intact") ||
			!rejects([](auto &snapshot) { snapshot.back().type = { parent_type_id, "egp.parent", 1, ValueKind::StableId }; },
					"World-owned type leaves active store intact") ||
			!rejects([](auto &snapshot) { snapshot.back().rows.clear(); }, "empty column leaves active store intact") ||
			!rejects([](auto &snapshot) { snapshot.back().rows.push_back(snapshot.back().rows.front()); },
					"duplicate owner in one column leaves active store intact") ||
			!rejects([](auto &snapshot) { snapshot.push_back(snapshot.back()); }, "duplicate column leaves active store intact") ||
			!egp::native_world_test::check_component_snapshot_schema_conflict(*captured)) {
		return false;
	}

	return component_snapshot_check(state.restore(empty) && state.capture() == empty && same_world(),
				   "empty restore clears components without mutating the World") &&
			component_snapshot_check(state.restore(*captured) && state.capture() == expected && same_world(),
					"saved components restore again after clearing the store");
}
