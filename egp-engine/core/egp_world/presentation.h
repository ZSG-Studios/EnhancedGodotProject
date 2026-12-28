#pragma once

#include "change_set.h"
#include "transform.h"

#include <memory>

namespace egp {

// Borrow one complete committed snapshot and its optional local bases.
struct PresentationInput {
	const Snapshot &records;
	const std::vector<LocalBasis> &bases;
	std::uint64_t epoch;
	std::uint64_t tick;
};

struct PresentationFrame {
	std::uint64_t epoch;
	std::uint64_t tick;
	double alpha;
	ChangeSet delta; // Committed World changes, independent of sampling and bases.
	TransformView transforms; // Sampled affine poses, including basis-only changes.
};

// Current membership, with local interpolation only across adjacent ticks in
// one epoch. First frames, restores and gaps snap to the current tick.
// Invalid inputs return null. The immutable result owns all data.
std::shared_ptr<const PresentationFrame> extract_presentation(const PresentationInput &current,
		const PresentationInput *previous = nullptr, double alpha = 1.0);

} // namespace egp
