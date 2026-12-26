#pragma once

#include "core/egp_world/cell_lifecycle.h"
#include "core/egp_world/checkpoint.h"

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <iostream>
#include <optional>
#include <vector>

namespace egp::native_world_test::survival_cases {

using namespace documents;

inline constexpr Cell retiring{ 7 }, retained{ 8 };
inline constexpr Instance owner{ 12 };
inline constexpr StableId root = 100, x = 101, y = 102, z = 103, neighbor = 104, external = 900;
inline constexpr TypeId velocity = 41;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world survival: " << description << '\n';
	}
	return condition;
}

inline Scene fixture(bool reversed) {
	const Pin entry{ Doc{ 1 }, 1 }, tree{ Doc{ 2 }, 1 }, single{ Doc{ 3 }, 1 };
	Scene scene{ entry, owner, {
		{ entry, {}, { { Placement{ 1 }, tree, {}, retiring }, { Placement{ 2 }, single, {}, retained } } },
		{ tree, {
			{ Object{ 1 }, {}, { 1, 0, 0 }, "root" },
			{ Object{ 2 }, Object{ 1 }, { 2, 0, 0 }, "x" },
			{ Object{ 3 }, Object{ 1 }, { 3, 0, 0 }, "y" },
			{ Object{ 4 }, Object{ 2 }, { 4, 0, 0 }, "z" },
		}, {} },
		{ single, { { Object{ 1 }, {}, { 5, 0, 0 }, "neighbor" } }, {} },
	} };
	if (reversed) {
		std::ranges::reverse(scene.definitions[0].placements);
		std::ranges::reverse(scene.definitions[1].nodes);
	}
	return scene;
}

// Compare both logical checkpoint contents and physical identity at the barrier.
template <typename Action>
bool unchanged(CheckpointScene &scene, const CellLifecycle &cells, Action action) {
	World &world = scene.world();
	const auto before = scene.capture(10);
	if (!before) {
		return false;
	}
	const auto events = world.events();
	const auto hash = world.state_hash();
	const auto epoch = world.epoch();
	const auto rows = scene.components().snapshot(velocity);
	std::vector<Handle> handles;
	std::vector<std::optional<Member>> members;
	for (const Record &row : before->records) {
		handles.push_back(world.find(row.id));
		members.push_back(cells.member(row.id));
	}
	const bool live = cells.active(retiring);
	if (!action() || scene.capture(10) != before || world.events() != events || world.state_hash() != hash ||
			world.epoch() != epoch || scene.components().snapshot(velocity) != rows ||
			!cells.valid() || !cells.active(retained) || cells.active(retiring) != live) {
		return false;
	}
	for (std::size_t i = 0; i < handles.size(); ++i) {
		const auto id = before->records[i].id;
		const auto after = cells.member(id);
		const auto &prior = members[i];
		if (world.find(id) != handles[i] || !world.alive(handles[i]) || after.has_value() != prior.has_value() ||
				(after && (after->owner != prior->owner || after->placed_root != prior->placed_root ||
								  after->cell != prior->cell || after->order != prior->order))) {
			return false;
		}
	}
	return true;
}

