#pragma once

#include "behavior_sequence_state.h"
#include "runtime_restore.h"
#include "standalone_sequence.h"

#include <memory>
#include <optional>
#include <vector>

namespace egp {

// One saved running invocation per authored player. IDs are resolved only
// in the restored World. Never carry a launch handle across the restore.
struct SequenceContinuation {
	StableId actor;
	documents::Key key;
	BehaviorSequenceState state;
	std::optional<StableId> target{};
};

// Coordinator only, between runtime calls. The runtime owns dispatch and
// lifetime. Copies of this observer cannot keep a batch or its providers alive.
class RestoredSequence {
public:
	// Invalid required data closes a fresh runtime. Duplicate or late requests
	// are refused without disturbing an existing session.
	[[nodiscard]] static std::optional<RestoredSequence> attach(RestoredRuntime &runtime,
			const documents::CookedScene &product, const std::vector<SequenceContinuation> &rows);

	// The returned observation owns its trace, including all task names.
	[[nodiscard]] std::optional<SequenceObservation> sequence(StableId id) const;

private:
	struct Owners;
	struct Batch;
	explicit RestoredSequence(const std::shared_ptr<Owners> &owners) : view(owners) {}
	std::weak_ptr<const Owners> view;
};

} // namespace egp
