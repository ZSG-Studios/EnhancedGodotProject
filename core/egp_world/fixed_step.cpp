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

	partial = carry ? fraction - until_next : partial + fraction;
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