inline bool check_restored_table(CheckpointScene &copy, const WorldCheckpoint &expected, Vec3 b, Vec3 c) {
	const auto *world = &copy.world();
	const auto *store = &copy.components();
	const auto epoch = world->epoch();
	const auto hash = world->state_hash();
	const Handle kept = world->find(neighbor), outside = world->find(external);
	const std::vector<ComponentRow> rows{ { neighbor, kept, b }, { external, outside, c } };
	const std::vector<Event> events{ { EventKind::Restored, 0, 0 } };
	const auto intact = [&] {
		return &copy.world() == world && &copy.components() == store &&
				copy.restored_tick() == expected.tick && copy.capture(expected.tick) == expected &&
				world->epoch() == epoch && world->state_hash() == hash && world->events() == events &&
				world->retired_ids() == expected.retired_ids && world->alive(kept) && world->alive(outside) &&
				world->find(neighbor) == kept && world->find(external) == outside && store->snapshot(velocity) == rows;
	};
	for (StableId id : expected.retired_ids) {
		if (!check(copy.world().create(id) == Handle{} &&
							!copy.world().spawn_batch({ { 901, neighbor, {} }, { id, external, {} } }) && intact(),
					"each unloaded ID still blocks creation and a whole mixed batch after restore")) {
			return false;
		}
	}

	WorldCheckpoint candidate = expected;
	++candidate.tick;
	candidate.records.front().local = { 99, 0, 0 };
	for (StableId live : { neighbor, external }) {
		candidate.retired_ids = expected.retired_ids;
		candidate.retired_ids.push_back(live);
		if (!check(!copy.restore(candidate, candidate.tick) && intact(),
					"overlap with either live survivor rejects the entire replacement")) {
			return false;
		}
	}
	// Stage a different valid reservation table, then fail on the final component.
	candidate.retired_ids = { 901 };
	candidate.components.front().rows.back().owner = 901;
	if (!check(!copy.restore(candidate, candidate.tick) && intact(),
				"late component rejection preserves both survivor bindings and all four reservations")) {
		return false;
	}
	const Handle fresh = copy.world().create(901, {}, kept);
	return check(world->alive(fresh) && world->parent(fresh) == kept && world->alive(outside) &&
					world->retired_ids() == expected.retired_ids && store->snapshot(velocity) == rows,
			"failed publication leaves the staged ID allocatable and both survivor rows intact");
}

