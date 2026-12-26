#pragma once

#include "behavior_sequence_cases.h"
#include "core/egp_world/standalone_sequence.h"

#include <cstddef>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::standalone_sequence_cases {

namespace fixture = behavior_sequence_cases;
using Count = FixedStep::Count;
using Event = SequenceEvent;
using Status = SequenceStatus;

enum class Route { Normal, Replace, Fail, Throw };

inline RuntimeConfig settings(std::size_t workers, Route route) {
	RuntimeConfig config;
	config.workers = workers;
	config.duration = 10;
	config.max_ticks_per_batch = 2;
	// Each committed tick adds one marker. Both jobs see the same phase input.
	config.systems = {
		{ { Phase::Simulate, 1, [route](const Snapshot &rows) {
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
			if (rows.size() == 4 && route == Route::Throw) {
				throw 1;
			}
#endif
			if (rows.size() == 4 && route == Route::Replace) {
				return Commands{ Destroy{ 70 }, Spawn{ { { 71, 40, { 0, 1, 0 } } } } };
			}
			return Commands{};
		} }, {}, {}, {} },
		{ { Phase::Simulate, 2, [route](const Snapshot &rows) {
			const StableId id = rows.size() == 4 && route == Route::Fail ? 103 : 100 + rows.size();
			return Commands{ Spawn{ { { id, 40, {} } } } };
		} }, {}, {}, {} },
	};
	return config;
}

inline bool committed(const Standalone &session, Count tick, Count debt = 0, Count remainder = 0) {
	const auto result = session.outcome();
	const auto *world = session.world();
	if (!session.running() || !world || !result || result->completed != tick ||
			result->scheduled != tick + debt || result->outstanding != debt || result->remainder != remainder ||
			world->size() != 3 + tick || result->state_hash != world->state_hash()) {
		return false;
	}
	for (Count i = 0; i < tick; ++i) {
		const auto marker = world->find(103 + i);
		if (!world->alive(marker) || world->parent(marker) != world->find(40)) {
			return false;
		}
	}
	return true;
}

using Trace = std::vector<SequenceObservationEvent>;

inline bool closed(const Standalone &session) {
	return !session.running() && !session.world() && !session.cooked_scene() && !session.outcome() &&
			!session.sequence(70) && !session.sequence(20) && !session.cancel_sequence(70);
}

inline bool at(const Standalone &session, StableId id, Handle original, Status status, Count tick,
		const Trace &expected) {
	const auto observation = session.sequence(id);
	return observation && observation->actor == original && observation->status == status &&
			observation->last_tick == tick && observation->trace == expected && !session.player(id);
}

inline const Trace fast{
	{ 1, Event::Entered, "start", 0 }, { 1, Event::Entered, "zeta", 1 },
	{ 2, Event::Entered, "leaf", 2 }, { 2, Event::Succeeded, "leaf", 2 },
	{ 2, Event::Succeeded, "zeta", 1 }, { 2, Event::Entered, "alpha", 1 },
	{ 3, Event::Entered, "leaf", 2 }, { 3, Event::Succeeded, "leaf", 2 },
	{ 3, Event::Succeeded, "alpha", 1 }, { 3, Event::Succeeded, "start", 0 },
};
inline const Trace slow{
	{ 1, Event::Entered, "start", 0 }, { 2, Event::Entered, "zeta", 1 },
	{ 3, Event::Entered, "leaf", 2 }, { 3, Event::Succeeded, "leaf", 2 },
	{ 3, Event::Succeeded, "zeta", 1 }, { 4, Event::Entered, "alpha", 1 },
	{ 5, Event::Entered, "leaf", 2 }, { 5, Event::Succeeded, "leaf", 2 },
	{ 5, Event::Succeeded, "alpha", 1 }, { 5, Event::Succeeded, "start", 0 },
};

