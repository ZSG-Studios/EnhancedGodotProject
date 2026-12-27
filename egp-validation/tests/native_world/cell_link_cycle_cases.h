#pragma once

#include "cell_link_inputs.h"
#include "core/egp_world/cell_link_values.h"

namespace egp::native_world_test::cell_link_cycle_cases {

namespace f = cell_cases;
namespace input = cell_link_inputs;
inline constexpr documents::Cell north{ 3 };
inline constexpr documents::Field field{ 73 };
inline constexpr StableId north_child = 15;

inline bool resolves(LevelTransition &level, StableId source, StableId target) {
	const auto &world = *level.world();
	const auto from = world.find(source), to = world.find(target);
	return world.alive(from) && world.alive(to) &&
			level.resolve_link(from, input::reference_id.id, field) == CellLinkResult{ to } &&
			level.resolve_link(from, input::opaque.id, field) == CellLinkResult{ CellLinkFailure::BindingMismatch };
}

inline bool blocked(LevelTransition &level, documents::Cell cell, const TypeDescriptor *scalar) {
	const auto image = level.capture();
	const f::Observation before(*level.world());
	return image && level.capture_resume() && !level.deactivate_for_resume_with_links(cell, scalar) &&
			before.matches(*level.world()) && level.capture() == image && level.cells()->active(cell) &&
			level.capture_resume().has_value();
}

inline bool return_cell(LevelTransition &level, documents::Cell cell, const TypeDescriptor *scalar) {
	auto &cells = *level.cells();
	const auto &world = *level.world();
	const auto image = level.capture();
	const f::Observation before(world);
	const auto cancelled = cells.prepare(cell);
	if (!image || !cancelled || level.capture_resume() || cells.activate(cancelled) ||
			!before.matches(world) || level.capture() != image || !cells.cancel(cancelled) ||
			cells.active(cell) || !before.matches(world) || level.capture() != image || !level.capture_resume()) {
		return false;
	}
	const auto next = cells.prepare(cell);
	return next && next != cancelled &&
			!level.activate_for_resume_with_links(before.epoch, cell, cancelled, scalar) &&
			before.matches(world) && level.capture() == image &&
			level.activate_for_resume_with_links(before.epoch, cell, next, scalar) &&
			!level.activate_for_resume_with_links(before.epoch, cell, next, scalar) &&
			cells.active(cell) && world.epoch() == before.epoch && level.capture_resume().has_value();
}

inline bool reciprocal(LinkRequirement policy, bool west_first) {
	TypeRegistry types;
	const documents::Draft draft(f::fixture_scene(), f::west_root);
	const auto refs = input::endpoints(draft);
	if (!refs || !input::register_types(types)) {
		return false;
	}
	FixedStep clock(10, 1);
	LevelTransition level(types, clock);
	const CellLinkPlan plan{ refs->entry, { input::reference_id, field, policy },
		{ { refs->source, refs->target }, { refs->target, refs->source } } };
	auto rows = input::seeds();
	rows[0].rows.push_back({ f::east_child, f::west_child });
	rows[1].rows.push_back({ f::east_child, f::west_child, ComponentSwitch{ true } });
	const auto epoch = level.prepare_linked(draft, { f::west, f::east }, rows, plan);
	if (!epoch || !level.publish(epoch) || !level.world() || !level.cells() || !level.components()) {
		return false;
	}
	const auto &world = *level.world();
	const auto original = level.capture();
	const auto west = world.find(f::west_child), east = world.find(f::east_child);
	const auto both = [&]() {
		return world.epoch() == epoch && level.capture() == original && clock.completed() == 0 && clock.begun() == 0 &&
				input::source_intact(level, world.find(f::west_child)) &&
				resolves(level, f::west_child, f::east_child) && resolves(level, f::east_child, f::west_child);
	};
	if (!original || original->components != rows || !both()) {
		return false;
	}
	if (policy == LinkRequirement::Required) {
		// Each departing source is itself the required target of the other.
		const bool left = blocked(level, f::west, &input::opaque);
		const bool right = blocked(level, f::east, &input::opaque);
		return left && right && both();
	}
	if (!level.deactivate_for_resume_with_links(f::west, &input::opaque) ||
			level.resolve_link(east, input::reference_id.id, field) != CellLinkResult{ CellLinkFailure::Unloaded } ||
			!level.deactivate_for_resume_with_links(f::east, &input::opaque) ||
			world.alive(west) || world.alive(east) || !level.capture_resume()) {
		return false;
	}
	const auto first = west_first ? f::west : f::east;
	const auto last = west_first ? f::east : f::west;
	const auto source = west_first ? f::west_child : f::east_child;
	if (!return_cell(level, first, &input::opaque)) {
		return false;
	}
	const auto fresh = world.find(source);
	return world.alive(fresh) &&
			level.resolve_link(fresh, input::reference_id.id, field) == CellLinkResult{ CellLinkFailure::Unloaded } &&
			return_cell(level, last, &input::opaque) && world.find(source) == fresh &&
			!world.alive(west) && !world.alive(east) && both();
}

inline bool shared_target(bool west_first) {
	TypeRegistry types;
	auto scene = f::fixture_scene();
	scene.definitions.front().placements.push_back({ documents::Placement{ 3 }, scene.definitions.back().pin, {}, north });
	const documents::Draft draft(scene, f::west_root);
	const auto refs = input::endpoints(draft);
	const auto extra = documents::capture_authoring_reference(draft,
			documents::Key{ f::instance, { documents::Placement{ 3 } }, documents::Object{ 2 } });
	if (!refs || !extra || extra->id != north_child || extra->cell != north || !input::register_types(types)) {
		return false;
	}
	FixedStep clock(10, 1);
	LevelTransition level(types, clock);
	const CellLinkPlan plan{ refs->entry, { input::reference_id, field, LinkRequirement::Required },
		{ { refs->source, refs->target }, { *extra, refs->target } } };
	auto rows = input::seeds();
	rows[0].rows.push_back({ north_child, f::east_child });
	// North's enabled number equals west's ID. It must never pin west.
	rows[1].rows.push_back({ north_child, f::west_child, ComponentSwitch{ true } });
	const auto epoch = level.prepare_linked(draft, { north, f::east, f::west }, rows, plan);
	if (!epoch || !level.publish(epoch) || !level.world() || !level.cells() || !level.components()) {
		return false;
	}
	const auto &world = *level.world();
	const auto original = level.capture();
	const auto target = world.find(f::east_child);
	const auto first = west_first ? f::west : north;
	const auto last = west_first ? north : f::west;
	const auto remaining = west_first ? north_child : f::west_child;
	const auto survivor = world.find(remaining);
	if (!original || original->components != rows || !resolves(level, f::west_child, f::east_child) ||
			!resolves(level, north_child, f::east_child) || !blocked(level, f::east, nullptr) ||
			!level.deactivate_for_resume_with_links(first, &input::opaque) || !blocked(level, f::east, nullptr) ||
			world.find(remaining) != survivor || world.find(f::east_child) != target ||
			!resolves(level, remaining, f::east_child)) {
		return false;
	}
	// Only after the last resident source leaves may the payload-free target depart.
	return level.deactivate_for_resume_with_links(last, &input::opaque) &&
			level.deactivate_for_resume_with_links(f::east) && !world.alive(target) &&
			return_cell(level, f::east, nullptr) && return_cell(level, last, &input::opaque) &&
			return_cell(level, first, &input::opaque) && world.epoch() == epoch && level.capture() == original &&
			input::fresh_target(level, target, world.find(f::east_child), epoch) &&
			input::source_intact(level, world.find(f::west_child)) &&
			resolves(level, f::west_child, f::east_child) && resolves(level, north_child, f::east_child) &&
			clock.begun() == 0 && clock.completed() == 0;
}

} // namespace egp::native_world_test::cell_link_cycle_cases

inline bool run_cell_link_cycle_cases() {
	namespace cases = egp::native_world_test::cell_link_cycle_cases;
	const bool required = cases::reciprocal(egp::LinkRequirement::Required, true);
	const bool west = cases::reciprocal(egp::LinkRequirement::Deferred, true);
	const bool east = cases::reciprocal(egp::LinkRequirement::Deferred, false);
	const bool one = cases::shared_target(true);
	const bool two = cases::shared_target(false);
	return required && west && east && one && two;
}
