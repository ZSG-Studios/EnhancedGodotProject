#pragma once

#include "documents.h"
#include "physics_participant.h"
#include "world_runtime.h"

#include <cstdint>
#include <functional>
#include <memory>
#include <optional>

namespace egp {

// Resolve handles in the actual started scene. Do not retain this view or
// reenter the coordinator. Dependencies of the result must outlive shutdown.
using PhysicsFactory = std::function<std::unique_ptr<PhysicsParticipant>(const World &)>;

struct StandaloneOutcome {
	FixedStep::Count scheduled;
	FixedStep::Count completed;
	FixedStep::Count outstanding;
	FixedStep::Count remainder;
	std::uint64_t state_hash;
};

// One coordinator owns the simulation. WorldRuntime owns the only tick loop
// and releases its services in reverse order on stop or destruction.
class Standalone {
public:
	// The draft supplies the entire initial scene, including the selected
	// top-level object. Leave config.scene empty. No authoring data is borrowed
	// after startup. Dependencies captured by systems must outlive shutdown.
	[[nodiscard]] bool start(const documents::Draft &draft, const documents::Key &root, RuntimeConfig config);
	// Required attachment before the first advance. Failure closes the new session.
	[[nodiscard]] bool start_with_physics(const documents::Draft &draft, const documents::Key &root,
			RuntimeConfig config, const PhysicsFactory &make);

	// One batch per call, in the same units as config.duration. Zero elapsed
	// drains existing debt. On failure check running() before retrying.
	[[nodiscard]] bool advance(FixedStep::Count elapsed) { return runtime.advance(elapsed); }
	bool running() const { return runtime.running(); }
	void stop() noexcept { runtime.stop(); }

	// Copy the last live outcome before stopping. Borrow World only between calls.
	[[nodiscard]] std::optional<StandaloneOutcome> outcome() const;
	const World *world() const { return runtime.world(); }

private:
	WorldRuntime runtime;
};

} // namespace egp
