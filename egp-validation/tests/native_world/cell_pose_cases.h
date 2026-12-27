#pragma once

#include "cell_resume_cases.h"

#include <optional>
#include <vector>

namespace egp::native_world_test::cell_pose_cases {

using namespace cell_cases;
namespace base = cell_resume_cases;

struct Pose {
	Vec3 root;
	Vec3 child_world;
};

inline constexpr Pose first{ { 9, 1, 0 }, { 9, 4, 0 } };
inline constexpr Pose second{ { -4, 6, 2 }, { -4, 9, 2 } };

struct Departed {
	Handle root;
	Handle child;
	WorldCheckpoint resident;
};

inline WorldCheckpoint expected(const Pose *pose) {
	auto image = base::expected(!pose);
	image.components.front().rows.front().activation = ComponentSwitch{ false };
	if (pose) {
		image.records[2].local = pose->root;
	}
	return image;
}

inline bool dormant(LevelTransition &level, const Departed &old) {
	auto &world = *level.world();
	auto &cells = *level.cells();
	return !world.alive(old.root) && !world.alive(old.child) && !cells.active(east) &&
			!cells.member(east_root) && !cells.member(east_child) && cells.active(west) &&
			level.capture() == expected(nullptr) && level.capture_resume().has_value();
}

inline std::optional<Departed> unload(LevelTransition &level, Pose pose) {
	auto &world = *level.world();
	const Handle root = world.find(east_root), child = world.find(east_child);
	const Handle west_owner = world.find(west_child);
	if (!world.apply_root_translations({ { east_root, root, pose.root } }) ||
			world.world_position(child) != pose.child_world || world.local_position(child) != Vec3{ 0, 3, 0 }) {
		return {};
	}
	const Observation moved(world);
	const auto image = level.capture();
	if (!image || *image != expected(&pose) || level.deactivate_for_resume(east) ||
			!moved.matches(world) || level.capture() != image || !level.cells()->active(east) ||
			!level.deactivate_for_resume_with_pose(east)) {
		return {};
	}
	Departed old{ root, child, *image };
	auto events = moved.events;
	events.push_back({ EventKind::Destroyed, east_child, east_root });
	events.push_back({ EventKind::Destroyed, east_root, 0 });
	if (world.events() != events || world.find(west_child) != west_owner || !dormant(level, old)) {
		return {};
	}
	return old;
}

inline bool reenter(LevelTransition &level, const Departed &old, Pose pose) {
	auto &world = *level.world();
	auto &cells = *level.cells();
	const Observation before(world);
	const auto west_owner = world.find(west_child);
	if (!dormant(level, old)) {
		return false;
	}
	const auto cancelled = cells.prepare(east);
	const auto still_hidden = [&]() {
		return before.matches(world) && level.capture() == expected(nullptr) &&
				!cells.active(east) && !cells.member(east_root) && !cells.member(east_child) &&
				cells.active(west) && owns(cells, west_root, west_root, west) && owns(cells, west_child, west_root, west);
	};
	if (!cancelled || !still_hidden() || cells.prepare(east) || !still_hidden() ||
			level.capture_resume() || !cells.cancel(cancelled) || cells.activate(cancelled) ||
			!before.matches(world) || !dormant(level, old)) {
		return false;
	}
	const auto next = cells.prepare(east);
	if (!next || next == cancelled || cells.activate(cancelled) || !before.matches(world) || !cells.activate(next)) {
		return false;
	}
	auto events = before.events;
	events.push_back({ EventKind::Created, east_root, 0 });
	events.push_back({ EventKind::Created, east_child, east_root });
	const Handle root = world.find(east_root), child = world.find(east_child);
	if (world.events() != events || world.epoch() != before.epoch || !world.alive(root) || !world.alive(child) ||
			world.alive(old.root) || world.alive(old.child) || root == old.root || child == old.child ||
			world.parent(root) != Handle{} || world.parent(child) != root || world.world_position(root) != pose.root ||
			world.local_position(child) != Vec3{ 0, 3, 0 } || world.world_position(child) != pose.child_world ||
			!owns(cells, east_root, east_root, east) || !owns(cells, east_child, east_root, east) ||
			world.find(west_child) != west_owner || !owns(cells, west_child, west_root, west) ||
			level.components()->activation(west_owner, base::marker.id) != ComponentSwitch{ false } ||
			level.capture() != old.resident || !level.capture_resume()) {
		return false;
	}
	const Observation visible(world);
	return !cells.activate(next) && !cells.cancel(next) && !cells.activate(cancelled) && !cells.prepare(east) &&
			world.create(base::unrelated) == Handle{} && visible.matches(world) && level.capture() == old.resident;
}

// Cycle the same controller again at the same tick, then perform a raw unload.
// Neither a qualified pose nor the earlier proof may survive the raw cycle.
inline bool repeat(LevelTransition &level) {
	const auto again = unload(level, second);
	const auto saved_second = level.capture_resume();
	if (!again || !saved_second || saved_second->tick() != 7 ||
			!reenter(level, *again, second) || !level.cells()->deactivate(east) ||
			level.capture_resume() || level.capture() != expected(nullptr)) {
		return false;
	}
	const auto ticket = level.cells()->prepare(east);
	const Pose authored{ { 2, 0, 0 }, { 2, 3, 0 } };
	if (!(ticket && level.cells()->activate(ticket) && level.capture() == expected(&authored) &&
			level.world()->world_position(level.world()->find(east_child)) == authored.child_world)) {
		return false;
	}

	// Only the exported proof can supply the second pose after the raw cycle.
	const Observation raw(*level.world());
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || types.register_type(base::marker) != RegistrationResult::Added || !types.freeze()) {
		return false;
	}
	LevelTransition fork(types, *clock);
	const auto pending = fork.prepare_resume(*saved_second);
	if (!pending || !base::hidden(fork) || fork.prepare_resume(*saved_second) || !base::hidden(fork) ||
			!fork.publish(pending) || fork.publish(pending) || !fork.world() || !fork.cells() || !fork.components() ||
			fork.world()->epoch() != pending || pending == raw.epoch || fork.world()->alive(level.world()->find(west_child))) {
		return false;
	}
	return reenter(fork, *again, second) && fork.capture() == expected(&second) &&
			fork.world()->world_position(fork.world()->find(east_root)) != first.root &&
			clock->begun() == 7 && clock->completed() == 7 &&
			raw.matches(*level.world()) && level.capture() == expected(&authored);
}

