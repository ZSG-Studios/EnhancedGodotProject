#pragma once

#include "hierarchy.h"
#include "viewport_selection.h"

namespace egp::documents {

enum class ViewportAction {
	Selected, Cleared, Unchanged, StaleEpoch, StaleDraft, StaleHistory, InvalidPick, Unmapped
};

// Editor-thread adapter. Use the hierarchy belonging to this history.
// All three owners outlive the adapter. The hierarchy owns the sole Inspector.
class ViewportController {
	const World &world;
	const History &history;
	HierarchyController &hierarchy;

public:
	ViewportController(const World &editor_world, const History &owner, HierarchyController &tree) :
			world(editor_world), history(owner), hierarchy(tree) {}

	// Capture bounds.revision (History) and draft_revision (Draft) with the
	// displayed frame. An unchanged hit preserves the existing gesture token.
	ViewportAction click(const PresentationFrame &frame, const ViewportBounds &bounds,
			std::uint64_t draft_revision, ViewportRay ray, std::size_t hit_index = 0);
};

} // namespace egp::documents
