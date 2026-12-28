#pragma once

#include "fixed_step.h"
#include "world.h"

#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>
#include <span>
#include <vector>

namespace egp {

struct HearingListener {
	StableId id;
	Handle owner;
	std::uint32_t category;
	double radius;
	std::size_t budget;
};

struct HearingPulse {
	FixedStep::Count tick;
	std::uint64_t ordinal;
	StableId source;
	Handle emitter;
	std::uint32_t category;

	bool operator==(const HearingPulse &) const = default;
};

enum class HearingStatus { Hit, Miss, Truncated, Lost };

struct HearingObservation {
	FixedStep::Count tick;
	StableId listener;
	Handle owner;
	HearingStatus status;
	std::size_t examined;
	std::optional<HearingPulse> hit;

	bool operator==(const HearingObservation &) const = default;
};

// Coordinator only. Bind at a completed barrier in increasing listener ID
// order. The exact World and clock must outlive this batch.
class Hearing {
public:
	static constexpr std::size_t max_listeners = 256;
	static constexpr std::size_t max_pulses = 1024;

	[[nodiscard]] static std::unique_ptr<Hearing> bind(const World &world, const FixedStep &clock,
			std::span<const HearingListener> listeners, std::size_t shared_budget);
	static std::unique_ptr<Hearing> bind(const World &&, const FixedStep &,
			std::span<const HearingListener>, std::size_t) = delete;
	static std::unique_ptr<Hearing> bind(const World &, const FixedStep &&,
			std::span<const HearingListener>, std::size_t) = delete;
	Hearing(const Hearing &) = delete;
	Hearing &operator=(const Hearing &) = delete;

	// Once per consecutive open tick after structural and pose commits.
	// Pulses use strictly increasing positive ordinals. Invalid input leaves
	// the tick available for retry. A retired emitter is a charged miss.
	[[nodiscard]] bool observe(std::span<const HearingPulse> pulses);

	// Owned diagnostics for the latest observation, only after acknowledgement.
	[[nodiscard]] std::optional<std::vector<HearingObservation>> completed() const;

private:
	Hearing(const World &scene, const FixedStep &timer, std::span<const HearingListener> rows, std::size_t budget);

	const World &world;
	const FixedStep &clock;
	const std::uint64_t epoch;
	const std::vector<HearingListener> listeners;
	const std::size_t shared_budget;
	FixedStep::Count last;
	std::vector<HearingObservation> observations;
};

} // namespace egp
