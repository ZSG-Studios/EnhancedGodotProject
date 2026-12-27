#pragma once

#include "cell_link_inputs.h"
#include "core/egp_world/cell_link_values.h"
#include "core/egp_world/runtime_tag_policy.h"

#include <array>
#include <cstdint>
#include <initializer_list>
#include <optional>
#include <vector>

namespace egp::native_world_test::cell_link_recovery_cases {

namespace f = cell_cases;
namespace input = cell_link_inputs;
inline constexpr documents::Field field{ 73 };
inline constexpr TagId a{ 51 }, b{ 52 };

struct Saved {
	LevelResume proof;
	WorldCheckpoint resident;
	WorldCheckpoint east_only;
	WorldCheckpoint dormant;
	Handle source;
	Handle target;
};

inline std::optional<Saved> unload(bool enabled, const RuntimeTags *initial) {
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	const documents::Draft draft(f::fixture_scene(), f::west_root);
	const auto refs = input::endpoints(draft);
	if (!clock || !input::register_types(types) || !refs) {
		return std::nullopt;
	}
	LevelTransition level(types, *clock);
	const CellLinkPlan plan{ refs->entry, { input::reference_id, field, LinkRequirement::Required },
		{ { refs->source, refs->target } } };
	// Equal payloads, opposite switches. Only 42 is an opaque scalar.
	auto rows = input::seeds(ComponentSwitch{ !enabled });
	rows.front().rows.front().activation = ComponentSwitch{ enabled };
	const auto epoch = level.prepare_linked(draft, { f::west, f::east }, rows, plan, initial);
	if (!epoch || !level.publish(epoch) || !level.world()) {
		return std::nullopt;
	}
	const auto source = level.world()->find(f::west_child), target = level.world()->find(f::east_child);
	const auto resident = level.capture();
	if (!resident || resident->components != rows || !level.world()->alive(source) || !input::target_matches(level, target) ||
			!level.deactivate_for_resume_with_links(f::west, &input::opaque)) {
		return std::nullopt;
	}
	const auto east_only = level.capture();
	if (!east_only || !east_only->components.empty() || level.world()->alive(source) || !level.world()->alive(target) ||
			!level.deactivate_for_resume_with_links(f::east)) {
		return std::nullopt;
	}
	const auto dormant = level.capture();
	const auto proof = level.capture_resume();
	if (!proof || proof->tick() != 7 || !dormant || !dormant->records.empty() || !dormant->components.empty() ||
			dormant->retired_ids != std::vector<StableId>{ f::west_root, f::west_child, f::east_root, f::east_child } ||
			level.world()->alive(target)) {
		return std::nullopt;
	}
	return Saved{ *proof, *resident, *east_only, *dormant, source, target };
}

inline bool recover(bool enabled, const RuntimeTags *initial) {
	const auto saved = unload(enabled, initial);
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	const auto refs = input::endpoints(documents::Draft(f::fixture_scene(), f::west_root));
	if (!saved || !clock || !input::register_types(types) || !refs) {
		return false;
	}
	LevelTransition level(types, *clock);
	const CellLinkPlan expected{ refs->entry, { input::reference_id, field, LinkRequirement::Required },
		{ { refs->source, refs->target } } };
	const auto *policy = initial ? &initial->policy : nullptr;
	const bool populated = initial && !initial->seeds.empty();
	if (populated) {
		const TagPolicy short_budget{ { a, b }, 2 };
		if (level.prepare_resume_linked(saved->proof, expected, &short_budget)) {
			return false;
		}
	}
	const auto epoch = level.prepare_resume_linked(saved->proof, expected, policy);
	if (!epoch || epoch == saved->source.epoch || !level.publish(epoch) || !level.world() || !level.cells() ||
			level.world()->epoch() != epoch || level.capture() != saved->dormant || !level.capture_resume() ||
			(level.tags() != nullptr) != (policy != nullptr)) {
		return false;
	}
	const auto &world = *level.world();
	auto &cells = *level.cells();
	const auto *tags = level.tags();
	const auto revisions = [&]() -> std::array<std::uint64_t, 3> {
		if (!tags) {
			return {};
		}
		return { tags->revision(), tags->revision(a), tags->revision(b) };
	};
	auto counts = revisions();
	const f::Observation before(world);
	const auto unchanged = [&]() {
		return before.matches(world) && level.capture() == saved->dormant && revisions() == counts &&
				!cells.active(f::west) && !cells.active(f::east) && clock->begun() == 7 && clock->completed() == 7;
	};
	// Correct scalar and ticket. The only missing dependency is the required east target.
	const auto early = cells.prepare(f::west);
	if (!early || level.capture_resume() || level.activate_for_resume_with_links(epoch, f::west, early, &input::opaque) ||
			!unchanged() || !cells.cancel(early) || !unchanged() || !level.capture_resume()) {
		return false;
	}

	const auto east = cells.prepare(f::east);
	if (!east || !level.activate_for_resume_with_links(epoch, f::east, east) || level.capture() != saved->east_only ||
			!level.capture_resume() || cells.active(f::west) || !f::owns(cells, f::east_child, f::east_root, f::east)) {
		return false;
	}
	const auto target = world.find(f::east_child);
	if (populated) {
		++counts[0];
		++counts[2];
		// The two west pairs remain reserved while east is live.
		if (!tags || tags->size() != 1 || !tags->contains(target, b) || level.set_tag(target, a, true)) {
			return false;
		}
	}
	if (revisions() != counts || level.capture() != saved->east_only || !world.alive(target)) {
		return false;
	}
	const auto west = cells.prepare(f::west);
	if (!west || west == early || level.activate_for_resume_with_links(epoch, f::west, early, &input::opaque) ||
			level.activate_for_resume_with_links(epoch, f::west, west, &input::reference_id) ||
			level.capture() != saved->east_only || revisions() != counts ||
			!level.activate_for_resume_with_links(epoch, f::west, west, &input::opaque)) {
		return false;
	}
	const auto source = world.find(f::west_child);
	if (populated) {
		counts[0] += 2;
		++counts[1];
		++counts[2];
		if (!tags || tags->size() != 3 || !tags->contains(source, a) || !tags->contains(source, b) || !tags->contains(target, b)) {
			return false;
		}
	}
	// The same stable source is resident again, but the donor handle has expired.
	if (level.resolve_link(saved->source, input::reference_id.id, field) != CellLinkResult{ CellLinkFailure::InvalidSource }) {
		return false;
	}
	// Restoring the source restores its Required edge, even when the switch is off.
	const f::Observation restored(world);
	const auto restored_proof = level.capture_resume();
	if (!restored_proof || restored_proof->tick() != 7 || level.capture() != saved->resident || revisions() != counts ||
			!cells.active(f::west) || !cells.active(f::east) || level.deactivate_for_resume_with_links(f::east) ||
			level.world() != &world || level.cells() != &cells || level.tags() != tags || !restored.matches(world)) {
		return false;
	}
	const auto *store = level.components();
	const auto selected = enabled ? CellLinkResult{ target } : CellLinkResult{ CellLinkFailure::Disabled };
	return store && world.alive(source) && !world.alive(saved->source) && input::fresh_target(level, saved->target, target, epoch) &&
			f::owns(cells, f::west_child, f::west_root, f::west) && world.id(world.parent(source)) == f::west_root &&
			store->activation(source, input::reference_id.id) == ComponentSwitch{ enabled } &&
			store->activation(source, input::opaque.id) == ComponentSwitch{ !enabled } &&
			level.resolve_link(source, input::reference_id.id, field) == selected &&
			level.resolve_link(source, input::opaque.id, field) == CellLinkResult{ CellLinkFailure::BindingMismatch } &&
			level.capture() == saved->resident && level.capture_resume() && revisions() == counts &&
			clock->begun() == 7 && clock->completed() == 7;
}

} // namespace egp::native_world_test::cell_link_recovery_cases

inline bool run_cell_link_recovery_cases() {
	namespace cases = egp::native_world_test::cell_link_recovery_cases;
	namespace f = egp::native_world_test::cell_cases;
	const egp::RuntimeTags empty{};
	const egp::RuntimeTags populated{ { { cases::a, cases::b }, 3 },
		{ { cases::a, f::west_child }, { cases::b, f::west_child }, { cases::b, f::east_child } } };
	bool passed = true;
	for (bool enabled : { true, false }) {
		passed &= cases::recover(enabled, nullptr);
		passed &= cases::recover(enabled, &empty);
		passed &= cases::recover(enabled, &populated);
	}
	return passed;
}
