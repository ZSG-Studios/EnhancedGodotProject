#include "step_timeline.h"

#include <algorithm>
#include <limits>
#include <utility>

namespace egp {
namespace {

using Count = FixedStep::Count;
constexpr Count maximum = (std::numeric_limits<Count>::max)();

// The deadline and the completed barrier that observes it must both fit.
bool reachable(Count now, Count duration, Count delay) {
	return duration && delay && 1 + (delay - 1) / duration <= (maximum - now) / duration;
}

bool valid_history(const TimelineSnapshot &saved) {
	Count tick = 0;
	Count elapsed = 0;
	Count duration = saved.changes.empty() ? saved.timers.duration : saved.changes.front().before;
	for (const StepChange &change : saved.changes) {
		if (!duration || duration != change.before || !change.after || change.after == duration ||
				change.tick < tick || change.tick - tick > (maximum - elapsed) / duration) {
			return false;
		}
		elapsed += (change.tick - tick) * duration;
		if (change.simulated != elapsed) {
			return false;
		}
		tick = change.tick;
		duration = change.after;
	}
	return duration && duration == saved.timers.duration && saved.timers.tick >= tick &&
			saved.timers.tick - tick <= (maximum - elapsed) / duration &&
			elapsed + (saved.timers.tick - tick) * duration == saved.simulated;
}

} // namespace

StepTimeline::StepTimeline(const World &source, Count duration, Count max_ticks_per_batch) :
		StepTimeline(source, max_ticks_per_batch, std::make_unique<FixedStep>(duration, max_ticks_per_batch)) {
	timers = std::make_unique<TimerQueue>(world, *step);
}

StepTimeline::StepTimeline(const World &source, Count batch_limit, std::unique_ptr<FixedStep> clock) :
		world(source), epoch(source.epoch()), limit(batch_limit), step(std::move(clock)) {}

bool StepTimeline::valid() const {
	return epoch && epoch == world.epoch() && step->valid();
}

bool StepTimeline::drained() const {
	return valid() && !step->outstanding() && !step->remainder();
}

StepTimeline::Count StepTimeline::simulated() const {
	// Derive time from the sole clock and the last rate boundary.
	const Count base = history.empty() ? 0 : history.back().simulated;
	const Count start = history.empty() ? 0 : history.back().tick;
	return base + (step->completed() - start) * step->duration();
}

bool StepTimeline::advance(Count elapsed) {
	if (!valid()) {
		return false;
	}
	if (!step->paused()) {
		// Prior admissions already bounded outstanding and fractional time.
		const Count room = maximum - simulated() - step->outstanding() * step->duration() - step->remainder();
		if (elapsed > room) {
			return false;
		}
	}
	return step->advance(elapsed);
}

TimerId StepTimeline::schedule(StableId owner, StableId target, std::uint32_t version,
		std::uint32_t cause, Count delay) {
	if (!valid() || !reachable(simulated(), step->duration(), delay)) {
		return 0;
	}
	if (delay % step->duration() == 0) {
		return timers->schedule(owner, target, version, cause, delay / step->duration());
	}

	// Keep the exact sub-step deadline through a later rate change. Stage
	// through the queue's canonical snapshot to retain its binding checks.
	auto saved = timers->capture();
	if (!saved || saved->last_id == maximum) {
		return 0;
	}
	const TimerId id = ++saved->last_id;
	auto position = std::upper_bound(saved->pending.begin(), saved->pending.end(), delay,
			[](Count time, const PendingTimer &item) { return time < item.remaining; });
	saved->pending.insert(position, PendingTimer{ { id, owner, target, version, cause }, delay });
	auto replacement = TimerQueue::restore(world, *step, *saved);
	if (!replacement) {
		return 0;
	}
	timers = std::move(replacement);
	return id;
}

bool StepTimeline::change_step(Count duration) {
	if (!duration || !drained() || duration == step->duration()) {
		return false;
	}
	auto saved = timers->capture();
	if (!saved) {
		return false;
	}
	const Count now = simulated();
	for (const auto &item : saved->pending) {
		if (!reachable(now, duration, item.remaining)) {
			return false;
		}
	}
	auto next = FixedStep::from_completed(duration, limit, step->completed());
	if (!next) {
		return false;
	}
	if (step->paused()) {
		next->pause();
	}
	auto queue = TimerQueue::restore(world, *next, *saved);
	if (!queue) {
		return false;
	}
	history.push_back({ step->completed(), now, step->duration(), duration });
	// Publish only after staging succeeds. Retire the old queue first.
	timers = std::move(queue);
	step = std::move(next);
	return true;
}

std::optional<TimelineSnapshot> StepTimeline::capture() const {
	if (!drained()) {
		return std::nullopt;
	}
	auto saved = timers->capture();
	if (!saved) {
		return std::nullopt;
	}
	return TimelineSnapshot{ std::move(*saved), simulated(), step->paused(), history };
}

std::unique_ptr<StepTimeline> StepTimeline::restore(const World &source, Count max_ticks_per_batch,
		const TimelineSnapshot &saved) {
	if (!valid_history(saved)) {
		return nullptr;
	}
	for (const auto &item : saved.timers.pending) {
		if (!reachable(saved.simulated, saved.timers.duration, item.remaining)) {
			return nullptr;
		}
	}
	auto clock = FixedStep::from_completed(saved.timers.duration, max_ticks_per_batch, saved.timers.tick);
	if (!clock) {
		return nullptr;
	}
	std::unique_ptr<StepTimeline> result(new StepTimeline(source, max_ticks_per_batch, std::move(clock)));
	result->timers = TimerQueue::restore(source, *result->step, saved.timers);
	if (!result->timers) {
		return nullptr;
	}
	result->history = saved.changes;
	if (saved.paused) {
		result->pause();
	}
	return result;
}

} // namespace egp
