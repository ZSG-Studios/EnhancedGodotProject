#pragma once

#include "world.h"

namespace egp {

struct PresentationPose {
	Record record;
	Vec3 world;
};

struct RecordChange {
	StableId id;
	std::optional<PresentationPose> before; // Absent for an addition.
	std::optional<PresentationPose> after; // Absent for a removal.
};

struct ChangeSet {
	std::uint64_t before_epoch;
	std::uint64_t after_epoch;
	std::vector<RecordChange> changes; // One row per affected ID, ascending.

	// Rebuild from all after values. Even unchanged IDs have fresh bindings.
	bool reset() const { return before_epoch != after_epoch; }
};

// Pair each complete World snapshot with its epoch at the same barrier.
// The result owns its rows and includes inherited changes in world position.
ChangeSet diff_snapshots(const Snapshot &before, std::uint64_t before_epoch,
		const Snapshot &after, std::uint64_t after_epoch);

} // namespace egp