inline bool launch(Standalone &session, std::size_t workers, Route route, bool target = false) {
	const auto product = fixture::cook(fixture::Shape::Ordered);
	const SequenceLimit second{ 20, 1, target ? std::optional<StableId>{ 70 } : std::nullopt };
	return product && session.start_cooked_with_sequences(*product, settings(workers, route), { { 70, 2 }, second }) &&
			session.cooked_scene() == product->get() && committed(session, 0) && !session.sequence(40);
}

inline bool traversal(std::size_t workers, Snapshot &final_rows) {
	Standalone session;
	if (!launch(session, workers, Route::Normal)) {
		return false;
	}
	const Handle a = session.world()->find(70), b = session.world()->find(20);
	const auto ready = [&] {
		return at(session, 70, a, Status::Ready, 0, {}) && at(session, 20, b, Status::Ready, 0, {});
	};
	if (!ready() || !session.advance(5) || !committed(session, 0, 0, 5) || !ready() ||
			!session.advance(5) || !committed(session, 1) ||
			!at(session, 70, a, Status::Running, 1, Trace(fast.begin(), fast.begin() + 2)) ||
			!at(session, 20, b, Status::Running, 1, Trace(slow.begin(), slow.begin() + 1))) {
		return false;
	}
	const auto saved = session.sequence(70);
	// Compare individual advances against a capped batch with one tick of debt.
	const bool batch = workers == 2;
	if (!session.advance(batch ? 30 : 10)) {
		return false;
	}
	if (!batch && (!committed(session, 2) ||
			!at(session, 70, a, Status::Running, 2, Trace(fast.begin(), fast.begin() + 6)) ||
			!at(session, 20, b, Status::Running, 2, Trace(slow.begin(), slow.begin() + 2)) ||
			!session.advance(10))) {
		return false;
	}
	if (!committed(session, 3, batch ? 1 : 0) || !at(session, 70, a, Status::Succeeded, 3, fast) ||
			!at(session, 20, b, Status::Running, 3, Trace(slow.begin(), slow.begin() + 5)) ||
			session.cancel_sequence(70) || !session.advance(batch ? 0 : 10) || !committed(session, 4) ||
			!at(session, 20, b, Status::Running, 4, Trace(slow.begin(), slow.begin() + 6))) {
		return false;
	}
	for (Count tick : { 5u, 6u }) {
		if (!session.advance(10) || !committed(session, tick) || !at(session, 70, a, Status::Succeeded, 3, fast) ||
				!at(session, 20, b, Status::Succeeded, 5, slow) || session.cancel_sequence(20)) {
			return false;
		}
	}
	final_rows = session.world()->snapshot();
	const auto terminal = session.sequence(20);
	session.stop();
	session.stop();
	return closed(session) && !session.advance(10) && saved && saved->actor == a && saved->last_tick == 1 &&
			saved->status == Status::Running && saved->trace == Trace(fast.begin(), fast.begin() + 2) &&
			terminal && terminal->actor == b && terminal->trace == slow;
}

inline bool replacement(bool targeted) {
	Standalone session;
	if (!launch(session, 2, Route::Replace, targeted)) {
		return false;
	}
	const Handle a = session.world()->find(70), b = session.world()->find(20);
	if (!session.advance(20) || !committed(session, 2)) {
		return false;
	}
	const Handle next = session.world()->find(71);
	const Trace lost_actor{ fast[0], fast[1], { 2, Event::Cancelled, "zeta", 1 } };
	const Trace lost_target{ slow[0], { 2, Event::Cancelled, "start", 0 } };
	const auto retired = [&] {
		return !session.world()->alive(a) && session.world()->alive(next) && session.world()->alive(b) &&
				!session.role(70) && !session.sequence(71) && !session.cancel_sequence(70) &&
				at(session, 70, a, Status::Cancelled, 2, lost_actor);
	};
	if (next.epoch != a.epoch || next.slot != a.slot || next.generation == a.generation || !retired()) {
		return false;
	}
	if (targeted) {
		if (!at(session, 20, b, Status::Cancelled, 2, lost_target) || session.cancel_sequence(20)) {
			return false;
		}
	} else if (!at(session, 20, b, Status::Running, 2, Trace(slow.begin(), slow.begin() + 2))) {
		return false;
	}
	if (!session.advance(20) || !session.advance(10) || !committed(session, 5) || !retired() ||
			!(targeted ? at(session, 20, b, Status::Cancelled, 2, lost_target) :
						 at(session, 20, b, Status::Succeeded, 5, slow))) {
		return false;
	}
	const auto saved = session.sequence(70);
	session.stop();
	return closed(session) && saved && saved->trace == lost_actor;
}

