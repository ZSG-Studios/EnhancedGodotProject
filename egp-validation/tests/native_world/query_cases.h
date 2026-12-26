#pragma once

#include "core/egp_world/query.h"
#include "core/egp_world/scheduler.h"

#include <array>
#include <initializer_list>
#include <iostream>
#include <type_traits>

namespace egp::native_world_test {

static_assert(std::is_constructible_v<SnapshotQuery, const Snapshot &>);
static_assert(!std::is_constructible_v<SnapshotQuery, Snapshot &&>);

inline bool query_check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world: query: " << description << '\n';
	}
	return condition;
}

inline bool query_ids_are(const SnapshotQuery &rows, std::initializer_list<StableId> expected) {
	if (rows.size() != expected.size()) {
		return false;
	}
	std::size_t index = 0;
	for (StableId id : expected) {
		if (rows[index].id != id) {
			return false;
		}
		++index;
	}
	return true;
}

inline bool check_query_in_phase(World &world, std::size_t workers) {
	const Snapshot before = world.snapshot();
	const auto epoch = world.epoch();
	const auto hash = world.state_hash();
	const auto events = world.events();
	std::array<bool, 2> checked{};
	Scheduler scheduler(workers);
	const std::vector<Job> jobs{
		{ Phase::Prepare, 2, [&](const Snapshot &phase) {
			const SnapshotQuery children(phase, QueryFilter{ .parent = 10, .first_id = 20, .last_id = 40 });
			checked[0] = &children.source() == &phase && query_ids_are(children, { 20, 40 }) &&
					children[0].local == Vec3{ 0, 2, 0 } && children[1].local == Vec3{ 0, 4, 0 };
			return Commands{};
		} },
		{ Phase::Prepare, 1, [&](const Snapshot &phase) {
			const SnapshotQuery roots(phase, QueryFilter{ .parent = 0 });
			checked[1] = &roots.source() == &phase && query_ids_are(roots, { 10, 50 });
			return Commands{};
		} },
	};
	return scheduler.run(world, jobs) && checked[0] && checked[1] &&
			world.snapshot() == before && world.epoch() == epoch &&
			world.state_hash() == hash && world.events() == events;
}

} // namespace egp::native_world_test

inline bool run_query_cases() {
	using namespace egp;
	using namespace egp::native_world_test;

	World world;
	const Snapshot expected{
		{ 10, 0, { 1, 0, 0 } },
		{ 20, 10, { 0, 2, 0 } },
		{ 30, 20, { 0, 3, 0 } },
		{ 40, 10, { 0, 4, 0 } },
		{ 50, 0, { 5, 0, 0 } },
	};
	const Snapshot shuffled{ expected[3], expected[0], expected[4], expected[2], expected[1] };
	if (!query_check(world.spawn_batch(shuffled), "seed World with a permuted batch")) {
		return false;
	}
	const Snapshot source = world.snapshot();
	if (!query_check(source == expected, "World snapshot contains the expected records")) {
		return false;
	}

	const SnapshotQuery ordered(source);
	const Snapshot equal_copy = shuffled;
	const SnapshotQuery reordered(shuffled);
	const SnapshotQuery copied(equal_copy);
	const Snapshot empty;
	if (!query_check(query_ids_are(ordered, { 10, 20, 30, 40, 50 }) &&
					query_ids_are(reordered, { 10, 20, 30, 40, 50 }) &&
					query_ids_are(copied, { 10, 20, 30, 40, 50 }),
					"default query returns all records in ascending stable-ID order") ||
			!query_check(&ordered.source() == &source && &reordered.source() == &shuffled &&
					&copied.source() == &equal_copy && &copied.source() != &reordered.source() &&
					&reordered[1] == &shuffled[4] && &reordered[3] == &shuffled[0] &&
					&copied[1] == &equal_copy[4] && shuffled == equal_copy,
					"ordered rows borrow their original records without changing source order") ||
			!query_check(SnapshotQuery(empty).size() == 0, "empty source yields no rows")) {
		return false;
	}

	if (!query_check(query_ids_are(SnapshotQuery(shuffled, QueryFilter{ .parent = 0 }), { 10, 50 }),
					"explicit zero parent selects only roots") ||
			!query_check(query_ids_are(SnapshotQuery(shuffled, QueryFilter{ .parent = 10 }), { 20, 40 }) &&
					query_ids_are(SnapshotQuery(shuffled, QueryFilter{ .parent = 20 }), { 30 }),
					"parent filter selects direct children in stable-ID order") ||
			!query_check(SnapshotQuery(shuffled, QueryFilter{ .parent = 99 }).size() == 0,
					"missing parent yields no rows") ||
			!query_check(query_ids_are(SnapshotQuery(shuffled, QueryFilter{ .first_id = 20, .last_id = 40 }),
					{ 20, 30, 40 }) &&
					query_ids_are(SnapshotQuery(shuffled, QueryFilter{ .parent = 10, .first_id = 20, .last_id = 40 }),
							{ 20, 40 }) &&
					query_ids_are(SnapshotQuery(shuffled, QueryFilter{ .first_id = 30, .last_id = 30 }), { 30 }),
					"inclusive range intersects the parent filter and permits a single ID") ||
			!query_check(SnapshotQuery(shuffled, QueryFilter{ .first_id = 40, .last_id = 20 }).size() == 0,
					"inverted range yields no rows")) {
		return false;
	}

	if (!query_check(check_query_in_phase(world, 1), "one worker reads the expected rows inside its phase") ||
			!query_check(check_query_in_phase(world, 2), "two workers read the same rows without changing World")) {
		return false;
	}

	const Handle old_child = world.find(40);
	const SnapshotQuery old_children(source, QueryFilter{ .parent = 10 });
	const auto old_epoch = world.epoch();
	Snapshot replacement = expected;
	replacement[3] = { 40, 0, { 4, 0, 0 } };
	if (!query_check(world.alive(old_child) && world.restore(replacement) && world.epoch() != old_epoch,
					"restore enters a new epoch with different query data")) {
		return false;
	}
	const Snapshot restored = world.snapshot();
	const SnapshotQuery new_children(restored, QueryFilter{ .parent = 10 });
	const SnapshotQuery new_roots(restored, QueryFilter{ .parent = 0 });
	const Handle new_child = world.find(40);
	return query_check(!world.alive(old_child) && world.alive(new_child) && world.id(new_child) == 40,
				   "only the new epoch handle resolves the preserved stable ID") &&
			query_check(source == expected && &old_children.source() == &source &&
					query_ids_are(old_children, { 20, 40 }) && &old_children[1] == &source[3],
					"the still-live old snapshot keeps its original rows across restore") &&
			query_check(restored == replacement && &new_children.source() == &restored &&
					query_ids_are(new_children, { 20 }) && query_ids_are(new_roots, { 10, 40, 50 }),
					"a fresh snapshot reflects the restored parent filter results");
}
