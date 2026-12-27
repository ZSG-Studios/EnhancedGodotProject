#pragma once

#include "cell_resume_cases.h"

#include <optional>

namespace egp::native_world_test::cell_component_policy_cases {

using namespace cell_cases;
namespace base = cell_resume_cases;
using base::marker;

// The coordinator knows which descriptor is opaque. Both columns deliberately
// have the same kind and integer payload, even though only one is a reference.
inline const TypeDescriptor west_link{ 42, "resume.west_link", 1, ValueKind::StableId };
inline const TypeDescriptor changed{ marker.id, marker.name, 2, marker.kind };

inline bool configure(TypeRegistry &types) {
	return types.register_type(marker) == RegistrationResult::Added &&
			types.register_type(west_link) == RegistrationResult::Added && types.freeze();
}

inline WorldCheckpoint resident() {
	auto result = base::expected(false);
	result.components.front().rows.push_back({ east_child, west_child, ComponentSwitch{ false } });
	return result;
}

inline std::optional<LevelResume> save() {
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || !configure(types)) {
		return std::nullopt;
	}
	LevelTransition level(types, *clock);
	if (!base::launch(level)) {
		return std::nullopt;
	}
	auto &world = *level.world();
	auto &store = *level.components();
	const auto root = world.find(east_root);
	const auto child = world.find(east_child);
	if (!store.insert(root, west_link.id, west_child) ||
			!store.insert(child, marker.id, west_child, ComponentSwitch{ false })) {
		return std::nullopt;
	}
	const Observation before(world);
	const auto intact = [&](const WorldCheckpoint &expected) {
		return before.matches(world) && level.capture() == expected && level.cells()->active(east) &&
				owns(*level.cells(), east_root, east_root, east) && owns(*level.cells(), east_child, east_root, east);
	};
	// Keep authored poses unchanged so the payload alone rules out strict unload.
	auto mixed = resident();
	mixed.components.push_back({ west_link, { { east_root, west_child } } });
	if (!intact(mixed) || level.deactivate_for_resume(east) || !intact(mixed) ||
			level.deactivate_for_resume_with_pose(east) || !intact(mixed) ||
			level.deactivate_for_resume_with_scalar(east, marker) || !intact(mixed) ||
			!store.remove(child, marker.id)) {
		return std::nullopt;
	}
	auto link_only = base::expected(false);
	link_only.components.push_back(mixed.components.back());
	if (!intact(link_only) || level.deactivate_for_resume_with_scalar(east, marker) || !intact(link_only) ||
			!store.remove(root, west_link.id) || !store.insert(child, marker.id, west_child, ComponentSwitch{ false }) ||
			!intact(resident()) || level.deactivate_for_resume_with_scalar(east, changed) || !intact(resident()) ||
			!level.deactivate_for_resume_with_scalar(east, marker) || level.capture() != base::expected(true)) {
		return std::nullopt;
	}
	return level.capture_resume();
}

inline bool same_owner() {
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || !configure(types)) {
		return false;
	}
	LevelTransition level(types, *clock);
	if (!base::launch(level, true)) {
		return false;
	}
	auto &world = *level.world();
	auto &store = *level.components();
	auto &cells = *level.cells();
	const auto owner = world.find(east_child);
	const auto target = world.find(west_child);
	const Observation before(world);
	// The disabled scalar and enabled link share a kind and owner. Distinct
	// values make an accidental substitution observable after reactivation.
	auto scalar_only = base::expected(false);
	scalar_only.components.front().rows.push_back({ east_child, StableId{ 92 }, ComponentSwitch{ false } });
	auto both = scalar_only;
	both.components.push_back({ west_link, { { east_child, west_child } } });
	if (!store.insert(owner, west_link.id, west_child)) {
		return false;
	}
	const auto unchanged = [&]() {
		return before.matches(world) && cells.active(east) && owns(cells, east_child, east_root, east) &&
				level.capture() == both && store.find(owner, marker.id) == ComponentValue{ StableId{ 92 } } &&
				store.activation(owner, marker.id) == ComponentSwitch{ false } &&
				store.find(owner, west_link.id) == ComponentValue{ west_child } &&
				store.activation(owner, west_link.id) == ComponentSwitch{ true };
	};
	if (!unchanged() || level.deactivate_for_resume_with_scalar(east, marker) || !unchanged()) {
		return false;
	}
	if (!store.remove(owner, west_link.id) || !before.matches(world) || level.capture() != scalar_only ||
			!store.snapshot(west_link.id).empty() || !level.deactivate_for_resume_with_scalar(east, marker) ||
			world.alive(owner) || cells.active(east) || level.capture() != base::expected(true)) {
		return false;
	}
	const auto request = cells.prepare(east);
	if (!request || !level.activate_for_resume_with_scalar(world.epoch(), east, request, marker)) {
		return false;
	}
	const auto restored = world.find(east_child);
	return restored != owner && world.alive(restored) && !world.alive(owner) && world.find(west_child) == target &&
			cells.active(east) && owns(cells, east_child, east_root, east) && level.capture() == scalar_only &&
			store.find(restored, marker.id) == ComponentValue{ StableId{ 92 } } &&
			store.activation(restored, marker.id) == ComponentSwitch{ false } &&
			!store.find(restored, west_link.id) && !store.activation(restored, west_link.id) &&
			store.snapshot(west_link.id).empty();
}

inline bool run() {
	if (!same_owner()) {
		return false;
	}
	const auto saved = save();
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	if (!saved || !clock || !configure(types)) {
		return false;
	}
	LevelTransition level(types, *clock);
	const auto publication = level.prepare_resume(*saved);
	if (!publication || !level.publish(publication) || !level.world() || !level.cells() || !level.components()) {
		return false;
	}
	auto &world = *level.world();
	auto &store = *level.components();
	const auto survivor = world.find(west_child);
	const auto epoch = world.epoch();
	const Observation before(world);
	const auto ticket = level.cells()->prepare(east);
	const auto unchanged = [&]() {
		return before.matches(world) && !level.cells()->active(east) &&
				level.capture() == base::expected(true) && store.snapshot(west_link.id).empty();
	};
	if (!ticket || !unchanged() || level.activate_for_resume_with_scalar(epoch, east, ticket, west_link) ||
			!unchanged() || level.activate_for_resume_with_scalar(epoch, east, ticket, changed) || !unchanged() ||
			!level.activate_for_resume_with_scalar(epoch, east, ticket, marker)) {
		return false;
	}
	const auto root = world.find(east_root);
	const auto child = world.find(east_child);
	return world.alive(survivor) && world.find(west_child) == survivor && world.alive(root) && world.alive(child) &&
			owns(*level.cells(), east_child, east_root, east) && level.capture() == resident() &&
			store.find(child, marker.id) == ComponentValue{ west_child } &&
			store.activation(child, marker.id) == ComponentSwitch{ false } &&
			!store.find(root, west_link.id) && !store.activation(root, west_link.id) && store.snapshot(west_link.id).empty();
}

} // namespace egp::native_world_test::cell_component_policy_cases

inline bool run_cell_component_policy_cases() {
	return egp::native_world_test::cell_component_policy_cases::run();
}
