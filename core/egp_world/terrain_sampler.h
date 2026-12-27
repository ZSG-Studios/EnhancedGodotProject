#pragma once

#include <FastNoise/FastNoise.h>

#include <array>
#include <bit>
#include <cstdint>
#include <optional>
#include <type_traits>
#include <utility>

namespace egp::terrain {

using Generator = FastNoise::SmartNode<const FastNoise::Simplex>;

// Even a nonconst copy of the handle must expose a read-only node.
static_assert(std::is_same_v<decltype(std::declval<Generator &>().get()), const FastNoise::Simplex *>);

enum class Tile { Left, Right };

struct Grid {
	int origin_x;
	std::array<float, 32 * 32> heights;
	float minimum, maximum;
};

[[nodiscard]] inline Generator make_generator() {
	auto node = FastNoise::New<FastNoise::Simplex>();
	if (!node || !node.unique()) {
		return {};
	}
	node->SetScale(100.0f);
	return node;
}

[[nodiscard]] inline std::optional<Grid> sample_tile(const Generator &generator, Tile tile) {
	if (!generator || (tile != Tile::Left && tile != Tile::Right)) {
		return std::nullopt;
	}

	constexpr int side = 32;
	Grid grid{};
	grid.origin_x = tile == Tile::Left ? 0 : side - 1;
	// An unwritten sample must fail even when the provider reports valid extrema.
	grid.heights.fill(std::bit_cast<float>(std::uint32_t{ 0x7fc00000u }));
	const auto range = generator->GenUniformGrid2D(grid.heights.data(),
			static_cast<float>(grid.origin_x), 0.0f, side, side, 1.0f, 1.0f, 1337);

	const auto finite_sample = [](float value) {
		return (std::bit_cast<std::uint32_t>(value) & 0x7f800000u) != 0x7f800000u;
	};
	if (!finite_sample(range.min) || !finite_sample(range.max) || !(range.min < range.max)) {
		return std::nullopt;
	}

	grid.minimum = grid.maximum = grid.heights.front();
	for (float height : grid.heights) {
		if (!finite_sample(height)) {
			return std::nullopt;
		}
		if (height < grid.minimum) {
			grid.minimum = height;
		}
		if (height > grid.maximum) {
			grid.maximum = height;
		}
	}
	if (grid.minimum != range.min || grid.maximum != range.max) {
		return std::nullopt;
	}
	return grid;
}

} // namespace egp::terrain
