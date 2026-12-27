#pragma once

#include "cell_resume_cases.h"

#include <optional>
#include <tuple>
#include <vector>

namespace egp::native_world_test::cell_pose_refusal_cases {

using namespace cell_cases;
namespace base = cell_resume_cases;

// capture() is deliberately unavailable during an open tick. Observe the
// actual live rows, component owners, membership and reservations there too.
inline bool refuse_both(LevelTransition &level, const FixedStep &clock) {
	const auto *world = level.world();
	const auto *store = level.components();
	const auto *cells = level.cells();
	if (!world || !store || !cells || !cells->active(east) ||
			!owns(*cells, east_root, east_root, east) || !owns(*cells, east_child, east_root, east)) {
		return false;
	}
	const Observation before(*world);
	const auto observe = [&] {
		using Resident = std::tuple<StableId, Instance, StableId, Cell, std::size_t,
				std::optional<Vec3>, std::vector<Handle>>;
		std::vector<Resident> membership;
		for (const auto &row : before.records) {
			if (const auto member = cells->member(row.id)) {
				const auto handle = world->find(row.id);
				membership.emplace_back(row.id, member->owner, member->placed_root, member->cell, member->order,
						world->world_position(handle), world->children(handle));
			}
		}
		return std::tuple{ level.instance(), cells->active(west), cells->active(east), membership,
			world->retired_ids(), store->snapshot(base::marker.id), level.capture(), level.capture_resume().has_value(),
			clock.duration(), clock.scheduled(), clock.begun(), clock.completed(), clock.outstanding(),
			clock.remainder(), clock.paused() };
	};
	const auto saved = observe();
	const auto unchanged = [&] {
		return level.world() == world && level.components() == store && level.cells() == cells &&
				before.matches(*world) && observe() == saved;
	};
	return !level.deactivate_for_resume(east) && unchanged() &&
			!level.deactivate_for_resume_with_pose(east) && unchanged();
}

inline bool hierarchy(TypeRegistry &types, FixedStep &clock) {
	LevelTransition level(types, clock);
	if (!base::launch(level)) {
		return false;
	}
	auto &world = *level.world();
	const auto root = world.find(east_root);
	const auto child = world.find(east_child);
	// First change only the parent. Then restore that edge while leaving
	// the child at its detached world position, changing only its local.
	if (!world.reparent(child, {}, Preserve::Local) || world.parent(child) != Handle{} ||
			world.local_position(child) != Vec3{ 0, 3, 0 } || !level.capture() || level.capture_resume() ||
			!refuse_both(level, clock)) {
		return false;
	}
	return world.reparent(child, root, Preserve::World) && world.parent(child) == root &&
			world.local_position(child) == Vec3{ -2, 3, 0 } && world.world_position(child) == Vec3{ 0, 3, 0 } &&
			level.capture_resume() && refuse_both(level, clock);
}

inline bool root_payload(TypeRegistry &types, FixedStep &clock) {
	LevelTransition level(types, clock);
	if (!base::launch(level)) {
		return false;
	}
	const auto root = level.world()->find(east_root);
	auto &store = *level.components();
	const auto intact = [&](bool enabled) {
		return store.find(root, base::marker.id) == ComponentValue{ StableId{ 92 } } &&
				store.activation(root, base::marker.id) == ComponentSwitch{ enabled } &&
				level.capture_resume() && refuse_both(level, clock);
	};
	// No changed pose can mask the payload guard on either route.
	return store.insert(root, base::marker.id, StableId{ 92 }) && intact(true) &&
			store.set_enabled(root, base::marker.id, false) == SwitchResult::Changed && intact(false);
}

inline bool pending_work(TypeRegistry &types, FixedStep &clock) {
	LevelTransition level(types, clock);
	if (!base::launch(level)) {
		return false;
	}
	const Draft draft(fixture_scene(), west_root);
	const auto replacement = level.prepare(draft, { west, east });
	if (!replacement || level.capture_resume() || !refuse_both(level, clock) ||
			!level.cancel(replacement) || level.publish(replacement) || !level.capture_resume()) {
		return false;
	}

	// A different cell's pending activation must survive both refusals.
	if (!level.components()->remove(level.world()->find(west_child), base::marker.id) ||
			!level.deactivate_for_resume(west) || !level.capture_resume()) {
		return false;
	}
	auto &cells = *level.cells();
	const auto activation = cells.prepare(west);
	if (!activation || cells.active(west) || level.capture_resume() || !refuse_both(level, clock)) {
		return false;
	}
	return cells.cancel(activation) && !cells.activate(activation) && level.capture_resume() &&
			cells.active(east) && !cells.active(west);
}

inline bool open_tick(TypeRegistry &types, FixedStep &clock) {
	LevelTransition level(types, clock);
	if (!base::launch(level) || !clock.advance(25) || clock.begin_tick() != 8 ||
			clock.completed() != 7 || clock.outstanding() != 2 || clock.remainder() != 5 ||
			level.capture() || !refuse_both(level, clock)) {
		return false;
	}
	// The original second tick must still be available without another advance.
	auto expected = base::expected(false);
	expected.tick = 9;
	return clock.complete_tick(8) && clock.begin_tick() == 9 && clock.complete_tick(9) &&
			!clock.outstanding() && clock.remainder() == 5 && level.capture() == expected;
}

} // namespace egp::native_world_test::cell_pose_refusal_cases

inline bool run_cell_pose_refusal_cases() {
	namespace cases = egp::native_world_test::cell_pose_refusal_cases;
	egp::TypeRegistry types;
	auto clock = egp::FixedStep::from_completed(10, 2, 7);
	if (!clock || types.register_type(cases::base::marker) != egp::RegistrationResult::Added || !types.freeze()) {
		return false;
	}
	const bool hierarchy = cases::hierarchy(types, *clock);
	const bool payload = cases::root_payload(types, *clock);
	const bool pending = cases::pending_work(types, *clock);
	const bool barrier = cases::open_tick(types, *clock);
	return hierarchy && payload && pending && barrier;
}
