#pragma once

#include "core/egp_world/session_batch_timers.h"

#include <atomic>
#include <cstdint>
#include <limits>
#include <memory>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::session_batch_cases {

using Count = FixedStep::Count;
using Batch = std::shared_ptr<const SessionBatch>;
using Due = std::vector<TimerDelivery>;

struct Scene {
	const documents::Pin entry{ documents::Doc{ 1 }, 1 };
	const documents::Key key{ documents::Instance{ 1 }, {}, documents::Object{ 1 } };
	const documents::Key leaf{ key.scene, {}, documents::Object{ 2 } };
	const documents::Draft draft{ documents::Scene{ entry, key.scene, { { entry,
			{ { key.object, std::nullopt, { 2, 0, 0 }, "Parent" },
					{ leaf.object, key.object, { 0, 3, 0 }, "Child" } }, {} } } } };
	const StableId root = draft.id(key).value_or(0);
	const StableId child = draft.id(leaf).value_or(0);

	RuntimeConfig config(std::atomic<unsigned> &jobs, Count limit, unsigned fail_at = 0) const {
		RuntimeConfig value;
		value.duration = 10;
		value.max_ticks_per_batch = limit;
		value.systems = { { { Phase::Simulate, 1, [parent = root, id = child, fail_at, &jobs](const Snapshot &rows) {
			if (++jobs == fail_at) {
				return Commands{ Destroy{ 999 } };
			}
			const StableId next = rows.at(1).parent ? 0 : parent;
			return Commands{ Reparent{ id, next, Preserve::Local } };
		} }, {}, {}, {} } };
		return value;
	}
};

inline bool same(const StandaloneOutcome &a, const StandaloneOutcome &b) {
	return a.scheduled == b.scheduled && a.completed == b.completed && a.outstanding == b.outstanding &&
			a.remainder == b.remainder && a.state_hash == b.state_hash;
}

inline bool closed(const SessionPump &pump, Count id) {
	return !pump.running() && !pump.latest_batch() && !pump.latest() && !pump.outcome() && pump.last_update() == id;
}

inline bool reference(const Scene &scene, SessionBatch &ticks) {
	std::atomic<unsigned> jobs{ 0 };
	SessionPump pump;
	if (!pump.start(scene.draft, scene.key, scene.config(jobs, 1)) || SessionBatchTimers::attach_bounded(pump, 2)) {
		return false;
	}
	std::vector<Event> events{ { EventKind::Created, scene.root, 0 }, { EventKind::Created, scene.child, scene.root } };
	for (Count tick = 1; tick <= 3; ++tick) {
		if (!pump.pump(40 + tick, tick == 1 ? 35 : 0) || pump.latest_batch()) {
			return false;
		}
		const auto sample = pump.latest();
		const StableId parent = tick == 2 ? scene.root : 0;
		events.push_back({ EventKind::Reparented, scene.child, parent });
		const Snapshot rows{ { scene.root, 0, { 2, 0, 0 } }, { scene.child, parent, { 0, 3, 0 } } };
		if (!sample || sample->update_id != 40 + tick || sample->records != rows || sample->events != events ||
				!same(sample->outcome, { 3, tick, 3 - tick, 5, sample->outcome.state_hash })) {
			return false;
		}
		ticks.push_back(sample);
	}
	return jobs.load() == 3 && ticks[0]->outcome.state_hash != ticks[1]->outcome.state_hash &&
			ticks[0]->outcome.state_hash == ticks[2]->outcome.state_hash;
}

