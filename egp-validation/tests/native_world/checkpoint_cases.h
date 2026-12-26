#pragma once

#include "core/egp_world/checkpoint.h"
#include "core/egp_world/world_runtime.h"

#include <array>
#include <cstddef>
#include <iostream>
#include <limits>
#include <thread>
#include <utility>
#include <vector>

namespace egp::native_world_test::checkpoint_cases {

inline const TypeDescriptor velocity{ 41, "test.velocity", 1, ValueKind::Vec3 };
inline const TypeDescriptor key{ 42, "test.key", 1, ValueKind::StableId };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world checkpoint: " << description << '\n';
	}
	return condition;
}

inline bool capture_from_workers(std::size_t workers, WorldCheckpoint &captured) {
	RuntimeConfig config;
	config.workers = workers;
	config.duration = 10;
	config.max_ticks_per_batch = 1;
	config.scene = { { 10, 0, { 2, 0, 0 } } };
	config.types = { key, velocity };
	config.components = { { 10, key.id, StableId{ 77 } }, { 10, velocity.id, Vec3{ 1, 2, 3 } } };

	std::array<std::thread::id, 2> observed{};
	const auto coordinator = std::this_thread::get_id();
	config.systems = {
		{ { Phase::Simulate, 2, [&](const Snapshot &) {
			observed[1] = std::this_thread::get_id();
			return Commands{ Spawn{ { { 30, 10, { 0, 0, 4 } } } } };
		} }, {}, {}, {} },
		{ { Phase::Simulate, 1, [&](const Snapshot &) {
			observed[0] = std::this_thread::get_id();
			return Commands{ Spawn{ { { 20, 10, { 0, 3, 0 } } } } };
		} }, {}, {}, {} },
	};

	const WorldCheckpoint initial{
		0,
		config.scene,
		{ { velocity, { { 10, Vec3{ 1, 2, 3 } } } }, { key, { { 10, StableId{ 77 } } } } },
	};
	WorldRuntime runtime;
	if (!check(!capture_runtime_checkpoint(runtime) && runtime.start(std::move(config)),
				"checkpoint is unavailable before runtime startup") ||
			!check(capture_runtime_checkpoint(runtime) == initial, "tick-zero capture contains the seeded world and typed values") ||
			!check(runtime.advance(20) && runtime.clock()->completed() == 1 && runtime.clock()->outstanding() == 1,
					"one tick commits while the second remains pending") ||
			!check(observed[0] != std::thread::id{} && observed[1] != std::thread::id{} &&
							observed[0] != coordinator && observed[1] != coordinator &&
							((observed[0] == observed[1]) == (workers == 1)),
					"both producers ran on the requested number of actual workers")) {
		return false;
	}

	const auto result = capture_runtime_checkpoint(runtime);
	const WorldCheckpoint expected{
		1,
		{ { 10, 0, { 2, 0, 0 } }, { 20, 10, { 0, 3, 0 } }, { 30, 10, { 0, 0, 4 } } },
		initial.components,
	};
	if (!check(result == expected, "capture uses completed tick identity and includes both committed spawns and typed values")) {
		return false;
	}
	captured = *result;
	runtime.stop();
	return check(!capture_runtime_checkpoint(runtime), "checkpoint is unavailable after runtime shutdown");
}

