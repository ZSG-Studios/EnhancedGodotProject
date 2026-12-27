#pragma once

#include "cell_link_inputs.h"
#include "core/egp_world/cell_link.h"
#include "core/egp_world/runtime_tag_policy.h"

#include <initializer_list>
#include <variant>

namespace egp::native_world_test::cell_link_barrier_cases {

namespace f = cell_cases;
namespace input = cell_link_inputs;
inline constexpr documents::Cell north{ 3 };
inline constexpr documents::Field field{ 73 };

inline bool exercise(LinkRequirement policy, bool disabled, bool configured) {
	TypeRegistry types;
	if (!input::register_types(types)) {
		return false;
	}
	FixedStep clock(10, 1);
	LevelTransition level(types, clock);
	auto scene = f::fixture_scene();
	scene.definitions.front().placements.push_back({ documents::Placement{ 3 }, scene.definitions.back().pin, {}, north });
	const documents::Draft draft(scene, f::west_root);
	const auto refs = input::endpoints(draft);
	if (!refs) {
		return false;
	}
	const CellLinkPlan plan{ refs->entry, { input::reference_id, field, policy }, { { refs->source, refs->target } } };
	auto rows = input::seeds();
	rows.front().rows.front().activation = ComponentSwitch{ !disabled };
	const RuntimeTags empty{};
	const auto epoch = level.prepare_linked(draft, { f::west, f::east }, rows, plan, configured ? &empty : nullptr);
	if (!epoch || !level.publish(epoch) || !level.world() || !level.cells() || level.world()->epoch() != epoch ||
			(level.tags() != nullptr) != configured || !level.capture_resume()) {
		return false;
	}
	const auto &world = *level.world();
	auto &cells = *level.cells();
	const auto source = world.find(f::west_child);
	const auto original = world.find(f::east_child);
	const auto select = [&]() { return level.resolve_link(source, input::reference_id.id, field); };
	const auto expected = disabled ? CellLinkResult{ CellLinkFailure::Disabled } : CellLinkResult{ original };
	const auto initial = level.capture();
	if (!initial || initial->components != rows || !input::target_matches(level, original) ||
			!world.alive(source) || select() != expected || cells.active(north) || world.find(14) != Handle{}) {
		return false;
	}

	// Right epoch, cell and ticket, but no unload proof. The original request must still work.
	const f::Observation before_first(world);
	const auto first = cells.prepare(north);
	if (!first || level.activate_for_resume_with_links(epoch, north, first) || cells.active(north) ||
			!before_first.matches(world) || level.capture() != initial || !cells.activate(first) ||
			!f::owns(cells, 14, 14, north) || !f::owns(cells, 15, 14, north) ||
			world.parent(world.find(15)) != world.find(14) || cells.activate(first) || !level.capture_resume()) {
		return false;
	}
	const auto survivor = world.find(15);
	const auto resident = level.capture();
	const f::Observation before_departure(world);
	const auto tag_revision = level.tags() ? level.tags()->revision() : 0;
	const auto stable = [&]() {
		return world.epoch() == epoch && world.find(f::west_child) == source && world.find(15) == survivor &&
				world.alive(survivor) && clock.begun() == 0 && clock.completed() == 0 &&
				(configured ? level.tags() && level.tags()->revision() == tag_revision : !level.tags());
	};
	const auto unchanged = [&]() {
		return stable() && before_departure.matches(world) && level.capture() == resident && level.capture_resume() &&
				input::target_matches(level, original) && select() == expected;
	};
	// East owns no payload. Matching the scalar/tag flags alone must never grant departure.
	if (!resident || resident->components != rows || cells.deactivate(f::east) || !unchanged() ||
			level.deactivate_for_resume(f::east) || !unchanged() || level.deactivate_for_resume_with_pose(f::east) ||
			!unchanged() || level.deactivate_for_resume_with_tags(f::east) || !unchanged()) {
		return false;
	}
	if (policy == LinkRequirement::Required) {
		return !level.deactivate_for_resume_with_links(f::east) && unchanged();
	}

	if (!level.deactivate_for_resume_with_links(f::east) || !level.capture_resume() ||
			!input::absent(level, { f::east_root, f::east_child }) || world.alive(original) ||
			!input::source_intact(level, source) || !stable() || select() != CellLinkResult{ CellLinkFailure::Unloaded } ||
			level.resolve_link(source, input::opaque.id, field) != CellLinkResult{ CellLinkFailure::BindingMismatch }) {
		return false;
	}
	const f::Observation dormant(world);
	const auto reduced = level.capture();
	const auto cancelled = cells.prepare(f::east);
	if (!reduced || reduced->components != rows || !cancelled || cells.activate(cancelled) ||
			level.activate_for_resume_with_tags(epoch, f::east, cancelled) || !dormant.matches(world) ||
			level.capture() != reduced || !cells.cancel(cancelled) || !level.capture_resume() ||
			!stable() || select() != CellLinkResult{ CellLinkFailure::Unloaded }) {
		return false;
	}
	const auto retry = cells.prepare(f::east);
	if (!retry || retry == cancelled || level.activate_for_resume_with_links(epoch, f::east, cancelled) ||
			!dormant.matches(world) || level.capture() != reduced ||
			!level.activate_for_resume_with_links(epoch, f::east, retry) ||
			level.activate_for_resume_with_links(epoch, f::east, retry)) {
		return false;
	}
	const auto result = select();
	const auto *target = std::get_if<Handle>(&result);
	return target && input::fresh_target(level, original, *target, epoch) && input::source_intact(level, source) &&
			stable() && level.capture() == resident && level.capture_resume();
}

} // namespace egp::native_world_test::cell_link_barrier_cases

inline bool run_cell_link_barrier_cases() {
	namespace cases = egp::native_world_test::cell_link_barrier_cases;
	using egp::LinkRequirement;
	bool passed = true;
	for (bool configured : { false, true }) {
		passed &= cases::exercise(LinkRequirement::Required, false, configured);
		passed &= cases::exercise(LinkRequirement::Required, true, configured);
		passed &= cases::exercise(LinkRequirement::Deferred, false, configured);
	}
	return passed;
}
