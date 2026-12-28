#include "hearing.h"

#include <cmath>

namespace egp {

Hearing::Hearing(const World &scene, const FixedStep &timer, std::span<const HearingListener> rows,
		std::size_t budget) :
		world(scene), clock(timer), epoch(scene.epoch()), listeners(rows.begin(), rows.end()),
		shared_budget(budget), last(timer.completed()) {}

std::unique_ptr<Hearing> Hearing::bind(const World &world, const FixedStep &clock,
		std::span<const HearingListener> listeners, std::size_t shared_budget) {
	if (!clock.valid() || clock.begun() != clock.completed() || !shared_budget ||
			listeners.empty() || listeners.size() > max_listeners) {
		return nullptr;
	}
	StableId previous = 0;
	for (const auto &listener : listeners) {
		if (listener.id <= previous || world.id(listener.owner) != listener.id ||
				!listener.category || !listener.budget || !std::isfinite(listener.radius) || listener.radius < 0) {
			return nullptr;
		}
		previous = listener.id;
	}
	return std::unique_ptr<Hearing>(new Hearing(world, clock, listeners, shared_budget));
}

bool Hearing::observe(std::span<const HearingPulse> pulses) {
	const auto tick = clock.begun();
	if (world.epoch() != epoch || clock.completed() != last || tick <= last ||
			tick > clock.scheduled() || pulses.size() > max_pulses) {
		return false;
	}

	// Validate the whole bounded envelope before querying any positions.
	// A pulse staged before retirement must never follow a reused slot.
	std::uint64_t previous = 0;
	for (const auto &pulse : pulses) {
		if (pulse.tick != tick || pulse.ordinal <= previous || !pulse.source || !pulse.category ||
				pulse.emitter.epoch != epoch || !pulse.emitter.generation) {
			return false;
		}
		const auto live = world.id(pulse.emitter);
		if (live && live != pulse.source) {
			return false;
		}
		previous = pulse.ordinal;
	}

	std::size_t remaining = shared_budget;
	std::vector<HearingObservation> next;
	next.reserve(listeners.size());
	for (const auto &listener : listeners) {
		auto &result = next.emplace_back(HearingObservation{ tick, listener.id, listener.owner,
				HearingStatus::Miss, 0, std::nullopt });
		const auto origin = world.world_position(listener.owner);
		if (!origin || world.id(listener.owner) != listener.id) {
			result.status = HearingStatus::Lost;
			continue;
		}
		for (const auto &pulse : pulses) {
			if (!remaining || result.examined == listener.budget) {
				result.status = HearingStatus::Truncated;
				break;
			}
			--remaining;
			++result.examined;
			if (pulse.source == listener.id || pulse.category != listener.category) {
				continue;
			}
			const auto position = world.world_position(pulse.emitter);
			if (!position) {
				continue;
			}
			const auto distance = std::hypot(position->x - origin->x,
					position->y - origin->y, position->z - origin->z);
			if (distance <= listener.radius) {
				result.status = HearingStatus::Hit;
				result.hit = pulse;
				break;
			}
		}
	}
	observations.swap(next);
	last = tick;
	return true;
}

std::optional<std::vector<HearingObservation>> Hearing::completed() const {
	if (observations.empty() || world.epoch() != epoch || clock.completed() != last) {
		return std::nullopt;
	}
	return observations;
}

} // namespace egp
