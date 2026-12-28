#pragma once

#include "authoring_publication.h"
#include "prefab_inspector.h"

namespace egp::documents {

// ReferenceDecision::Resolved means the panel accepted a fresh row.
// PrefabSelectionError describes a presentation refusal.
using AuthoringSelectionResult = std::variant<ReferenceDecision, PrefabSelectionError>;

// One editor owner thread. History outlives the presentation. The last
// accepted view remains displayable but never proves current residency.
class AuthoringSelection {
	History &host;
	std::shared_ptr<const InspectorView> selected;

public:
	explicit AuthoringSelection(History &owner) : host(owner) {}

	[[nodiscard]] std::shared_ptr<const InspectorView> current() const { return selected; }
	void clear();

	// Supply the view current when the selection request was issued, or null
	// for an empty panel. Resolve against this panel's History at the barrier.
	// An unissued or expired publication returns ReferenceDecision::Unavailable.
	[[nodiscard]] AuthoringSelectionResult select_loaded(const AuthoringPublisher &publisher,
			LevelTransition &levels, AuthoringPublisher::Ticket ticket, const AuthoringReference &reference,
			const std::shared_ptr<const InspectorView> &expected_prior,
			const ReferenceAvailabilityView *absence = nullptr);
};

} // namespace egp::documents
