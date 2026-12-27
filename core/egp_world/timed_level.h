#pragma once

#include "level_transition.h"
#include "timers.h"

#include <cstdint>
#include <memory>
#include <optional>
#include <vector>

namespace egp {

// Only a single settled owner can issue this pair. No independent restore inputs.
class TimedLevelCheckpoint final {
	friend class TimedLevel;

	const LevelResume level;
	const TimerSnapshot queue;

	TimedLevelCheckpoint(const LevelResume &saved, TimerSnapshot timers);

public:
	TimedLevelCheckpoint(const TimedLevelCheckpoint &) = default;
	TimedLevelCheckpoint &operator=(const TimedLevelCheckpoint &) = delete;

	const TimerSnapshot &timers() const { return queue; }
};

// Exclusive coordinator, fixed duration, one complete step per call.
// The frozen registry outlives the level. No World replacement after binding.
class TimedLevel final {
public:
	TimedLevel(const TimedLevel &) = delete;
	TimedLevel &operator=(const TimedLevel &) = delete;

	[[nodiscard]] static std::unique_ptr<TimedLevel> start(TypeRegistry &types, const documents::Draft &draft,
			std::vector<documents::Cell> cells, const ComponentSnapshot &rows, const CellLinkPlan &plan,
			FixedStep::Count duration, FixedStep::Count completed, const RuntimeTags *initial = nullptr);
	[[nodiscard]] static std::unique_ptr<TimedLevel> restore(TypeRegistry &types,
			const TimedLevelCheckpoint &saved, const CellLinkPlan &expected, const TagPolicy *policy = nullptr);

	Handle find(StableId id);
	[[nodiscard]] CellLinkResult resolve_link(Handle source, TypeId type, documents::Field field) const;
	// Observation only. Use capture for a recoverable fork.
	[[nodiscard]] std::optional<WorldCheckpoint> snapshot() const;
	[[nodiscard]] std::optional<TimedLevelCheckpoint> capture() const;

	[[nodiscard]] bool unload(documents::Cell cell, const TypeDescriptor *scalar = nullptr);
	[[nodiscard]] bool reload(documents::Cell cell, const TypeDescriptor *scalar = nullptr);
	[[nodiscard]] TimerId schedule(Handle owner, Handle target, std::uint32_t version,
			std::uint32_t cause, FixedStep::Count delay_ticks);
	[[nodiscard]] bool cancel(TimerId id);
	// Returns all events for this completed tick, including an empty result.
	[[nodiscard]] std::optional<std::vector<TimerEvent>> advance_one();

private:
	TimedLevel(TypeRegistry &types, std::unique_ptr<FixedStep> step);
	bool settled() const;

	// Reverse destruction releases queue borrows before the World and its clock.
	std::unique_ptr<FixedStep> clock;
	LevelTransition level;
	std::unique_ptr<TimerQueue> queue;
	bool polling = false;
};

} // namespace egp