inline bool parity(const Scene &scene, const SessionBatch &ticks, bool timed) {
	std::atomic<unsigned> jobs{ 0 };
	Batch first, second, empty;
	{
		SessionPump pump;
		if (!pump.start_batch(scene.draft, scene.key, scene.config(jobs, 2)) || pump.latest() || pump.latest_batch()) {
			return false;
		}
		std::optional<RuntimeTimers> timers;
		if (timed) {
			if (pump.pump(0, 35) || pump.last_update() || pump.latest_batch() || SessionBatchTimers::attach_bounded(pump, 0)) {
				return false;
			}
			timers = SessionBatchTimers::attach_bounded(pump, 2);
			if (!timers || SessionBatchTimers::attach_bounded(pump, 2) ||
					timers->schedule(scene.root, scene.child, 1, 11, 1) != 1 ||
					timers->schedule(scene.root, scene.child, 1, 33, 3) != 2) {
				return false;
			}
		}
		const auto alias = timers;
		if (!pump.pump(41, 35)) {
			return false;
		}
		first = pump.latest_batch();
		const auto owing = [&] {
			const auto now = pump.outcome();
			return pump.running() && pump.last_update() == 41 && jobs.load() == 2 && now &&
					same(*now, ticks[1]->outcome) && pump.latest_batch() == first && pump.latest() == first->back();
		};
		if (!first || first->size() != 2 || !first->front() || !first->back() || !owing() ||
				pump.pump(41, 0) || pump.pump(40, 10) || pump.pump(0, 10) || !owing() ||
				SessionBatchTimers::attach_bounded(pump, 2) || !pump.pump(42, 0)) {
			return false;
		}
		second = pump.latest_batch();
		if (!second || second->size() != 1 || !second->front() || pump.latest() != second->front() ||
				pump.last_update() != 42 || jobs.load() != 3 || !pump.pump(43, 0)) {
			return false;
		}
		empty = pump.latest_batch();
		const auto end = pump.outcome();
		if (!empty || !empty->empty() || empty != pump.latest_batch() || pump.latest() != second->front() ||
				pump.last_update() != 43 || !end || !same(*end, ticks[2]->outcome) || jobs.load() != 3) {
			return false;
		}
		const Due expected{ { 1, { 1, scene.root, scene.child, 1, 11 } }, { 3, { 2, scene.root, scene.child, 1, 33 } } };
		if (timed && (alias->take_due() != expected || timers->take_due() != Due{})) {
			return false;
		}
		pump.stop();
		pump.stop();
		if (!closed(pump, 43) || pump.pump(44, 10) || SessionBatchTimers::attach_bounded(pump, 2) ||
				(timed && alias->take_due())) {
			return false;
		}
	}
	if (first->size() != 2 || second->size() != 1 || !empty->empty() || jobs.load() != 3) {
		return false;
	}
	for (Count i = 0; i < 3; ++i) {
		const auto &sample = i < 2 ? (*first)[i] : second->front();
		if (!sample || !sample->epoch || sample->epoch != first->front()->epoch || sample->update_id != (i < 2 ? 41u : 42u) ||
				!same(sample->outcome, ticks[i]->outcome) || sample->records != ticks[i]->records || sample->events != ticks[i]->events) {
			return false;
		}
	}
	return true;
}

inline bool accounting(const Scene &scene) {
	std::atomic<unsigned> jobs{ 0 };
	auto config = scene.config(jobs, 2);
	config.duration = 1;
	SessionPump pump;
	if (!pump.start_batch(scene.draft, scene.key, std::move(config)) || !pump.pump(41, 3)) {
		return false;
	}
	const auto first = pump.latest_batch();
	const auto last = pump.latest();
	const auto preserved = [&] {
		const auto now = pump.outcome();
		return pump.running() && pump.last_update() == 42 && jobs.load() == 2 && pump.latest_batch() == first &&
				pump.latest() == last && now && same(*now, last->outcome);
	};
	if (!first || first->size() != 2 || !last || first->back() != last ||
			!same(last->outcome, { 3, 2, 1, 0, last->outcome.state_hash }) ||
			pump.pump(42, (std::numeric_limits<Count>::max)()) || !preserved() || pump.pump(42, 0) || !preserved() ||
			!pump.pump(43, 0)) {
		return false;
	}
	const auto next = pump.latest_batch();
	if (!next || next == first || next->size() != 1 || !next->front() || next->front() != pump.latest() ||
			next->front()->update_id != 43 || !same(next->front()->outcome, { 3, 3, 0, 0, next->front()->outcome.state_hash }) ||
			jobs.load() != 3 || first->back() != last || last->update_id != 41) {
		return false;
	}
	if (!pump.pump(44, 0) || pump.latest() != next->front()) {
		return false;
	}
	const auto empty = pump.latest_batch();
	if (!empty || !empty->empty() || !pump.pump(45, 1)) {
		return false;
	}
	const auto fourth = pump.latest_batch();
	return fourth && fourth->size() == 1 && fourth->front() && pump.latest() == fourth->front() &&
			fourth->front()->update_id == 45 && same(fourth->front()->outcome, { 4, 4, 0, 0, last->outcome.state_hash }) &&
			empty->empty() && next->front()->outcome.completed == 3 && jobs.load() == 4;
}

