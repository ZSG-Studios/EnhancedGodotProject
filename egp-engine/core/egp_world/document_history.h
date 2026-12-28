#pragma once

#include "documents.h"

#include <list>
#include <memory>
#include <variant>

namespace egp::documents {

struct SceneCandidate;
struct SceneStager;

struct Property {
	Target target;
	std::optional<Vec3> before;
	std::optional<Vec3> after;
};

struct Rename {
	Pin pin;
	Object object;
	std::string label;
};

struct MoveRoot {
	Key root;
	Cell expected;
	Cell destination;
};

// Definition-local operation. All instances keep their existing placement paths.
struct Reparent {
	Pin pin;
	Object object;
	std::optional<Object> before;
	std::optional<Object> after;
	Preserve mode;
};

using Operation = std::variant<Property, Rename, MoveRoot, Reparent, DefinitionLocal>;

// Editor-only history. Each entry owns a complete accepted authoring state.
// Use History::revision() for every expected argument. It advances once per
// successful commit, undo or redo. Draft::revision() belongs to the selected
// draft only and may reset on reconstruction or rewind on undo. Reacquire
// current() after each transition, as a new branch discards redo entries.
class History {
	friend struct SceneStager;
	friend struct DocumentMigrationAccess;
	friend class CookSelection;
	bool commit_fields(std::uint64_t expected, StableId id, const AuthoredFields &group);
	// Candidates can outlive a discarded branch or even the originating History.
	const std::shared_ptr<const int> identity = std::make_shared<const int>(0);
	const std::size_t field_limit;
	StableId reserved = 0;
	bool append(Draft next);
	std::list<Draft> states;
	std::list<Draft>::iterator cursor;
	std::size_t depth = 0;
	std::uint64_t version = 1;

public:
	explicit History(Draft initial, std::size_t field_budget = Draft::field_budget);
	std::size_t retained_field_limit() const { return field_limit; }
	History(const History &) = delete;
	History &operator=(const History &) = delete;

	// Capture the selected draft and all ID reservations, including undone edits.
	[[nodiscard]] std::optional<Checkpoint> save_authoring() const;
	// Trusted authoring checkpoints only. Reopen with a fresh owner and empty history.
	[[nodiscard]] static std::unique_ptr<History> reopen_authoring(const Checkpoint &saved,
			std::size_t field_budget = Draft::field_budget);

	const Draft &current() const { return *cursor; }
	std::uint64_t revision() const { return version; }
	std::size_t undo_count() const { return depth; }
	std::size_t redo_count() const { return states.size() - depth - 1; }

	bool commit(std::uint64_t expected, const std::vector<Operation> &batch);
	// Remove only the named unresolved override. Other conflicts remain editable.
	bool discard_conflict(std::uint64_t expected, const Conflict &conflict, Vec3 before);
	bool commit_scene(std::uint64_t expected, const SceneCandidate &candidate);
	// Install the exact staged bindings, including gaps and retained reservations.
	bool commit_bound_scene(std::uint64_t expected, const SceneCandidate &candidate);
	bool undo(std::uint64_t expected);
	bool redo(std::uint64_t expected);
};

} // namespace egp::documents
