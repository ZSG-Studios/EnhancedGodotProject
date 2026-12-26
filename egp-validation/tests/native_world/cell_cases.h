#pragma once

#include "core/egp_world/cell_lifecycle.h"

#include <cstddef>
#include <cstdint>
#include <iostream>
#include <vector>

namespace egp::native_world_test::cell_cases {

using namespace documents;

inline constexpr Instance instance{ 7 };
inline constexpr Cell west{ 1 };
inline constexpr Cell east{ 2 };
inline constexpr StableId west_root = 10;
inline constexpr StableId west_child = 11;
inline constexpr StableId east_root = 12;
inline constexpr StableId east_child = 13;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world cell: " << description << '\n';
	}
	return condition;
}

inline Scene fixture_scene() {
	const Pin entry{ Doc{ 1 }, 1 };
	const Pin prefab{ Doc{ 2 }, 1 };
	const Object root{ 1 };
	return { entry, instance, {
		{ entry, {}, { { Placement{ 1 }, prefab, {}, west }, { Placement{ 2 }, prefab, {}, east } } },
		{ prefab, { { root, {}, { 2, 0, 0 }, "root" }, { Object{ 2 }, root, { 0, 3, 0 }, "child" } }, {} },
	} };
}

struct Observation {
	Snapshot records;
	std::vector<Event> events;
	std::uint64_t epoch;
	std::uint64_t hash;
	std::vector<Handle> handles;

	explicit Observation(const World &world) :
			records(world.snapshot()), events(world.events()), epoch(world.epoch()), hash(world.state_hash()) {
		for (const Record &record : records) {
			handles.push_back(world.find(record.id));
		}
	}

	bool matches(const World &world) const {
		if (records != world.snapshot() || events != world.events() || epoch != world.epoch() || hash != world.state_hash()) {
			return false;
		}
		for (std::size_t index = 0; index < records.size(); ++index) {
			if (world.find(records[index].id) != handles[index] || !world.alive(handles[index])) {
				return false;
			}
		}
		return true;
	}
};

inline bool owns(const CellLifecycle &cells, StableId id, StableId root, Cell cell) {
	const auto member = cells.member(id);
	return member && member->owner == instance && member->placed_root == root && member->cell == cell;
}

inline bool check_duplicate_id(const Draft &draft) {
	World world;
	CellLifecycle cells(world, draft);
	const auto ticket = cells.prepare(west);
	const Handle occupied = world.create(west_child, { 9, 0, 0 });
	if (!check(cells.valid() && ticket != 0 && world.alive(occupied), "reserve a cell then occupy its last stable ID")) {
		return false;
	}

	const Observation before(world);
	return check(!cells.activate(ticket) && before.matches(world) && !cells.active(west) &&
							world.find(west_root) == Handle{} && !cells.member(west_root) && !cells.member(west_child),
				   "late duplicate ID rejects the entire cell and preserves the unrelated live owner") &&
			check(cells.cancel(ticket) && cells.prepare(west) == 0 && before.matches(world),
					"failed activation remains cancellable and active collision blocks preparation");
}

