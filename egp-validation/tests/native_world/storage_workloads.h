#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>

namespace egp::native_world_test::storage {

enum class Mode { Check, Measure };
enum class Layout { Archetype, Sparse };

struct Sample {
	std::size_t operations{};
	std::size_t rows{};
	std::size_t tagged{};
	std::size_t chunks{};
	std::size_t unused_chunk_bytes{};
	std::uint64_t checksum{};
	std::int64_t nanoseconds{};
};

struct Trial {
	std::size_t chunk_kib{};
	Layout layout{};
	std::array<Sample, 4> stages{}; // Spawn, motion, stream, build.
};

using Comparison = std::array<Trial, 6>;

// Fixed replay only. An invalid mode or any disagreement rejects the comparison.
[[nodiscard]] std::optional<Comparison> run_storage_workloads(Mode mode = Mode::Check);

} // namespace egp::native_world_test::storage
