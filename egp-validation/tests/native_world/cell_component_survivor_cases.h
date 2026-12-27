#pragma once

#include "cell_component_cases.h"
#include "cell_component_refusal_cases.h"

#include <optional>
#include <vector>

namespace egp::native_world_test::cell_component_survivor_cases {

using namespace cell_cases;
namespace base = cell_resume_cases;
namespace positive = cell_component_cases;
namespace refusal = cell_component_refusal_cases;
using base::marker;
using refusal::resident;

inline constexpr StableId temporary = 201;

inline WorldCheckpoint expected_image(bool dormant) {
	auto image = dormant ? base::expected(true) : positive::resident(positive::first);
	if (!dormant) {
		auto &rows = image.components.front().rows;
		rows.insert(rows.begin() + 1, ComponentRecord{ east_root, StableId{ 94 } });
	}
	image.components.insert(image.components.begin(),
			ComponentColumn{ resident, { { west_child, StableId{ 81 }, ComponentSwitch{ false } } } });
	return image;
}

inline bool reenter(LevelTransition &level, const positive::Saved &saved, bool check_refusal) {
	auto *world = level.world();
	auto *store = level.components();
	auto *cells = level.cells();
	if (!world || !store || !cells || level.capture() != expected_image(true)) {
		return false;
	}
	const auto epoch = world->epoch();
	const auto survivor = world->find(west_child);
	// Unload prunes stale bindings. Create this one only after unload or publication.
	const auto expired = world->create(temporary);
	if (!world->alive(expired) || !store->insert(expired, resident.id, StableId{ 82 }) || !world->destroy(expired)) {
		return false;
	}
	auto dormant = expected_image(true);
	auto full = expected_image(false);
	dormant.retired_ids.push_back(temporary);
	full.retired_ids.push_back(temporary);
	const Observation before(*world);
	const std::vector<ComponentRow> west_column{ { west_child, survivor, StableId{ 81 }, ComponentSwitch{ false } } };
	std::vector<ComponentRow> markers{ { west_child, survivor, StableId{ 91 } } };
	const auto intact = [&]() {
		return level.world() == world && level.components() == store && level.cells() == cells &&
				world->epoch() == epoch && world->alive(survivor) && world->find(west_child) == survivor &&
				owns(*cells, west_child, west_root, west) && store->snapshot(resident.id) == west_column &&
				store->find(survivor, resident.id) == ComponentValue{ StableId{ 81 } } &&
				store->activation(survivor, resident.id) == ComponentSwitch{ false } &&
				store->find(survivor, marker.id) == ComponentValue{ StableId{ 91 } } &&
				store->activation(survivor, marker.id) == ComponentSwitch{ true } &&
				!world->alive(expired) && !store->find(expired, resident.id) &&
				!world->alive(saved.root) && !world->alive(saved.child) &&
				!store->find(saved.root, marker.id) && !store->find(saved.child, marker.id);
	};
	const auto hidden = [&]() {
		return intact() && before.matches(*world) && !cells->active(east) && !cells->member(east_root) &&
				!cells->member(east_child) && level.capture() == dormant && store->snapshot(marker.id) == markers;
	};
	const auto ticket = cells->prepare(east);
	if (!ticket || !hidden()) {
		return false;
	}
	if (check_refusal) {
		if (level.activate_for_resume_with_scalar(epoch, east, ticket, resident) || !hidden() ||
				cells->activate(ticket) || !hidden() || store->prune_stale() != 1 || !hidden()) {
			return false;
		}
	}
	// The success-only branch leaves the invisible row for the real commit to remove.
	if (!level.activate_for_resume_with_scalar(epoch, east, ticket, marker) || !intact() || store->prune_stale() != 0) {
		return false;
	}
	const auto root = world->find(east_root);
	const auto child = world->find(east_child);
	markers.push_back({ east_root, root, StableId{ 94 } });
	markers.push_back({ east_child, child, positive::first.value, positive::first.activation });
	auto events = before.events;
	events.push_back({ EventKind::Created, east_root, 0 });
	events.push_back({ EventKind::Created, east_child, east_root });
	if (!world->alive(root) || !world->alive(child) || world->parent(child) != root ||
			world->world_position(child) != positive::first.child_world || world->events() != events ||
			!owns(*cells, east_root, east_root, east) || !owns(*cells, east_child, east_root, east) ||
			store->snapshot(marker.id) != markers || level.capture() != full || !level.capture_resume()) {
		return false;
	}
	return store->set_enabled(survivor, resident.id, true) == SwitchResult::Changed &&
			store->set_enabled(survivor, resident.id, true) == SwitchResult::Unchanged &&
			store->activation(world->find(west_child), resident.id) == ComponentSwitch{ true } &&
			store->snapshot(marker.id) == markers &&
			store->set_enabled(survivor, resident.id, false) == SwitchResult::Changed &&
			intact() && level.capture() == full && world->events() == events;
}

inline bool exercise(bool check_refusal) {
	std::optional<positive::Saved> saved;
	{
		TypeRegistry types;
		auto clock = FixedStep::from_completed(10, 2, 7);
		if (!clock || !refusal::register_columns(types, &marker) || !types.freeze()) {
			return false;
		}
		LevelTransition donor(types, *clock);
		if (!base::launch(donor, true)) {
			return false;
		}
		auto &world = *donor.world();
		const auto root = world.find(east_root);
		const auto child = world.find(east_child);
		const auto survivor = world.find(west_child);
		if (!donor.components()->insert(survivor, resident.id, StableId{ 81 }, ComponentSwitch{ false }) ||
				!donor.components()->insert(root, marker.id, StableId{ 94 }) ||
				!world.apply_root_translations({ { east_root, root, positive::first.root } }) ||
				donor.capture() != expected_image(false) || !donor.deactivate_for_resume_with_scalar(east, marker)) {
			return false;
		}
		const auto proof = donor.capture_resume();
		if (!proof || world.find(west_child) != survivor) {
			return false;
		}
		saved.emplace(positive::Saved{ *proof, root, child, survivor });
		if (!reenter(donor, *saved, check_refusal)) {
			return false;
		}
	}
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || !refusal::register_columns(types, &marker) || !types.freeze()) {
		return false;
	}
	LevelTransition receiver(types, *clock);
	const auto publication = receiver.prepare_resume(saved->proof);
	return publication && receiver.publish(publication) && receiver.world() &&
			receiver.world()->epoch() != saved->west_owner.epoch && !receiver.world()->alive(saved->west_owner) &&
			reenter(receiver, *saved, check_refusal);
}

} // namespace egp::native_world_test::cell_component_survivor_cases

inline bool run_cell_component_survivor_cases() {
	const bool refusal = egp::native_world_test::cell_component_survivor_cases::exercise(true);
	const bool success = egp::native_world_test::cell_component_survivor_cases::exercise(false);
	return refusal && success;
}
