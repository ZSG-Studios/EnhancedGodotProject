#pragma once

#include "fixed_step.h"
#include "world.h"

#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>
#include <vector>

namespace egp {

using TimerId = std::uint64_t;

struct TimerEvent {
	TimerId id;
	StableId owner;
	StableId target;
	std::uint32_t version;
	std::uint32_t cause;

	bool operator==(const TimerEvent &) const = default;
};

struct PendingTimer {
	TimerEvent event;
	FixedStep::Count remaining; // Simulation duration units at the snapshot tick.

	bool operator==(const PendingTimer &) const = default;
};

struct TimerSnapshot {
	FixedStep::Count tick;
	FixedStep::Count duration;
	TimerId last_id;
	std::vector<PendingTimer> pending; // Only live, uncancelled timers.

	bool operator==(const TimerSnapshot &) const = default;
};

// One coordinator at completed barriers. Both providers must outlive this
// queue. Poll before scheduling or capturing at a newly completed tick.
// Returned events are data only. The caller owns any subsequent action.
class TimerQueue {
public:
	TimerQueue(const World &world, const FixedStep &clock);
	TimerQueue(const World &&, const FixedStep &) = delete;
	TimerQueue(const World &, const FixedStep &&) = delete;
	TimerQueue(const TimerQueue &) = delete;
	TimerQueue &operator=(const TimerQueue &) = delete;

	// Zero indicates rejection. IDs are scoped to this queue's lineage.
	[[nodiscard]] TimerId schedule(StableId owner, StableId target, std::uint32_t version,
			std::uint32_t cause, FixedStep::Count delay_ticks);
	[[nodiscard]] bool cancel(TimerId id);
	std::size_t cancel_owner(StableId owner);

	// Stale bindings are removed before expiry. Order by due time then ID.
	[[nodiscard]] std::optional<std::vector<TimerEvent>> poll();
	[[nodiscard]] std::optional<TimerSnapshot> capture() const;
	[[nodiscard]] static std::unique_ptr<TimerQueue> restore(const World &world,
			const FixedStep &clock, const TimerSnapshot &saved);
	static std::unique_ptr<TimerQueue> restore(const World &&, const FixedStep &, const TimerSnapshot &) = delete;
	static std::unique_ptr<TimerQueue> restore(const World &, const FixedStep &&, const TimerSnapshot &) = delete;

private:
	friend class RuntimeTimers;
	std::size_t pending_count() const noexcept { return entries.size(); }

	struct Entry {
		PendingTimer timer;
		Handle owner;
		Handle target;
	};

	bool at_boundary() const;
	bool live(const Entry &entry) const;
	bool insert(PendingTimer timer);

	const World &world;
	const FixedStep &clock;
	const std::uint64_t epoch;
	FixedStep::Count tick;
	TimerId last_id = 0;
	std::vector<Entry> entries;
};

} // namespace egp
