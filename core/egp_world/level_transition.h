#pragma once

#include "cell_lifecycle.h"
#include "cell_resume.h"
#include "fixed_step.h"

#include <cstddef>
#include <cstdint>
#include <map>
#include <memory>
#include <optional>
#include <vector>

namespace egp {

struct RuntimeTags;
struct TagPolicy;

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
	// Explicit destination only. The active level supplies no generator defaults.
	[[nodiscard]] Ticket prepare_bound(terrain::GeneratorBinding destination, const documents::Draft &draft,
			std::vector<documents::Cell> cells, const ComponentSnapshot &components = {},
			const RuntimeTags *initial = nullptr, const CellLinkPlan *plan = nullptr);
	// Configure and seed only the private candidate, including an empty policy.
	[[nodiscard]] Ticket prepare_tagged(const documents::Draft &draft, std::vector<documents::Cell> cells,
			const RuntimeTags &tags, const ComponentSnapshot &components = {});
	// Both endpoints must be initially resident. Link policy belongs to the level.
	[[nodiscard]] Ticket prepare_linked(const documents::Draft &draft, std::vector<documents::Cell> cells,
			const ComponentSnapshot &components, const CellLinkPlan &plan, const RuntimeTags *initial = nullptr);
	[[nodiscard]] Ticket prepare_resume_linked(const LevelResume &saved, const CellLinkPlan &expected,
			const TagPolicy *policy = nullptr);
	[[nodiscard]] bool deactivate_for_resume_with_links(documents::Cell cell, const TypeDescriptor *scalar = nullptr);
	[[nodiscard]] bool activate_for_resume_with_links(std::uint64_t expected_epoch, documents::Cell cell,
			CellLifecycle::Ticket ticket, const TypeDescriptor *scalar = nullptr);
	[[nodiscard]] CellLinkResult resolve_link(Handle source, TypeId type, documents::Field field) const;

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
	// Configured groups require tagged completion even when no pairs departed.
	// Null permits no departing components. Otherwise supply the same opaque
	// descriptor on both calls, independently of which members carry tags.
	[[nodiscard]] bool deactivate_for_resume_with_tags(documents::Cell cell, const TypeDescriptor *scalar = nullptr);
	[[nodiscard]] bool activate_for_resume_with_tags(std::uint64_t expected_epoch, documents::Cell cell,
			CellLifecycle::Ticket ticket, const TypeDescriptor *scalar = nullptr);
	[[nodiscard]] std::optional<LevelResume> capture_resume() const;
	[[nodiscard]] Ticket prepare_resume(const LevelResume &saved);
	[[nodiscard]] Ticket prepare_resume_tagged(const LevelResume &saved, const TagPolicy &policy);
	// The independent destination binding must match the saved World exactly.
	[[nodiscard]] Ticket prepare_resume_bound(terrain::GeneratorBinding destination, const LevelResume &saved,
			const TagPolicy *policy = nullptr, const CellLinkPlan *expected = nullptr);
	// Direct completion also covers tagged preparation. Publisher tickets remain private.
	[[nodiscard]] bool cancel(Ticket ticket);
	[[nodiscard]] bool publish(Ticket ticket);

	// Borrowed until successful publication. Only this coordinator replaces levels.
	documents::Instance instance() const;
	World *world();
	ComponentStore *components();
	CellLifecycle *cells();
	const SparseTags *tags() const;
	// Mutate only at a completed barrier with capacity reserved for dormant pairs.
	[[nodiscard]] bool set_tag(Handle owner, TagId tag, bool present);
	std::optional<WorldCheckpoint> capture() const;

	// Borrow at a completed barrier only. Settle any staged replacement first.
	const FixedStep *action_clock() const { return !pending && at_boundary() ? &clock : nullptr; }

private:
	friend class documents::AuthoringPublisher;
	[[nodiscard]] Ticket prepare_resident_for(const documents::AuthoringPublisher *owner,
			const documents::Draft &draft, const WorldCheckpoint &image, documents::Cell cell);
	[[nodiscard]] Ticket prepare_for(const documents::AuthoringPublisher *owner, const documents::Draft &draft,
			std::vector<documents::Cell> cells, const ComponentSnapshot &components, const RuntimeTags *initial = nullptr,
			const CellLinkPlan *plan = nullptr, const terrain::GeneratorBinding *destination = nullptr);
	Ticket prepare_resume_impl(const LevelResume &saved, const TagPolicy *policy, const CellLinkPlan *expected = nullptr,
			const terrain::GeneratorBinding *destination = nullptr);
	[[nodiscard]] bool cancel_for(const documents::AuthoringPublisher *owner, Ticket ticket);
	[[nodiscard]] bool publish_for(const documents::AuthoringPublisher *owner, Ticket ticket);

	struct Level {
		const documents::Draft pinned;
		std::shared_ptr<const CellLinkPlan> plan;
		std::map<documents::Cell, LevelResume::Unload> evidence;
		CheckpointScene scene;
		std::optional<CellLifecycle> cells; // Destroy before the World it references.

		Level(TypeRegistry &types, const documents::Draft &draft);
		Level(TypeRegistry &types, const documents::Draft &draft, terrain::GeneratorBinding binding);
	};

	bool unload_for_resume(documents::Cell cell, bool preserve_pose, const TypeDescriptor *scalar = nullptr,
			bool tagged = false, bool linked = false);
	bool activate_payload(std::uint64_t expected_epoch, documents::Cell cell, CellLifecycle::Ticket ticket,
			const TypeDescriptor *scalar, bool tagged, bool linked = false);
	static bool valid_links(const Level &level, const WorldCheckpoint &image, const LevelResume::Groups &states);
	static bool required_targets(const Level &level, const CellLifecycle::Group *changing = nullptr);
	static std::optional<LevelResume::Groups> resume_groups(Level &level, const WorldCheckpoint &image,
			const CellLifecycle::Group *completing = nullptr, std::size_t *dormant_count = nullptr);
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
