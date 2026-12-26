#include "change_set.h"

#include "query.h"

#include <stdexcept>
#include <unordered_map>

namespace egp {
namespace {

// Resolve each translation once, parent first, even for deep hierarchies
// whose stable IDs put descendants before their ancestors.
std::vector<Vec3> world_positions(const SnapshotQuery &rows) {
	std::unordered_map<StableId, std::size_t> indices;
	indices.reserve(rows.size());
	for (std::size_t i = 0; i < rows.size(); ++i) {
		if (!rows[i].id || !indices.emplace(rows[i].id, i).second) {
			throw std::invalid_argument("Invalid World snapshot ID");
		}
	}

	std::vector<Vec3> positions(rows.size());
	std::vector<bool> resolved(rows.size());
	std::vector<std::size_t> path;
	for (std::size_t i = 0; i < rows.size(); ++i) {
		std::size_t node = i;
		while (!resolved[node]) {
			const Record &row = rows[node];
			if (!row.parent) {
				positions[node] = row.local;
				resolved[node] = true;
				break;
			}
			const auto parent = indices.find(row.parent);
			if (parent == indices.end() || path.size() == rows.size()) {
				throw std::invalid_argument("Incomplete or cyclic World snapshot");
			}
			path.push_back(node);
			node = parent->second;
		}
		Vec3 origin = positions[node];
		while (!path.empty()) {
			node = path.back();
			path.pop_back();
			const Vec3 local = rows[node].local;
			origin = { origin.x + local.x, origin.y + local.y, origin.z + local.z };
			positions[node] = origin;
			resolved[node] = true;
		}
	}
	return positions;
}

} // namespace

ChangeSet diff_snapshots(const Snapshot &before, std::uint64_t before_epoch,
		const Snapshot &after, std::uint64_t after_epoch) {
	const SnapshotQuery previous(before);
	const SnapshotQuery current(after);
	const auto old_positions = world_positions(previous);
	const auto new_positions = world_positions(current);
	ChangeSet result{ before_epoch, after_epoch, {} };

	std::size_t i = 0;
	std::size_t j = 0;
	while (i < previous.size() || j < current.size()) {
		if (j == current.size() || (i < previous.size() && previous[i].id < current[j].id)) {
			result.changes.push_back({ previous[i].id, PresentationPose{ previous[i], old_positions[i] }, std::nullopt });
			++i;
		} else if (i == previous.size() || current[j].id < previous[i].id) {
			result.changes.push_back({ current[j].id, std::nullopt, PresentationPose{ current[j], new_positions[j] } });
			++j;
		} else {
			if (result.reset() || previous[i] != current[j] || old_positions[i] != new_positions[j]) {
				result.changes.push_back({ current[j].id, PresentationPose{ previous[i], old_positions[i] },
						PresentationPose{ current[j], new_positions[j] } });
			}
			++i;
			++j;
		}
	}
	return result;
}

} // namespace egp
