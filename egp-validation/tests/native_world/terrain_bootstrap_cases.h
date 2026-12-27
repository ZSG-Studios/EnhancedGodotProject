#pragma once

#include "core/egp_world/checkpoint.h"
#include "core/egp_world/terrain_regeneration.h"
#include "core/egp_world/utility_selection.h"
#include "core/egp_world/world_runtime.h"
#include "terrain_identity_cases.h"
#include "terrain_regeneration_cases.h"

#include <utility>
#include <vector>

namespace egp::native_world_test::terrain_bootstrap_cases {

using terrain_regeneration_cases::Batch;
using terrain_regeneration_cases::matches;
using terrain::Tile;

inline bool retained(const Batch &batch) {
	if (!batch.left || !batch.right) {
		return false;
	}
	const bool left_matches = matches(batch, *batch.left, 0);
	const bool right_matches = matches(batch, *batch.right, 31);
	// This trial's reference crops must distinguish the two requested tiles.
	return left_matches && right_matches && batch.left->heights != batch.right->heights;
}

inline bool closed(const WorldRuntime &runtime) {
	return !runtime.running() && !runtime.world() && !runtime.clock() && !runtime.registry() &&
			!runtime.components() && !runtime.tag_state() && !capture_runtime_checkpoint(runtime);
}

inline bool trial(Batch &batch, bool invalid_clock) {
	const auto recipe = terrain_identity_cases::reference_recipe();
	const auto binding = terrain::GeneratorBinding::make(recipe);
	if (!binding) {
		return false;
	}

	RuntimeConfig config;
	config.duration = invalid_clock ? 0 : 10;
	config.scene = { { 10, 0, { 2, 0, 0 } }, { 20, 10, { 0, 3, 0 } } };
	config.systems = {
		{ { Phase::Simulate, 1, [](const Snapshot &) { return Commands{ Destroy{ 20 } }; } }, {}, {}, {} },
	};
	WorldCheckpoint expected;
	expected.generator = recipe;
	expected.records = config.scene;

	terrain::TerrainService owner;
	WorldRuntime runtime;
	int order = 0, acquired = 0, attempted = 0, stopped = 0, released = 0;
	bool refused = false, closed_at_release = false;
	auto provider = owner.registration();
	provider.initialize = [&, acquire = std::move(provider.initialize)] {
		if (!acquire()) {
			return false;
		}
		acquired = ++order;
		return true;
	};
	provider.shutdown = [&, release = std::move(provider.shutdown)] {
		closed_at_release = closed(runtime) && !owner.sample(Tile::Left);
		release();
		released = ++order;
	};

	// List the consumer first so the actual dependency must order startup.
	std::vector<Lifecycle::Service> rows;
	rows.push_back({ "bound_world", { "egp_terrain" }, [&] {
		attempted = ++order;
		const bool started = runtime.start_bound(std::move(config), *binding);
		refused = !started;
		return started;
	}, [&] {
		runtime.stop();
		stopped = ++order;
	} });
	rows.push_back(std::move(provider));
	UtilitySelection selection;
	selection.terrain = UtilityPresence::Required;
	const auto checked = check_utilities(selection, rows);
	if (!checked.matches_selected() || checked.terrain != UtilityStatus::Present) {
		return false;
	}

	Lifecycle graph(std::move(rows));
	const bool started = owner.start(graph);
	if (acquired != 1 || attempted != 2 || refused != invalid_clock || started == invalid_clock) {
		return false;
	}
	if (invalid_clock) {
		// Startup itself must have unwound the provider before any explicit stop.
		if (graph.state() != Lifecycle::State::Failed || stopped != 0 || released != 3 ||
				!closed_at_release || !closed(runtime) || owner.sample(Tile::Right)) {
			return false;
		}
	} else {
		if (graph.state() != Lifecycle::State::Running || order != 2 ||
				capture_runtime_checkpoint(runtime) != expected) {
			return false;
		}
		const auto *initial = runtime.world();
		if (!initial || !initial->epoch() || initial->generator() != expected.generator) {
			return false;
		}
		const auto epoch = initial->epoch();
		batch.left = terrain::regenerate(*initial, owner, { epoch, recipe, Tile::Left });
		if (!batch.left || !runtime.advance(10)) {
			return false;
		}
		expected.tick = 1;
		expected.records.pop_back();
		expected.retired_ids = { 20 };
		const auto *live = runtime.world();
		if (!live || live->epoch() != epoch || live->generator() != expected.generator ||
				!runtime.clock() || runtime.clock()->completed() != 1 || capture_runtime_checkpoint(runtime) != expected) {
			return false;
		}
		batch.right = terrain::regenerate(*live, owner, { live->epoch(), recipe, Tile::Right });
		if (!retained(batch)) {
			return false;
		}
	}

	graph.stop();
	graph.stop();
	return graph.state() == (invalid_clock ? Lifecycle::State::Failed : Lifecycle::State::Stopped) &&
			stopped == (invalid_clock ? 0 : 3) && released == (invalid_clock ? 3 : 4) && order == released &&
			closed_at_release && closed(runtime) && !owner.sample(Tile::Left) && !owner.sample(Tile::Right);
}

} // namespace egp::native_world_test::terrain_bootstrap_cases

inline bool run_terrain_bootstrap_cases() {
	namespace cases = egp::native_world_test::terrain_bootstrap_cases;
	cases::Batch grids{}, failed{};
	const bool success = egp::native_world_test::terrain_regeneration_cases::reference_batch(grids) &&
			cases::trial(grids, false) && cases::retained(grids);
	const bool rollback = cases::trial(failed, true) && !failed.left && !failed.right;
	return success && rollback;
}
