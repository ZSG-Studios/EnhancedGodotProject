#pragma once

#include <cstdint>
#include <memory>
#include <optional>

namespace egp {

// One coordinator supplies elapsed time in the same integer units as duration.
// Scheduled ticks include all debt. Only the caller can confirm a World commit.
class FixedStep {
public:
	using Count = std::uint64_t;

	FixedStep(Count duration, Count max_ticks_per_batch);
	FixedStep(const FixedStep &) = delete;
	FixedStep &operator=(const FixedStep &) = delete;

	// New clock at a completed barrier. No debt, fraction, pause or open
	// batch crosses epochs. The maximum tick is valid but has no successor.
	[[nodiscard]] static std::unique_ptr<FixedStep> from_completed(Count duration, Count max_ticks_per_batch, Count tick);

	bool valid() const { return step != 0 && limit != 0; }
	Count duration() const { return step; }
	Count scheduled() const { return scheduled_count; }
	Count begun() const { return begun_count; }
	Count completed() const { return completed_count; }
	Count outstanding() const { return scheduled_count - completed_count; }
	Count remainder() const { return partial; }

	void pause() { paused_flag = true; }
	void resume() { paused_flag = false; }
	bool paused() const { return paused_flag; }

	// Open one batch, including with zero elapsed to drain existing debt.
	// Paused time is ignored. Invalid, overflowing or in-flight advances fail
	// without changing the existing batch or accumulated time.
	bool advance(Count elapsed);

	// Returns the next one-based tick, or zero when no tick can begin.
	Count begin_tick();
	// Acknowledge only after the complete scheduler run succeeds.
	bool complete_tick(Count tick);

private:
	friend class RuntimeTimers;
	// Only rate-changing sessions cap cumulative elapsed admissions.
	std::optional<Count> elapsed_room;
	Count step;
	const Count limit;
	Count scheduled_count = 0;
	Count begun_count = 0;
	Count completed_count = 0;
	Count partial = 0;
	Count budget = 0;
	bool paused_flag = false;
	bool require_clean_terminal = false;
};

} // namespace egp
