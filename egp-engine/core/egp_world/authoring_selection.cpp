#include "authoring_selection.h"

#include <algorithm>

namespace egp::documents {

void AuthoringSelection::clear() {
	selected.reset();
}

AuthoringSelectionResult AuthoringSelection::select_loaded(const AuthoringPublisher &publisher,
		LevelTransition &levels, AuthoringPublisher::Ticket ticket, const AuthoringReference &reference,
		const std::shared_ptr<const InspectorView> &expected_prior,
		const ReferenceAvailabilityView *absence) {
	const auto publication = publisher.resolve(host, levels, ticket);
	if (!publication) {
		return ReferenceDecision::Unavailable;
	}
	if (selected != expected_prior) {
		return PrefabSelectionError::BindingMismatch;
	}
	const auto view = observe_authoring_availability(*publication, reference, absence);
	if (!view) {
		return ReferenceDecision::Unavailable;
	}
	const auto decision = resolve_authoring_reference(host, reference, *view);
	if (decision != ReferenceDecision::Resolved) {
		return decision;
	}

	// Resolve the current pin after a rename.
	if (reference.key.path.empty()) {
		return PrefabSelectionError::NotPrefab;
	}
	const auto tree = Inspector(host).hierarchy();
	if (!tree || !tree->conflicts.empty() || tree->revision != view->revision) {
		return PrefabSelectionError::Unavailable;
	}
	const auto row = std::find_if(tree->rows.begin(), tree->rows.end(), [&](const HierarchyRow &candidate) {
		return candidate.id == reference.id && !(candidate.key < reference.key) && !(reference.key < candidate.key);
	});
	if (row == tree->rows.end() || row->membership.cell != reference.cell ||
			row->membership.owner != reference.key.scene) {
		return PrefabSelectionError::BindingMismatch;
	}

	// select_row clears its own state on refusal. Keep only an accepted immutable view.
	const auto result = PrefabInspector(host).select_row(host, view->revision, *row);
	if (const auto *error = std::get_if<PrefabSelectionError>(&result)) {
		return *error;
	}
	selected = std::get<std::shared_ptr<const InspectorView>>(result);
	return ReferenceDecision::Resolved;
}

} // namespace egp::documents
