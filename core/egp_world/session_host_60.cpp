#include "session_host_60.h"

#include <limits>
#include <utility>

namespace egp {

bool SessionHost60::start(const documents::Draft &draft, const documents::Key &root, RuntimeConfig config) {
	config.duration = duration;
	return host.start(draft, root, std::move(config), 0);
}

bool SessionHost60::start_cooked(const documents::CookedScene &product, RuntimeConfig config) {
	config.duration = duration;
	return host.start_cooked(product, std::move(config), 0);
}

bool SessionHost60::start_batch(const documents::Draft &draft, const documents::Key &root, RuntimeConfig config) {
	config.duration = duration;
	return host.start_batch(draft, root, std::move(config), 0);
}

bool SessionHost60::start_cooked_batch(const documents::CookedScene &product, RuntimeConfig config) {
	config.duration = duration;
	return host.start_cooked_batch(product, std::move(config), 0);
}

bool SessionHost60::begin_us(std::uint64_t raw) {
	if (!host.running() || watermark) {
		return false;
	}
	watermark = raw;
	return true;
}

std::optional<FixedStep::Count> SessionHost60::timestamp(std::uint64_t raw) const {
	if (!host.running() || !watermark || raw < *watermark) {
		return std::nullopt;
	}
	if (paused) {
		return stamp;
	}

	// Scale only the active interval, never the platform's absolute uptime.
	constexpr FixedStep::Count units_per_us = 3;
	static_assert(units_per_us * 1'000'000 == units_per_second && duration * 60 == units_per_second);
	const auto delta = raw - *watermark;
	if (delta > ((std::numeric_limits<FixedStep::Count>::max)() - stamp) / units_per_us) {
		return std::nullopt;
	}
	return stamp + delta * units_per_us;
}

bool SessionHost60::outer_update_us(std::uint64_t raw) {
	const auto next = timestamp(raw);
	if (!next) {
		return false;
	}
	if (paused) {
		watermark = raw;
		return false;
	}

	const auto before = host.last_update();
	if (before == (std::numeric_limits<std::uint64_t>::max)()) {
		return false;
	}
	const bool advanced = host.outer_update(*next);
	// Admission consumes the interval even when the dispatched update fails.
	if (host.last_update() == before + 1) {
		watermark = raw;
		stamp = *next;
	}
	return advanced;
}

bool SessionHost60::pause_solo_us(std::uint64_t raw) {
	if (paused) {
		return false;
	}
	const auto next = timestamp(raw);
	if (!next) {
		return false;
	}
	// Keep the active gap since the last update for the first resumed pass.
	stamp = *next;
	watermark = raw;
	paused = true;
	return true;
}

bool SessionHost60::resume_solo_us(std::uint64_t raw) {
	if (!paused || !timestamp(raw)) {
		return false;
	}
	watermark = raw;
	paused = false;
	return true;
}

} // namespace egp
