#pragma once

#include <array>
#include <cstdint>

namespace egp::terrain {

struct GeneratorIdentity {
	enum class Backend : std::uint8_t { Unknown, FastNoise2, FastNoiseLite };
	enum class Algorithm : std::uint8_t { Unknown, Simplex2D };
	enum class MathPolicy : std::uint8_t { Unknown, RelaxedSIMD };
	enum class Precision : std::uint8_t { Unknown, Binary32 };
	enum class Layout : std::uint8_t { Unknown, XFastestXZ };

	// Full lowercase Git revision plus terminator, owned by the record.
	using Revision = std::array<char, 41>;

	std::uint32_t schema_version{};
	std::uint32_t algorithm_revision{};
	Backend backend{};
	Algorithm algorithm{};
	std::array<std::uint16_t, 3> backend_version{};
	Revision fastnoise2_revision{};
	Revision fastsimd_revision{};
	MathPolicy math_policy{};
	Precision precision{};
	std::int32_t seed{};
	std::int32_t seed_offset{};
	std::uint32_t scale_bits{};
	std::uint32_t output_min_bits{};
	std::uint32_t output_span_bits{};
	std::uint32_t step_x_bits{};
	std::uint32_t step_z_bits{};
	Layout layout{};
	std::uint32_t width{};
	std::uint32_t height{};
	std::uint32_t row_stride{};
	std::uint32_t tile_stride_x{};

	constexpr bool operator==(const GeneratorIdentity &) const = default;
};

// Explicit new-world recipe only. Recovery compares the complete saved value
// against the selected provider. A default record is unsupported.
[[nodiscard]] constexpr GeneratorIdentity current_identity() {
	using Id = GeneratorIdentity;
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
		.scale_bits = 0x42c80000u, // 100
		.output_min_bits = 0xbf800000u, // -1
		.output_span_bits = 0x40000000u, // 2
		.step_x_bits = 0x3f800000u, // 1
		.step_z_bits = 0x3f800000u, // 1
		.layout = Id::Layout::XFastestXZ,
		.width = 32,
		.height = 32,
		.row_stride = 32,
		.tile_stride_x = 31, // Adjacent tiles share one column, starting at (0, 0).
	};
}

static_assert(GeneratorIdentity{} != current_identity());

} // namespace egp::terrain
