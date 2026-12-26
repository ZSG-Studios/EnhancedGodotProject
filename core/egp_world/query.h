#pragma once

#include "world.h"

namespace egp {

struct QueryFilter {
	std::optional<StableId> parent; // Unset matches all, zero selects roots.
	StableId first_id = 0;
	StableId last_id = UINT64_MAX;
};

// Borrows an immutable World snapshot. Keep the query and its rows within
// the snapshot's lifetime (within the callback for a scheduler phase).
class SnapshotQuery {
public:
	explicit SnapshotQuery(const Snapshot &snapshot, QueryFilter filter = {});
	SnapshotQuery(const Snapshot &&, QueryFilter = {}) = delete;

	// Object identity only, not a persistent revision or World epoch.
	const Snapshot &source() const { return records; }
	std::size_t size() const { return matches.size(); }
	const Record &operator[](std::size_t index) const { return records[matches[index]]; }

private:
	const Snapshot &records;
	std::vector<std::size_t> matches;
};

} // namespace egp
