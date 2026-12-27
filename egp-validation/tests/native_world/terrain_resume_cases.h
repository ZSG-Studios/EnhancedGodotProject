#pragma once

#include "cell_link_inputs.h"
#include "core/egp_world/runtime_tag_policy.h"

#include <optional>

namespace egp::native_world_test::terrain_resume_cases {

namespace f = cell_cases;
namespace input = cell_link_inputs;
inline constexpr documents::Field field{ 73 };
inline constexpr TagId a{ 51 }, b{ 52 };

inline bool exercise(bool bound, bool linked) {
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	const auto recipe = terrain::current_identity();
	const auto destination = terrain::GeneratorBinding::make(recipe);
	const auto refs = input::endpoints(documents::Draft(f::fixture_scene(), f::west_root));
	if (!clock || !destination || !refs || !input::register_types(types)) {
		return false;
	}
	const CellLinkPlan plan{ refs->entry, { input::reference_id, field, LinkRequirement::Deferred },
		{ { refs->source, refs->target } } };
	const TagPolicy policy{ { a, b }, 2 };
	WorldCheckpoint full{ 7, { { f::west_root, 0, { 2, 0, 0 } }, { f::west_child, f::west_root, { 0, 3, 0 } },
		{ f::east_root, 0, { 2, 0, 0 } }, { f::east_child, f::east_root, { 0, 3, 0 } } }, {} };
	if (bound) {
		full.generator = recipe;
	}
	if (linked) {
		full.components = input::seeds();
		full.tags = TagSnapshot{ { a, { f::west_child } }, { b, { f::east_child } } };
	}
	auto dormant = full;
	dormant.records.resize(2);
	dormant.retired_ids = { f::east_root, f::east_child };
	if (linked) {
		dormant.tags = TagSnapshot{ { a, { f::west_child } }, { b, {} } };
	}

	Handle old_source, old_target;
	std::optional<LevelResume> saved;
	{
		LevelTransition donor(types, *clock);
		const documents::Draft draft(f::fixture_scene(), f::west_root);
		const auto selection = terrain::GeneratorBinding::make(terrain::current_identity());
		const RuntimeTags initial{ { { a, b }, 2 }, { { a, f::west_child }, { b, f::east_child } } };
		const CellLinkPlan declared{ refs->entry, { input::reference_id, field, LinkRequirement::Deferred },
			{ { refs->source, refs->target } } };
		if (!selection) {
			return false;
		}
		const auto ticket = bound ? donor.prepare_bound(*selection, draft, { f::west, f::east }, full.components,
				linked ? &initial : nullptr, linked ? &declared : nullptr) :
				linked ? donor.prepare_linked(draft, { f::west, f::east }, full.components, declared, &initial) :
						 donor.prepare(draft, { f::west, f::east });
		if (!ticket || !donor.publish(ticket) || !donor.world() || donor.capture() != full) {
			return false;
		}
		old_source = donor.world()->find(f::west_child);
		old_target = donor.world()->find(f::east_child);
		if (!donor.world()->alive(old_source) || !donor.world()->alive(old_target) ||
				!(linked ? donor.deactivate_for_resume_with_links(f::east) : donor.deactivate_for_resume(f::east)) ||
				donor.capture() != dormant || donor.world()->alive(old_target) || !donor.world()->alive(old_source)) {
			return false;
		}
		const auto proof = donor.capture_resume();
		if (!proof || proof->tick() != 7) {
			return false;
		}
		saved.emplace(*proof);
	}

	LevelTransition level(types, *clock);
	const auto stable = [&]() {
		return clock->valid() && clock->duration() == 10 && clock->begun() == 7 && clock->completed() == 7 &&
				clock->scheduled() == 7 && !clock->outstanding() && !clock->remainder() && !clock->paused();
	};
	const auto hidden = [&](bool pending) {
		return !level.world() && !level.cells() && !level.components() && !level.tags() && !level.capture() &&
				!level.capture_resume() && level.action_clock() == (pending ? nullptr : clock.get()) && stable();
	};
	const auto prepare = [&](bool checked, const TagPolicy *tags, const CellLinkPlan *expected) {
		if (checked) {
			return level.prepare_resume_bound(*destination, *saved, tags, expected);
		}
		return expected ? level.prepare_resume_linked(*saved, *expected, tags) : level.prepare_resume(*saved);
	};
	const auto *tags = linked ? &policy : nullptr;
	const auto *expected = linked ? &plan : nullptr;
	if (linked) {
		const CellLinkPlan changed{ plan.entry, { input::reference_id, field, LinkRequirement::Required }, plan.bindings };
		const TagPolicy short_budget{ { a, b }, 1 };
		if (prepare(bound, tags, &changed) || !hidden(false) || prepare(bound, &short_budget, expected) || !hidden(false)) {
			return false;
		}
	}
	// Only the selection changes between refusal and the first accepted request.
	if (prepare(!bound, tags, expected) || !hidden(false)) {
		return false;
	}
	const auto cancelled = prepare(bound, tags, expected);
	if (!cancelled || cancelled == old_source.epoch || !hidden(true) || level.publish(old_source.epoch) ||
			level.cancel(old_source.epoch) || !hidden(true) || !level.cancel(cancelled) || !hidden(false)) {
		return false;
	}
	const auto epoch = prepare(bound, tags, expected);
	if (!epoch || epoch == cancelled || epoch == old_source.epoch || !hidden(true) || level.publish(cancelled) ||
			level.cancel(cancelled) || !hidden(true) || !level.publish(epoch) || level.publish(epoch) || level.cancel(epoch) ||
			!level.world() || !level.cells() || !level.components() || level.action_clock() != clock.get() || !stable() ||
			level.capture() != dormant || !level.capture_resume()) {
		return false;
	}
	const auto &world = *level.world();
	auto &cells = *level.cells();
	const auto source = world.find(f::west_child);
	if (world.epoch() != epoch || world.generator() != full.generator || world.alive(old_source) || world.alive(old_target) ||
			!world.alive(source) || source.epoch != epoch || !cells.active(f::west) ||
			!f::owns(cells, f::west_child, f::west_root, f::west) || !input::absent(level, dormant.retired_ids) ||
			(level.tags() != nullptr) != linked) {
		return false;
	}
	if (linked && (!input::source_intact(level, source) || level.tags()->capacity() != 2 ||
			!level.tags()->contains(source, a) || level.set_tag(source, b, true) ||
			level.resolve_link(source, input::reference_id.id, field) != CellLinkResult{ CellLinkFailure::Unloaded })) {
		return false;
	}
	const auto reload = cells.prepare(f::east);
	if (!reload || level.capture_resume() || level.capture() != dormant ||
			!(linked ? level.activate_for_resume_with_links(epoch, f::east, reload) : cells.activate(reload))) {
		return false;
	}
	const auto target = world.find(f::east_child);
	return world.epoch() == epoch && world.generator() == full.generator && world.find(f::west_child) == source &&
			input::fresh_target(level, old_target, target, epoch) && cells.active(f::east) &&
			(!linked || (input::source_intact(level, source) && level.tags() && level.tags()->contains(target, b) &&
					level.resolve_link(source, input::reference_id.id, field) == CellLinkResult{ target })) &&
			level.capture() == full && level.capture_resume() && level.action_clock() == clock.get() && stable();
}

} // namespace egp::native_world_test::terrain_resume_cases

inline bool run_terrain_resume_cases() {
	namespace cases = egp::native_world_test::terrain_resume_cases;
	const bool plain = cases::exercise(false, false);
	const bool bound = cases::exercise(true, false);
	const bool plain_linked = cases::exercise(false, true);
	const bool bound_linked = cases::exercise(true, true);
	return plain && bound && plain_linked && bound_linked;
}
