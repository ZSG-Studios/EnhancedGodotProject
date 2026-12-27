#pragma once

#include "cell_resume_cases.h"

#include <cstdint>
#include <optional>
#include <vector>

namespace egp::native_world_test::cell_component_refusal_cases {

using namespace cell_cases;
namespace base = cell_resume_cases;
using base::marker;

// Keep the resident schema independent of the dormant descriptor.
inline const TypeDescriptor resident{ 9, "resume.west", 1, ValueKind::StableId };

inline WorldCheckpoint image(bool dormant, bool payload) {
	auto result = base::expected(dormant);
	result.components.front().type = resident;
	if (!dormant) {
		result.records[2].local = { 9, 1, 0 };
		if (payload) {
			result.components.push_back({ marker, { { east_child, StableId{ 92 }, ComponentSwitch{ false } } } });
		}
	}
	return result;
}

inline bool register_columns(TypeRegistry &types, const TypeDescriptor *extra) {
	return types.register_type(resident) == RegistrationResult::Added &&
			(!extra || types.register_type(*extra) == RegistrationResult::Added);
}

inline std::optional<LevelResume> save(bool payload) {
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || !register_columns(types, &marker) || !types.freeze()) {
		return std::nullopt;
	}
	LevelTransition level(types, *clock);
	const documents::Draft draft(fixture_scene(), west_root);
	const auto full = image(false, payload);
	const auto ticket = level.prepare(draft, { west, east }, full.components);
	if (!ticket || !level.publish(ticket) || !level.world() || !level.cells() || !level.components()) {
		return std::nullopt;
	}
	auto &world = *level.world();
	const auto west_owner = world.find(west_child);
	const auto east_owner = world.find(east_child);
	const auto temporary = world.create(base::unrelated);
	if (!world.destroy(temporary) || !world.apply_root_translations({ { east_root, world.find(east_root), { 9, 1, 0 } } }) ||
			level.capture() != full) {
		return std::nullopt;
	}
	const Observation before(world);
	if (payload) {
		if (level.deactivate_for_resume(east) || !before.matches(world) || level.capture() != full ||
				level.deactivate_for_resume_with_pose(east) || !before.matches(world) || level.capture() != full ||
				level.deactivate_for_resume_with_scalar(east, resident) || !before.matches(world) || level.capture() != full ||
				!level.deactivate_for_resume_with_scalar(east, marker)) {
			return std::nullopt;
		}
	} else if (level.deactivate_for_resume_with_scalar(east, marker) || !before.matches(world) ||
			level.capture() != full || !level.deactivate_for_resume_with_pose(east)) {
		return std::nullopt;
	}
	if (level.capture() != image(true, false) || world.find(west_child) != west_owner || world.alive(east_owner) ||
			!level.components()->snapshot(marker.id).empty() || level.cells()->active(east)) {
		return std::nullopt;
	}
	return level.capture_resume();
}

inline bool mismatch(const LevelResume &saved, const LevelResume &pose, const TypeDescriptor *variant) {
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || !register_columns(types, variant) || !types.freeze() || !types.frozen() ||
			types.register_type(marker) != RegistrationResult::Frozen) {
		return false;
	}
	LevelTransition receiver(types, *clock);
	if (receiver.prepare_resume(saved) || !base::hidden(receiver) || clock->begun() != 7 || clock->completed() != 7) {
		return false;
	}
	// Same west image, clock and receiver. A stranded private candidate also fails this control.
	const auto ticket = receiver.prepare_resume(pose);
	return ticket && base::hidden(receiver) && receiver.publish(ticket) && receiver.capture() == image(true, false) &&
			receiver.components() && receiver.components()->snapshot(marker.id).empty();
}

