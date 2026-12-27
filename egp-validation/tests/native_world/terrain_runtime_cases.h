#pragma once

#include "core/egp_world/checkpoint.h"
#include "core/egp_world/world_runtime.h"

#include <cstddef>
#include <optional>
#include <utility>

namespace egp::native_world_test::terrain_runtime_cases {

inline const TypeDescriptor marker{ 41, "terrain.marker", 1, ValueKind::StableId };

inline bool closed(const WorldRuntime &runtime) {
	return !runtime.running() && !runtime.world() && !runtime.registry() && !runtime.components() &&
			!runtime.tag_state() && !runtime.clock() && !capture_runtime_checkpoint(runtime);
}

// No caller-owned binding or configuration survives the return.
inline bool launch(WorldRuntime &runtime, RuntimeConfig config, terrain::GeneratorIdentity identity) {
	const auto binding = terrain::GeneratorBinding::make(identity);
	return binding && runtime.start_bound(std::move(config), *binding);
}

inline RuntimeConfig setup(std::size_t workers, bool empty) {
	RuntimeConfig config;
	config.workers = workers;
	config.duration = 10;
	config.types = { marker };
	if (!empty) {
		config.scene = { { 10, 0, { 2, 0, 0 } }, { 20, 10, { 0, 3, 0 } } };
		config.components = { { 10, marker.id, StableId{ 77 }, ComponentSwitch{ false } } };
	}
	config.systems = {
		{ { Phase::Simulate, 1, [](const Snapshot &rows) {
			if (rows.empty()) {
				return Commands{ Spawn{ { { 10, 0, { 2, 0, 0 } } } } };
			}
			return Commands{ Destroy{ 20 } };
		} }, {}, {}, {} },
	};
	return config;
}

inline std::optional<WorldCheckpoint> run(std::size_t workers, bool empty, bool bound) {
	WorldRuntime runtime;
	if (!closed(runtime)) {
		return {};
	}
	if (bound) {
		// Neither the legacy backend nor an equal effective seed is this recipe.
		auto wrong = terrain::current_identity();
		wrong.backend = terrain::GeneratorIdentity::Backend::FastNoiseLite;
		if (launch(runtime, setup(workers, empty), wrong) || !closed(runtime)) {
			return {};
		}
		wrong = terrain::current_identity();
		--wrong.seed;
		++wrong.seed_offset;
		if (launch(runtime, setup(workers, empty), wrong) || !closed(runtime) ||
				!launch(runtime, setup(workers, empty), terrain::current_identity())) {
			return {};
		}
	} else if (!runtime.start(setup(workers, empty))) {
		return {};
	}

	WorldCheckpoint initial;
	if (bound) {
		initial.generator = terrain::current_identity();
	}
	if (!empty) {
		initial.records = { { 10, 0, { 2, 0, 0 } }, { 20, 10, { 0, 3, 0 } } };
		initial.components = { { marker, { { 10, StableId{ 77 }, ComponentSwitch{ false } } } } };
	}
	const auto first = capture_runtime_checkpoint(runtime);
	if (!runtime.world() || !runtime.world()->epoch() || runtime.world()->generator() != initial.generator ||
			first != initial) {
		return {};
	}
	const auto epoch = runtime.world()->epoch();
	const bool restarted = bound ? runtime.start(setup(workers, empty)) :
			launch(runtime, setup(workers, empty), terrain::current_identity());
	if (restarted || !runtime.world() || runtime.world()->epoch() != epoch ||
			capture_runtime_checkpoint(runtime) != initial || !runtime.advance(10)) {
		return {};
	}

	auto expected = initial;
	expected.tick = 1;
	expected.records = { { 10, 0, { 2, 0, 0 } } };
	if (!empty) {
		expected.retired_ids = { 20 };
	}
	auto last = capture_runtime_checkpoint(runtime);
	if (!runtime.world() || runtime.world()->epoch() != epoch || runtime.world()->generator() != expected.generator ||
			!runtime.clock() || runtime.clock()->completed() != 1 || last != expected) {
		return {};
	}
	runtime.stop();
	runtime.stop();
	if (!closed(runtime) || runtime.advance(10) || first != initial || last != expected) {
		return {};
	}
	return last;
}

inline bool compare(std::size_t workers, bool empty) {
	const auto bound = run(workers, empty, true);
	const auto plain = run(workers, empty, false);
	if (!bound || !plain || bound->generator != terrain::current_identity() || plain->generator || bound == plain) {
		return false;
	}
	auto rows_only = *bound;
	rows_only.generator.reset();
	return rows_only == *plain;
}

inline bool failed_start(std::size_t workers, bool late) {
	auto config = setup(workers, false);
	if (late) {
		config.components.front().owner = 99;
	} else {
		config.scene.back().parent = 99;
	}
	WorldRuntime runtime;
	if (launch(runtime, std::move(config), terrain::current_identity()) || !closed(runtime) ||
			runtime.start(setup(workers, false))) {
		return false;
	}
	runtime.stop();
	return closed(runtime);
}

inline bool exercise(std::size_t workers) {
	const bool populated = compare(workers, false);
	const bool empty = compare(workers, true);
	const bool spawn = failed_start(workers, false);
	const bool component = failed_start(workers, true);
	return populated && empty && spawn && component;
}

} // namespace egp::native_world_test::terrain_runtime_cases

inline bool run_terrain_runtime_cases() {
	namespace cases = egp::native_world_test::terrain_runtime_cases;
	const bool serial = cases::exercise(1);
	const bool parallel = cases::exercise(2);
	return serial && parallel;
}
