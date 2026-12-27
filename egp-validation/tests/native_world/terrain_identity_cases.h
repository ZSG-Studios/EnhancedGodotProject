#pragma once

#include "core/egp_world/terrain_identity.h"

#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <optional>

namespace egp::native_world_test::terrain_identity_cases {

using Id = terrain::GeneratorIdentity;

constexpr std::uint32_t bits(float value) {
	return std::bit_cast<std::uint32_t>(value);
}

constexpr Id reference_recipe() {
	return {
		.schema_version = 1,
		.algorithm_revision = 1,
		.backend = Id::Backend::FastNoise2,
		.algorithm = Id::Algorithm::Simplex2D,
		.backend_version = { 1, 1, 1 },
		.fastnoise2_revision = std::to_array("c35d6041ce7efc05bc84e26d762f6a38d2dcc71e"),
		.fastsimd_revision = std::to_array("1059f95cfda54910c252a038eb52466253a740cc"),
		.math_policy = Id::MathPolicy::RelaxedSIMD,
		.precision = Id::Precision::Binary32,
		.seed = 1337,
		.seed_offset = 0,
		.scale_bits = bits(100.f),
		.output_min_bits = bits(-1.f),
		.output_span_bits = bits(2.f),
		.step_x_bits = bits(1.f),
		.step_z_bits = bits(1.f),
		.layout = Id::Layout::XFastestXZ,
		.width = 32,
		.height = 32,
		.row_stride = 32,
		.tile_stride_x = 31,
	};
}

inline bool check_identity() {
	const Id current = terrain::current_identity();
	const Id expected = reference_recipe();
	const std::optional<Id> missing;
	const std::optional<Id> saved = expected;
	if (expected != current || saved != current || missing == current || missing == saved || missing == Id{}) {
		return false;
	}

	// Two identical unsupported records must still differ from the actual provider.
	const auto refused = [&](const Id &candidate) {
		const std::optional<Id> copy = candidate;
		return copy == candidate && copy != current && current != candidate && candidate != expected;
	};
	const auto changed = [&](auto member, auto value) {
		Id candidate = expected;
		candidate.*member = value;
		return refused(candidate);
	};

	Id seed_only{};
	seed_only.seed = 1337;
	Id equivalent_seed = expected;
	equivalent_seed.seed = 1336;
	equivalent_seed.seed_offset = 1;
	if (!refused(Id{}) || !refused(seed_only) ||
			equivalent_seed.seed + equivalent_seed.seed_offset != current.seed + current.seed_offset ||
			!refused(equivalent_seed)) {
		return false;
	}

	for (std::size_t i = 0; i < expected.backend_version.size(); ++i) {
		Id version = expected;
		++version.backend_version[i];
		if (!refused(version)) {
			return false;
		}
	}
	auto noise_revision = expected.fastnoise2_revision;
	noise_revision[39] = 'f';
	return changed(&Id::schema_version, 2u) &&
			changed(&Id::algorithm_revision, 2u) &&
			changed(&Id::backend, Id::Backend::FastNoiseLite) &&
			changed(&Id::backend, Id::Backend::Unknown) &&
			changed(&Id::algorithm, Id::Algorithm::Unknown) &&
			changed(&Id::fastnoise2_revision, noise_revision) &&
			changed(&Id::fastsimd_revision, std::to_array("f7e9ce6fca475731c0a3c115ec29dcfd36886b2a")) &&
			changed(&Id::math_policy, Id::MathPolicy::Unknown) &&
			changed(&Id::precision, Id::Precision::Unknown) &&
			changed(&Id::seed, 1338) &&
			changed(&Id::seed_offset, 1) &&
			changed(&Id::seed_offset, 1337) &&
			changed(&Id::scale_bits, bits(50.f)) &&
			changed(&Id::output_min_bits, bits(0.f)) &&
			changed(&Id::output_span_bits, bits(1.f)) &&
			changed(&Id::step_x_bits, bits(2.f)) &&
			changed(&Id::step_z_bits, bits(2.f)) &&
			changed(&Id::layout, Id::Layout::Unknown) &&
			changed(&Id::width, 31u) &&
			changed(&Id::height, 31u) &&
			changed(&Id::row_stride, 33u) &&
			changed(&Id::tile_stride_x, 32u) &&
			saved == terrain::current_identity();
}

} // namespace egp::native_world_test::terrain_identity_cases

inline bool run_terrain_identity_cases() {
	return egp::native_world_test::terrain_identity_cases::check_identity();
}
