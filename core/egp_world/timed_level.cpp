#include "timed_level.h"

#include <utility>

namespace egp {

TimedLevelCheckpoint::TimedLevelCheckpoint(const LevelResume &saved, TimerSnapshot timers) :
		level(saved), queue(std::move(timers)) {}

TimedLevel::TimedLevel(TypeRegistry &types, std::unique_ptr<FixedStep> step) :
		clock(std::move(step)), level(types, *clock) {}

std::unique_ptr<TimedLevel> TimedLevel::start(TypeRegistry &types, const documents::Draft &draft,
		std::vector<documents::Cell> cells, const ComponentSnapshot &rows, const CellLinkPlan &plan,
		FixedStep::Count duration, FixedStep::Count completed, const RuntimeTags *initial) {
	auto step = FixedStep::from_completed(duration, 1, completed);
	if (!step) {
		return nullptr;
	}
	auto result = std::unique_ptr<TimedLevel>(new TimedLevel(types, std::move(step)));
	auto &level = result->level;
	const auto ticket = level.prepare_linked(draft, std::move(cells), rows, plan, initial);
	if (!ticket || !level.publish(ticket)) {
		return nullptr;
	}
	result->queue = std::make_unique<TimerQueue>(*level.world(), *result->clock);
	return result;
}

std::unique_ptr<TimedLevel> TimedLevel::restore(TypeRegistry &types, const TimedLevelCheckpoint &saved,
		const CellLinkPlan &expected, const TagPolicy *policy) {
	if (saved.level.tick() != saved.queue.tick) {
		return nullptr;
	}
	auto step = FixedStep::from_completed(saved.queue.duration, 1, saved.level.tick());
	if (!step) {
		return nullptr;
	}
	auto result = std::unique_ptr<TimedLevel>(new TimedLevel(types, std::move(step)));
	auto &level = result->level;
	const auto ticket = level.prepare_resume_linked(saved.level, expected, policy);
	if (!ticket || !level.publish(ticket)) {
		return nullptr;
	}
	// Publication is still private. Bind only on the final World and verify
	// the full ordered queue, even when only the ID watermark survives.
	result->queue = TimerQueue::restore(*level.world(), *result->clock, saved.queue);
	if (!result->queue || result->queue->capture() != saved.queue) {
		return nullptr;
	}
	return result;
}

bool TimedLevel::settled() const {
	return !polling && level.action_clock() == clock.get() && !clock->outstanding() && !clock->remainder();
}

Handle TimedLevel::find(StableId id) {
	return settled() ? level.world()->find(id) : Handle{};
}

CellLinkResult TimedLevel::resolve_link(Handle source, TypeId type, documents::Field field) const {
	if (!settled()) {
		return CellLinkFailure::Missing;
	}
	return level.resolve_link(source, type, field);
}

std::optional<WorldCheckpoint> TimedLevel::snapshot() const {
	return settled() ? level.capture() : std::nullopt;
}

std::optional<TimedLevelCheckpoint> TimedLevel::capture() const {
	if (!settled()) {
		return std::nullopt;
	}
	const auto saved = level.capture_resume();
	auto timers = queue->capture();
	if (!saved || !timers || saved->tick() != timers->tick || timers->tick != clock->completed() ||
			timers->duration != clock->duration()) {
		return std::nullopt;
	}
	return TimedLevelCheckpoint(*saved, std::move(*timers));
}

bool TimedLevel::unload(documents::Cell cell, const TypeDescriptor *scalar) {
	if (!settled() || !level.deactivate_for_resume_with_links(cell, scalar)) {
		return false;
	}
	// No elapsed time since the last drain. Discard retired bindings now,
	// before a same-tick return can expose new handles for the same IDs.
	polling = true;
	const auto due = queue->poll();
	if (!due || !due->empty()) {
		return false;
	}
	polling = false;
	return true;
}

bool TimedLevel::reload(documents::Cell cell, const TypeDescriptor *scalar) {
	if (!settled()) {
		return false;
	}
	auto &cells = *level.cells();
	const auto ticket = cells.prepare(cell);
	if (!ticket) {
		return false;
	}
	struct Request {
		CellLifecycle &cells;
		CellLifecycle::Ticket ticket;
		~Request() {
			if (ticket) {
				(void)cells.cancel(ticket);
			}
		}
	} request{ cells, ticket };
	if (!level.activate_for_resume_with_links(level.world()->epoch(), cell, ticket, scalar)) {
		return false;
	}
	request.ticket = 0;
	return true;
}

TimerId TimedLevel::schedule(Handle owner, Handle target, std::uint32_t version,
		std::uint32_t cause, FixedStep::Count delay_ticks) {
	if (!settled()) {
		return 0;
	}
	const auto &world = *level.world();
	return queue->schedule(world.id(owner), world.id(target), version, cause, delay_ticks);
}

bool TimedLevel::cancel(TimerId id) {
	return settled() && queue->cancel(id);
}

std::optional<std::vector<TimerEvent>> TimedLevel::advance_one() {
	if (!settled() || !clock->advance(clock->duration())) {
		return std::nullopt;
	}
	const auto tick = clock->begin_tick();
	if (!tick || !clock->complete_tick(tick)) {
		return std::nullopt;
	}
	// A failed or throwing poll must not allow another step or checkpoint.
	polling = true;
	auto due = queue->poll();
	if (due) {
		polling = false;
	}
	return due;
}

} // namespace egp
