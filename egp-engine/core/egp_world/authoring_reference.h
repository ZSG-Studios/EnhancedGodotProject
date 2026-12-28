#pragma once

#include "document_history.h"

namespace egp::documents {

// Stable authoring data only. Key includes the level instance and placement path.
// The cell is a routing precondition. A move requires explicit reconciliation.
struct AuthoringReference {
	Doc level;
	Key key;
	StableId id;
	Cell cell;
};

enum class ReferenceAvailability { Unknown, Loaded, Unloaded, Deleted };

// Borrow the current host for one decision. The caller supplies a fresh,
// exact-target observation at the editor barrier, including explicit deletions.
struct ReferenceAvailabilityView {
	const History &host;
	std::uint64_t revision;
	AuthoringReference target;
	ReferenceAvailability state = ReferenceAvailability::Unknown;
};

enum class ReferenceDecision {
	Unavailable,
	Resolved,
	Unloaded,
	Deleted,
	WrongHost,
	StaleRevision,
	WrongLevel,
	WrongCell,
	BindingMismatch,
};

[[nodiscard]] std::optional<AuthoringReference> capture_authoring_reference(const Draft &draft, const Key &key);

// Compare the intended live host with the observation owner. Only Resolved
// permits a fresh selection. No runtime handles or borrowed rows are returned.
[[nodiscard]] ReferenceDecision resolve_authoring_reference(const History &host,
		const AuthoringReference &reference, const ReferenceAvailabilityView &view);

} // namespace egp::documents
