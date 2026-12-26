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

// One local player and one authored replacement. Both histories, the donor
// publisher and the coordinator outlive this owner. Serialize at level barriers.
class PlayerTravel {
public:
	using Ticket = LevelTransition::Ticket;

	[[nodiscard]] static std::unique_ptr<PlayerTravel> bind(LocalPlayerRecord player,
			const AuthoringPublisher &publisher, const History &source, const History &destination,
			LevelTransition &levels, Ticket donor, const SceneNodeBinding &departure);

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