inline bool changed_child(TypeRegistry &types, FixedStep &clock) {
	LevelTransition level(types, clock);
	if (!base::launch(level)) {
		return false;
	}
	auto &world = *level.world();
	const Handle root = world.find(east_root), child = world.find(east_child);
	// Preserve the old world pose while detaching, then keep it as a new local.
	// The final parent matches the authored hierarchy. Only the child local differs.
	if (!world.reparent(child, {}, Preserve::World) || !world.reparent(child, root, Preserve::Local) ||
			world.parent(child) != root || world.local_position(child) != Vec3{ 2, 3, 0 }) {
		return false;
	}
	const Observation before(world);
	const auto image = level.capture();
	return image && !level.deactivate_for_resume_with_pose(east) && before.matches(world) &&
			level.capture() == image && owns(*level.cells(), east_child, east_root, east);
}

inline bool disabled_east(TypeRegistry &types, FixedStep &clock) {
	LevelTransition level(types, clock);
	if (!base::launch(level, true)) {
		return false;
	}
	auto &world = *level.world();
	const auto child = world.find(east_child);
	if (!world.apply_root_translations({ { east_root, world.find(east_root), first.root } })) {
		return false;
	}
	const auto image = level.capture();
	const Observation before(world);
	return image && !level.deactivate_for_resume_with_pose(east) && before.matches(world) &&
			level.capture() == image && owns(*level.cells(), east_child, east_root, east) &&
			level.components()->activation(child, base::marker.id) == ComponentSwitch{ false } &&
			level.components()->find(child, base::marker.id) == ComponentValue{ StableId{ 92 } };
}

inline bool run() {
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || types.register_type(base::marker) != RegistrationResult::Added || !types.freeze() ||
			!changed_child(types, *clock) || !disabled_east(types, *clock)) {
		return false;
	}
	std::optional<LevelResume> saved;
	std::optional<Departed> old;
	Handle west_before;
	{
		LevelTransition donor(types, *clock);
		if (!base::launch(donor)) {
			return false;
		}
		west_before = donor.world()->find(west_child);
		if (donor.components()->set_enabled(west_before, base::marker.id, false) != SwitchResult::Changed) {
			return false;
		}
		old = unload(donor, first);
		const auto proof = donor.capture_resume();
		if (!old || !proof || proof->tick() != 7) {
			return false;
		}
		saved.emplace(*proof);
		if (!reenter(donor, *old, first) || !repeat(donor)) {
			return false;
		}
	}
	// The donor exhausted both poses and was destroyed. The fork still owns the first.
	auto fresh = FixedStep::from_completed(10, 2, saved->tick());
	if (!fresh) {
		return false;
	}
	LevelTransition restored(types, *fresh);
	const auto cancelled = restored.prepare_resume(*saved);
	if (!cancelled || !base::hidden(restored) || !restored.cancel(cancelled) ||
			restored.publish(cancelled) || !base::hidden(restored)) {
		return false;
	}
	const auto ticket = restored.prepare_resume(*saved);
	if (!ticket || ticket == cancelled || !base::hidden(restored) || !restored.publish(ticket) ||
			restored.publish(ticket) || !restored.world() || !restored.cells() || !restored.components() ||
			restored.world()->epoch() != ticket || ticket == west_before.epoch || restored.world()->alive(west_before) ||
			restored.world()->events() != std::vector<Event>{ { EventKind::Restored, 0, 0 } }) {
		return false;
	}
	saved.reset();
	return reenter(restored, *old, first) && repeat(restored) &&
			fresh->begun() == 7 && fresh->completed() == 7 && clock->completed() == 7;
}

} // namespace egp::native_world_test::cell_pose_cases

inline bool run_cell_pose_cases() {
	return egp::native_world_test::cell_pose_cases::run();
}
