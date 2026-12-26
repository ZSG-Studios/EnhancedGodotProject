#pragma once

#include "cell_cases.h"
#include "core/egp_world/level_transition.h"

inline bool run_cell_recovery_cases() {
	using namespace egp;
	using namespace egp::native_world_test::cell_cases;

	TypeRegistry registry;
	if (!registry.freeze()) {
		return false;
	}
	documents::Draft draft(fixture_scene(), west_root);
	CheckpointScene source(registry);
	CellLifecycle original(source.world(), draft);
	const auto load = original.prepare(east);
	if (!check(load && original.activate(load) && original.deactivate(east), "retire east before west ever loads")) {
		return false;
	}
	const std::vector<Event> donor_events{
		{ EventKind::Created, 12, 0 }, { EventKind::Created, 13, 12 },
		{ EventKind::Destroyed, 13, 12 }, { EventKind::Destroyed, 12, 0 },
	};
	if (!check(source.world().events() == donor_events, "east creates parent first and retires child first")) {
		return false;
	}
	const auto saved = source.capture(0);
	CheckpointScene recovered(registry);
	const documents::Key root{ instance, { documents::Placement{ 2 } }, documents::Object{ 1 } };
	if (!check(saved && saved->records.empty() && saved->retired_ids == std::vector<StableId>{ east_root, east_child } &&
						recovered.restore(*saved, 0) && draft.move(root, east, west) && draft.id(root) == east_root,
				"move the retired subtree into the fresh placement's cell without changing its identity")) {
		return false;
	}

	// A reservation carries no proof of ownership. A new controller cannot adopt
	// the old reload privilege, even when its draft names the same stable IDs.
	CellLifecycle moved(recovered.world(), draft);
	const Observation before(recovered.world());
	if (!check(before.events == std::vector<Event>{ { EventKind::Restored, 0, 0 } },
				"the replacement World starts with exactly one restore event")) {
		return false;
	}
	const auto ticket = moved.prepare(west);
	if (!check(ticket && !moved.activate(ticket) && !moved.active(west) && !moved.member(west_root) &&
						!moved.member(east_child) && before.matches(recovered.world()) && recovered.capture(0) == saved &&
						!moved.activate(ticket) && !moved.active(west) && !moved.member(west_root) && !moved.member(east_child) &&
						before.matches(recovered.world()) && recovered.capture(0) == saved &&
						moved.cancel(ticket) && !moved.activate(ticket) && before.matches(recovered.world()) && recovered.capture(0) == saved,
				"late retired IDs reject the whole mixed batch and cancellation preserves every reservation")) {
		return false;
	}

	FixedStep clock(10, 2);
	LevelTransition levels(registry, clock);
	const auto fresh = levels.prepare(draft, { west });
	const std::vector<Event> fresh_events{
		{ EventKind::Created, 10, 0 }, { EventKind::Created, 12, 0 },
		{ EventKind::Created, 11, 10 }, { EventKind::Created, 13, 12 },
	};
	return check(fresh && levels.publish(fresh) && levels.cells() && levels.world() &&
							levels.world()->events() == fresh_events && levels.world()->snapshot().size() == 4 && !levels.cells()->active(east) &&
							owns(*levels.cells(), west_root, west_root, west) && owns(*levels.cells(), west_child, west_root, west) &&
							owns(*levels.cells(), east_root, east_root, west) && owns(*levels.cells(), east_child, east_root, west) &&
							before.matches(recovered.world()) && recovered.capture(0) == saved,
			"a fresh level admits both placements in west without consuming the restored World's reservations");
}
