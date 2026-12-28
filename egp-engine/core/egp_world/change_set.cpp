#include "change_set.h"

#include "query.h"

#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
#include <stdexcept>
#endif
#include <unordered_map>
#include <utility>

namespace egp {
namespace {

enum class SnapshotError { None, InvalidId, InvalidHierarchy };

// Resolve each translation once, parent first, even for deep hierarchies
// whose stable IDs put descendants before their ancestors.
SnapshotError world_positions(const SnapshotQuery &rows, std::vector<Vec3> &positions) {
	std::unordered_map<StableId, std::size_t> indices;
	indices.reserve(rows.size());
	for (std::size_t i = 0; i < rows.size(); ++i) {
		if (!rows[i].id || !indices.emplace(rows[i].id, i).second) {
			return SnapshotError::InvalidId;
		}
	}

	positions.resize(rows.size());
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
				return SnapshotError::InvalidHierarchy;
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
	return SnapshotError::None;
}

std::optional<ChangeSet> checked_diff(const Snapshot &before, std::uint64_t before_epoch,
		const Snapshot &after, std::uint64_t after_epoch, SnapshotError &error) {
	const SnapshotQuery previous(before);
	std::vector<Vec3> old_positions;
	error = world_positions(previous, old_positions);
	if (error != SnapshotError::None) {
		return std::nullopt;
	}
	const SnapshotQuery current(after);
	std::vector<Vec3> new_positions;
	error = world_positions(current, new_positions);
	if (error != SnapshotError::None) {
		return std::nullopt;
	}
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

} // namespace

std::optional<ChangeSet> try_diff_snapshots(const Snapshot &before, std::uint64_t before_epoch,
		const Snapshot &after, std::uint64_t after_epoch) {
	SnapshotError error;
	return checked_diff(before, before_epoch, after, after_epoch, error);
}

#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
ChangeSet diff_snapshots(const Snapshot &before, std::uint64_t before_epoch,
		const Snapshot &after, std::uint64_t after_epoch) {
	SnapshotError error;
	auto result = checked_diff(before, before_epoch, after, after_epoch, error);
	if (!result) {
		throw std::invalid_argument(error == SnapshotError::InvalidId ?
				"Invalid World snapshot ID" : "Incomplete or cyclic World snapshot");
	}
	return std::move(*result);
}
#endif

} // namespace egp
