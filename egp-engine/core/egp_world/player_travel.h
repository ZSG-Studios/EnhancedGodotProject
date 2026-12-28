#pragma once

#include "persistent_transfer.h"

#include <cstdint>
#include <memory>
#include <optional>
#include <vector>

namespace egp::documents {

struct LocalPlayerRecord {
	std::uint64_t key = 0;
	std::int64_t value = 0;
};

// Value observation for the current barrier. Re-resolve before subsequent use.
struct PlayerActor {
	LocalPlayerRecord player;
	SceneNodeBinding role;
	SceneSequenceId task;
	StableId id;
	Handle handle;
};

// One local player and one authored replacement. Both histories, the coordinator
// and any external publisher passed to bind must outlive this owner.
// Serialize at level barriers.
class PlayerTravel {
public:
	using Ticket = LevelTransition::Ticket;

	PlayerTravel(const PlayerTravel &) = delete;
	PlayerTravel &operator=(const PlayerTravel &) = delete;
	PlayerTravel(PlayerTravel &&) = delete;
	PlayerTravel &operator=(PlayerTravel &&) = delete;

	[[nodiscard]] static std::unique_ptr<PlayerTravel> bind(LocalPlayerRecord player,
			const AuthoringPublisher &publisher, const History &source, const History &destination,
			LevelTransition &levels, Ticket donor, const SceneNodeBinding &departure);

	// The successor retains the arrival publisher independently of this owner.
	// Its source (this destination) and next_destination must outlive it.
	[[nodiscard]] std::unique_ptr<PlayerTravel> bind_next(Ticket current, const History &next_destination) const;

	LocalPlayerRecord record() const { return player; }
	[[nodiscard]] Ticket prepare(const PersistentSelection &selection, const SceneNodeBinding &arrival, std::vector<Cell> cells);
	[[nodiscard]] bool cancel(Ticket ticket);
	[[nodiscard]] bool publish(Ticket ticket);
	[[nodiscard]] std::optional<PlayerActor> resolve(Ticket ticket) const;

private:
	struct Binding {
		SceneNodeBinding role;
		SceneSequenceId task;
		AuthoringReference reference;
		Ticket ticket;
	};

	static std::unique_ptr<Binding> describe(const Draft &draft, const SceneNodeBinding &role);
	PlayerTravel(LocalPlayerRecord player, const AuthoringPublisher &publisher, const History &source,
			const History &destination, LevelTransition &levels, std::unique_ptr<Binding> departure);

	const LocalPlayerRecord player;
	// Empty for external donors. Destroy after both borrowers below.
	std::shared_ptr<const AuthoringPublisher> retained_donor;
	const AuthoringPublisher &publisher;
	const History &source;
	const History &destination;
	LevelTransition &levels;
	PersistentTransfer transfer;
	const Ticket donor;
	std::unique_ptr<Binding> active;
	std::unique_ptr<Binding> pending;
};

} // namespace egp::documents
