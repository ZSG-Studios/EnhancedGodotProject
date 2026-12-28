#include "timers.h"

#include <algorithm>
#include <limits>
#include <set>
#include <tuple>

namespace egp {
namespace {

using Count = FixedStep::Count;
constexpr Count max_count = (std::numeric_limits<Count>::max)();

bool earlier(const PendingTimer &a, const PendingTimer &b) {
	return std::tie(a.remaining, a.event.id) < std::tie(b.remaining, b.event.id);
}

bool fits(Count remaining, Count duration, Count tick) {
	// Round up to the first completed barrier at or after the deadline.
	return remaining && duration && 1 + (remaining - 1) / duration <= max_count - tick;
}

} // namespace

TimerQueue::TimerQueue(const World &p_world, const FixedStep &p_clock) :
		world(p_world), clock(p_clock), epoch(world.epoch()), tick(clock.completed()) {}

bool TimerQueue::at_boundary() const {
	return epoch && world.epoch() == epoch && clock.valid() &&
			clock.begun() == clock.completed() && clock.completed() >= tick;
}

bool TimerQueue::live(const Entry &entry) const {
	return world.alive(entry.owner) && world.alive(entry.target);
}

bool TimerQueue::insert(PendingTimer timer) {
	const TimerEvent &event = timer.event;
	Entry entry{ timer, world.find(event.owner), world.find(event.target) };
	if (!event.version || !event.cause || !live(entry) || !fits(timer.remaining, clock.duration(), tick)) {
		return false;
	}
	auto position = std::lower_bound(entries.begin(), entries.end(), timer,
			[](const Entry &item, const PendingTimer &key) { return earlier(item.timer, key); });
	entries.insert(position, entry);
	return true;
}

TimerId TimerQueue::schedule(StableId owner, StableId target, std::uint32_t version,
		std::uint32_t cause, Count delay_ticks) {
	if (!at_boundary() || tick != clock.completed() || last_id == max_count ||
			!delay_ticks || delay_ticks > max_count / clock.duration()) {
		return 0;
	}
	if (!insert({ { last_id + 1, owner, target, version, cause }, delay_ticks * clock.duration() })) {
		return 0;
	}
	return ++last_id;
}

bool TimerQueue::cancel(TimerId id) {
	return at_boundary() && std::erase_if(entries, [id](const Entry &item) { return item.timer.event.id == id; }) != 0;
}

std::size_t TimerQueue::cancel_owner(StableId owner) {
	if (!at_boundary()) {
		return 0;
	}
	return std::erase_if(entries, [owner](const Entry &item) { return item.timer.event.owner == owner; });
}

std::optional<std::vector<TimerEvent>> TimerQueue::poll() {
	if (!at_boundary()) {
		return std::nullopt;
	}
	const Count steps = clock.completed() - tick;
	const Count duration = clock.duration();
	// Saturation expires every representable delay even after a large jump.
	const Count elapsed = steps > max_count / duration ? max_count : steps * duration;
	std::vector<TimerEvent> due;
	for (const Entry &entry : entries) {
		if (entry.timer.remaining > elapsed) {
			break;
		}
		if (live(entry)) {
			due.push_back(entry.timer.event);
		}
	}

	// Allocate all results before consuming any timers.
	std::erase_if(entries, [&](const Entry &entry) { return entry.timer.remaining <= elapsed || !live(entry); });
	for (Entry &entry : entries) {
		entry.timer.remaining -= elapsed;
	}
	tick = clock.completed();
	return due;
}

std::optional<TimerSnapshot> TimerQueue::capture() const {
	if (!at_boundary() || tick != clock.completed()) {
		return std::nullopt;
	}
	TimerSnapshot saved{ tick, clock.duration(), last_id, {} };
	for (const Entry &entry : entries) {
		if (live(entry)) {
			saved.pending.push_back(entry.timer);
		}
	}
	return saved;
}

std::unique_ptr<TimerQueue> TimerQueue::restore(const World &world, const FixedStep &clock, const TimerSnapshot &saved) {
	auto candidate = std::make_unique<TimerQueue>(world, clock);
	if (!candidate->at_boundary() || !saved.duration) {
		return nullptr;
	}
	std::set<TimerId> ids;
	const PendingTimer *previous = nullptr;
	for (const PendingTimer &timer : saved.pending) {
		const TimerId id = timer.event.id;
		if (!id || id > saved.last_id || !ids.insert(id).second || (previous && !earlier(*previous, timer)) ||
				!fits(timer.remaining, saved.duration, saved.tick) || !candidate->insert(timer)) {
			return nullptr;
		}
		previous = &timer;
	}
	candidate->last_id = saved.last_id;
	return candidate;
}

} // namespace egp