inline bool check_lifecycle(const Draft &draft) {
	World world;
	CellLifecycle cells(world, draft);
	const Observation initial(world);
	const auto cancelled = cells.prepare(west);
	if (!check(cells.valid() && cancelled != 0 && cells.prepare(west) == 0 && !cells.active(west) &&
							!cells.member(west_root) && !cells.member(west_child) && initial.matches(world),
				"preparation reserves one ticket without publishing entities") ||
			!check(cells.cancel(cancelled) && !cells.cancel(cancelled) && !cells.activate(cancelled) &&
							!cells.active(west) && initial.matches(world),
					"cancellation consumes the ticket without publishing a populated cell")) {
		return false;
	}

	const Snapshot west_records{ { west_root, 0, { 2, 0, 0 } }, { west_child, west_root, { 0, 3, 0 } } };
	const Snapshot east_records{ { east_root, 0, { 2, 0, 0 } }, { east_child, east_root, { 0, 3, 0 } } };
	Snapshot both = west_records;
	both.insert(both.end(), east_records.begin(), east_records.end());
	const auto west_ticket = cells.prepare(west);
	if (!check(west_ticket != 0 && west_ticket != cancelled && !cells.activate(cancelled) &&
							initial.matches(world) && cells.activate(west_ticket),
				"fresh ticket survives refusal of cancelled ticket and publishes west") ||
			!check(world.snapshot() == west_records && world.epoch() == initial.epoch &&
							world.events() == std::vector<Event>{ { EventKind::Created, west_root, 0 },
									{ EventKind::Created, west_child, west_root } } &&
							cells.active(west) && owns(cells, west_root, west_root, west) &&
							owns(cells, west_child, west_root, west) && !cells.active(east),
					"activation publishes exactly the west placement, its ownership and two ordered events")) {
		return false;
	}
	const Observation west_live(world);
	const auto east_ticket = cells.prepare(east);
	if (!check(!cells.activate(west_ticket) && cells.prepare(west) == 0 && west_live.matches(world),
				"consumed ticket and active cell cannot publish twice") ||
			!check(east_ticket != 0 && cells.activate(east_ticket) && world.snapshot() == both &&
							owns(cells, east_root, east_root, east) && owns(cells, east_child, east_root, east),
					"east placement has distinct stable IDs and ownership") ||
			!check(world.reparent(world.find(east_root), world.find(west_root), Preserve::Local),
					"create a live cross-cell hierarchy edge")) {
		return false;
	}
	const Observation linked(world);
	const auto memberships_live = [&] {
		return cells.valid() && cells.active(west) && cells.active(east) &&
				owns(cells, west_root, west_root, west) && owns(cells, west_child, west_root, west) &&
				owns(cells, east_root, east_root, east) && owns(cells, east_child, east_root, east);
	};
	const auto crossing_intact = [&] {
		return linked.matches(world) && memberships_live() &&
				world.parent(world.find(east_root)) == world.find(west_root) &&
				world.world_position(world.find(east_child)) == Vec3{ 4, 3, 0 };
	};
	if (!check(!cells.deactivate(west) && crossing_intact(),
				"unload rejects a child from another cell without mutation") ||
			!check(!cells.deactivate(east) && crossing_intact(),
					"unload rejects a parent in another cell without mutation") ||
			!check(world.reparent(world.find(east_root), {}, Preserve::Local) && world.snapshot() == both,
					"detach the cross-cell link before retiring west")) {
		return false;
	}

	const auto full_hash = world.state_hash();
	const auto full_epoch = world.epoch();
	const Handle original_root = world.find(west_root);
	const Handle original_child = world.find(west_child);
	const Handle surviving_root = world.find(east_root);
	const Handle surviving_child = world.find(east_child);
	for (int cycle = 0; cycle < 2; ++cycle) {
		const Handle old_root = world.find(west_root);
		const Handle old_child = world.find(west_child);
		auto retirement_events = world.events();
		retirement_events.push_back({ EventKind::Destroyed, west_child, west_root });
		retirement_events.push_back({ EventKind::Destroyed, west_root, 0 });
		if (!check(cells.deactivate(west) && cells.valid() && !cells.active(west) && cells.active(east) &&
							world.snapshot() == east_records && world.epoch() == full_epoch && world.events() == retirement_events &&
							world.find(east_root) == surviving_root && world.find(east_child) == surviving_child &&
							world.alive(surviving_root) && world.alive(surviving_child) &&
							!cells.member(west_root) && !cells.member(west_child) &&
							world.find(west_root) == Handle{} && world.find(west_child) == Handle{} &&
							!world.alive(old_root) && !world.alive(old_child) &&
							owns(cells, east_root, east_root, east) && owns(cells, east_child, east_root, east) &&
							world.world_position(world.find(east_child)) == Vec3{ 2, 3, 0 },
					"populated retirement removes only west and leaves the east placement intact")) {
			return false;
		}
		const Observation unloaded(world);
		if (!check(!cells.deactivate(west) && unloaded.matches(world), "repeated unload is rejected without mutation") ||
				!check(world.create(west_root) == Handle{} && !world.spawn_batch(west_records) && unloaded.matches(world),
						"ordinary spawning cannot claim IDs reserved for cell reload")) {
			return false;
		}

		const auto withdrawn = cells.prepare(west);
		if (!check(withdrawn != 0 && cells.cancel(withdrawn) && !cells.activate(withdrawn) &&
							unloaded.matches(world) && !cells.active(west) && !cells.member(west_root) &&
							!cells.member(west_child) && cells.active(east),
					"cancelled reload leaves west retired and preserves the east placement")) {
			return false;
		}

		const auto ticket = cells.prepare(west);
		auto expected_events = unloaded.events;
		expected_events.push_back({ EventKind::Created, west_root, 0 });
		expected_events.push_back({ EventKind::Created, west_child, west_root });
		if (!check(ticket != 0 && ticket != withdrawn && !cells.activate(withdrawn) &&
							unloaded.matches(world) && cells.activate(ticket) &&
							world.snapshot() == both && world.state_hash() == full_hash &&
							world.epoch() == unloaded.epoch && world.events() == expected_events && memberships_live() &&
							world.find(east_root) == surviving_root && world.find(east_child) == surviving_child &&
							world.alive(world.find(west_root)) && world.alive(world.find(west_child)) &&
							world.find(west_root) != old_root && world.find(west_child) != old_child &&
							!world.alive(old_root) && !world.alive(old_child) &&
							!world.alive(original_root) && !world.alive(original_child) &&
							world.world_position(world.find(west_child)) == Vec3{ 2, 3, 0 },
					"reload restores the same logical state and ownership without reviving old handles")) {
			return false;
		}
	}
	return true;
}

} // namespace egp::native_world_test::cell_cases

inline bool run_cell_cases() {
	using namespace egp::native_world_test::cell_cases;
	const Draft draft(fixture_scene(), west_root);
	return check_duplicate_id(draft) && check_lifecycle(draft);
}
