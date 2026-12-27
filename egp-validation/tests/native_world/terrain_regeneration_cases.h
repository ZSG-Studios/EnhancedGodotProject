#pragma once

#include "core/egp_world/checkpoint.h"
#include "core/egp_world/terrain_regeneration.h"

#include <FastNoise/FastNoise.h>

#include <array>
#include <bit>
#include <cstdint>
#include <initializer_list>
#include <optional>
#include <utility>

namespace egp::native_world_test::terrain_regeneration_cases {

using terrain::GeneratorIdentity;
using terrain::Grid;
using terrain::GridRequest;
using terrain::TerrainService;
using terrain::Tile;
using terrain::regenerate;

struct Batch {
	std::array<float, 63 * 32> reference;
	std::optional<Grid> left, repeat, right, recovered, recovered_right;
};

inline bool finite_height(float value) {
	return (std::bit_cast<std::uint32_t>(value) & 0x7f800000u) != 0x7f800000u;
}

inline bool reference_batch(Batch &batch) {
	auto oracle = FastNoise::New<FastNoise::Simplex>();
	if (!oracle || !oracle.unique()) {
		return false;
	}
	oracle->SetScale(100.0f);
	batch.reference.fill(std::bit_cast<float>(std::uint32_t{ 0x7fc00000u }));
	const auto range = oracle->GenUniformGrid2D(batch.reference.data(), 0.0f, 0.0f, 63, 32, 1.0f, 1.0f, 1337);
	float low = batch.reference.front(), high = low;
	for (float value : batch.reference) {
		if (!finite_height(value)) {
			return false;
		}
		if (value < low) {
			low = value;
		}
		if (value > high) {
			high = value;
		}
	}
	return low < high && finite_height(range.min) && finite_height(range.max) && range.min == low && range.max == high;
}

inline bool matches(const Batch &batch, const Grid &grid, int origin) {
	if (grid.origin_x != origin || !finite_height(grid.minimum) || !finite_height(grid.maximum)) {
		return false;
	}
	float low = batch.reference[origin], high = low;
	for (int z = 0; z < 32; ++z) {
		for (int x = 0; x < 32; ++x) {
			const float expected = batch.reference[z * 63 + origin + x];
			const float actual = grid.heights[z * 32 + x];
			if (!finite_height(actual) || actual != expected) {
				return false;
			}
			if (expected < low) {
				low = expected;
			}
			if (expected > high) {
				high = expected;
			}
		}
	}
	return low < high && grid.minimum == low && grid.maximum == high;
}

inline bool verified(const Batch &batch) {
	if (!batch.left || !batch.repeat || !batch.right || !batch.recovered || !batch.recovered_right ||
			!matches(batch, *batch.left, 0) || !matches(batch, *batch.repeat, 0) ||
			!matches(batch, *batch.right, 31) || !matches(batch, *batch.recovered, 0) ||
			!matches(batch, *batch.recovered_right, 31)) {
		return false;
	}
	bool varied = false;
	for (int z = 0; z < 32; ++z) {
		const float seam = batch.left->heights[z * 32 + 31];
		if (seam != batch.right->heights[z * 32] ||
				batch.recovered->heights[z * 32 + 31] != batch.recovered_right->heights[z * 32]) {
			return false;
		}
		varied |= seam != batch.left->heights[31];
	}
	return varied;
}

inline bool refused_start(const World &world, const GridRequest &request) {
	TerrainService owner;
	bool hidden = false;
	Lifecycle graph({ owner.registration(), { "late", { "egp_terrain" }, [&]() {
		hidden = !regenerate(world, owner, request);
		return false;
	}, []() {} } });
	return !regenerate(world, owner, request) && !owner.start(graph) && hidden &&
			graph.state() == Lifecycle::State::Failed && !regenerate(world, owner, request);
}

inline bool exercise(Batch &batch) {
	TypeRegistry types;
	const auto recipe = terrain::current_identity();
	const auto binding = terrain::GeneratorBinding::make(recipe);
	if (!binding || !types.freeze()) {
		return false;
	}
	CheckpointScene scene(types, *binding), plain(types);
	const Handle original = scene.world().create(10, { 2, 3, 4 });
	const auto saved = scene.capture(7);
	const auto ordinary = plain.capture(7);
	const GridRequest issued{ scene.world().epoch(), recipe, Tile::Left };
	if (!scene.world().alive(original) || !saved || saved->generator != recipe || !ordinary || ordinary->generator ||
			!plain.restore(*ordinary, 7) || !refused_start(scene.world(), issued)) {
		return false;
	}

	TerrainService owner;
	// Arm only after live verification. All captured storage survives graph teardown.
	std::optional<GridRequest> stopping_request;
	const Lifecycle *selected = nullptr;
	bool refused_stopping = false;
	unsigned shutdowns = 0;
	auto provider = owner.registration();
	provider.shutdown = [&, release = std::move(provider.shutdown)] {
		++shutdowns;
		refused_stopping = stopping_request && selected && selected->state() == Lifecycle::State::Stopping &&
				scene.world().epoch() == stopping_request->epoch && scene.world().generator() == stopping_request->expected &&
				!regenerate(scene.world(), owner, *stopping_request);
		release();
	};
	Lifecycle graph({ std::move(provider) });
	selected = &graph;
	if (!owner.start(graph) || graph.state() != Lifecycle::State::Running || !reference_batch(batch)) {
		return false;
	}
	World peer(*binding);
	auto legacy = recipe;
	legacy.backend = GeneratorIdentity::Backend::FastNoiseLite;
	auto wrong_pin = recipe;
	wrong_pin.fastnoise2_revision[0] = '0';
	auto wrong_simd = recipe;
	wrong_simd.fastsimd_revision[0] = '0';
	auto equivalent = recipe;
	equivalent.seed = 1336;
	equivalent.seed_offset = 1;
	if (regenerate(plain.world(), owner, { plain.world().epoch(), recipe, Tile::Left }) ||
			regenerate(peer, owner, issued) || regenerate(scene.world(), owner, { 0, recipe, Tile::Left }) ||
			regenerate(scene.world(), owner, { issued.epoch, recipe, static_cast<Tile>(255) })) {
		return false;
	}
	for (const auto &invalid : { GeneratorIdentity{}, legacy, wrong_pin, wrong_simd, equivalent }) {
		if (terrain::GeneratorBinding::make(invalid) || regenerate(scene.world(), owner, { issued.epoch, invalid, Tile::Left })) {
			return false;
		}
	}

	batch.left = regenerate(scene.world(), owner, issued);
	batch.right = regenerate(scene.world(), owner, { issued.epoch, recipe, Tile::Right });
	auto mismatch = *saved;
	mismatch.generator = equivalent;
	if (scene.restore(mismatch, 7) || scene.world().epoch() != issued.epoch || !scene.world().alive(original) ||
			scene.restored_tick() || scene.capture(7) != saved) {
		return false;
	}
	// Refusal leaves the exact request usable. Successful replacement retires it.
	batch.repeat = regenerate(scene.world(), owner, issued);
	if (!scene.restore(*saved, 7) || scene.restored_tick() != 7 || scene.world().epoch() == issued.epoch ||
			scene.world().alive(original) || !scene.world().alive(scene.world().find(10)) ||
			scene.capture(7) != saved || regenerate(scene.world(), owner, issued)) {
		return false;
	}
	const GridRequest fresh{ scene.world().epoch(), recipe, Tile::Left };
	batch.recovered = regenerate(scene.world(), owner, fresh);
	batch.recovered_right = regenerate(scene.world(), owner, { fresh.epoch, recipe, Tile::Right });
	if (!verified(batch)) {
		return false;
	}
	stopping_request = fresh;
	graph.stop();
	return shutdowns == 1 && refused_stopping && graph.state() == Lifecycle::State::Stopped &&
			!regenerate(scene.world(), owner, fresh);
}

} // namespace egp::native_world_test::terrain_regeneration_cases

inline bool run_terrain_regeneration_cases() {
	namespace cases = egp::native_world_test::terrain_regeneration_cases;
	cases::Batch batch{};
	return cases::exercise(batch) && cases::verified(batch);
}