inline bool recover(const LevelResume &saved) {
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || !register_columns(types, &marker)) {
		return false;
	}
	std::uint64_t old_epoch = 0;
	CellLifecycle::Ticket old_ticket = 0;
	{
		LevelTransition old(types, *clock);
		if (old.prepare_resume(saved) || !base::hidden(old) || !types.freeze()) {
			return false;
		}
		const auto ticket = old.prepare_resume(saved);
		if (!ticket || !old.publish(ticket) || !old.world() || !old.cells()) {
			return false;
		}
		old_epoch = old.world()->epoch();
		old_ticket = old.cells()->prepare(east);
		if (!old_ticket || !old.cells()->cancel(old_ticket)) {
			return false;
		}
	}

	LevelTransition level(types, *clock);
	const auto abandoned = level.prepare_resume(saved);
	if (!abandoned || !base::hidden(level) || !level.cancel(abandoned) || level.publish(abandoned)) {
		return false;
	}
	const auto publication = level.prepare_resume(saved);
	if (!publication || !level.publish(publication) || !level.world() || !level.cells() || !level.components() ||
			level.capture() != image(true, false)) {
		return false;
	}
	auto &world = *level.world();
	auto &cells = *level.cells();
	const auto epoch = world.epoch();
	const auto root = world.find(west_root);
	const auto child = world.find(west_child);
	const auto west_intact = [&] {
		return world.find(west_root) == root && world.find(west_child) == child && owns(cells, west_child, west_root, west) &&
				level.components()->snapshot(resident.id) == std::vector<ComponentRow>{
					{ west_child, child, StableId{ 91 }, ComponentSwitch{ true } }
				};
	};
	const Observation before(world);
	const auto untouched = [&] {
		return before.matches(world) && west_intact() && !cells.active(east) && !cells.member(east_child) &&
				level.capture() == image(true, false) && level.components()->snapshot(marker.id).empty();
	};
	const auto ticket = cells.prepare(east);
	if (!ticket || ticket != old_ticket || epoch == old_epoch ||
			level.activate_for_resume_with_scalar(old_epoch, east, old_ticket, marker) || !untouched() ||
			cells.activate(ticket) || !untouched() ||
			level.activate_for_resume_with_scalar(epoch, east, ticket, resident) || !untouched() ||
			!cells.cancel(ticket) || !untouched() || !level.capture_resume()) {
		return false;
	}
	const auto retry = cells.prepare(east);
	if (!retry || retry == ticket || level.activate_for_resume_with_scalar(epoch, east, ticket, marker) || !untouched() ||
			!level.activate_for_resume_with_scalar(epoch, east, retry, marker)) {
		return false;
	}
	const auto owner = world.find(east_child);
	const auto restored = [&] {
		return west_intact() && level.capture() == image(false, true) && owns(cells, east_child, east_root, east) &&
				world.world_position(owner) == Vec3{ 9, 4, 0 } &&
				level.components()->snapshot(marker.id) == std::vector<ComponentRow>{
					{ east_child, owner, StableId{ 92 }, ComponentSwitch{ false } }
				} && level.components()->find(owner, marker.id) == ComponentValue{ StableId{ 92 } } &&
				level.components()->activation(owner, marker.id) == ComponentSwitch{ false };
	};
	const Observation after(world);
	return restored() && !level.activate_for_resume_with_scalar(epoch, east, retry, marker) &&
			after.matches(world) && restored();
}

inline bool run() {
	const auto saved = save(true);
	const auto pose = save(false);
	if (!saved || !pose || saved->tick() != 7 || pose->tick() != 7) {
		return false;
	}
	const TypeDescriptor variants[]{
		{ marker.id, marker.name, 2, marker.kind },
		{ marker.id, "resume.renamed", marker.version, marker.kind },
		{ marker.id, marker.name, marker.version, ValueKind::Vec3 },
		{ 11, marker.name, marker.version, marker.kind },
	};
	if (!mismatch(*saved, *pose, nullptr)) {
		return false;
	}
	for (const auto &variant : variants) {
		if (!mismatch(*saved, *pose, &variant)) {
			return false;
		}
	}
	return recover(*saved);
}

} // namespace egp::native_world_test::cell_component_refusal_cases

inline bool run_cell_component_refusal_cases() {
	return egp::native_world_test::cell_component_refusal_cases::run();
}
