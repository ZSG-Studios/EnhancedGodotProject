#pragma once

#include "authoring_publication.h"

#include <cstddef>
#include <optional>
#include <vector>

namespace egp::documents {

struct PersistentBinding {
	AuthoringReference source;
	AuthoringReference destination;
};

struct PersistentSelection {
	PersistentBinding root;
	std::vector<PersistentBinding> members; // All descendants, excluding the root.
	// StableId payloads are required links unless explicitly declared opaque.
	std::vector<TypeId> scalar_types{};
};

// One authored replacement at a structural barrier. Both histories, the donor
// publisher and levels outlive this object. Drive its ticket exclusively here.
// The destination supplies transforms. Selected extra components carry over.
class PersistentTransfer {
public:
	using Ticket = LevelTransition::Ticket;

	PersistentTransfer(const AuthoringPublisher &publisher, const History &source,
			const History &destination, LevelTransition &levels);

	[[nodiscard]] Ticket prepare(Ticket donor, const PersistentSelection &selection, std::vector<Cell> cells);
	[[nodiscard]] bool cancel(Ticket ticket);
	[[nodiscard]] bool publish(Ticket ticket);
	[[nodiscard]] std::optional<AuthoringPublication> resolve(Ticket ticket) const;

private:
	struct Pending {
		Ticket ticket;
		Ticket donor;
		std::size_t events;
		WorldCheckpoint checkpoint;
	};

	const AuthoringPublisher &publisher;
	const History &source;
	const History &destination;
	LevelTransition &levels;
	AuthoringPublisher target;
	std::optional<Pending> pending;
};

} // namespace egp::documents
