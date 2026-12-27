#pragma once

#include "cell_resume_cases.h"

#include <optional>
#include <vector>

namespace egp::native_world_test::cell_component_cases {

using namespace cell_cases;
namespace base = cell_resume_cases;
using base::marker;

struct Sample {
	Vec3 root;
	Vec3 child_world;
	StableId value;
	ComponentSwitch activation;
};

inline constexpr Sample first{ { 9, 1, 0 }, { 9, 4, 0 }, 92, ComponentSwitch{ false } };
inline constexpr Sample second{ { -4, 6, 2 }, { -4, 9, 2 }, 93, ComponentSwitch{ true } };

struct Saved {
	LevelResume proof;
	Handle root;
	Handle child;
	Handle west_owner;
};

inline WorldCheckpoint resident(const Sample &sample) {
	auto image = base::expected(false);
	image.records[2].local = sample.root;
	image.components.front().rows.push_back({ east_child, sample.value, sample.activation });
	return image;
}

inline bool reenter(LevelTransition &level, const Saved &saved, const Sample &sample) {
	auto &world = *level.world();
	auto &cells = *level.cells();
	auto &store = *level.components();
	const auto epoch = world.epoch();
	const auto survivor = world.find(west_child);
	const Observation before(world);
	const std::vector<ComponentRow> west_only{ { west_child, survivor, StableId{ 91 } } };
	const auto same_providers = [&]() {
		return level.world() == &world && level.cells() == &cells && level.components() == &store;
	};
	const auto stale_absent = [&]() {
		return !world.alive(saved.root) && !world.alive(saved.child) &&
				!store.find(saved.child, marker.id) && !store.activation(saved.child, marker.id);
	};
	const auto hidden = [&]() {
		return same_providers() && before.matches(world) && stale_absent() && !cells.active(east) &&
				!cells.member(east_root) && !cells.member(east_child) && owns(cells, west_child, west_root, west) &&
				level.capture() == base::expected(true) && store.snapshot(marker.id) == west_only;
	};
	if (!hidden() || !level.capture_resume()) {
		return false;
	}
	const auto cancelled = cells.prepare(east);
	if (!cancelled || cells.activate(cancelled) || !hidden() || level.capture_resume() ||
			!cells.cancel(cancelled) || !hidden() || !level.capture_resume()) {
		return false;
	}
	const auto ticket = cells.prepare(east);
	if (!ticket || ticket == cancelled || level.activate_for_resume_with_scalar(epoch, east, cancelled, marker) ||
			!hidden() || !level.activate_for_resume_with_scalar(epoch, east, ticket, marker)) {
		return false;
	}
	const Handle root = world.find(east_root), child = world.find(east_child);
	auto rows = west_only;
	rows.push_back({ east_child, child, sample.value, sample.activation });
	auto events = before.events;
	events.push_back({ EventKind::Created, east_root, 0 });
	events.push_back({ EventKind::Created, east_child, east_root });
	if (!same_providers() || world.epoch() != epoch || !stale_absent() || !world.alive(root) || !world.alive(child) ||
			world.find(west_child) != survivor || world.events() != events || world.parent(child) != root ||
			world.world_position(root) != sample.root || world.world_position(child) != sample.child_world ||
			!owns(cells, east_root, east_root, east) || !owns(cells, east_child, east_root, east) ||
			store.find(root, marker.id) || store.activation(root, marker.id) ||
			store.find(child, marker.id) != ComponentValue{ sample.value } ||
			store.activation(child, marker.id) != sample.activation || store.snapshot(marker.id) != rows ||
			level.capture() != resident(sample) || !level.capture_resume()) {
		return false;
	}
	const Observation visible(world);
	return !level.activate_for_resume_with_scalar(epoch, east, ticket, marker) && same_providers() && !cells.cancel(ticket) &&
			world.create(base::unrelated) == Handle{} && visible.matches(world) &&
			store.snapshot(marker.id) == rows && level.capture() == resident(sample);
}

inline bool direct(LevelTransition &level, const Sample &sample, std::optional<Saved> &saved) {
	auto &world = *level.world();
	auto &store = *level.components();
	const Handle root = world.find(east_root), child = world.find(east_child), survivor = world.find(west_child);
	if (!store.insert(root, marker.id, StableId{ 94 }) || !store.remove(root, marker.id) ||
			!world.apply_root_translations({ { east_root, root, sample.root } }) ||
			level.capture() != resident(sample) || !level.deactivate_for_resume_with_scalar(east, marker)) {
		return false;
	}
	const auto proof = level.capture_resume();
	if (!proof || proof->tick() != 7 || level.world() != &world || level.components() != &store || world.find(west_child) != survivor) {
		return false;
	}
	saved.emplace(Saved{ *proof, root, child, survivor });
	return reenter(level, *saved, sample);
}

inline bool restored(const Saved &saved, const Sample &sample) {
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || types.register_type(marker) != RegistrationResult::Added || !types.freeze()) {
		return false;
	}
	LevelTransition level(types, *clock);
	const auto ticket = level.prepare_resume(saved.proof);
	if (!ticket || !base::hidden(level) || !level.publish(ticket) || level.publish(ticket) ||
			!level.world() || !level.cells() || !level.components() || level.world()->epoch() != ticket ||
			ticket == saved.west_owner.epoch || level.world()->alive(saved.west_owner)) {
		return false;
	}
	return reenter(level, saved, sample) && clock->begun() == 7 && clock->completed() == 7;
}

