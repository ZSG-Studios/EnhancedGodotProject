#pragma once

#include "player_travel.h"
#include "runtime_timers.h"

#include <cstddef>
#include <memory>
#include <optional>
#include <vector>

namespace egp {

class CharacterArrival;
struct ArrivalState;

// Trusted local pairing. Only the pending form starts a CharacterReceiver.
// A settled pair resumes through the ordinary timer restore path.
struct CharacterCheckpoint {
	documents::LocalPlayerRecord record;
	StableId player;
	StableId character;
	TimerCheckpoint timed;
};

struct CharacterSchema {
	TypeDescriptor link;
	TypeDescriptor vector;
	TypeDescriptor opaque;
};

// One coordinator, between calls only. The frozen registry must outlive us.
// No other systems or external stores attach to the privately restored scene.
class CharacterReceiver {
public:
	CharacterReceiver(const CharacterReceiver &) = delete;
	CharacterReceiver &operator=(const CharacterReceiver &) = delete;
	CharacterReceiver(CharacterReceiver &&) = delete;
	CharacterReceiver &operator=(CharacterReceiver &&) = delete;

	[[nodiscard]] static std::unique_ptr<CharacterReceiver> restore(TypeRegistry &registry,
			const CharacterCheckpoint &saved, const CharacterSchema &schema, TimerEvent expected, std::size_t workers);

	// Claim once after acknowledgement. A held delivery blocks further steps.
	[[nodiscard]] bool step_one();
	[[nodiscard]] bool retry_replace(StableId fresh);
	[[nodiscard]] std::optional<CharacterCheckpoint> capture() const;

	documents::LocalPlayerRecord record() const { return player_record; }
	FixedStep::Count tick() const { return receiver.runtime->clock().completed(); }
	std::optional<TimerDelivery> held() const;
	Handle find(StableId id) const;
	std::vector<Event> events() const;
	std::vector<ComponentRow> rows(TypeId type) const;

private:
	friend class CharacterTrip;
	FixedStep *trip_clock(const TypeRegistry &types) const;
	enum class Phase { Ready, Held, Applied, Failed };

	CharacterReceiver(TimedReceiver source, documents::LocalPlayerRecord record,
			const CharacterSchema &schema, TimerDelivery expected);
	bool barrier() const;

	friend class CharacterArrival;
	bool stage_arrival(CharacterArrival &arrival, TypeRegistry &types, const WorldCheckpoint &image);
	[[nodiscard]] static SwitchResult enable_arrival_marker(CharacterArrival &arrival, const documents::PlayerActor &expected);
	static ArrivalState arrival_state(const RestoredRuntime &runtime);

	TimedReceiver receiver;
	const documents::LocalPlayerRecord player_record;
	const CharacterSchema columns;
	const TimerDelivery due;
	const RuntimeCompletion *const completion;
	const Handle player;
	Handle character;
	StableId current;
	Phase phase = Phase::Ready;
	std::optional<TimerDelivery> output;
};

} // namespace egp
