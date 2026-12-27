#include "fixed_step.h"

#include <limits>

namespace egp {

FixedStep::FixedStep(Count duration, Count max_ticks_per_batch) :
		step(duration), limit(max_ticks_per_batch) {}

std::unique_ptr<FixedStep> FixedStep::from_completed(Count duration, Count max_ticks_per_batch, Count tick) {
	if (!duration || !max_ticks_per_batch) {
		return nullptr;
	}
	// Tick identity is already in step units. Never form tick * duration.
	auto clock = std::make_unique<FixedStep>(duration, max_ticks_per_batch);
	clock->scheduled_count = tick;
	clock->begun_count = tick;
	clock->completed_count = tick;
	return clock;
}

bool FixedStep::advance(Count elapsed) {
	if (!valid() || begun_count != completed_count) {
		return false;
	}
	if (paused_flag) {
		return true;
	}

	// Split before adding so even a near-maximum duration can carry safely.
	const Count whole = elapsed / step;
	const Count fraction = elapsed % step;
	const Count until_next = step - partial;
	const bool carry = fraction >= until_next;
	const Count room = (std::numeric_limits<Count>::max)() - scheduled_count;
	if (whole > room || (whole == room && carry)) {
		return false;
	}

	const Count next_partial = carry ? fraction - until_next : partial + fraction;
	// Paired timers need a clean barrier for delivery and capture. A
	// fraction after scheduling the last ordinal could never finish.
	if (require_clean_terminal && next_partial && room - whole == static_cast<Count>(carry)) {
		return false;
	}
	// Charge elapsed once, including debt and fractions. Draining a
	// previously admitted tick with advance(0) consumes no further room.
	if (elapsed_room) {
		if (elapsed > *elapsed_room) {
			return false;
		}
		const Count remaining = *elapsed_room - elapsed;
		// A partial interval must still be able to reach a clean barrier.
		if (next_partial && remaining < step - next_partial) {
			return false;
		}
		*elapsed_room = remaining;
	}
	partial = next_partial;
	scheduled_count += whole + (carry ? 1 : 0);
	budget = limit;
	return true;
}

FixedStep::Count FixedStep::begin_tick() {
	if (paused_flag || budget == 0 || begun_count != completed_count || begun_count == scheduled_count) {
		return 0;
	}
	--budget;
	return ++begun_count;
}

bool FixedStep::complete_tick(Count tick) {
	if (begun_count == completed_count || tick != begun_count) {
		return false;
	}
	completed_count = tick;
	return true;
}

} // namespace egp
