#include "viewport_controller.h"

#include <algorithm>

namespace egp::documents {

ViewportAction ViewportController::click(const PresentationFrame &frame, const ViewportBounds &bounds,
		std::uint64_t draft_revision, ViewportRay ray, std::size_t hit_index) {
	const auto stale = [&]() -> std::optional<ViewportAction> {
		if (!frame.epoch || frame.epoch != world.epoch() || bounds.epoch != frame.epoch) {
			return ViewportAction::StaleEpoch;
		}
		if (draft_revision != history.current().revision()) {
			return ViewportAction::StaleDraft;
		}
		if (bounds.revision != history.revision()) {
			return ViewportAction::StaleHistory;
		}
		return {};
	};
	if (const auto reason = stale()) {
		return *reason;
	}

	const auto pick = pick_viewport(frame, bounds, world.epoch(), ray);
	if (pick.status == PickStatus::StaleEpoch) {
		return ViewportAction::StaleEpoch;
	}
	const bool miss = pick.status == PickStatus::Miss;
	if (miss ? hit_index != 0 : (pick.status != PickStatus::Hit || hit_index >= pick.hits.size())) {
		return ViewportAction::InvalidPick;
	}

	const auto tree = hierarchy.hierarchy();
	if (!tree) {
		return ViewportAction::Unmapped;
	}
	if (tree->revision != pick.revision) {
		return ViewportAction::StaleHistory;
	}
	StableId id = 0;
	if (!miss) {
		id = pick.hits[hit_index].id;
		// Resolve the full placement path. A prefab's object number alone
		// cannot distinguish two occurrences of the same definition.
		const auto row = std::find_if(tree->rows.begin(), tree->rows.end(),
				[id](const HierarchyRow &candidate) { return candidate.id == id; });
		if (row == tree->rows.end() || history.current().id(row->key) != id || !world.alive(world.find(id))) {
			return ViewportAction::Unmapped;
		}
	}

	const auto selected = hierarchy.selection();
	// clear() is unconditional, so guard it as well as the revisioned select().
	if (const auto reason = stale()) {
		return *reason;
	}
	if (miss) {
		if (!selected) {
			return ViewportAction::Unchanged;
		}
		hierarchy.clear();
		return ViewportAction::Cleared;
	}
	if (selected && selected->root.row.id == id) {
		return ViewportAction::Unchanged;
	}
	if (!hierarchy.select(pick.revision, id)) {
		return stale().value_or(ViewportAction::Unmapped);
	}
	return ViewportAction::Selected;
}

} // namespace egp::documents
