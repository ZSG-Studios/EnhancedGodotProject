#pragma once

#include "standalone.h"

#include <atomic>
#include <string>
#include <vector>

namespace egp {

// One attempt on one coordinator. Only request_stop may be called from
// callbacks or another thread. Dependencies must outlive shutdown.
class DedicatedRuntime {
public:
	DedicatedRuntime(std::vector<std::string> required, std::vector<Lifecycle::Service> providers);
	~DedicatedRuntime();
	DedicatedRuntime(const DedicatedRuntime &) = delete;
	DedicatedRuntime &operator=(const DedicatedRuntime &) = delete;

	// Supply the entire scene through draft, leaving config.scene empty.
	[[nodiscard]] bool start(const documents::Draft &draft, const documents::Key &root, RuntimeConfig config);
	// Acquire providers first. A cancelled or refused attachment unwinds startup.
	[[nodiscard]] bool start_with_physics(const documents::Draft &draft, const documents::Key &root,
			RuntimeConfig config, const PhysicsFactory &make);
	// True means the batch succeeded, even if a stop arrived during it.
	[[nodiscard]] bool advance(FixedStep::Count elapsed);
	void request_stop() noexcept { requested.store(true); }
	void stop() noexcept;

	bool running() const { return session.running(); }
	bool clean_exit() const { return started && providers.state() == Lifecycle::State::Stopped; }
	// Live views only, between coordinator calls.
	const World *world() const { return session.world(); }
	[[nodiscard]] std::optional<StandaloneOutcome> outcome() const { return session.outcome(); }

private:
	bool start_impl(const documents::Draft &draft, const documents::Key &root,
			RuntimeConfig config, const PhysicsFactory *make);

	std::atomic<bool> requested{ false };
	bool started = false;
	Lifecycle providers;
	Standalone session;
};

} // namespace egp