inline bool check_restore(const WorldCheckpoint &saved) {
	TypeRegistry types;
	if (!check(types.register_type(velocity) == RegistrationResult::Added &&
						types.register_type(key) == RegistrationResult::Added && types.freeze(),
				"freeze a compatible scene registry independent of the runtime")) {
		return false;
	}

	CheckpointScene scene(types);
	const Handle old = scene.world().create(10, { 8, 0, 0 });
	const Handle retired = scene.world().create(40);
	if (!check(scene.world().alive(old) && scene.world().alive(retired) && !scene.restored_tick() &&
						scene.components().insert(old, key.id, StableId{ 88 }),
				"seed a different live scene without a prior restore") ||
			!check(scene.restore(saved, saved.tick), "restore a runtime checkpoint into an independently owned scene")) {
		return false;
	}

	const Handle fresh = scene.world().find(10);
	const Handle child = scene.world().find(20);
	if (!check(scene.restored_tick() == saved.tick && scene.capture(saved.tick) == saved &&
						scene.world().events() == std::vector<Event>{ { EventKind::Restored, 0, 0 } },
				"restore publishes the exact checkpoint and tick with a fresh journal") ||
			!check(scene.world().alive(fresh) && scene.world().alive(child) && fresh.epoch != old.epoch &&
							!scene.world().alive(old) && !scene.world().alive(retired) && scene.world().find(40) == Handle{} &&
							scene.world().parent(child) == fresh && scene.world().world_position(child) == Vec3{ 2, 3, 0 } &&
							scene.components().find(fresh, key.id) == ComponentValue{ StableId{ 77 } } &&
							scene.components().find(fresh, velocity.id) == ComponentValue{ Vec3{ 1, 2, 3 } } &&
							!scene.components().find(old, key.id),
					"restored hierarchy and typed values resolve on new handles and stale handles cannot reach them")) {
		return false;
	}

	const Handle live_only = scene.world().create(99);
	if (!check(scene.world().alive(live_only) && scene.components().insert(live_only, key.id, StableId{ 91 }),
				"create live state that would be lost by an incorrectly published candidate")) {
		return false;
	}

	const World *active_world = &scene.world();
	const ComponentStore *active_components = &scene.components();
	const auto before = scene.capture(2);
	const auto events = scene.world().events();
	const auto hash = scene.world().state_hash();
	const auto epoch = scene.world().epoch();
	const auto unchanged = [&] {
		return &scene.world() == active_world && &scene.components() == active_components &&
				scene.restored_tick() == saved.tick && scene.capture(2) == before &&
				scene.world().epoch() == epoch && scene.world().state_hash() == hash && scene.world().events() == events &&
				scene.world().find(10) == fresh && scene.world().find(20) == child &&
				scene.world().find(99) == live_only && scene.world().alive(live_only) &&
				scene.components().find(live_only, key.id) == ComponentValue{ StableId{ 91 } };
	};

	const auto rejects = [&](auto mutate, const char *description) {
		WorldCheckpoint invalid = saved;
		invalid.tick = 2;
		mutate(invalid);
		return check(!scene.restore(invalid, 2) && unchanged(), description);
	};

	return check(before.has_value() && !scene.restore(saved, 2) && unchanged(),
				   "wrong expected tick preserves the current scene and last restored tick") &&
			rejects([](WorldCheckpoint &candidate) { candidate.records.back().parent = 30; },
					"invalid candidate hierarchy preserves the current scene") &&
			rejects([](WorldCheckpoint &candidate) { candidate.components.back().rows.back().owner = 99; },
					"owner present only in the live scene cannot resolve in a candidate checkpoint") &&
			rejects([](WorldCheckpoint &candidate) { candidate.components.back().rows.push_back(candidate.components.back().rows.back()); },
					"duplicate final component row preserves both the live hierarchy and components") &&
			rejects([](WorldCheckpoint &candidate) { ++candidate.components.back().type.version; },
					"incompatible final component descriptor preserves the current scene") &&
			rejects([](WorldCheckpoint &candidate) {
				candidate.components.front().rows.front().value = Vec3{ std::numeric_limits<double>::infinity(), 0, 0 };
			}, "nonfinite component value preserves the current scene");
}

} // namespace egp::native_world_test::checkpoint_cases

inline bool run_checkpoint_cases() {
	using namespace egp::native_world_test::checkpoint_cases;
	egp::WorldCheckpoint serial;
	egp::WorldCheckpoint parallel;
	return capture_from_workers(1, serial) && capture_from_workers(2, parallel) &&
			check(serial == parallel, "one and two workers yield equal combined checkpoints") && check_restore(parallel);
}
