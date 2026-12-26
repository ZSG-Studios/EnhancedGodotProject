#pragma once

#include "sequence_resume_cases.h"
#include "core/egp_world/cell_lifecycle.h"

#include <algorithm>
#include <array>
#include <memory>
#include <optional>
#include <vector>

namespace egp::native_world_test::sequence_reservations_cases {

namespace base = sequence_resume_cases;
using Status = SequenceStatus;
using Event = SequenceEvent;

inline constexpr StableId unloaded = 101;
inline constexpr StableId destroyed = 200;

inline std::optional<BehaviorSequenceState> capture(Scheduler &scheduler, Snapshot &rows,
		std::vector<StableId> &reservations) {
	using namespace documents;
	World source;
	FixedStep clock(10, 1);
	const auto product = base::cook(false);
	if (!product || !product->get() || !source.spawn_batch(product->get()->scene)) {
		return {};
	}
	const auto actor = source.find(70);
	const auto target = source.find(20);
	auto player = BehaviorSequence::bind(source, clock, *product, actor, base::actor, 2, target);
	if (!player || !base::step(source, clock, scheduler, *player, 1, Status::Running)) {
		return {};
	}

	// Unload an unrelated placed root and retire a separate ordinary entity.
	// Neither operation may change the selected actor, target or visible checkpoint.
	const Cell cell{ 7 };
	const Pin entry{ Doc{ 201 }, 1 }, prefab{ Doc{ 202 }, 1 };
	const Draft draft(Scene{ entry, Instance{ 12 }, {
		{ entry, {}, { { Placement{ 1 }, prefab, {}, cell } } },
		{ prefab, { { Object{ 1 }, {}, { 1, 0, 0 }, "Temporary" } }, {} },
	} }, unloaded);
	CellLifecycle cells(source, draft);
	const auto ticket = cells.prepare(cell);
	if (!ticket || !cells.activate(ticket) || !cells.active(cell)) {
		return {};
	}
	const auto placed = source.find(unloaded);
	const auto ordinary = source.create(destroyed);
	if (!source.alive(placed) || !source.alive(ordinary) || !source.destroy(ordinary) ||
			!cells.deactivate(cell) || cells.active(cell) || source.alive(placed) || source.alive(ordinary) ||
			source.find(70) != actor || source.find(20) != target) {
		return {};
	}
	rows = source.snapshot();
	reservations = source.retired_ids();
	if (rows != product->get()->scene || reservations != std::vector<StableId>{ unloaded, destroyed }) {
		return {};
	}
	return BehaviorSequenceState::capture(*player);
}

inline std::unique_ptr<BehaviorSequence> restore(World &destination, FixedStep &clock, Scheduler &scheduler) {
	Snapshot rows;
	std::vector<StableId> reservations;
	const auto saved = capture(scheduler, rows, reservations);
	// Only the saved state still owns the source product. Supply an independent equivalent cook.
	const auto equivalent = base::cook(false);
	if (!saved || saved->tick() != 1 || !equivalent || !equivalent->get() || equivalent->get()->scene != rows) {
		return {};
	}
	const auto refused = [&](World &world) {
		const auto actor = world.find(70);
		const auto target = world.find(20);
		return world.snapshot() == rows && world.alive(actor) && world.alive(target) &&
				!saved->resume(world, clock, *equivalent, actor, base::actor, target);
	};
	World bare, changed;
	if (!bare.restore(rows) || !bare.retired_ids().empty() || !refused(bare) ||
			!changed.restore_checkpoint(rows, { unloaded + 1, destroyed }) || !refused(changed) ||
			!destination.restore_checkpoint(rows, reservations) || destination.snapshot() != rows ||
			destination.retired_ids() != reservations) {
		return {};
	}
	return saved->resume(destination, clock, *equivalent, destination.find(70), base::actor, destination.find(20));
}

inline bool run() {
	World world;
	auto clock = FixedStep::from_completed(10, 1, 1);
	Scheduler scheduler(2);
	if (!clock) {
		return false;
	}
	auto player = restore(world, *clock, scheduler);
	// The source invocation, saved state and both caller products have expired.
	constexpr std::array<SequenceTrace, 10> expected{ {
		{ 1, Event::Entered, "start", 0 },
		{ 1, Event::Entered, "zeta", 1 },
		{ 2, Event::Entered, "leaf", 2 },
		{ 2, Event::Succeeded, "leaf", 2 },
		{ 2, Event::Succeeded, "zeta", 1 },
		{ 2, Event::Entered, "alpha", 1 },
		{ 3, Event::Entered, "leaf", 2 },
		{ 3, Event::Succeeded, "leaf", 2 },
		{ 3, Event::Succeeded, "alpha", 1 },
		{ 3, Event::Succeeded, "start", 0 },
	} };
	const auto prefix = [&](std::size_t count) {
		const auto trace = player->trace();
		return trace.size() == count && std::equal(trace.begin(), trace.end(), expected.begin(), expected.begin() + count);
	};
	return player && player->actor() == world.find(70) && player->status() == Status::Running &&
			player->last_tick() == 1 && prefix(2) && world.create(unloaded) == Handle{} &&
			world.create(destroyed) == Handle{} && base::step(world, *clock, scheduler, *player, 2, Status::Running) &&
			prefix(6) && base::step(world, *clock, scheduler, *player, 3, Status::Succeeded) &&
			prefix(10) && !BehaviorSequenceState::capture(*player) &&
			world.retired_ids() == std::vector<StableId>{ unloaded, destroyed };
}

} // namespace egp::native_world_test::sequence_reservations_cases

inline bool run_sequence_reservations_cases() {
	return egp::native_world_test::sequence_reservations_cases::run();
}