inline bool exercise(std::uint32_t generation_limit, bool reversed, bool prune) {
	TypeRegistry types;
	const TypeDescriptor descriptor{ velocity, "test.velocity", 1, ValueKind::Vec3 };
	if (!check(types.register_type(descriptor) == RegistrationResult::Added && types.freeze(), "freeze velocity schema")) {
		return false;
	}
	CheckpointScene scene(types, generation_limit);
	World &world = scene.world();
	ComponentStore &store = scene.components();
	const Draft draft(fixture(reversed), root);
	CellLifecycle cells(world, draft);
	if (!check(cells.activate(cells.prepare(retiring)) && cells.activate(cells.prepare(retained)),
				"activate the tree and its independent neighbor")) {
		return false;
	}
	const auto epoch = world.epoch();
	const Handle old = world.find(x), kept = world.find(neighbor);
	const Handle outside = world.create(external, { 9, 0, 0 });
	const Vec3 a{ 1, 2, 3 }, b{ 4, 5, 6 }, c{ 7, 8, 9 };
	const std::vector<ComponentRow> survivors{ { neighbor, kept, b }, { external, outside, c } };
	const auto intact = [&] {
		const auto member = cells.member(neighbor);
		return world.epoch() == epoch && world.find(neighbor) == kept && world.find(external) == outside &&
				world.world_position(kept) == Vec3{ 5, 0, 0 } && world.world_position(outside) == Vec3{ 9, 0, 0 } &&
				member && member->owner == owner && member->cell == retained && member->placed_root == neighbor &&
				!cells.member(external) && store.find(kept, velocity) == ComponentValue{ b } &&
				store.find(outside, velocity) == ComponentValue{ c };
	};
	if (!check(store.insert(old, velocity, a) && store.insert(kept, velocity, b) &&
						store.insert(outside, velocity, c) && intact(), "seed three independent component owners") ||
			!check(world.reparent(outside, world.find(z), Preserve::Local) &&
							unchanged(scene, cells, [&] { return !cells.deactivate(retiring); }) &&
							world.reparent(outside, {}, Preserve::Local) && intact(),
					"external descendant blocks unload without disturbing owners, rows or membership")) {
		return false;
	}

	auto events = world.events();
	events.insert(events.end(), { { EventKind::Destroyed, z, x }, { EventKind::Destroyed, y, root },
										{ EventKind::Destroyed, x, root }, { EventKind::Destroyed, root, 0 } });
	if (!check(cells.deactivate(retiring) && world.events() == events && intact() &&
						!world.alive(old) && !cells.member(x) && !store.find(old, velocity) &&
						store.snapshot(velocity) == survivors, "reverse breadth-first retirement hides only the retired row")) {
		return false;
	}
	const WorldCheckpoint expected{ 11, { { neighbor, 0, { 5, 0, 0 } }, { external, 0, { 9, 0, 0 } } },
		{ { descriptor, { { neighbor, b }, { external, c } } } }, { root, x, y, z } };
	const auto saved = scene.capture(11);
	// Restore into a separate owner. Swapping the source would invalidate cells.
	CheckpointScene copy(types);
	if (!check(saved == expected && world.retired_ids() == expected.retired_ids &&
						copy.restore(*saved, 11) && copy.capture(11) == saved &&
						!copy.world().alive(kept) && !copy.world().alive(outside) && copy.world().find(x) == Handle{} &&
						copy.components().find(copy.world().find(neighbor), velocity) == ComponentValue{ b },
				"checkpoint excludes unpruned stale rows and rebinds survivors in a new World") ||
			!check_restored_table(copy, expected, b, c)) {
		return false;
	}

	const auto cancelled = cells.prepare(retiring);
	if (!check(cancelled && unchanged(scene, cells, [&] {
			return cells.cancel(cancelled) && !cells.activate(cancelled) && !store.insert(old, velocity, a) &&
					!store.remove(old, velocity) && !world.spawn_batch({ { 901, 0, {} }, { x, 0, {} } });
		}) && !cells.member(x) && intact(), "cancelled reload and mixed retired-ID batch leave survivors unchanged")) {
		return false;
	}
	if (prune && !check(store.prune_stale() == 1 && store.snapshot(velocity) == survivors,
						"prune removes exactly the retired owner")) {
		return false;
	}
	const auto fresh = cells.prepare(retiring);
	if (!check(fresh && fresh != cancelled && cells.activate(fresh), "activate a fresh reload ticket")) {
		return false;
	}
	const Handle current = world.find(x);
	if (!check(intact() && world.retired_ids().empty() && world.alive(current) && !world.alive(old) && current != old &&
						(generation_limit == 1 ? current.slot != old.slot :
								current.slot == old.slot && current.generation == old.generation + 1) &&
						!store.find(current, velocity) && store.snapshot(velocity) == survivors &&
						store.insert(current, velocity, c) && !store.remove(old, velocity) &&
						store.find(current, velocity) == ComponentValue{ c } && store.prune_stale() == 0,
				"reloaded ID never inherits the old row and a stale handle cannot erase its replacement")) {
		return false;
	}

	if (!check(world.destroy(world.find(y)) && world.retired_ids() == std::vector<StableId>{ y } && !cells.member(y) &&
					unchanged(scene, cells, [&] { return !cells.deactivate(retiring) && world.create(y) == Handle{}; }) &&
					intact() && store.find(current, velocity) == ComponentValue{ c },
			"missing managed sibling rejects the whole unload and remains retired")) {
		return false;
	}
	const Snapshot remaining = world.snapshot();
	return check(world.restore(remaining) && world.retired_ids().empty() && !cells.valid() && !cells.member(neighbor) &&
					!cells.deactivate(retained) && !world.alive(kept) && store.snapshot(velocity).empty() &&
					store.prune_stale() == 3 && world.snapshot() == remaining,
			"explicit whole-World restore invalidates the old controller and all remaining component handles");
}

} // namespace egp::native_world_test::survival_cases

inline bool run_survival_cases() {
	using namespace egp::native_world_test::survival_cases;
	return exercise(UINT32_MAX, false, true) && exercise(UINT32_MAX, true, false) &&
			exercise(1, false, false) && exercise(1, true, true);
}
