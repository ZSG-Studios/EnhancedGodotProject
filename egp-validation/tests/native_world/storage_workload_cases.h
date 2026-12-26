#pragma once

#include "storage_workloads.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <iostream>

namespace egp::native_world_test::storage_workload_cases {

inline bool check_replay(const storage::Comparison &trials, const char *replay) {
	using storage::Layout;
	constexpr std::size_t rows = 4096;
	constexpr std::size_t row_bytes = 32;
	constexpr std::array<std::size_t, 3> sizes{ 16, 32, 64 };
	constexpr std::array<std::size_t, 4> operations{ 4096, 4096, 2048, 1536 };
	constexpr std::array<std::size_t, 4> tagged{ 0, 0, 0, 512 };
	// Reference checksums from logical ID/position/tag records edited independently
	// of the chunk and sparse implementations, in spawn, motion, stream, build order.
	constexpr std::array<std::uint64_t, 4> checksums{
		0x377126bc13c96ff9ULL, 0xd0ed895166ebbcfbULL, 0x8cb74f9da7710106ULL, 0xdd57380928671a26ULL,
	};
	constexpr std::array<const char *, 4> stages{ "spawn", "motion", "stream", "build" };

	for (std::size_t i = 0; i < trials.size(); ++i) {
		const auto &trial = trials[i];
		const std::size_t chunk_kib = sizes[i / 2];
		const Layout layout = i % 2 == 0 ? Layout::Archetype : Layout::Sparse;
		if (trial.chunk_kib != chunk_kib || trial.layout != layout) {
			std::cerr << "native_world storage workload: " << replay << " wrong trial at index " << i << '\n';
			return false;
		}

		const std::size_t chunk_bytes = chunk_kib * 1024;
		const std::size_t base_chunks = rows * row_bytes / chunk_bytes;
		// The build step places 1024 tags before removing half. Archetype pages
		// retain that high-water allocation. Sparse tags use the same plain pages.
		constexpr std::size_t placed_bytes = 1024 * row_bytes;
		const std::size_t retained_chunks = (placed_bytes + chunk_bytes - 1) / chunk_bytes;
		for (std::size_t stage = 0; stage < trial.stages.size(); ++stage) {
			const auto &sample = trial.stages[stage];
			const std::size_t chunks = base_chunks +
					((stage == 3 && layout == Layout::Archetype) ? retained_chunks : 0);
			if (sample.rows != rows || sample.operations != operations[stage] || sample.tagged != tagged[stage] ||
					sample.checksum != checksums[stage] || sample.nanoseconds != 0 ||
					sample.chunks != chunks || sample.unused_chunk_bytes != chunks * chunk_bytes - rows * row_bytes) {
				std::cerr << "native_world storage workload: " << replay << " trial " << i << " ("
						  << chunk_kib << " KiB) " << stages[stage] << " differs from the check-mode oracle\n";
				return false;
			}
		}
	}
	return true;
}

} // namespace egp::native_world_test::storage_workload_cases

inline bool run_storage_workload_cases() {
	using egp::native_world_test::storage::Mode;
	using egp::native_world_test::storage::run_storage_workloads;
	using egp::native_world_test::storage_workload_cases::check_replay;

	const auto first = run_storage_workloads(Mode::Check);
	if (!first) {
		std::cerr << "native_world storage workload: first check-mode replay rejected\n";
		return false;
	}
	if (!check_replay(*first, "first replay")) {
		return false;
	}

	// Re-run with fresh World and layout state. Checking every field against
	// the same oracle requires both logical and allocation results to repeat.
	const auto repeated = run_storage_workloads(Mode::Check);
	if (!repeated) {
		std::cerr << "native_world storage workload: repeated check-mode replay rejected\n";
		return false;
	}
	return check_replay(*repeated, "repeated replay");
}
