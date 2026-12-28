#pragma once

#include "authoring_reference.h"
#include "level_transition.h"

namespace egp::documents {

// The coordinator associates the exact source History revision with the
// successful publication ticket. Both owners outlive this borrowed receipt.
struct AuthoringPublication {
	const History &host;
	std::uint64_t revision;
	LevelTransition &levels;
	LevelTransition::Ticket ticket;
};

// Observe and consume at one structural barrier. An empty result refuses
// selection. Only the coordinator may attest an exact unload or deletion.
// Never retain a view across residency changes, even at the same revision.
[[nodiscard]] std::optional<ReferenceAvailabilityView> observe_authoring_availability(
		const AuthoringPublication &publication, const AuthoringReference &reference,
		const ReferenceAvailabilityView *absence = nullptr);

} // namespace egp::documents
