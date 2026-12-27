#pragma once

#include "restored_sequence.h"

#include <optional>
#include <vector>

namespace egp {

// One trusted in-memory fork. Keep the value alive while borrowing its fields.
// The receiving coordinator supplies its own workers and compatible systems.
class SequenceCapture {
public:
	const documents::CookedScene &product() const { return scene; }
	const WorldCheckpoint &checkpoint() const { return snapshot; }
	const std::vector<SequenceContinuation> &rows() const { return continuations; }
	const std::vector<TypeDescriptor> &schema() const { return types; }
	const std::optional<TagPolicy> &policy() const { return tags; }
	FixedStep::Count duration() const { return step; }
	FixedStep::Count max_ticks_per_batch() const { return limit; }

private:
	friend class Standalone;
	explicit SequenceCapture(const documents::CookedScene &product) : scene(product) {}

	documents::CookedScene scene;
	WorldCheckpoint snapshot;
	std::vector<SequenceContinuation> continuations;
	std::vector<TypeDescriptor> types;
	std::optional<TagPolicy> tags;
	FixedStep::Count step = 0;
	FixedStep::Count limit = 0;
};

} // namespace egp