inline bool restore_two_owners() {
	const StableId root_value = 95;
	const ComponentSwitch enabled{ true };
	auto expected = resident(first);
	auto &markers = expected.components.front().rows;
	markers.insert(markers.begin() + 1, ComponentRecord{ east_root, root_value, enabled });
	std::optional<Saved> saved;
	{
		TypeRegistry types;
		auto clock = FixedStep::from_completed(10, 2, 7);
		if (!clock || types.register_type(marker) != RegistrationResult::Added || !types.freeze()) {
			return false;
		}
		LevelTransition donor(types, *clock);
		if (!base::launch(donor, true)) {
			return false;
		}
		auto &source = *donor.world();
		const auto root = source.find(east_root), child = source.find(east_child), west_handle = source.find(west_child);
		if (!donor.components()->insert(root, marker.id, root_value, enabled) ||
				!source.apply_root_translations({ { east_root, root, first.root } }) ||
				donor.capture() != expected || !donor.deactivate_for_resume_with_scalar(east, marker) ||
				donor.capture() != base::expected(true) || source.find(west_child) != west_handle ||
				source.alive(root) || source.alive(child)) {
			return false;
		}
		const auto proof = donor.capture_resume();
		if (!proof || proof->tick() != 7) {
			return false;
		}
		saved.emplace(Saved{ *proof, root, child, west_handle });
	}

	TypeRegistry receiving;
	auto fresh = FixedStep::from_completed(10, 2, 7);
	if (!fresh || receiving.register_type(marker) != RegistrationResult::Added || !receiving.freeze()) {
		return false;
	}
	LevelTransition receiver(receiving, *fresh);
	const auto epoch = receiver.prepare_resume(saved->proof);
	if (!epoch || epoch == saved->root.epoch || !base::hidden(receiver) || !receiver.publish(epoch) ||
			!receiver.world() || !receiver.cells() || !receiver.components() || receiver.world()->epoch() != epoch ||
			receiver.capture() != base::expected(true)) {
		return false;
	}
	const auto west_handle = receiver.world()->find(west_child);
	const auto request = receiver.cells()->prepare(east);
	if (!request || !receiver.activate_for_resume_with_scalar(epoch, east, request, marker) ||
			!receiver.world() || !receiver.cells() || !receiver.components()) {
		return false;
	}
	const auto &world = *receiver.world();
	const auto &store = *receiver.components();
	const auto root = world.find(east_root), child = world.find(east_child);
	const std::vector<ComponentRow> ordered{
		{ west_child, west_handle, StableId{ 91 }, enabled },
		{ east_root, root, root_value, enabled },
		{ east_child, child, first.value, first.activation },
	};
	return world.epoch() == epoch && world.find(west_child) == west_handle && world.alive(west_handle) &&
			!world.alive(saved->west_owner) && !world.alive(saved->root) && !world.alive(saved->child) &&
			world.alive(root) && world.alive(child) && world.parent(child) == root &&
			world.world_position(root) == first.root && world.world_position(child) == first.child_world &&
			owns(*receiver.cells(), west_child, west_root, west) && owns(*receiver.cells(), east_root, east_root, east) &&
			owns(*receiver.cells(), east_child, east_root, east) && store.snapshot(marker.id) == ordered &&
			store.find(root, marker.id) == ComponentValue{ root_value } && store.activation(root, marker.id) == enabled &&
			store.find(child, marker.id) == ComponentValue{ first.value } && store.activation(child, marker.id) == first.activation &&
			receiver.capture() == expected && fresh->begun() == 7 && fresh->completed() == 7;
}

inline bool run() {
	if (!restore_two_owners()) {
		return false;
	}
	std::optional<Saved> disabled, enabled;
	{
		TypeRegistry types;
		auto clock = FixedStep::from_completed(10, 2, 7);
		if (!clock || types.register_type(marker) != RegistrationResult::Added || !types.freeze()) {
			return false;
		}
		LevelTransition donor(types, *clock);
		if (!base::launch(donor, true) || !direct(donor, first, disabled)) {
			return false;
		}
		const auto child = donor.world()->find(east_child);
		auto &store = *donor.components();
		if (!store.remove(child, marker.id) || !store.insert(child, marker.id, second.value, first.activation) ||
				store.set_enabled(child, marker.id, true) != SwitchResult::Changed ||
				!direct(donor, second, enabled) || clock->begun() != 7 || clock->completed() != 7) {
			return false;
		}
	}
	// Both proofs outlive the source controller, component store, clock and registry.
	const bool original = restored(*disabled, first);
	const bool changed = restored(*enabled, second);
	return original && changed;
}

} // namespace egp::native_world_test::cell_component_cases

inline bool run_cell_component_cases() {
	return egp::native_world_test::cell_component_cases::run();
}
