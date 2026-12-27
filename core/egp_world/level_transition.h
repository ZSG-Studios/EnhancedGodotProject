#pragma once

#include "cell_lifecycle.h"
#include "cell_resume.h"
#include "fixed_step.h"

#include <cstdint>
#include <map>
#include <memory>
#include <optional>
#include <vector>

namespace egp {

namespace documents {
class AuthoringPublisher;
}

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
	// Opt-in recovery at a completed barrier. Only an empty coordinator may
	// prepare a saved level. Use the same cancel/publish protocol as prepare.
	[[nodiscard]] bool deactivate_for_resume(documents::Cell cell);
	// Preserve only placed-root translations for the next successful cell reload.
	[[nodiscard]] bool deactivate_for_resume_with_pose(documents::Cell cell);
	// Trusted caller declares one exact StableId schema opaque on both calls.
	// A link is indistinguishable by kind alone. Never select one as scalar.
	[[nodiscard]] bool deactivate_for_resume_with_scalar(documents::Cell cell, const TypeDescriptor &scalar);
	[[nodiscard]] bool activate_for_resume_with_scalar(std::uint64_t expected_epoch, documents::Cell cell,
			CellLifecycle::Ticket ticket, const TypeDescriptor &scalar);
	[[nodiscard]] std::optional<LevelResume> capture_resume() const;
	[[nodiscard]] Ticket prepare_resume(const LevelResume &saved);
	// Direct completion applies only to direct prepare and prepare_resume.
	[[nodiscard]] bool cancel(Ticket ticket);
	[[nodiscard]] bool publish(Ticket ticket);

	// Borrowed until successful publication. Only this coordinator replaces levels.
	documents::Instance instance() const;
	World *world();
	ComponentStore *components();
	CellLifecycle *cells();
	std::optional<WorldCheckpoint> capture() const;

	// Borrow at a completed barrier only. Settle any staged replacement first.
	const FixedStep *action_clock() const { return !pending && at_boundary() ? &clock : nullptr; }

private:
	friend class documents::AuthoringPublisher;
	[[nodiscard]] Ticket prepare_for(const documents::AuthoringPublisher *owner, const documents::Draft &draft,
			std::vector<documents::Cell> cells, const ComponentSnapshot &components);
	[[nodiscard]] bool cancel_for(const documents::AuthoringPublisher *owner, Ticket ticket);
	[[nodiscard]] bool publish_for(const documents::AuthoringPublisher *owner, Ticket ticket);

	struct Level {
		const documents::Draft pinned;
		std::map<documents::Cell, LevelResume::Unload> evidence;
		CheckpointScene scene;
		std::optional<CellLifecycle> cells; // Destroy before the World it references.

		Level(TypeRegistry &types, const documents::Draft &draft);
	};

	bool unload_for_resume(documents::Cell cell, bool preserve_pose, const TypeDescriptor *scalar = nullptr);
	static std::optional<LevelResume::Groups> resume_groups(Level &level, const WorldCheckpoint &image,
			const CellLifecycle::Group *completing = nullptr);
	bool at_boundary() const;
	std::uint64_t active_epoch() const;

	TypeRegistry &registry;
	const FixedStep &clock;
	std::unique_ptr<Level> active;
	std::unique_ptr<Level> pending;
	// Identity only. The nonmoving publisher cancels outstanding work on destruction.
	const documents::AuthoringPublisher *pending_owner = nullptr;
	FixedStep::Count prepared_tick = 0;
	std::uint64_t source_epoch = 0;
};

} // namespace egp
