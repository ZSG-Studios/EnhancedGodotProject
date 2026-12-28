#pragma once

#include "editor_session.h"

#include <utility>

namespace egp::documents {

struct LocalMember {
	StableId id;
	Target target;
	Vec3 inherited;
	std::optional<Vec3> explicit_value;
	Vec3 effective;
};

class MultiEditToken {
	friend class MultiEdit;
	std::shared_ptr<const HierarchySelection> selection;

	explicit MultiEditToken(std::shared_ptr<const HierarchySelection> selected) : selection(std::move(selected)) {}
};

struct MultiEditView {
	MultiEditToken token;
	std::vector<LocalMember> members;
	bool mixed;
	std::optional<Vec3> common;
	bool mixed_overrides;
};

// EditorSession outlives this editor-side gesture. The session retains sole
// ownership of selection, history, manipulation and Play transitions.
class MultiEdit {
	EditorSession &editor;
	std::shared_ptr<const HierarchySelection> pending;
	std::uint64_t revision = 0;
	bool staged = false;
	std::optional<Vec3> value;

	bool stage(const MultiEditToken &token, std::optional<Vec3> next);
	bool current(const MultiEditToken &token) const;

public:
	explicit MultiEdit(EditorSession &owner) : editor(owner) {}
	MultiEdit(const MultiEdit &) = delete;
	MultiEdit &operator=(const MultiEdit &) = delete;

	std::optional<MultiEditView> begin(std::uint64_t expected_revision);
	bool set_local(const MultiEditToken &token, Vec3 local);
	bool clear_local(const MultiEditToken &token);
	bool commit(const MultiEditToken &token);
	bool cancel(const MultiEditToken &token);
};

} // namespace egp::documents
