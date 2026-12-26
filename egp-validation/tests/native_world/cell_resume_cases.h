#pragma once

#include "cell_cases.h"
#include "core/egp_world/level_transition.h"

#include <optional>
#include <vector>

namespace egp::native_world_test::cell_resume_cases {

using namespace cell_cases;

inline const TypeDescriptor marker{ 10, "resume.marker", 1, ValueKind::StableId };
inline constexpr StableId unrelated = 200;

inline WorldCheckpoint expected(bool unloaded) {
	WorldCheckpoint image{ 7, { { west_root, 0, { 2, 0, 0 } }, { west_child, west_root, { 0, 3, 0 } } },
		{ { marker, { { west_child, StableId{ 91 } } } } }, { unrelated } };
	if (unloaded) {
		image.retired_ids = { east_root, east_child, unrelated };
	} else {
		image.records.push_back({ east_root, 0, { 2, 0, 0 } });
		image.records.push_back({ east_child, east_root, { 0, 3, 0 } });
	}
	return image;
}

inline bool launch(LevelTransition &level, bool east_payload = false) {
	const documents::Draft draft(fixture_scene(), west_root);
	auto seeds = expected(false).components;
	if (east_payload) {
		seeds.front().rows.push_back({ east_child, StableId{ 92 }, ComponentSwitch{ false } });
	}
	const auto ticket = level.prepare(draft, { east, west }, seeds);
	if (!ticket || !level.publish(ticket) || !level.world() || !level.cells() || !level.components()) {
		return false;
	}
	auto &world = *level.world();
	const auto temporary = world.create(unrelated);
	auto initial = expected(false);
	initial.components = seeds;
	return world.alive(temporary) && world.destroy(temporary) && level.capture() == initial;
}

inline bool ordinary_controls(TypeRegistry &types, FixedStep &clock, const WorldCheckpoint &qualified) {
	LevelTransition destroyed(types, clock);
	LevelTransition ordinary(types, clock);
	if (!launch(destroyed) || !launch(ordinary)) {
		return false;
	}
	auto &world = *destroyed.world();
	return world.destroy(world.find(east_child)) && world.destroy(world.find(east_root)) &&
			destroyed.capture() == qualified && !destroyed.capture_resume() &&
			ordinary.cells()->deactivate(east) && ordinary.capture() == qualified && !ordinary.capture_resume();
}

inline bool rejects_loss(TypeRegistry &types, FixedStep &clock, bool payload) {
	LevelTransition level(types, clock);
	if (!launch(level, payload)) {
		return false;
	}
	auto &world = *level.world();
	if (!payload && !world.apply_root_translations({ { east_root, world.find(east_root), { 9, 1, 0 } } })) {
		return false;
	}
	const Observation before(world);
	const auto image = level.capture();
	return image && !level.deactivate_for_resume(east) && before.matches(world) && level.capture() == image &&
			level.cells()->active(east) && owns(*level.cells(), east_child, east_root, east);
}

inline bool hidden(LevelTransition &level) {
	return !level.world() && !level.components() && !level.cells() && !level.capture() &&
			!level.capture_resume() && level.instance() == documents::Instance{};
}

inline bool recover(TypeRegistry &types, const LevelResume &saved, const WorldCheckpoint &qualified,
		Handle old_west, Handle old_east) {
	auto early = FixedStep::from_completed(10, 2, 6);
	auto clock = FixedStep::from_completed(10, 2, 7);
	if (!early || !clock || saved.tick() != 7) {
		return false;
	}
	LevelTransition wrong_tick(types, *early);
	LevelTransition level(types, *clock);
	if (wrong_tick.prepare_resume(saved) || !hidden(wrong_tick)) {
		return false;
	}
	const auto cancelled = level.prepare_resume(saved);
	if (!cancelled || !hidden(level) || level.prepare_resume(saved) || !level.cancel(cancelled) ||
			level.publish(cancelled) || !hidden(level)) {
		return false;
	}
	const auto ticket = level.prepare_resume(saved);
	if (!ticket || ticket == cancelled || !hidden(level) || !level.publish(ticket) ||
			level.prepare_resume(saved) || level.instance() != instance || !level.world() ||
			!level.cells() || !level.components() || level.capture() != qualified || !level.capture_resume()) {
		return false;
	}
	auto &world = *level.world();
	auto &cells = *level.cells();
	const auto root = world.find(west_root);
	const auto child = world.find(west_child);
	const auto west_intact = [&] {
		return cells.active(west) && owns(cells, west_root, west_root, west) && owns(cells, west_child, west_root, west) &&
				world.alive(root) && world.alive(child) && world.find(west_root) == root && world.find(west_child) == child &&
				world.parent(child) == root && level.components()->find(child, marker.id) == ComponentValue{ StableId{ 91 } } &&
				!level.components()->find(old_west, marker.id);
	};
	if (world.epoch() != ticket || world.epoch() == old_west.epoch || world.alive(old_west) || world.alive(old_east) ||
			world.events() != std::vector<Event>{ { EventKind::Restored, 0, 0 } } || !west_intact() ||
			cells.active(east) || cells.member(east_root) || cells.member(east_child)) {
		return false;
	}
	const Observation before(world);
	const auto first = cells.prepare(east);
	if (!first || level.capture_resume() || !cells.cancel(first) || cells.activate(first) ||
			!before.matches(world) || level.capture() != qualified || !level.capture_resume()) {
		return false;
	}
	const auto next = cells.prepare(east);
	if (!next || next == first || !cells.activate(next) || cells.activate(next) ||
			!west_intact() || !cells.active(east) || !owns(cells, east_root, east_root, east) ||
			!owns(cells, east_child, east_root, east) || world.alive(old_east) ||
			world.parent(world.find(east_child)) != world.find(east_root) ||
			world.create(unrelated) != Handle{} || level.capture() != expected(false) || !level.capture_resume()) {
		return false;
	}
	const auto parent_info = cells.member(east_root);
	const auto child_info = cells.member(east_child);
	// The same IDs retire at the same tick. The prior residency's proof must not survive.
	return parent_info && parent_info->order == 1 && child_info && child_info->order == 0 &&
			cells.deactivate(east) && level.capture() == qualified && !level.capture_resume() &&
			west_intact() && clock->begun() == 7 && clock->completed() == 7;
}

inline bool independent_residency(TypeRegistry &types, FixedStep &clock) {
	const documents::Draft draft(fixture_scene(), west_root);
	const auto rows = draft.activation_snapshot();
	LevelTransition donor(types, clock);
	const auto start = donor.prepare(draft, { west, east });
	if (!rows || !start || !donor.publish(start) || !donor.cells() || !donor.world() ||
			!donor.deactivate_for_resume(east) || !donor.capture_resume()) {
		return false;
	}
	// Only west changes residency. East's uninterrupted unload must remain qualified.
	const auto old = donor.world()->find(west_child);
	const auto dormant = donor.capture();
	if (!dormant || dormant->retired_ids != std::vector<StableId>{ east_root, east_child } ||
			!donor.world()->alive(old) || !donor.deactivate_for_resume(west) || !donor.capture_resume()) {
		return false;
	}
	const auto west_ticket = donor.cells()->prepare(west);
	if (!west_ticket || !donor.cells()->activate(west_ticket) || donor.world()->alive(old) ||
			donor.capture() != dormant || donor.cells()->active(east)) {
		return false;
	}
	const auto proof = donor.capture_resume();
	const Observation unchanged(*donor.world());
	LevelTransition restored(types, clock);
	if (!proof || proof->tick() != 7) {
		return false;
	}
	const auto ticket = restored.prepare_resume(*proof);
	if (!ticket || ticket == start || !restored.publish(ticket) || !restored.cells() || !restored.world() ||
			restored.capture() != dormant || restored.world()->alive(donor.world()->find(west_child))) {
		return false;
	}
	const auto east_ticket = restored.cells()->prepare(east);
	return east_ticket && restored.cells()->activate(east_ticket) && restored.world()->snapshot() == *rows &&
			restored.world()->retired_ids().empty() && owns(*restored.cells(), east_child, east_root, east) &&
			unchanged.matches(*donor.world()) && donor.capture() == dormant && donor.capture_resume() &&
			clock.begun() == 7 && clock.completed() == 7;
}

inline bool run() {
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || types.register_type(marker) != RegistrationResult::Added || !types.freeze()) {
		return false;
	}
	std::optional<LevelResume> saved;
	WorldCheckpoint qualified;
	Handle old_west, old_east;
	{
		LevelTransition donor(types, *clock);
		if (!launch(donor)) {
			return false;
		}
		auto &world = *donor.world();
		old_west = world.find(west_child);
		old_east = world.find(east_child);
		if (!world.alive(old_west) || !world.alive(old_east) || !donor.deactivate_for_resume(east) ||
				!world.alive(old_west) || world.alive(old_east) || donor.cells()->active(east)) {
			return false;
		}
		const auto image = donor.capture();
		const auto proof = donor.capture_resume();
		if (!image || *image != expected(true) || !proof) {
			return false;
		}
		saved.emplace(*proof);
		qualified = *image;
	}
	return check(ordinary_controls(types, *clock, qualified), "equal ordinary tombstones cannot authorize reload") &&
			check(rejects_loss(types, *clock, false), "changed east pose must survive refused unload") &&
			check(rejects_loss(types, *clock, true), "disabled east component must survive refused unload") &&
			check(independent_residency(types, *clock), "cycling west must preserve east reload proof") &&
			check(recover(types, *saved, qualified, old_west, old_east), "fresh recovery, cancellation or residency proof mismatch");
}

} // namespace egp::native_world_test::cell_resume_cases

inline bool run_cell_resume_cases() {
	return egp::native_world_test::cell_resume_cases::run();
}
