#pragma once

#include "runtime_restore.h"
#include "step_timeline.h"
#include "timers.h"

#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>
#include <utility>
#include <vector>

namespace egp {

class Standalone;
struct TimedReceiver;

struct TimerDelivery {
	FixedStep::Count tick;
	TimerEvent event;

	bool operator==(const TimerDelivery &) const = default;
};

// Bind both handles in the receiving World before the delivery tick.
struct TimerSwitch {
	TimerDelivery expected;
	Handle owner;
	Handle target;
	TypeDescriptor type;
	StableId scalar;
	ComponentSwitch before;
	bool enabled;
};

// One immutable in-memory fork. The two halves cannot be selected independently.
class TimerCheckpoint {
	friend class RuntimeTimers;

	struct Image {
		WorldCheckpoint world;
		TimerSnapshot timers;
		std::vector<StepChange> changes;
	};
	std::shared_ptr<const Image> image;

	TimerCheckpoint(WorldCheckpoint world, TimerSnapshot timers, const std::vector<StepChange> &changes) :
			image(std::make_shared<const Image>(Image{ std::move(world), std::move(timers), changes })) {}

public:
	TimerCheckpoint(const TimerCheckpoint &) = default;
	TimerCheckpoint &operator=(const TimerCheckpoint &) = default;

	const WorldCheckpoint &world() const { return image->world; }
	const TimerSnapshot &timers() const { return image->timers; }
};

// Coordinator only, between advances. Copies share a single drain and never
// extend the lifetime of a queue, World or clock.
class RuntimeTimers {
public:
	[[nodiscard]] static std::optional<RuntimeTimers> attach(Standalone &session);
	[[nodiscard]] static std::optional<TimedReceiver> restore(TypeRegistry &registry,
			const TimerCheckpoint &saved, std::unique_ptr<FixedStep> &clock, std::size_t workers,
			std::vector<TickSystem> systems, std::optional<TagPolicy> policy = std::nullopt);

	// Reserve a delivery slot for every pending timer. The positive limit
	// counts pending plus unread events, independently for each receiver.
	// Ordinary attach and restore have no caller-selected limit.
	[[nodiscard]] static std::optional<RuntimeTimers> attach_bounded(Standalone &session, std::size_t capacity);
	[[nodiscard]] static std::optional<TimedReceiver> restore_bounded(TypeRegistry &registry,
			const TimerCheckpoint &saved, std::unique_ptr<FixedStep> &clock, std::size_t workers,
			std::vector<TickSystem> systems, std::size_t capacity, std::optional<TagPolicy> policy = std::nullopt);

	// Count inherited and new rate changes separately from event capacity.
	// Zero keeps the original duration. A full history still permits delivery.
	[[nodiscard]] static std::optional<RuntimeTimers> attach_bounded_with_history(Standalone &session,
			std::size_t capacity, std::size_t max_changes);
	[[nodiscard]] static std::optional<TimedReceiver> restore_bounded_with_history(TypeRegistry &registry,
			const TimerCheckpoint &saved, std::unique_ptr<FixedStep> &clock, std::size_t workers,
			std::vector<TickSystem> systems, std::size_t capacity, std::size_t max_changes,
			std::optional<TagPolicy> policy = std::nullopt);

	// Between advances only, with drained output and rate-independent systems.
	// The next tick uses the new duration. Existing deadlines keep their units.
	[[nodiscard]] bool change_step(Standalone &session, FixedStep::Count next) const;
	[[nodiscard]] bool change_step(RestoredRuntime &runtime, FixedStep::Count next) const;

	[[nodiscard]] TimerId schedule(StableId owner, StableId target, std::uint32_t version,
			std::uint32_t cause, FixedStep::Count delay_ticks) const;
	[[nodiscard]] bool cancel(TimerId id) const;
	std::size_t cancel_owner(StableId owner) const;

	// At a clean barrier, apply the sole current delivery to its target.
	// Changed and Unchanged consume it for all aliases. Rejected leaves it unread.
	[[nodiscard]] SwitchResult consume_switch(Standalone &session, const TimerSwitch &request) const;
	[[nodiscard]] SwitchResult consume_switch(RestoredRuntime &runtime, const TimerSwitch &request) const;

	// After teardown, only previously published, unread values remain drainable.
	[[nodiscard]] std::optional<std::vector<TimerDelivery>> take_due() const;
	[[nodiscard]] std::optional<TimerCheckpoint> capture(const Standalone &session) const;
	[[nodiscard]] std::optional<TimerCheckpoint> capture(const RestoredRuntime &runtime) const;

private:
	friend class CharacterReceiver;
	[[nodiscard]] bool claim_single(const RestoredRuntime &runtime, const TimerDelivery &expected,
			std::optional<TimerDelivery> &out) const noexcept;

	struct State;
	struct Batch;
	class Completion;

	[[nodiscard]] bool can_continue(const RestoredRuntime &runtime) const noexcept;
	bool change_step_impl(const RuntimeCompletion *slot, const World *world, FixedStep &clock, FixedStep::Count next) const;
	SwitchResult consume_switch_impl(const RuntimeCompletion *slot, const World &world, const FixedStep &clock,
			const TypeRegistry &types, ComponentStore &store, const TimerSwitch &request) const;
	static bool valid_capacity(std::size_t capacity);
	static std::optional<RuntimeTimers> attach_impl(Standalone &session, std::optional<std::size_t> capacity,
			std::optional<std::size_t> max_changes = std::nullopt);
	static std::optional<TimedReceiver> restore_impl(TypeRegistry &registry, const TimerCheckpoint &saved,
			std::unique_ptr<FixedStep> &clock, std::size_t workers, std::vector<TickSystem> systems,
			std::optional<TagPolicy> policy, std::optional<std::size_t> capacity,
			std::optional<std::size_t> max_changes = std::nullopt);

	explicit RuntimeTimers(const Completion &owner);
	std::weak_ptr<State> view;
	std::shared_ptr<std::vector<Batch>> deliveries;
};

struct TimedReceiver {
	std::unique_ptr<RestoredRuntime> runtime;
	RuntimeTimers timers;
};

} // namespace egp
