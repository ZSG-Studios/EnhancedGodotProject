#pragma once

#include "timers.h"

#include <cstddef>
#include <cstdint>
#include <limits>
#include <memory>
#include <optional>
#include <vector>

namespace egp {

struct StepChange {
	FixedStep::Count tick;
	FixedStep::Count simulated;
	FixedStep::Count before;
	FixedStep::Count after;

	bool operator==(const StepChange &) const = default;
};

// Replay boundaries in insertion order, including several changes at one tick.
// Shared by the standalone timeline and the paired runtime checkpoint.
inline std::optional<FixedStep::Count> step_history_time(const TimerSnapshot &timers, const std::vector<StepChange> &changes) {
	using Count = FixedStep::Count;
	constexpr Count maximum = (std::numeric_limits<Count>::max)();
	Count tick = 0;
	Count elapsed = 0;
	Count duration = changes.empty() ? timers.duration : changes.front().before;
	for (const StepChange &change : changes) {
		if (!duration || duration != change.before || !change.after || change.after == duration ||
				change.tick < tick || change.tick - tick > (maximum - elapsed) / duration) {
			return std::nullopt;
		}
		elapsed += (change.tick - tick) * duration;
		if (change.simulated != elapsed) {
			return std::nullopt;
		}
		tick = change.tick;
		duration = change.after;
	}
	if (!duration || duration != timers.duration || timers.tick < tick ||
			timers.tick - tick > (maximum - elapsed) / duration) {
		return std::nullopt;
	}
	return elapsed + (timers.tick - tick) * duration;
}

struct TimelineSnapshot {
	TimerSnapshot timers;
	FixedStep::Count simulated;
	bool paused;
	std::vector<StepChange> changes;

	bool operator==(const TimelineSnapshot &) const = default;
};

// Single coordinator. The World must outlive the timeline. Use the same
// integer unit for elapsed inputs, step sizes and timer delays.
class StepTimeline {
public:
	using Count = FixedStep::Count;

	StepTimeline(const World &world, Count duration, Count max_ticks_per_batch);
	StepTimeline(const World &&, Count, Count) = delete;
	StepTimeline(const StepTimeline &) = delete;
	StepTimeline &operator=(const StepTimeline &) = delete;

	bool valid() const;
	// Reacquire borrows after a successful change_step.
	const FixedStep &clock() const { return *step; }
	const std::vector<StepChange> &changes() const { return history; }
	Count simulated() const;
	void pause() { step->pause(); }
	void resume() { step->resume(); }
	[[nodiscard]] bool advance(Count elapsed);
	Count begin_tick() { return valid() ? step->begin_tick() : 0; }
	[[nodiscard]] bool complete_tick(Count tick) { return valid() && step->complete_tick(tick); }

	// Poll after completion before scheduling, saving or changing the rate.
	// Non-aligned delays fire on the first barrier at or after the deadline.
	[[nodiscard]] TimerId schedule(StableId owner, StableId target, std::uint32_t version,
			std::uint32_t cause, Count delay);
	[[nodiscard]] bool cancel(TimerId id) { return timers->cancel(id); }
	std::size_t cancel_owner(StableId owner) { return timers->cancel_owner(owner); }
	[[nodiscard]] std::optional<std::vector<TimerEvent>> poll() { return timers->poll(); }

	// Changes and snapshots require a drained batch with no fractional input.
	[[nodiscard]] bool change_step(Count duration);
	[[nodiscard]] std::optional<TimelineSnapshot> capture() const;
	[[nodiscard]] static std::unique_ptr<StepTimeline> restore(const World &world,
			Count max_ticks_per_batch, const TimelineSnapshot &saved);
	static std::unique_ptr<StepTimeline> restore(const World &&, Count, const TimelineSnapshot &) = delete;

private:
	StepTimeline(const World &world, Count limit, std::unique_ptr<FixedStep> clock);
	bool drained() const;

	const World &world;
	const std::uint64_t epoch;
	const Count limit;
	std::vector<StepChange> history;
	std::unique_ptr<FixedStep> step;
	std::unique_ptr<TimerQueue> timers;
};

} // namespace egp
