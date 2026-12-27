#pragma once

#include "lifecycle.h"
#include "terrain_sampler.h"

#include <functional>
#include <optional>
#include <utility>

namespace egp::terrain {

// Declare before the Lifecycle whose callbacks capture this owner.
class TerrainService final {
	Generator generator;
	const Lifecycle *graph = nullptr;
	bool attempted = false;

public:
	TerrainService() = default;
	TerrainService(const TerrainService &) = delete;
	TerrainService &operator=(const TerrainService &) = delete;
	TerrainService(TerrainService &&) = delete;
	TerrainService &operator=(TerrainService &&) = delete;

	[[nodiscard]] Lifecycle::Service registration() {
		return { "egp_terrain", {}, [this]() {
			if (!graph || graph->state() != Lifecycle::State::Starting || generator) {
				return false;
			}
			auto node = make_generator();
			if (!node || !node.unique()) {
				return false;
			}
			generator = std::move(node);
			return true;
		}, [this]() noexcept {
			graph = nullptr;
			generator.reset();
		} };
	}

	// Only for a service declaring egp_terrain as a dependency. Release any
	// retained copy in its shutdown, or locally if its own startup fails.
	[[nodiscard]] std::function<bool()> dependent_initializer(
			std::function<bool(const Generator &)> initialize) const {
		if (!initialize) {
			return {};
		}
		return [this, initialize = std::move(initialize)]() {
			return graph && graph->state() == Lifecycle::State::Starting &&
					generator && initialize(generator);
		};
	}

	// Start the selected graph once. Bind the exact coordinator so an
	// unrelated Running lifecycle cannot expose a partially started node.
	[[nodiscard]] bool start(Lifecycle &lifecycle) {
		if (attempted || lifecycle.state() != Lifecycle::State::Ready) {
			return false;
		}
		attempted = true;
		graph = &lifecycle;
		if (!lifecycle.start()) {
			graph = nullptr;
			return false;
		}
		if (!generator) {
			graph = nullptr;
			lifecycle.stop();
			return false;
		}
		return true;
	}

	[[nodiscard]] std::optional<Grid> sample(Tile tile) const {
		if (!graph || graph->state() != Lifecycle::State::Running) {
			return std::nullopt;
		}
		return sample_tile(generator, tile);
	}
};

} // namespace egp::terrain
