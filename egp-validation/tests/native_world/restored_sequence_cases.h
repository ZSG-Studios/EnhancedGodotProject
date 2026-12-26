#pragma once

#include "sequence_resume_cases.h"

#include "core/egp_world/restored_sequence.h"

#include <optional>
#include <vector>

namespace egp::native_world_test::restored_sequence_cases {

namespace fork_fixture = sequence_resume_cases;
using Status = SequenceStatus;
using Event = SequenceEvent;
using Rows = std::vector<SequenceContinuation>;

inline bool matches(const SequenceObservation &row, const BehaviorSequence &original, Handle actor) {
	const auto trace = original.trace();
	if (row.actor != actor || row.status != original.status() || row.last_tick != original.last_tick() ||
			row.trace.size() != trace.size()) {
		return false;
	}
	for (std::size_t i = 0; i < trace.size(); ++i) {
		const auto &a = row.trace[i];
		const auto &b = trace[i];
		if (a.tick != b.tick || a.event != b.event || a.task != b.task || a.depth != b.depth) {
			return false;
		}
	}
	return true;
}

inline bool admission(TypeRegistry &types, const WorldCheckpoint &checkpoint,
		const documents::CookedScene &fresh, const Rows &rows) {
	const auto refused = [&](const WorldCheckpoint &image, const documents::CookedScene &product, const Rows &batch) {
		auto runtime = RestoredRuntime::from_checkpoint(types, image, 10, 1, 1, {});
		return runtime && !RestoredSequence::attach(*runtime, product, batch) && !runtime->running() &&
				!runtime->world() && !runtime->capture() && !runtime->advance(10);
	};
	auto omitted = rows;
	omitted.front().target.reset();
	const auto reordered = fork_fixture::cook(true);
	CheckpointScene missing(types);
	if (!reordered || !reordered->get() || reordered->get()->scene != checkpoint.records ||
			!missing.restore(checkpoint, checkpoint.tick) || !missing.world().destroy(missing.world().find(20))) {
		return false;
	}
	const auto absent = missing.capture(checkpoint.tick);
	if (!absent || !refused(*absent, fresh, rows) || !refused(checkpoint, fresh, omitted) ||
			!refused(checkpoint, fresh, {}) || !refused(checkpoint, fresh, { rows.front(), rows.front() }) ||
			!refused(checkpoint, *reordered, rows)) {
		return false;
	}

	// Even a zero-duration call closes installation while the clock still matches.
	auto late = RestoredRuntime::from_checkpoint(types, checkpoint, 10, 1, 1, {});
	return late && late->advance(0) && late->clock().completed() == 1 &&
			!RestoredSequence::attach(*late, fresh, rows) && late->advance(10) && late->clock().completed() == 2;
}

inline bool structural_fork(TypeRegistry &types, const WorldCheckpoint &checkpoint,
		const documents::CookedScene &fresh, const Rows &rows, StableId victim) {
	const TickSystem retire{ Phase::Simulate, 1, [victim](const TickInput &input) {
		return input.tick == 2 ? Commands{ Destroy{ victim } } : Commands{};
	}, {}, {}, {} };
	auto runtime = RestoredRuntime::from_checkpoint(types, checkpoint, 10, 1, 2, { retire });
	if (!runtime || !runtime->world()) {
		return false;
	}
	const auto target = runtime->world()->find(20);
	const auto view = RestoredSequence::attach(*runtime, fresh, rows);
	if (!view || !runtime->world()->alive(target) || !view->sequence(70)) {
		return false;
	}
	if (victim == 999) {
		// An absent ID fails the graph before the batch can run or complete tick two.
		return !runtime->advance(10) && runtime->clock().begun() == 2 && runtime->clock().completed() == 1 &&
				!runtime->running() && !runtime->world() && !runtime->capture() && !view->sequence(70) &&
				!runtime->advance(10);
	}
	if (!runtime->advance(10) || runtime->clock().completed() != 2 || runtime->world()->alive(target)) {
		return false;
	}
	const auto cancelled = view->sequence(70);
	if (!cancelled || !runtime->world()->alive(cancelled->actor) || cancelled->status != Status::Cancelled ||
			cancelled->last_tick != 2 || cancelled->trace.size() != 3 ||
			cancelled->trace.back() != SequenceObservationEvent{ 2, Event::Cancelled, "zeta", 1 } ||
			!runtime->advance(10) || runtime->clock().completed() != 3) {
		return false;
	}
	const auto terminal = view->sequence(70);
	return terminal && terminal->status == Status::Cancelled && terminal->last_tick == 2 &&
			terminal->actor == cancelled->actor && terminal->trace == cancelled->trace;
}

inline bool observer_lifetime(TypeRegistry &types, const WorldCheckpoint &checkpoint,
		const documents::CookedScene &fresh, const Rows &rows) {
	auto runtime = RestoredRuntime::from_checkpoint(types, checkpoint, 10, 1, 1, {});
	if (!runtime) {
		return false;
	}
	const auto view = RestoredSequence::attach(*runtime, fresh, rows);
	if (!view || !runtime->advance(10) || !runtime->running() || runtime->clock().completed() != 2) {
		return false;
	}
	const auto actor = runtime->world()->find(70);
	const auto retained = view->sequence(70);
	if (!retained || retained->status != Status::Running || retained->last_tick != 2 || retained->actor != actor) {
		return false;
	}
	runtime.reset();
	return !view->sequence(70) && retained->actor == actor && retained->status == Status::Running &&
			retained->last_tick == 2 && retained->trace == std::vector<SequenceObservationEvent>{
				{ 1, Event::Entered, "start", 0 }, { 1, Event::Entered, "zeta", 1 },
				{ 2, Event::Entered, "leaf", 2 }, { 2, Event::Succeeded, "leaf", 2 },
				{ 2, Event::Succeeded, "zeta", 1 }, { 2, Event::Entered, "alpha", 1 },
			};
}

inline bool without_observer(TypeRegistry &types, const WorldCheckpoint &checkpoint,
		const documents::CookedScene &fresh, const Rows &rows) {
	auto runtime = RestoredRuntime::from_checkpoint(types, checkpoint, 10, 1, 1, {});
	if (!runtime) {
		return false;
	}
	{
		const auto only_view = RestoredSequence::attach(*runtime, fresh, rows);
		if (!only_view || !only_view->sequence(70)) {
			return false;
		}
	}
	// Still before first advance, so late admission cannot explain refusal.
	if (RestoredSequence::attach(*runtime, fresh, rows)) {
		return false;
	}
	// Checkpoint publication witnesses completed runtime ticks only. No public
	// sequence status is available once the last observer has gone away.
	for (FixedStep::Count tick = 2; tick <= 3; ++tick) {
		if (!runtime->advance(10)) {
			return false;
		}
		const auto published = runtime->capture();
		if (!published || published->tick != tick || published->records != checkpoint.records ||
				runtime->clock().completed() != tick) {
			return false;
		}
	}
	return true;
}

inline bool compare_forks(std::optional<SequenceObservation> &retained) {
	TypeRegistry types;
	if (!types.freeze()) {
		return false;
	}
	CheckpointScene scene(types);
	auto &world = scene.world();
	FixedStep clock(10, 1);
	Scheduler scheduler(2);
	const auto product = fork_fixture::cook(false);
	if (!product || !product->get() || !world.spawn_batch(product->get()->scene)) {
		return false;
	}
	const auto actor = world.find(70);
	const auto target = world.find(20);
	auto player = BehaviorSequence::bind(world, clock, *product, actor, fork_fixture::actor, 2, target);
	if (!player || !fork_fixture::step(world, clock, scheduler, *player, 1, Status::Running)) {
		return false;
	}
	const auto saved = BehaviorSequenceState::capture(*player);
	const auto checkpoint = scene.capture(clock.completed());
	auto fresh = fork_fixture::cook(false);
	if (!saved || saved->tick() != 1 || saved->next != 2 || saved->open != std::vector<std::size_t>{ 0, 1 } ||
			!checkpoint || checkpoint->tick != saved->tick() || !fresh || !fresh->get() ||
			fresh->get() == product->get() || fresh->get()->scene != checkpoint->records) {
		return false;
	}
	const Rows rows{ { 70, fork_fixture::actor, *saved, 20 } };
	if (!admission(types, *checkpoint, *fresh, rows) || !structural_fork(types, *checkpoint, *fresh, rows, 20) ||
			!structural_fork(types, *checkpoint, *fresh, rows, 999) ||
			!observer_lifetime(types, *checkpoint, *fresh, rows) || !without_observer(types, *checkpoint, *fresh, rows)) {
		return false;
	}

	auto runtime = RestoredRuntime::from_checkpoint(types, *checkpoint, 10, 1, 2, {});
	if (!runtime || runtime->capture() != checkpoint || !runtime->world() || runtime->world()->alive(actor) ||
			runtime->world()->alive(target) || runtime->world()->epoch() == world.epoch()) {
		return false;
	}
	const auto owner = runtime->world()->find(70);
	const auto view = RestoredSequence::attach(*runtime, *fresh, rows);
	if (!view || RestoredSequence::attach(*runtime, *fresh, rows) || view->sequence(20) ||
			!runtime->running() || !runtime->world()->alive(owner)) {
		return false;
	}
	fresh.reset();
	const auto first = view->sequence(70);
	if (!first || first->trace.size() != 2 || !matches(*first, *player, owner) ||
			!fork_fixture::step(world, clock, scheduler, *player, 2, Status::Running) ||
			!runtime->advance(10) || runtime->clock().completed() != 2) {
		return false;
	}
	const auto second = view->sequence(70);
	if (!second || !matches(*second, *player, owner) || second->trace.size() != 6 ||
			second->trace[2] != SequenceObservationEvent{ 2, Event::Entered, "leaf", 2 } ||
			!fork_fixture::step(world, clock, scheduler, *player, 3, Status::Succeeded) ||
			!runtime->advance(10) || runtime->clock().completed() != 3 || runtime->world()->snapshot() != world.snapshot()) {
		return false;
	}
	retained = view->sequence(70);
	runtime.reset();
	return !view->sequence(70) && retained && matches(*retained, *player, owner);
}

inline bool retained_history() {
	std::optional<SequenceObservation> retained;
	return compare_forks(retained) && retained && retained->status == Status::Succeeded && retained->last_tick == 3 &&
			retained->trace == std::vector<SequenceObservationEvent>{
				{ 1, Event::Entered, "start", 0 }, { 1, Event::Entered, "zeta", 1 },
				{ 2, Event::Entered, "leaf", 2 }, { 2, Event::Succeeded, "leaf", 2 },
				{ 2, Event::Succeeded, "zeta", 1 }, { 2, Event::Entered, "alpha", 1 },
				{ 3, Event::Entered, "leaf", 2 }, { 3, Event::Succeeded, "leaf", 2 },
				{ 3, Event::Succeeded, "alpha", 1 }, { 3, Event::Succeeded, "start", 0 },
			};
}

} // namespace egp::native_world_test::restored_sequence_cases

inline bool run_restored_sequence_cases() {
	return egp::native_world_test::restored_sequence_cases::retained_history();
}
