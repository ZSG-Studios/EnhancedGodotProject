#include "hearing_feed.h"

#include <cstdint>
#include <limits>

namespace egp {

struct HearingFeed::State {
	State(const World &scene, const FixedStep &timer, std::unique_ptr<Hearing> batch) :
			world(scene), clock(timer), epoch(scene.epoch()), hearing(std::move(batch)), last(timer.completed()) {}

	bool at_barrier() const {
		return world.epoch() == epoch && clock.begun() == last && clock.completed() == last;
	}

	const World &world;
	const FixedStep &clock;
	const std::uint64_t epoch;
	std::unique_ptr<Hearing> hearing;
	FixedStep::Count last;
	std::optional<std::vector<HearingPulse>> pending;
};

bool HearingFeed::stage(std::span<const HearingPulse> pulses) const {
	const auto state = view.lock();
	if (!state || !state->at_barrier() || state->pending || pulses.size() > Hearing::max_pulses ||
			state->last == (std::numeric_limits<FixedStep::Count>::max)()) {
		return false;
	}

	// Require live identity now. The graph may retire this exact generation
	// before observation, in which case Hearing charges a miss.
	const auto due = state->last + 1;
	std::uint64_t previous = 0;
	for (const auto &pulse : pulses) {
		if (pulse.tick != due || pulse.ordinal <= previous || !pulse.category || !pulse.source ||
				state->world.id(pulse.emitter) != pulse.source) {
			return false;
		}
		previous = pulse.ordinal;
	}
	state->pending.emplace(pulses.begin(), pulses.end());
	return true;
}

std::optional<std::vector<HearingObservation>> HearingFeed::completed() const {
	const auto state = view.lock();
	if (!state || !state->at_barrier()) {
		return std::nullopt;
	}
	return state->hearing->completed();
}

std::optional<HearingFeedOwner> HearingFeedOwner::bind(const World &world, const FixedStep &clock,
		std::span<const HearingListener> listeners, std::size_t shared_budget) {
	auto batch = Hearing::bind(world, clock, listeners, shared_budget);
	if (!batch) {
		return std::nullopt;
	}
	return HearingFeedOwner(std::make_shared<State>(world, clock, std::move(batch)),
			[](State &state, const World &scene, const FixedStep &timer) {
				if (&scene != &state.world || &timer != &state.clock) {
					return false;
				}
				std::span<const HearingPulse> pulses;
				if (state.pending) {
					pulses = *state.pending;
				}
				if (!state.hearing->observe(pulses)) {
					return false;
				}
				state.pending.reset();
				state.last = timer.begun();
				return true;
			});
}

} // namespace egp
