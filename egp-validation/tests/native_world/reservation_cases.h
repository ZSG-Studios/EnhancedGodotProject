#pragma once

#include "core/egp_world/cell_lifecycle.h"
#include "core/egp_world/checkpoint.h"
#include "core/egp_world/level_transition.h"
#include "core/egp_world/runtime_restore.h"

#include <iostream>
#include <vector>

namespace egp::native_world_test::reservation_cases {

inline constexpr StableId unloaded = 101;
inline constexpr StableId destroyed = 200;
inline constexpr StableId survivor = 300;
inline constexpr StableId unused = 400;
inline constexpr StableId batch_unused = 401;
inline constexpr TypeId value_type = 41;
inline constexpr documents::Cell cell{ 7 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world reservation: " << description << '\n';
	}
	return condition;
}

inline documents::Scene fixture_scene() {
	using namespace documents;
	const Pin entry{ Doc{ 1 }, 1 };
	const Pin prefab{ Doc{ 2 }, 1 };
	return { entry, Instance{ 12 }, {
		{ entry, {}, { { Placement{ 1 }, prefab, {}, cell } } },
		{ prefab, { { Object{ 1 }, {}, { 1, 0, 0 }, "root" } }, {} },
	} };
}

inline bool check_malformed(CheckpointScene &scene, const WorldCheckpoint &saved) {
	const World *world = &scene.world();
	const ComponentStore *store = &scene.components();
	const auto events = world->events();
	const auto hash = world->state_hash();
	const auto epoch = world->epoch();
	const auto handle = world->find(survivor);

	const auto rejects = [&](const std::vector<StableId> &ids, const char *description) {
		WorldCheckpoint candidate = saved;
		++candidate.tick;
		candidate.records.front().local = { 9, 0, 0 };
		candidate.retired_ids = ids;
		return check(!scene.restore(candidate, candidate.tick) &&
						&scene.world() == world && &scene.components() == store &&
						scene.restored_tick() == saved.tick && scene.capture(saved.tick) == saved &&
						world->retired_ids() == saved.retired_ids && world->epoch() == epoch &&
						world->state_hash() == hash && world->events() == events &&
						world->find(survivor) == handle && world->alive(handle) &&
						store->find(handle, value_type) == ComponentValue{ StableId{ 77 } },
				description);
	};

	return rejects({ 0, unloaded, destroyed }, "zero reservation rejects restore atomically") &&
			rejects({ unloaded, unloaded, destroyed }, "duplicate reservation rejects restore atomically") &&
			rejects({ destroyed, unloaded }, "unsorted reservations reject restore atomically") &&
			rejects({ unloaded, destroyed, survivor }, "live and retired overlap rejects restore atomically");
}

inline bool check_allocation(CheckpointScene &scene, const WorldCheckpoint &saved) {
	World &world = scene.world();
	const auto events = world.events();
	const auto epoch = world.epoch();
	const auto handle = world.find(survivor);
	if (!check(world.create(unloaded) == Handle{} && world.create(destroyed) == Handle{} &&
						!world.spawn_batch({ { batch_unused, 0, {} }, { unloaded, 0, {} } }) &&
						!world.spawn_batch({ { batch_unused, 0, {} }, { destroyed, 0, {} } }) &&
						scene.capture(saved.tick) == saved && world.events() == events &&
						world.epoch() == epoch && world.find(survivor) == handle && world.alive(handle),
				"both retired IDs reject ordinary create and mixed batches without publication")) {
		return false;
	}
	const Handle unrelated = world.create(unused, { 4, 0, 0 });
	return check(world.alive(unrelated) && world.id(unrelated) == unused &&
							world.spawn_batch({ { batch_unused, unused, { 0, 2, 0 } } }) &&
							world.world_position(world.find(batch_unused)) == Vec3{ 4, 2, 0 } &&
							world.retired_ids() == saved.retired_ids,
			"unrelated IDs still allocate, including the valid record from a rejected batch");
}

