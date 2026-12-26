#pragma once

#include "hierarchy.h"

namespace egp::documents {

// Sharing a unique immutable basis distinguishes successive gestures, even
// when cancellation leaves the history revision and selection unchanged.
class DragId {
	friend class Manipulation;
	std::shared_ptr<const Preserve> basis;

	explicit DragId(Preserve mode) : basis(std::make_shared<const Preserve>(mode)) {}
};

struct TranslationPreview {
	StableId root;
	Vec3 local;
	Vec3 world;
	std::vector<StableId> selected;
};

// Editor-only. The owning History outlives this selection and gesture model.
class Manipulation {
	struct Descendant {
		std::size_t depth;
		Vec3 local;
	};

	struct Gesture {
		DragId id;
		std::uint64_t revision;
		Target target;
		std::optional<Vec3> before;
		Vec3 initial;
		Vec3 parent;
		TranslationPreview preview;
		std::vector<Descendant> descendants;
	};

	History &history;
	HierarchyController controller;
	std::optional<Gesture> gesture;

	bool current(const DragId &id) const;

public:
	explicit Manipulation(History &owner) : history(owner), controller(owner) {}

	std::optional<Hierarchy> hierarchy() { return controller.hierarchy(); }
	std::optional<HierarchySelection> selection() { return controller.selection(); }
	bool select(std::uint64_t revision, StableId id, SelectionScope scope = SelectionScope::Node);
	void clear();

	std::optional<DragId> begin(std::uint64_t revision, Preserve basis);
	bool update(const DragId &id, Vec3 absolute_position);
	std::optional<TranslationPreview> preview(const DragId &id) const;
	bool cancel(const DragId &id);
	bool commit(const DragId &id);
};

} // namespace egp::documents
