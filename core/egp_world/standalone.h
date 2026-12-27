#pragma once

#include "behavior_player.h"
#include "cooked_scene.h"
#include "documents.h"
#include "physics_participant.h"
#include "world_runtime.h"

#include <cstddef>
#include <cstdint>
#include <functional>
#include <memory>
#include <optional>
#include <span>
#include <type_traits>
#include <utility>
#include <vector>

namespace egp {

class BehaviorSequence;
class HearingFeed;
class SequenceCapture;
struct HearingListener;
struct SequenceLimit;
struct SequenceObservation;

// Resolve handles in the actual started scene. Do not retain this view or
// reenter the coordinator. Dependencies of the result must outlive shutdown.
using PhysicsFactory = std::function<std::unique_ptr<PhysicsParticipant>(const World &)>;

struct BehaviorObservation {
	Handle actor;
	FixedStep::Count last_tick;
};

struct StandaloneOutcome {
	FixedStep::Count scheduled;
	FixedStep::Count completed;
	FixedStep::Count outstanding;
	FixedStep::Count remainder;
	std::uint64_t state_hash;
};

// One coordinator owns the simulation. WorldRuntime owns the only tick loop
// and releases its services in reverse order on stop or destruction.
class Standalone {
public:
	// The draft supplies the entire initial scene, including the selected
	// top-level object. Leave config.scene empty. No authoring data is borrowed
	// after startup. Dependencies captured by systems must outlive shutdown.
	[[nodiscard]] bool start(const documents::Draft &draft, const documents::Key &root, RuntimeConfig config);
	// The closed product supplies the full launch snapshot. Leave config.scene empty.
	[[nodiscard]] bool start_cooked(const documents::CookedScene &product, RuntimeConfig config);
	// Require all declared players. Delay both symbol references until an
	// opt-in call instantiates this entry, even with optimization disabled.
	template <typename Player = BehaviorPlayer>
		requires std::is_same_v<Player, BehaviorPlayer>
	[[nodiscard]] bool start_cooked_with_players(const documents::CookedScene &product, RuntimeConfig config) {
		return start_cooked(product, std::move(config), { &Player::bind, &Player::tick });
	}
	[[nodiscard]] std::optional<BehaviorObservation> player(StableId id) const;

	// Include standalone_sequence.h for the opt-in types. Observe or cancel
	// only on the coordinator between advances.
	[[nodiscard]] bool start_cooked_with_sequences(const documents::CookedScene &product,
			RuntimeConfig config, std::vector<SequenceLimit> limits);
	// Select the destination before binding any player to the new World.
	[[nodiscard]] bool start_cooked_with_sequences_bound(terrain::GeneratorBinding destination,
			const documents::CookedScene &product, RuntimeConfig config, std::vector<SequenceLimit> limits);
	[[nodiscard]] std::optional<SequenceObservation> sequence(StableId id) const;
	[[nodiscard]] bool cancel_sequence(StableId id);

	// Include hearing_feed.h. Attach once to live sequence players before
	// advancing. Feed copies expire when this session stops.
	[[nodiscard]] std::optional<HearingFeed> attach_hearing(std::span<const HearingListener> listeners,
			std::size_t shared_budget);

	// Include sequence_capture.h. Fork only at a completed, debt-free barrier
	// with every invocation still running. Refusal leaves the session live.
	[[nodiscard]] std::optional<SequenceCapture> capture_sequences() const;

	// Borrow only between calls. The product describes launch state, while role()
	// additionally requires that the assigned entity is still alive.
	[[nodiscard]] const documents::CookedScene::Data *cooked_scene() const;
	[[nodiscard]] const documents::CookedNode *role(StableId id) const;

	// Required attachment before the first advance. Failure closes the new session.
	[[nodiscard]] bool start_with_physics(const documents::Draft &draft, const documents::Key &root,
			RuntimeConfig config, const PhysicsFactory &make);

	// One batch per call, in the same units as config.duration. Zero elapsed
	// drains existing debt. On failure check running() before retrying.
	[[nodiscard]] bool advance(FixedStep::Count elapsed) { return runtime.advance(elapsed); }
	[[nodiscard]] bool advance_observed(FixedStep::Count elapsed, CompletedTickSink &sink) {
		return runtime.advance_observed(elapsed, sink);
	}
	bool running() const { return runtime.running(); }
	void stop() noexcept { runtime.stop(); }

	// Copy the last live outcome before stopping. Borrow World only between calls.
	[[nodiscard]] std::optional<StandaloneOutcome> outcome() const;
	const World *world() const { return runtime.world(); }

private:
	friend class RuntimeTimers;
	struct PlayerOps {
		std::unique_ptr<BehaviorPlayer> (*bind)(const World &, const FixedStep &, const documents::CookedScene &,
				Handle, const documents::Key &);
		BehaviorTick (BehaviorPlayer::*step)();
	};
	struct Players;
	struct Sequences;
	struct SequenceLimits;
	struct SequenceInputs {
		FixedStep::Count max_ticks_per_batch;
		std::optional<TagPolicy> policy;
		std::vector<std::pair<StableId, std::optional<StableId>>> bindings;
	};
	[[nodiscard]] bool start_sequences(const documents::CookedScene &product, RuntimeConfig config,
			const std::vector<SequenceLimit> &players_requested, const terrain::GeneratorBinding *destination);
	[[nodiscard]] bool attach_sequences(SequenceLimits &limits);
	[[nodiscard]] bool install_hearing(std::unique_ptr<BehaviorBatch> step);
	const SequenceInputs *sequence_inputs() const;
	const BehaviorSequence *sequence_owner(StableId id) const;
	[[nodiscard]] bool start_cooked(const documents::CookedScene &product, RuntimeConfig config, PlayerOps ops,
			const terrain::GeneratorBinding *destination = nullptr);
	[[nodiscard]] bool attach_players(const documents::CookedScene &product, PlayerOps ops);

	// The runtime-owned batch clears its observer before services unwind.
	Sequences *sequences = nullptr;
	const Players *players = nullptr;
	std::optional<documents::CookedScene> cooked;
	WorldRuntime runtime;
};

} // namespace egp
