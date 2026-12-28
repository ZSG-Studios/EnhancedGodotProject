#pragma once

#include "document_history.h"

namespace egp::documents {

struct DuplicateSubtree {};
struct DeleteSubtree {};
struct InsertNode {
	Vec3 local;
	std::string label;
};
using SceneCommand = std::variant<DuplicateSubtree, DeleteSubtree, InsertNode>;

// Immutable proposal with the exact bindings validated during staging.
struct SceneCandidate {
	const std::uint64_t revision;
	const Scene scene;
	const std::map<Key, StableId> ids;
	const std::map<Target, Vec3> overrides;
	const StableId high_water;
	const Snapshot records;
	const StableId selection_before;
	const StableId selection_after;

private:
	friend struct SceneStager;
	friend class History;
	std::weak_ptr<const int> owner;
	SceneCandidate(const std::shared_ptr<const int> &origin, std::uint64_t version, Scene source,
			std::map<Key, StableId> bindings, std::map<Target, Vec3> values, StableId floor,
			Snapshot snapshot, StableId before, StableId after);
};

// The ID reservation includes any retired IDs above the current live range.
// History is borrowed for Inspector projection only. No cursor movement.
[[nodiscard]] std::optional<SceneCandidate> stage_scene(History &history, std::uint64_t expected,
		StableId selected, const SceneCommand &command, StableId reserved_through = 0);

// Replace a direct entry leaf and author its first behavior binding together.
// The new stable ID follows both the History floor and reserved_through.
// Inspect selection_after before commit_bound_scene if a specific ID is required.
[[nodiscard]] std::optional<SceneCandidate> stage_behavior_replacement(History &history, std::uint64_t expected,
		StableId selected, const Key &prior, const Node &replacement, const SceneRoles &roles,
		StableId reserved_through = 0);

} // namespace egp::documents
