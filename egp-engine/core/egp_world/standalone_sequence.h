#pragma once

#include "behavior_sequence.h"
#include "standalone.h"

#include <cstddef>
#include <optional>
#include <string>
#include <vector>

namespace egp {

// Supply exactly one row per behavior player. Resolve targets once at launch.
struct SequenceLimit {
	StableId actor;
	std::size_t budget;
	std::optional<StableId> target{};
};

struct SequenceObservationEvent {
	FixedStep::Count tick;
	SequenceEvent event;
	std::string task;
	std::size_t depth;

	bool operator==(const SequenceObservationEvent &) const = default;
};

// Owned history of the original invocation. The actor handle can be retired.
struct SequenceObservation {
	Handle actor;
	SequenceStatus status;
	FixedStep::Count last_tick;
	std::vector<SequenceObservationEvent> trace;
};

} // namespace egp
