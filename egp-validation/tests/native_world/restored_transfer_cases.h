#pragma once

#include "core/egp_world/level_transition.h"
#include "core/egp_world/scheduler.h"

#include <array>
#include <cstddef>
#include <optional>
#include <vector>

namespace egp::native_world_test::restored_transfer_cases {

inline constexpr documents::Cell west{ 1 }, east{ 2 };

inline documents::Draft draft(documents::Instance instance) {
	using namespace documents;
	const Pin entry{ Doc{ 1 }, 1 }, prefab{ Doc{ 2 }, 1 };
	const Object root{ 1 };
	return Draft(Scene{ entry, instance, {
		{ entry, {}, { { Placement{ 1 }, prefab, {}, west }, { Placement{ 2 }, prefab, {}, east } } },
		{ prefab, { { root, {}, { 2, 0, 0 }, "root" }, { Object{ 2 }, root, { 0, 3, 0 }, "child" } }, {} },
	} }, 10);
}

// Compare logical state across worker counts. Epochs and handles are checked
// only within a run, since every restored and published World has a fresh epoch.
struct Trace {
	WorldCheckpoint saved, transferred, final_state;
	std::vector<Event> source, restored, destination;
	std::array<std::vector<Snapshot>, 3> inputs;

	bool operator==(const Trace &) const = default;
};

inline bool paused(const FixedStep &clock) {
	return clock.paused() && clock.scheduled() == 2 && clock.begun() == 1 &&
			clock.completed() == 1 && clock.outstanding() == 1 && clock.remainder() == 5;
}

inline std::optional<Trace> exercise(std::size_t workers) {
	TypeRegistry registry;
	const TypeDescriptor tag{ 10, "transfer.tag", 1, ValueKind::StableId };
	if (registry.register_type(tag) != RegistrationResult::Added || !registry.freeze()) {
		return std::nullopt;
	}
	FixedStep clock(10, 1);
	Trace trace;
	const Snapshot survivors{ { 12, 0, { 2, 0, 0 } }, { 13, 12, { 0, 3, 0 } } };
	const Snapshot both{ { 10, 0, { 2, 0, 0 } }, { 11, 10, { 0, 3, 0 } }, survivors[0], survivors[1] };
	Handle donor, retired;
	{
		CheckpointScene source(registry);
		World &world = source.world();
		const auto scene = draft(documents::Instance{ 7 });
		CellLifecycle cells(world, scene);
		if (!cells.activate(cells.prepare(east))) {
			return std::nullopt;
		}
		donor = world.find(12);
		const Handle child = world.find(13);
		if (!source.components().insert(donor, tag.id, StableId{ 71 })) {
			return std::nullopt;
		}
		const auto before = source.capture(0);
		const auto events = world.events();
		const auto cancelled = cells.prepare(west);
		if (!before || !cancelled || !cells.cancel(cancelled) || cells.cancel(cancelled) ||
				cells.activate(cancelled) || cells.active(west) || source.capture(0) != before ||
				world.events() != events || world.find(12) != donor || world.find(13) != child) {
			return std::nullopt;
		}
		const auto fresh = cells.prepare(west);
		if (!fresh || fresh == cancelled || cells.activate(cancelled) || !cells.activate(fresh)) {
			return std::nullopt;
		}
		retired = world.find(10);
		if (!source.components().insert(retired, tag.id, StableId{ 72 })) {
			return std::nullopt;
		}

		Scheduler pool(workers);
		const Job read{ Phase::Simulate, 1, [&](const Snapshot &view) {
			trace.inputs[0].push_back(view);
			return Commands{};
		} };
		if (!clock.advance(25) || clock.begin_tick() != 1 || !pool.run(world, { read }) || !clock.complete_tick(1)) {
			return std::nullopt;
		}
		clock.pause();
		pool.stop();
		if (pool.started() != workers || pool.joined() != workers || !paused(clock) ||
				!cells.deactivate(west) || cells.active(west) || !cells.active(east) || world.alive(retired) ||
				source.components().find(retired, tag.id) || world.find(12) != donor || world.find(13) != child) {
			return std::nullopt;
		}
		const auto saved = source.capture(clock.completed());
		const WorldCheckpoint expected{ 1, survivors, { { tag, { { 12, StableId{ 71 } } } } }, { 10, 11 } };
		trace.source = world.events();
		if (saved != expected || trace.source != std::vector<Event>{
				{ EventKind::Created, 12, 0 }, { EventKind::Created, 13, 12 },
				{ EventKind::Created, 10, 0 }, { EventKind::Created, 11, 10 },
				{ EventKind::Destroyed, 11, 10 }, { EventKind::Destroyed, 10, 0 } }) {
			return std::nullopt;
		}
		trace.saved = *saved;
	} // No donor or source scheduler survives into the restore.

	LevelTransition levels(registry, clock);
	Handle restored;
	{
		CheckpointScene current(registry);
		if (!current.restore(trace.saved, clock.completed()) || current.capture(1) != trace.saved) {
			return std::nullopt;
		}
		restored = current.world().find(12);
		if (current.restore(trace.saved, 2) || current.capture(1) != trace.saved ||
				current.world().find(12) != restored || current.restored_tick() != 1) {
			return std::nullopt;
		}
		World &world = current.world();
		if (!world.alive(restored) || world.alive(donor) || restored.epoch == donor.epoch ||
				world.create(10) != Handle{} || !current.components().insert(world.find(13), tag.id, StableId{ 73 })) {
			return std::nullopt;
		}
		// Only the restored owner has the marker on 13. Transfer the recaptured
		// rows, never the saved rows or the independently constructed oracle.
		const auto live = current.capture(clock.completed());
		auto expected = trace.saved;
		expected.components.front().rows.push_back({ 13, StableId{ 73 } });
		if (live != expected || !paused(clock)) {
			return std::nullopt;
		}
		trace.transferred = *live;
		const auto target = draft(documents::Instance{ 8 });
		auto bad = live->components;
		bad.front().rows.back().owner = 99;
		if (levels.prepare(target, { east, west }, bad)) {
			return std::nullopt;
		}
		const auto cancelled = levels.prepare(target, { east, west }, live->components);
		if (!cancelled || !levels.cancel(cancelled) || levels.publish(cancelled) || levels.world() ||
				current.capture(1) != live || !world.alive(restored) || !paused(clock)) {
			return std::nullopt;
		}
		const auto next = levels.prepare(target, { east, west }, live->components);
		if (!next || next == cancelled || levels.publish(cancelled) || !levels.publish(next) ||
				levels.publish(next) || levels.instance() != documents::Instance{ 8 } || !paused(clock)) {
			return std::nullopt;
		}
		trace.restored = world.events();
		if (trace.restored != std::vector<Event>{ { EventKind::Restored, 0, 0 } } || current.capture(1) != live) {
			return std::nullopt;
		}
	}

	WorldCheckpoint expected{ 1, both, trace.transferred.components };
	World *world = levels.world();
	if (!world || !levels.cells() || levels.capture() != expected || world->alive(retired) || world->alive(donor) ||
			world->alive(restored) || !world->alive(world->find(10)) || !world->alive(world->find(12)) ||
			!levels.cells()->active(west) || !levels.cells()->active(east)) {
		return std::nullopt;
	}

	// Each producer owns a different trace slot. Submission order deliberately
	// opposes the deterministic phase/producer commit order.
	Scheduler pool(workers);
	const auto spawn = [&](std::size_t producer) {
		return Job{ Phase::Simulate, producer, [&, producer](const Snapshot &view) {
			trace.inputs[producer].push_back(view);
			return Commands{ Spawn{ { { 20 + producer, 12, {} } } } };
		} };
	};
	clock.resume();
	if (!clock.advance(0) || clock.begin_tick() != 2 || !pool.run(*world, { spawn(2), spawn(1) }) ||
			!clock.complete_tick(2) || clock.complete_tick(2) || clock.begin_tick() != 0) {
		return std::nullopt;
	}
	pool.stop();
	expected.tick = 2;
	expected.records.push_back({ 21, 12, {} });
	expected.records.push_back({ 22, 12, {} });
	const auto result = levels.capture();
	trace.destination = world->events();
	if (pool.started() != workers || pool.joined() != workers || result != expected ||
			clock.scheduled() != 2 || clock.completed() != 2 || clock.outstanding() != 0 || clock.remainder() != 5 ||
			trace.destination != std::vector<Event>{
				{ EventKind::Created, 10, 0 }, { EventKind::Created, 11, 10 },
				{ EventKind::Created, 12, 0 }, { EventKind::Created, 13, 12 },
				{ EventKind::Created, 21, 12 }, { EventKind::Created, 22, 12 } }) {
		return std::nullopt;
	}
	for (const auto &calls : trace.inputs) {
		if (calls.size() != 1 || calls.front() != both) {
			return std::nullopt;
		}
	}
	trace.final_state = *result;
	return trace;
}

} // namespace egp::native_world_test::restored_transfer_cases

inline bool run_restored_transfer_cases() {
	using egp::native_world_test::restored_transfer_cases::exercise;
	const auto serial = exercise(1);
	const auto parallel = exercise(2);
	return serial && parallel && *serial == *parallel;
}
