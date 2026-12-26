#pragma once

#include "sequence_resume_cases.h"
#include "core/egp_world/standalone_sequence.h"

#include <algorithm>
#include <array>
#include <atomic>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::sequence_epoch_cases {

namespace base = sequence_resume_cases;
using Status = SequenceStatus;
using Event = SequenceEvent;

inline bool replaced(const World &world, Handle before, Handle after, const Snapshot &rows) {
	return world.snapshot() == rows && !world.events().empty() && world.events().back().kind == EventKind::Restored &&
			world.epoch() != before.epoch && world.alive(after) && !world.alive(before) && world.id(after) == 70 &&
			after.slot == before.slot && after.generation == before.generation;
}

inline bool restart() {
	World world;
	FixedStep clock(10, 1);
	Scheduler scheduler(2);
	auto product = base::cook(false);
	if (!product || !product->get() || !world.spawn_batch(product->get()->scene)) {
		return false;
	}
	const auto rows = world.snapshot();
	const auto before = world.find(70);
	// No target. Only the actor epoch changes at the second structural barrier.
	auto old = BehaviorSequence::bind(world, clock, *product, before, base::actor, 2);
	if (!old || !base::step(world, clock, scheduler, *old, 1, Status::Running) ||
			!clock.advance(10) || clock.begin_tick() != 2 ||
			!scheduler.run(world, { { Phase::Simulate, 1, [](const Snapshot &view) {
				return Commands{ Restore{ view } };
			} } })) {
		return false;
	}
	const auto after = world.find(70);
	constexpr std::array<SequenceTrace, 3> expected{ {
		{ 1, Event::Entered, "start", 0 },
		{ 1, Event::Entered, "zeta", 1 },
		{ 2, Event::Cancelled, "zeta", 1 },
	} };
	const auto cancelled = [&] {
		const auto trace = old->trace();
		return old->status() == Status::Cancelled && old->last_tick() == 2 && old->actor() == before &&
				std::equal(trace.begin(), trace.end(), expected.begin(), expected.end());
	};
	if (!replaced(world, before, after, rows) || old->tick() != Status::Cancelled || !cancelled() ||
			old->cancel() || old->tick() != Status::Rejected || !clock.complete_tick(2) ||
			!clock.advance(10) || clock.begin_tick() != 3 || old->tick() != Status::Rejected ||
			!cancelled() || !clock.complete_tick(3)) {
		return false;
	}

	FixedStep fresh_clock(10, 1);
	if (BehaviorSequence::bind(world, fresh_clock, *product, before, base::actor, 2)) {
		return false;
	}
	auto fresh = BehaviorSequence::bind(world, fresh_clock, *product, after, base::actor, 2);
	product.reset();
	if (!fresh || fresh->actor() != after || fresh->status() != Status::Ready || fresh->last_tick() ||
			!fresh->trace().empty() || !base::step(world, fresh_clock, scheduler, *fresh, 1, Status::Running)) {
		return false;
	}
	const auto trace = fresh->trace();
	return std::equal(trace.begin(), trace.end(), expected.begin(), expected.begin() + 2) && cancelled();
}

inline bool owned_observation() {
	std::optional<SequenceObservation> saved;
	Handle before;
	{
		std::atomic<bool> restore_requested{ false };
		Standalone session;
		auto product = base::cook(false);
		RuntimeConfig config;
		config.duration = 10;
		config.max_ticks_per_batch = 1;
		config.systems = {
			{ { Phase::Simulate, 1, [&restore_requested](const Snapshot &view) {
				return restore_requested.exchange(false) ? Commands{ Restore{ view } } : Commands{};
			} }, {}, {}, {} },
		};
		if (!product || !session.start_cooked_with_sequences(*product, std::move(config), { { 70, 2, {} } }) ||
				!session.world() || !session.advance(10)) {
			return false;
		}
		product.reset();
		const auto running = session.sequence(70);
		if (!running || running->status != Status::Running || running->last_tick != 1) {
			return false;
		}
		before = running->actor;
		const auto rows = session.world()->snapshot();
		restore_requested.store(true);
		if (!session.advance(10) || !session.world() ||
				!replaced(*session.world(), before, session.world()->find(70), rows) || !session.role(70) ||
				session.cancel_sequence(70) || !session.advance(10)) {
			return false;
		}
		saved = session.sequence(70);
		session.stop();
		if (session.world() || session.cooked_scene() || session.sequence(70)) {
			return false;
		}
	}
	// Only the value returned by the public observation API outlives this session.
	return saved && saved->actor == before && saved->status == Status::Cancelled && saved->last_tick == 2 &&
			saved->trace == std::vector<SequenceObservationEvent>{
				{ 1, Event::Entered, "start", 0 },
				{ 1, Event::Entered, "zeta", 1 },
				{ 2, Event::Cancelled, "zeta", 1 },
			};
}

} // namespace egp::native_world_test::sequence_epoch_cases

inline bool run_sequence_epoch_cases() {
	namespace cases = egp::native_world_test::sequence_epoch_cases;
	const bool restart = cases::restart();
	const bool owned = cases::owned_observation();
	return restart && owned;
}
