#pragma once

#include "inspector.h"
#include "prefab_edits.h"

#include <variant>

namespace egp::documents {

enum class PrefabFieldAction { ApplyDefinition, RevertInstance };

enum class PrefabSelectionError { WrongOwner, StaleRevision, Unavailable, BindingMismatch, NotPrefab };
using PrefabSelectionResult = std::variant<PrefabSelectionError, std::shared_ptr<const InspectorView>>;

struct PrefabFieldPreview {
	std::shared_ptr<const InspectorView> selection;
	std::variant<std::shared_ptr<const DefinitionPreview>, std::shared_ptr<const PrefabPreview>> detail;
	std::size_t affected_instances; // Includes occurrences masked by explicit overrides.
	std::size_t effective_changes;
};

// Single editor thread. History outlives this adapter. A selection is an
// immutable Inspector result and expires on reselection or history navigation.
class PrefabInspector {
	History &history;
	Inspector inspector;
	PrefabEdits edits;
	std::uint64_t revision = 0;
	std::shared_ptr<const InspectorView> selected;
	std::shared_ptr<const PrefabFieldPreview> pending;

	void discard();

public:
	explicit PrefabInspector(History &owner) : history(owner), inspector(owner), edits(owner) {}

	// For a row retained from a live History, pass its original owner and revision.
	// Unavailable means the loaded Draft cannot resolve the authored reference.
	[[nodiscard]] PrefabSelectionResult select_row(const History &owner, std::uint64_t expected, const HierarchyRow &row);
	// IDs alone are local to this panel's current History.
	[[nodiscard]] std::shared_ptr<const InspectorView> select(std::uint64_t expected, StableId id);
	void clear();
	[[nodiscard]] std::shared_ptr<const PrefabFieldPreview> preview(
			const std::shared_ptr<const InspectorView> &selection, PrefabFieldAction action);
	[[nodiscard]] bool commit(const std::shared_ptr<const PrefabFieldPreview> &request);
	[[nodiscard]] bool cancel(const std::shared_ptr<const PrefabFieldPreview> &request);
};

} // namespace egp::documents
