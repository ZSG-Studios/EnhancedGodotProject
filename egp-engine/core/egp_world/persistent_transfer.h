#pragma once

#include "authoring_publication.h"

#include <cstddef>
#include <memory>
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
	PersistentTransfer(const PersistentTransfer &) = delete;
	PersistentTransfer &operator=(const PersistentTransfer &) = delete;
	PersistentTransfer(PersistentTransfer &&) = delete;
	PersistentTransfer &operator=(PersistentTransfer &&) = delete;

	[[nodiscard]] Ticket prepare(Ticket donor, const PersistentSelection &selection, std::vector<Cell> cells);
	[[nodiscard]] bool cancel(Ticket ticket);
	[[nodiscard]] bool publish(Ticket ticket);
	[[nodiscard]] std::optional<AuthoringPublication> resolve(Ticket ticket) const;

private:
	// Only a published target may be shared with a successor, as a const donor.
	friend class PlayerTravel;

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
	std::shared_ptr<AuthoringPublisher> target;
	std::optional<Pending> pending;
};

} // namespace egp::documents
