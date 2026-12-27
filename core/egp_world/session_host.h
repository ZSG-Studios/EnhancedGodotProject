#pragma once

#include "session_pump.h"

#include <cstdint>
#include <memory>
#include <optional>

namespace egp {

// One coordinator and one launch attempt per session. Baseline and now are
// absolute monotonic timestamps in the same integer units as config.duration.
// Only the normal outer loop calls outer_update, once after draining events.
// A second sequential call is a new update even at the same timestamp.
class SessionHost {
public:
	SessionHost() = default;
	SessionHost(const SessionHost &) = delete;
	SessionHost &operator=(const SessionHost &) = delete;

	[[nodiscard]] bool start(const documents::Draft &draft, const documents::Key &root, RuntimeConfig config, FixedStep::Count baseline);
	[[nodiscard]] bool start_cooked(const documents::CookedScene &product, RuntimeConfig config, FixedStep::Count baseline);

	// Explicit batch mode keeps the configured tick cap and the same update path.
	[[nodiscard]] bool start_batch(const documents::Draft &draft, const documents::Key &root, RuntimeConfig config, FixedStep::Count baseline);
	[[nodiscard]] bool start_cooked_batch(const documents::CookedScene &product, RuntimeConfig config, FixedStep::Count baseline);

	// A dispatched update consumes its interval and ID even on pump failure.
	// Equal timestamps can drain existing debt without scheduling more time.
	[[nodiscard]] bool outer_update(FixedStep::Count now);
	bool running() const { return session.running(); }
	std::uint64_t last_update() const { return session.last_update(); }
	std::optional<StandaloneOutcome> outcome() const { return session.outcome(); }

	// Redraws only retain a completed sample. Copies outlive the host.
	std::shared_ptr<const SessionSample> latest() const { return session.latest(); }

	// Stop or destroy between calls only. SessionPump also stops on destruction.
	// Null outside batch mode or before success. An empty batch leaves latest() intact.
	std::shared_ptr<const SessionBatch> latest_batch() const { return session.latest_batch(); }
	void stop() noexcept { session.stop(); }

private:
	FixedStep::Count previous = 0;
	SessionPump session;
};

} // namespace egp
