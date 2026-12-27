#pragma once

#include "session_host.h"

#include <cstdint>
#include <memory>
#include <optional>

namespace egp {

// Single coordinator. Supply monotonic microseconds only from the outer loop.
// The host owns update admission and FixedStep owns all simulation debt.
class SessionHost60 {
public:
	static constexpr FixedStep::Count units_per_second = 3'000'000;
	static constexpr FixedStep::Count duration = 50'000;

	// Ordinary launches set config.duration and retain the host's capacity-one rule.
	[[nodiscard]] bool start(const documents::Draft &draft, const documents::Key &root, RuntimeConfig config);
	[[nodiscard]] bool start_cooked(const documents::CookedScene &product, RuntimeConfig config);

	// Explicit batch mode keeps the configured tick cap and the same update path.
	[[nodiscard]] bool start_batch(const documents::Draft &draft, const documents::Key &root, RuntimeConfig config);
	[[nodiscard]] bool start_cooked_batch(const documents::CookedScene &product, RuntimeConfig config);

	// Set the origin once after successful launch, without admitting an update.
	[[nodiscard]] bool begin_us(std::uint64_t raw);
	// Equal readings may drain debt. While paused, ordered readings only move
	// the raw watermark and return false. Check last_update() for admission.
	[[nodiscard]] bool outer_update_us(std::uint64_t raw);
	[[nodiscard]] bool pause_solo_us(std::uint64_t raw);
	[[nodiscard]] bool resume_solo_us(std::uint64_t raw);

	bool running() const { return host.running(); }
	std::uint64_t last_update() const { return host.last_update(); }
	std::optional<StandaloneOutcome> outcome() const { return host.outcome(); }
	std::shared_ptr<const SessionSample> latest() const { return host.latest(); }
	// Null outside batch mode or before success. An empty batch leaves latest() intact.
	std::shared_ptr<const SessionBatch> latest_batch() const { return host.latest_batch(); }
	void stop() noexcept { host.stop(); }

private:
	[[nodiscard]] std::optional<FixedStep::Count> timestamp(std::uint64_t raw) const;

	std::optional<std::uint64_t> watermark;
	FixedStep::Count stamp = 0;
	bool paused = false;
	SessionHost host;
};

} // namespace egp