// A successful prefix inside the failed call may publish timers, never a batch.
inline bool failure(const Scene &scene, bool prior) {
	std::atomic<unsigned> jobs{ 0 };
	SessionPump pump;
	const unsigned failed = prior ? 3 : 2;
	if (!pump.start_batch(scene.draft, scene.key, scene.config(jobs, 2, failed))) {
		return false;
	}
	const auto timers = SessionBatchTimers::attach_bounded(pump, 2);
	if (!timers || timers->schedule(scene.root, scene.child, 1, 11, failed - 1) != 1 ||
			timers->schedule(scene.root, scene.child, 1, 22, failed) != 2) {
		return false;
	}
	const auto alias = *timers;
	Batch held;
	if (prior) {
		if (!pump.pump(40, 10)) {
			return false;
		}
		held = pump.latest_batch();
		if (!held || held->size() != 1 || !held->front() || pump.latest() != held->front()) {
			return false;
		}
	}
	const Due prefix{ { failed - 1, { 1, scene.root, scene.child, 1, 11 } } };
	if (pump.pump(41, 35) || jobs.load() != failed || !closed(pump, 41) ||
			pump.pump(42, 0) || !closed(pump, 41) || jobs.load() != failed ||
			alias.take_due() != prefix || timers->take_due()) {
		return false;
	}
	return !prior || (held->size() == 1 && held->front()->update_id == 40 && held->front()->outcome.completed == 1 &&
			held->front()->records == Snapshot{ { scene.root, 0, { 2, 0, 0 } }, { scene.child, 0, { 0, 3, 0 } } } &&
			held->front()->events == std::vector<Event>{ { EventKind::Created, scene.root, 0 },
					{ EventKind::Created, scene.child, scene.root }, { EventKind::Reparented, scene.child, 0 } });
}

inline bool initial_empty(const Scene &scene) {
	std::atomic<unsigned> jobs{ 0 };
	SessionPump pump;
	if (!pump.start_batch(scene.draft, scene.key, scene.config(jobs, 2)) || pump.latest_batch() ||
			!pump.pump(1, 0)) {
		return false;
	}
	const auto empty = pump.latest_batch();
	return pump.running() && empty && empty->empty() && !pump.latest() && pump.last_update() == 1 &&
			!SessionBatchTimers::attach_bounded(pump, 2) && jobs.load() == 0;
}

} // namespace egp::native_world_test::session_batch_cases

inline bool run_session_batch_cases() {
	namespace cases = egp::native_world_test::session_batch_cases;
	const cases::Scene scene;
	cases::SessionBatch ticks;
	if (!scene.root || scene.root >= scene.child || scene.root == 999 || scene.child == 999 ||
			!cases::reference(scene, ticks)) {
		return false;
	}
	const bool empty = cases::initial_empty(scene);
	const bool plain = cases::parity(scene, ticks, false);
	const bool timed = cases::parity(scene, ticks, true);
	const bool overflow = cases::accounting(scene);
	const bool failed = cases::failure(scene, false);
	const bool retained = cases::failure(scene, true);
	return empty && plain && timed && overflow && failed && retained;
}
