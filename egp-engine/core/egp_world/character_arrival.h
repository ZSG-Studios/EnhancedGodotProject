#pragma once

#include "character_publication.h"

#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>
#include <vector>

namespace egp {

// Compare identities only while both owners remain alive across a handoff.
struct ArrivalState {
	FixedStep::Count scheduled{}, begun{}, completed{}, duration{}, outstanding{}, remainder{};
	bool paused = false;
	std::size_t started{}, joined{};
	bool completion_attached = false;

	bool operator==(const ArrivalState &) const = default;
	bool same_owners(const ArrivalState &other) const {
		return clock_id && pool_id && clock_id == other.clock_id && pool_id == other.pool_id;
	}

private:
	friend class CharacterReceiver;
	std::uintptr_t clock_id{}, pool_id{};
};

struct ArrivalObservation {
	std::size_t count{};
	FixedStep::Count tick{}, delta{};
	Snapshot records;
};

// Serialized coordinator, between calls only. The original frozen registry
// must outlive this owner. The settled timer pair remains historical.
class CharacterArrival {
public:
	CharacterArrival(const CharacterArrival &) = delete;
	CharacterArrival &operator=(const CharacterArrival &) = delete;
	CharacterArrival(CharacterArrival &&) = delete;
	CharacterArrival &operator=(CharacterArrival &&) = delete;

	[[nodiscard]] static std::unique_ptr<CharacterArrival> continue_arrival(
			std::unique_ptr<CharacterTrip> &trip, CharacterTrip::Ticket published, TypeRegistry &types);
	static ArrivalState inspect(const CharacterTrip &trip);
	ArrivalState state() const;
	CharacterCheckpoint origin_checkpoint() const { return settled; }
	std::optional<WorldCheckpoint> capture() const;
	std::optional<documents::PlayerActor> actor() const;
	Handle find(StableId id) const;
	bool alive(Handle handle) const;
	std::vector<ComponentRow> rows(TypeId type) const;

	[[nodiscard]] bool step_one();
	std::optional<ArrivalObservation> observation() const;
	[[nodiscard]] SwitchResult enable_actor_marker(const documents::PlayerActor &expected);

private:
	friend class CharacterReceiver;
	CharacterArrival(const CharacterTrip &trip, documents::PlayerActor actor);
	bool current() const;

	const CharacterCheckpoint settled;
	const std::shared_ptr<const documents::History> destination;
	const std::uint64_t revision;
	documents::PlayerActor binding;
	const TypeDescriptor link_type;
	const TypeDescriptor opaque_type;
	bool attempted = false;
	bool complete = false;
	ArrivalObservation observed;
	// Destroy the pool and graph before releasing worker observation storage.
	std::unique_ptr<RestoredRuntime> runtime;
};

} // namespace egp
