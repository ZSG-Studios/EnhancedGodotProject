#include "query.h"

#include <algorithm>

namespace egp {

SnapshotQuery::SnapshotQuery(const Snapshot &snapshot, QueryFilter filter) : records(snapshot) {
	bool ordered = true;
	for (std::size_t i = 0; i < records.size(); ++i) {
		const Record &row = records[i];
		if (row.id < filter.first_id || row.id > filter.last_id || (filter.parent && row.parent != *filter.parent)) {
			continue;
		}
		if (!matches.empty() && records[matches.back()].id > row.id) {
			ordered = false;
		}
		matches.push_back(i);
	}

	// World::snapshot() already emits stable ID order. Also support a
	// reordered copy without sorting or copying the underlying records.
	if (!ordered) {
		std::sort(matches.begin(), matches.end(), [this](std::size_t a, std::size_t b) {
			return records[a].id < records[b].id;
		});
	}
}

} // namespace egp
