#pragma once

#include "terrain_service.h"
#include "world.h"

#include <cstdint>
#include <optional>

namespace egp::terrain {

// Keep the issuing epoch and recipe by value across a possible World replacement.
struct GridRequest {
	std::uint64_t epoch{};
	GeneratorIdentity expected{};
	Tile tile{};
};

// Borrow the current World and its selected service together at a coordinator
// barrier. After restore, reacquire the World and issue a fresh request.
[[nodiscard]] inline std::optional<Grid> regenerate(
		const World &active, const TerrainService &owner, const GridRequest &request) {
	const auto &bound = active.generator();
	if (!request.epoch || active.epoch() != request.epoch || !bound ||
			*bound != request.expected || *bound != current_identity() ||
			(request.tile != Tile::Left && request.tile != Tile::Right)) {
		return std::nullopt;
	}
	return owner.sample(request.tile);
}

} // namespace egp::terrain
