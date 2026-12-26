#pragma once

#include "checkpoint.h"
#include "runtime_tag_policy.h"
#include "tick_schedule.h"

#include <cstddef>
#include <memory>
#include <optional>
#include <vector>

namespace egp {

// Single coordinator. The frozen registry must outlive this object. A successful
// handoff takes the caller's clock including pause, debt and partial duration.
// The caller retains the clock on failure. No retained mutable clock aliases.
class RestoredRuntime {
public:
	// Both factories require an explicit policy for configured checkpoints,
	// including zero columns. Saved data never selects capacity or declarations.
	// Resume from saved.tick alone with a fresh unpaused clock. The caller
	// supplies the time base because WorldCheckpoint holds no timing policy.
	[[nodiscard]] static std::unique_ptr<RestoredRuntime> from_checkpoint(TypeRegistry &registry,
			const WorldCheckpoint &saved, FixedStep::Count duration, FixedStep::Count max_ticks_per_batch,
			std::size_t workers, std::vector<TickSystem> systems, std::optional<TagPolicy> policy = std::nullopt);

	// For a live handoff, preserve the matching clock's full time state.
	[[nodiscard]] static std::unique_ptr<RestoredRuntime> create(TypeRegistry &registry,
			const WorldCheckpoint &saved, std::unique_ptr<FixedStep> &clock,
			std::size_t workers, std::vector<TickSystem> systems, std::optional<TagPolicy> policy = std::nullopt);

	RestoredRuntime(const RestoredRuntime &) = delete;
	RestoredRuntime &operator=(const RestoredRuntime &) = delete;

	// Between calls only. Failed dispatch is terminal and hides partial state.
	bool running() const { return pool != nullptr; }
	const FixedStep &clock() const { return *timer; }
	const World *world() const { return running() ? &scene.world() : nullptr; }
	const ComponentStore *components() const { return running() ? &scene.components() : nullptr; }
	const SparseTags *tags() const { return running() ? scene.tags() : nullptr; }
	std::optional<WorldCheckpoint> capture() const;
	void pause() { timer->pause(); }
	void resume() { timer->resume(); }
	[[nodiscard]] bool advance(FixedStep::Count elapsed);

private:
	explicit RestoredRuntime(TypeRegistry &registry) :
			scene(registry) {}

	// Join workers before destroying jobs and their captured dependencies.
	std::unique_ptr<FixedStep> timer;
	mutable CheckpointScene scene; // CheckpointScene only provides non-const accessors.
	std::unique_ptr<SystemGraph> graph;
	std::unique_ptr<Scheduler> pool;
};

} // namespace egp
