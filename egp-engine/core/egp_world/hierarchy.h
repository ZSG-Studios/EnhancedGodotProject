#pragma once

#include "inspector.h"

namespace egp::documents {

enum class SelectionScope { Node, Subtree };

class HierarchyToken {
	friend class HierarchyController;
	std::shared_ptr<const SelectionScope> scope;
	std::uint64_t revision;

	HierarchyToken(const std::shared_ptr<const SelectionScope> &selection, std::uint64_t version) :
			scope(selection), revision(version) {}
};

struct HierarchySelection {
	InspectorView root;
	std::vector<StableId> ids;
	HierarchyToken token;
};

// Editor-only. History outlives the controller. Inspector owns the selected
// identity and projection. A new scope object invalidates pending drag gestures.
class HierarchyController {
	History &history;
	Inspector inspector;
	std::shared_ptr<const SelectionScope> scope;

	bool current(const HierarchyToken &token) const;
	bool override_local(const HierarchyToken &token, std::optional<Vec3> value);

public:
	explicit HierarchyController(History &owner) : history(owner), inspector(owner) {}

	std::optional<Hierarchy> hierarchy() { return inspector.hierarchy(); }
	[[nodiscard]] std::shared_ptr<const Hierarchy> conflict_view() { return inspector.conflict_view(); }
	[[nodiscard]] bool discard_conflict(const std::shared_ptr<const Hierarchy> &view, std::size_t index) {
		return inspector.discard_conflict(view, index);
	}

	bool select(std::uint64_t revision, StableId id, SelectionScope mode = SelectionScope::Node);
	void clear();
	std::optional<HierarchySelection> selection();

	// Move the root only. Destination zero detaches a scene node.
	bool reparent(const HierarchyToken &token, StableId destination, Preserve mode);
	bool set_local(const HierarchyToken &token, Vec3 value);
	bool clear_local(const HierarchyToken &token);
	bool undo(std::uint64_t revision) { return inspector.undo(revision); }
	bool redo(std::uint64_t revision) { return inspector.redo(revision); }
};

} // namespace egp::documents
