#pragma once

#include "cell_lifecycle.h"
#include "checkpoint.h"
#include "fixed_step.h"

#include <cstdint>
#include <memory>
#include <optional>
#include <vector>

namespace egp {

// One coordinator. Both providers outlive the levels. Publish only after
// draining all jobs and readers of the old level at a structural barrier.
class LevelTransition {
public:
	using Ticket = std::uint64_t;

	LevelTransition(TypeRegistry &registry, FixedStep &clock);
	LevelTransition(const LevelTransition &) = delete;
	LevelTransition &operator=(const LevelTransition &) = delete;

	// Zero rejects admission. One outstanding ticket, scoped to its completed tick.
	[[nodiscard]] Ticket prepare(const documents::Draft &draft, std::vector<documents::Cell> cells,
			const ComponentSnapshot &components = {});
	[[nodiscard]] bool cancel(Ticket ticket);
	[[nodiscard]] bool publish(Ticket ticket);

	// Borrowed until successful publication. Only this coordinator replaces levels.
	documents::Instance instance() const;
	World *world();
	ComponentStore *components();
	CellLifecycle *cells();
	std::optional<WorldCheckpoint> capture() const;

private:
	struct Level {
		documents::Instance instance;
		CheckpointScene scene;
		CellLifecycle cells; // Destroy before the World it references.

		Level(TypeRegistry &types, const documents::Draft &draft);
	};

	bool at_boundary() const;
	std::uint64_t active_epoch() const;

	TypeRegistry &registry;
	const FixedStep &clock;
	std::unique_ptr<Level> active;
	std::unique_ptr<Level> pending;
	FixedStep::Count prepared_tick = 0;
	std::uint64_t source_epoch = 0;
};

} // namespace egp
