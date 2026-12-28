#pragma once

#include "character_receiver.h"
#include "standalone.h"

#include <memory>
#include <optional>

namespace egp {

class CharacterArrival;

// A real startup and one paired reopen. Retain stable authoring data and
// handle values, never references into the running donor or its History.
class CharacterOrigin {
public:
	[[nodiscard]] static std::unique_ptr<CharacterOrigin> start(Standalone &source,
			const documents::History &before, const documents::AuthoringReference &root,
			const documents::AuthoringReference &actor, RuntimeConfig config);
	[[nodiscard]] std::unique_ptr<CharacterReceiver> reopen(const Standalone &source,
			const RuntimeTimers &timers, TypeRegistry &types, documents::LocalPlayerRecord record,
			const CharacterSchema &schema, TimerEvent expected, std::size_t workers);

private:
	friend class CharacterTrip;
	CharacterOrigin(const CharacterOrigin &) = default;
	CharacterOrigin &operator=(const CharacterOrigin &) = delete;
	CharacterOrigin(std::shared_ptr<const documents::History> original,
			const documents::AuthoringReference &root, const documents::AuthoringReference &actor);

	std::shared_ptr<const documents::History> original;
	documents::AuthoringReference root;
	documents::AuthoringReference actor;
	Handle launched;
	Handle reopened;
};

// Single coordinator at the applied barrier. The registry must outlive
// the trip. All publication owners have stable addresses until teardown.
class CharacterTrip {
public:
	using Ticket = LevelTransition::Ticket;
	CharacterTrip(const CharacterTrip &) = delete;
	CharacterTrip &operator=(const CharacterTrip &) = delete;
	CharacterTrip(CharacterTrip &&) = delete;
	CharacterTrip &operator=(CharacterTrip &&) = delete;

	[[nodiscard]] static std::unique_ptr<CharacterTrip> begin(std::unique_ptr<CharacterReceiver> &receiver,
			TypeRegistry &types, const CharacterOrigin &origin, std::shared_ptr<const documents::History> source,
			std::uint64_t revision, const documents::SceneNodeBinding &selected,
			std::shared_ptr<const documents::History> destination);

	[[nodiscard]] Ticket prepare(const documents::PersistentSelection &selection,
			const documents::SceneNodeBinding &arrival);
	[[nodiscard]] bool cancel(Ticket ticket);
	[[nodiscard]] bool publish(Ticket ticket);

	Ticket ticket() const { return active; }
	FixedStep::Count tick() const { return applied->tick(); }
	FixedStep::Count duration() const { return settled.timed.timers().duration; }
	CharacterCheckpoint origin_checkpoint() const { return settled; }
	std::optional<documents::PlayerActor> resolve(Ticket ticket) const;
	std::optional<WorldCheckpoint> capture() const;

private:
	friend class CharacterArrival;
	CharacterTrip(TypeRegistry &types, FixedStep &clock, const CharacterOrigin &origin,
			CharacterCheckpoint saved, std::shared_ptr<const documents::History> source,
			std::shared_ptr<const documents::History> destination);

	// Reverse destruction releases travel and publishers before levels,
	// then releases the receiver that owns the borrowed clock.
	std::unique_ptr<CharacterReceiver> applied;
	const CharacterOrigin origin;
	const CharacterCheckpoint settled;
	const std::shared_ptr<const documents::History> source;
	const std::shared_ptr<const documents::History> destination;
	LevelTransition levels;
	documents::AuthoringPublisher publisher;
	std::unique_ptr<documents::PlayerTravel> travel;
	Ticket active = 0;
	Ticket pending = 0;
	bool arrived = false;
};

} // namespace egp
