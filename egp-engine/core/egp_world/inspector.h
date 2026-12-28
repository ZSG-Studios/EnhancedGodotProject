#pragma once

#include "document_history.h"

#include <memory>

namespace egp::documents {

struct HierarchyRow {
	StableId id;
	StableId parent;
	std::size_t depth;
	Key key;
	Pin pin;
	std::string label;
	Member membership;
	Vec3 inherited;
};

struct Hierarchy {
	std::uint64_t revision;
	std::vector<HierarchyRow> rows;
	std::vector<Conflict> conflicts;
};

// Each selection owns a distinct identity. A delayed edit cannot target another
// Inspector or a later selection of the same row at the same history revision.
class InspectorToken {
	friend class Inspector;
	std::shared_ptr<const Key> selection;
	std::uint64_t revision;

	InspectorToken(const std::shared_ptr<const Key> &key, std::uint64_t version) :
			selection(key), revision(version) {}
};

struct InspectorView {
	HierarchyRow row;
	InspectorToken token;
	Target target;
	Vec3 inherited;
	std::optional<Vec3> explicit_value;
	Vec3 effective;
};

// Editor-only. History outlives this model. No cached row borrows draft storage.
class Inspector {
	History &history;
	std::shared_ptr<const Key> selection;
	StableId selected_id = 0;
	std::uint64_t cached_revision = 0;
	std::shared_ptr<const Hierarchy> tree;
	std::map<StableId, std::size_t> indices;

	void refresh();
	bool edit(const InspectorToken &token, std::optional<Vec3> value);

public:
	explicit Inspector(History &owner) : history(owner) {}
	Inspector(const Inspector &) = delete;
	Inspector &operator=(const Inspector &) = delete;

	std::optional<Hierarchy> hierarchy();
	// Choose an index from this Inspector's immutable conflict list. A new
	// History revision invalidates the view even when undo restores the rows.
	[[nodiscard]] std::shared_ptr<const Hierarchy> conflict_view();
	bool discard_conflict(const std::shared_ptr<const Hierarchy> &view, std::size_t index);

	bool select(std::uint64_t expected_revision, StableId id);
	void clear();
	std::optional<InspectorView> inspect();

	bool set_local(const InspectorToken &token, Vec3 value);
	bool clear_local(const InspectorToken &token);
	bool undo(std::uint64_t expected_revision);
	bool redo(std::uint64_t expected_revision);
};

} // namespace egp::documents
