#pragma once

#include "core/egp_world/checkpoint.h"
#include "core/egp_world/world_runtime.h"

#include <array>
#include <cstdint>
#include <iostream>
#include <limits>
#include <utility>
#include <vector>

namespace egp::native_world_test::component_validation {

inline const TypeDescriptor velocity_type{ 41, "test.velocity", 1, ValueKind::Vec3 };
inline const Vec3 first_velocity{ 1.25, -2.5, 3.75 };
inline const Vec3 second_velocity{ -4.5, 0, 6.25 };

struct RejectedVector {
	const char *label;
	Vec3 value;
};

inline constexpr std::array<RejectedVector, 3> rejected_vectors{ {
		{ "+infinity in x", { std::numeric_limits<double>::infinity(), 1, -2 } },
		{ "-infinity in y", { 1, -std::numeric_limits<double>::infinity(), -2 } },
		{ "NaN in z", { 1, -2, std::numeric_limits<double>::quiet_NaN() } },
} };

inline bool check(bool condition, const char *description, const char *detail = "") {
	if (!condition) {
		std::cerr << "native_world component validation: " << description << " " << detail << '\n';
	}
	return condition;
}

inline bool insert_validation() {
	TypeRegistry types;
	if (!check(types.register_type(velocity_type) == RegistrationResult::Added && types.freeze(),
				"freeze the velocity schema")) {
		return false;
	}
	CheckpointScene scene(types);
	const Handle first = scene.world().create(10, { 2, 0, 0 });
	const Handle second = scene.world().create(20, { 0, 3, 0 });
	auto &store = scene.components();
	if (!check(scene.world().alive(first) && scene.world().alive(second) &&
						store.accepts(velocity_type.id, first_velocity) &&
						store.insert(first, velocity_type.id, first_velocity),
				"admit a finite vector and leave a second live owner eligible for insertion")) {
		return false;
	}

	constexpr std::uint64_t tick = 7;
	const WorldCheckpoint expected{
		tick,
		{ { 10, 0, { 2, 0, 0 } }, { 20, 0, { 0, 3, 0 } } },
		{ { velocity_type, { { 10, first_velocity } } } },
	};
	const auto before = scene.capture(tick);
	const auto rows = store.snapshot(velocity_type.id);
	const auto events = scene.world().events();
	const auto epoch = scene.world().epoch();
	const auto hash = scene.world().state_hash();
	if (!check(before == expected && rows == std::vector<ComponentRow>{ { 10, first, first_velocity } },
				"capture the exact known-good state before rejection")) {
		return false;
	}

	bool passed = true;
	for (const auto &invalid : rejected_vectors) {
		// The second owner has no velocity, so duplicate insertion cannot hide an admission bug.
		const bool inserted = store.insert(second, velocity_type.id, invalid.value);
		passed = check(!inserted && !store.accepts(velocity_type.id, invalid.value) &&
								store.snapshot(velocity_type.id) == rows && !store.find(second, velocity_type.id) &&
								store.find(first, velocity_type.id) == ComponentValue{ first_velocity } &&
								scene.world().alive(first) && scene.world().alive(second) &&
								scene.world().epoch() == epoch && scene.world().events() == events &&
								scene.world().state_hash() == hash && scene.capture(tick) == before,
							"reject insert and preserve prior state and checkpoint:", invalid.label) &&
				passed;
	}
	if (!passed) {
		return false;
	}
	WorldCheckpoint with_second = expected;
	with_second.components.front().rows.push_back({ 20, second_velocity });
	return check(store.insert(second, velocity_type.id, second_velocity) &&
							scene.capture(tick) == with_second,
					"finite insertion into the previously rejected slot succeeds and remains capturable");
}

inline RuntimeConfig seed_config(Vec3 candidate) {
	RuntimeConfig config;
	config.workers = 1;
	config.duration = 10;
	config.max_ticks_per_batch = 1;
	config.scene = { { 10, 0, { 2, 0, 0 } }, { 20, 0, { 0, 3, 0 } } };
	config.types = { velocity_type };
	// Stage a valid row first, then exercise all-or-nothing publication on the second row.
	config.components = { { 10, velocity_type.id, first_velocity }, { 20, velocity_type.id, candidate } };
	return config;
}

inline bool runtime_seed_validation() {
	bool passed = true;
	for (const auto &invalid : rejected_vectors) {
		WorldRuntime runtime;
		const bool started = runtime.start(seed_config(invalid.value));
		passed = check(!started && !runtime.running() && !runtime.world() && !runtime.components() &&
								!runtime.registry() && !runtime.clock() && !capture_runtime_checkpoint(runtime) &&
								!runtime.advance(10),
							"reject seed without publishing either row, a World, or a checkpoint:", invalid.label) &&
				passed;
	}

	auto config = seed_config(second_velocity);
	const WorldCheckpoint expected{
		0, config.scene, { { velocity_type, { { 10, first_velocity }, { 20, second_velocity } } } },
	};
	WorldRuntime runtime;
	if (!check(runtime.start(std::move(config)) && runtime.world() && runtime.components(),
				"start the same runtime configuration with both vectors finite")) {
		return false;
	}
	const Handle original_first = runtime.world()->find(10);
	const Handle original_second = runtime.world()->find(20);
	const auto saved = capture_runtime_checkpoint(runtime);
	runtime.stop();
	if (!check(saved == expected && !capture_runtime_checkpoint(runtime),
				"retain the exact finite checkpoint after runtime shutdown")) {
		return false;
	}

	TypeRegistry types;
	if (!check(types.register_type(velocity_type) == RegistrationResult::Added && types.freeze(),
				"freeze an independent compatible checkpoint schema")) {
		return false;
	}
	CheckpointScene restored(types);
	if (!check(restored.restore(*saved, expected.tick), "restore the finite runtime checkpoint")) {
		return false;
	}
	const Handle first = restored.world().find(10);
	const Handle second = restored.world().find(20);
	return check(restored.restored_tick() == expected.tick && restored.capture(expected.tick) == saved &&
							restored.world().id(first) == 10 && restored.world().id(second) == 20 &&
							!restored.world().alive(original_first) && !restored.world().alive(original_second) &&
							restored.components().find(first, velocity_type.id) == ComponentValue{ first_velocity } &&
							restored.components().find(second, velocity_type.id) == ComponentValue{ second_velocity },
					"round-trip both finite vectors and owner identities into independent storage") &&
			passed;
}

} // namespace egp::native_world_test::component_validation

inline bool run_component_validation_cases() {
	const bool insert_passed = egp::native_world_test::component_validation::insert_validation();
	const bool seed_passed = egp::native_world_test::component_validation::runtime_seed_validation();
	return insert_passed && seed_passed;
}