inline bool interruption(Route route) {
	Standalone session;
	if (!launch(session, 2, route) || !session.advance(10) || !committed(session, 1)) {
		return false;
	}
	const auto saved = session.sequence(70);
	if (route != Route::Normal) {
		// A duplicate marker or producer exception aborts the second graph pass.
		if (session.advance(10) || !closed(session) || session.advance(10)) {
			return false;
		}
	} else {
		const Handle a = session.world()->find(70), b = session.world()->find(20);
		const Trace cancelled{ fast[0], fast[1], { 1, Event::Cancelled, "zeta", 1 } };
		if (!session.cancel_sequence(70) || session.cancel_sequence(70) || !committed(session, 1) ||
				!session.advance(10) || !committed(session, 2) ||
				!at(session, 70, a, Status::Cancelled, 1, cancelled) ||
				!at(session, 20, b, Status::Running, 2, Trace(slow.begin(), slow.begin() + 2))) {
			return false;
		}
		session.stop();
	}
	return closed(session) && saved && saved->status == Status::Running &&
			saved->trace == Trace(fast.begin(), fast.begin() + 2);
}

inline bool policies() {
	const auto product = fixture::cook(fixture::Shape::Ordered);
	const auto unsupported = fixture::cook(fixture::Shape::Override);
	if (!product || !unsupported) {
		return false;
	}
	Standalone legacy, metadata;
	if (legacy.start_cooked_with_players(*product, settings(1, Route::Normal)) || !closed(legacy) ||
			!metadata.start_cooked(*product, settings(1, Route::Normal)) || !metadata.advance(10) ||
			!committed(metadata, 1) || metadata.sequence(70) || metadata.sequence(20) || metadata.cancel_sequence(70)) {
		return false;
	}
	metadata.stop();
	const auto refuses = [](const documents::CookedScene &scene, std::vector<SequenceLimit> limits) {
		Standalone session;
		return !session.start_cooked_with_sequences(scene, settings(1, Route::Normal), std::move(limits)) &&
				closed(session);
	};
	return closed(metadata) && refuses(*unsupported, { { 70, 2 }, { 20, 1 } }) &&
			refuses(*product, { { 70, 2 } }) && refuses(*product, { { 70, 2 }, { 70, 1 } }) &&
			refuses(*product, { { 70, 2 }, { 40, 1 } }) && refuses(*product, { { 70, 2 }, { 20, 0 } }) &&
			refuses(*product, { { 70, 2 }, { 20, 1, 999 } });
}

} // namespace egp::native_world_test::standalone_sequence_cases

inline bool run_standalone_sequence_cases() {
	namespace cases = egp::native_world_test::standalone_sequence_cases;
	egp::Snapshot serial, parallel;
	const bool one = cases::traversal(1, serial);
	const bool two = cases::traversal(2, parallel);
	const bool lost = cases::replacement(true);
	const bool survivor = cases::replacement(false);
	const bool cancelled = cases::interruption(cases::Route::Normal);
	bool failed = cases::interruption(cases::Route::Fail);
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	failed = cases::interruption(cases::Route::Throw) && failed;
#endif
	const bool modes = cases::policies();
	return one && two && serial == parallel && lost && survivor && cancelled && failed && modes;
}
