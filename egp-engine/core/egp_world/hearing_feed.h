#pragma once

#include "hearing.h"

#include <cstddef>
#include <memory>
#include <optional>
#include <span>
#include <utility>
#include <vector>

namespace egp {

// Coordinator only, between advances. All copies share one next-tick slot.
// Neither a feed nor an observation copy keeps the session alive.
class HearingFeed {
public:
	[[nodiscard]] bool stage(std::span<const HearingPulse> pulses) const;
	[[nodiscard]] std::optional<std::vector<HearingObservation>> completed() const;

private:
	friend class HearingFeedOwner;
	struct State;
	explicit HearingFeed(const std::shared_ptr<State> &owner) : view(owner) {}

	std::weak_ptr<State> view;
};

// Keep this single owner in the behavior batch. Destroy it before the bound
// World and clock. Only the opt-in installer needs the concrete hearing units.
class HearingFeedOwner {
public:
	[[nodiscard]] static std::optional<HearingFeedOwner> bind(const World &world, const FixedStep &clock,
			std::span<const HearingListener> listeners, std::size_t shared_budget);
	static std::optional<HearingFeedOwner> bind(const World &&, const FixedStep &,
			std::span<const HearingListener>, std::size_t) = delete;
	static std::optional<HearingFeedOwner> bind(const World &, const FixedStep &&,
			std::span<const HearingListener>, std::size_t) = delete;

	HearingFeedOwner(const HearingFeedOwner &) = delete;
	HearingFeedOwner &operator=(const HearingFeedOwner &) = delete;
	HearingFeedOwner(HearingFeedOwner &&) noexcept = default;
	HearingFeedOwner &operator=(HearingFeedOwner &&) noexcept = default;

	[[nodiscard]] HearingFeed feed() const { return HearingFeed(state); }

	// Invoke once after pose commit and before sequence traversal. The indirect
	// call keeps disabled sequence consumers free of concrete hearing symbols.
	[[nodiscard]] bool tick(const World &world, const FixedStep &clock) {
		return state && dispatch(*state, world, clock);
	}

private:
	using State = HearingFeed::State;
	using Dispatch = bool (*)(State &, const World &, const FixedStep &);
	HearingFeedOwner(std::shared_ptr<State> owner, Dispatch step) :
			state(std::move(owner)), dispatch(step) {}

	std::shared_ptr<State> state;
	Dispatch dispatch;
};

} // namespace egp