inline bool check_level_continuation(TypeRegistry &registry) {
	auto clock = FixedStep::from_completed(10, 1, 11);
	if (!check(clock != nullptr, "create a level clock at tick 11")) {
		return false;
	}
	LevelTransition level(registry, *clock);
	const documents::Draft draft(fixture_scene(), unloaded);
	const auto ticket = level.prepare(draft, { cell });
	if (!check(ticket != 0 && level.publish(ticket), "publish the original level before taking its checkpoint")) {
		return false;
	}

	const auto live = level.capture();
	const Handle old = level.world()->find(unloaded);
	if (!check(live == WorldCheckpoint{ 11, { { unloaded, 0, { 1, 0, 0 } } }, {}, {} } &&
						level.world()->alive(old) && clock->advance(10) &&
						clock->begin_tick() == 12 && clock->complete_tick(12) && level.cells()->deactivate(cell),
				"live checkpoint contains ID 101 before tick 12 unloads it")) {
		return false;
	}

	const auto saved = level.capture();
	const WorldCheckpoint expected{ 12, {}, {}, { unloaded } };
	if (!check(saved == expected && !level.world()->alive(old) && level.world()->create(unloaded) == Handle{},
				"level checkpoint at tick 12 retains the unloaded ID and rejects ordinary reuse")) {
		return false;
	}

	const auto run_spawn = [&](StableId id) {
		return RestoredRuntime::from_checkpoint(registry, *saved, 10, 1, 1, {
			{ Phase::Simulate, 1, [id](const TickInput &) {
				return Commands{ Spawn{ { { id, 0, { 4, 0, 0 } } } } };
			}, {}, {}, {} },
		});
	};
	auto reserved = run_spawn(unloaded);
	auto unknown = run_spawn(unused);
	const WorldCheckpoint resumed{ 13, { { unused, 0, { 4, 0, 0 } } }, {}, { unloaded } };
	if (!check(reserved && reserved->capture() == expected &&
						!reserved->advance(10) && !reserved->running() && reserved->clock().completed() == 12,
				"next tick cannot spawn the reserved ID after restoring a level checkpoint") ||
			!check(unknown && unknown->capture() == expected && unknown->advance(10) &&
							unknown->capture() == resumed && level.capture() == expected,
					"next tick can spawn an unknown ID without changing the donor or losing its reservation")) {
		return false;
	}

	auto replacement = fixture_scene();
	replacement.instance = documents::Instance{ 13 };
	const documents::Draft target(replacement, unloaded);
	const auto replacement_ticket = level.prepare(target, { cell });
	return check(replacement_ticket != 0 && level.publish(replacement_ticket) &&
							level.capture() == WorldCheckpoint{ 12, live->records, {}, {} } && !level.world()->alive(old),
			"deliberate level replacement uses an independent reservation set and a fresh handle");
}


} // namespace egp::native_world_test::reservation_cases

inline bool run_reservation_cases() {
	using namespace egp;
	using namespace egp::native_world_test::reservation_cases;
	const TypeDescriptor type{ value_type, "test.reservation.value", 1, ValueKind::StableId };
	TypeRegistry registry;
	if (!check(registry.register_type(type) == RegistrationResult::Added && registry.freeze(),
				"freeze the checkpoint schema")) {
		return false;
	}

	CheckpointScene donor(registry);
	const documents::Draft draft(fixture_scene(), unloaded);
	CellLifecycle cells(donor.world(), draft);
	const auto ticket = cells.prepare(cell);
	if (!check(cells.valid() && ticket != 0 && cells.activate(ticket), "activate the cell containing ID 101")) {
		return false;
	}

	const Handle old = donor.world().find(unloaded);
	const Handle ordinary = donor.world().create(destroyed);
	const Handle kept = donor.world().create(survivor, { 3, 0, 0 });
	if (!check(donor.world().alive(old) && donor.world().alive(ordinary) && donor.world().alive(kept) &&
						donor.components().insert(kept, value_type, StableId{ 77 }) &&
						donor.world().destroy(ordinary) && cells.deactivate(cell) && !donor.world().alive(old),
				"retire a cell ID and an ordinarily destroyed ID while retaining a typed owner")) {
		return false;
	}

	const WorldCheckpoint expected{
		11,
		{ { survivor, 0, { 3, 0, 0 } } },
		{ { type, { { survivor, StableId{ 77 } } } } },
		{ unloaded, destroyed },
	};
	const auto captured = donor.capture(11);
	CheckpointScene restored(registry);
	if (!check(captured == expected && donor.world().retired_ids() == expected.retired_ids &&
						restored.restore(*captured, 11) && restored.capture(11) == expected &&
						restored.restored_tick() == 11 && !restored.world().alive(kept),
				"capture and restore both reservation kinds at tick 11 under a fresh epoch") ||
			!check_malformed(restored, expected) ||
			!check_allocation(donor, expected) || !check_allocation(restored, expected) ||
			!check(donor.capture(11) == restored.capture(11) &&
							donor.world().state_hash() == restored.world().state_hash(),
					"donor and checkpoint continuation make equal stable-ID allocation decisions")) {
		return false;
	}

	World fresh;
	if (!check(fresh.restore(captured->records) && fresh.retired_ids().empty() &&
						fresh.alive(fresh.create(unloaded)) && fresh.alive(fresh.create(destroyed)),
				"bare record restore reproduces the historical reservation loss for a deliberate fresh level")) {
		return false;
	}

	const auto reload = cells.prepare(cell);
	return check(reload != 0 && cells.activate(reload) && donor.world().alive(donor.world().find(unloaded)) &&
							!donor.world().alive(old) && donor.world().retired_ids() == std::vector<StableId>{ destroyed },
			"original cell controller can reload its ID without consuming the ordinary retirement") &&
			check_level_continuation(registry);
}
