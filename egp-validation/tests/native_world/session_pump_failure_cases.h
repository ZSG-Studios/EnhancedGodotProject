#pragma once

#include "core/egp_world/session_pump.h"

#include <atomic>
#include <cstddef>
#include <cstdint>
#include <initializer_list>
#include <limits>
#include <memory>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::session_pump_failure_cases {

using Count = FixedStep::Count;
using Sample = std::shared_ptr<const SessionSample>;

struct Scene {
	const documents::Pin entry{ documents::Doc{ 1 }, 1 };
	const documents::Key key{ documents::Instance{ 1 }, {}, documents::Object{ 1 } };
	const documents::Key leaf{ key.scene, {}, documents::Object{ 2 } };
	const documents::Draft draft{ documents::Scene{ entry, key.scene, { { entry,
			{ { key.object, std::nullopt, { 2, 0, 0 }, "Parent" },
					{ leaf.object, key.object, { 0, 3, 0 }, "Child" } }, {} } } } };
};

inline bool closed(const SessionPump &pump, Count last) {
	return !pump.running() && !pump.latest() && !pump.outcome() && pump.last_update() == last;
}

inline bool launches(const Scene &scene) {
	const auto refused = [&](Count duration, Count capacity, std::size_t workers, const documents::Key &key) {
		RuntimeConfig config;
		config.duration = duration;
		config.max_ticks_per_batch = capacity;
		config.workers = workers;
		SessionPump pump;
		return !pump.start(scene.draft, key, std::move(config)) && closed(pump, 0) &&
				!pump.start(scene.draft, scene.key, {}) && !pump.pump(1, 1) && closed(pump, 0);
	};
	const documents::Key missing{ scene.key.scene, {}, documents::Object{ 3 } };
	SessionPump stopped;
	stopped.stop();
	return refused(1, 0, 1, scene.key) && refused(1, 2, 1, scene.key) && refused(0, 1, 1, scene.key) &&
			refused(1, 1, 0, scene.key) && refused(1, 1, 1, scene.leaf) &&
			refused(1, 1, 1, missing) && !stopped.start(scene.draft, scene.key, {}) && closed(stopped, 0);
}

inline bool matches(const StandaloneOutcome &value, Count scheduled, Count completed, Count remainder, std::uint64_t hash) {
	return value.scheduled == scheduled && value.completed == completed && value.outstanding == scheduled - completed &&
			value.remainder == remainder && value.state_hash == hash;
}

inline bool graph_registration(const Scene &scene) {
	std::atomic<unsigned> first{ 0 }, second{ 0 };
	RuntimeConfig valid;
	valid.systems = {
		{ { Phase::Simulate, 1, [&first](const Snapshot &) {
			++first;
			return Commands{};
		} }, {}, {}, {} },
		{ { Phase::Simulate, 2, [&second](const Snapshot &) {
			++second;
			return Commands{};
		} }, {}, {}, {} },
	};
	auto duplicate = valid;
	duplicate.systems[1].job.producer = duplicate.systems[0].job.producer;
	{
		SessionPump rejected;
		if (rejected.start(scene.draft, scene.key, std::move(duplicate)) || !closed(rejected, 0) ||
				rejected.start(scene.draft, scene.key, valid) || rejected.pump(1, 1) || !closed(rejected, 0)) {
			return false;
		}
	}
	if (first.load() != 0 || second.load() != 0) {
		return false;
	}
	SessionPump accepted;
	if (!accepted.start(scene.draft, scene.key, std::move(valid)) || first.load() != 0 || second.load() != 0 ||
			!accepted.pump(1, 1)) {
		return false;
	}
	const auto published = accepted.latest();
	accepted.stop();
	return published && published->outcome.completed == 1 && first.load() == 1 && second.load() == 1 && closed(accepted, 1);
}

inline bool boundaries(const Scene &scene, bool exhaust) {
	// Run the paired startup control once on the duration-one path.
	if (!exhaust && !graph_registration(scene)) {
		return false;
	}
	constexpr Count limit = (std::numeric_limits<Count>::max)();
	std::atomic<unsigned> calls{ 0 };
	RuntimeConfig config;
	config.duration = exhaust ? 10 : 1;
	config.systems = { { { Phase::Simulate, 1, [&calls](const Snapshot &) {
		++calls;
		return Commands{};
	} }, {}, {}, {} } };
	SessionPump pump;
	if (!pump.start(scene.draft, scene.key, std::move(config))) {
		return false;
	}
	const auto initial = pump.outcome();
	if (!initial || pump.pump(0, 10) || pump.last_update() || pump.latest() || calls.load() != 0) {
		return false;
	}
	const auto hash = initial->state_hash;
	const Count scheduled = exhaust ? 3 : 2;
	const Count first_id = exhaust ? limit - 1 : 1;
	const auto check = [&](Count last, const Sample &saved, Count id, Count tick) {
		const auto current = pump.outcome();
		return pump.running() && pump.last_update() == last && saved && pump.latest() == saved &&
				saved->update_id == id && calls.load() == tick && current &&
				matches(*current, scheduled, tick, 0, hash) && matches(saved->outcome, scheduled, tick, 0, hash);
	};
	if (!pump.pump(first_id, exhaust ? 30 : 2)) {
		return false;
	}
	const auto first = pump.latest();
	if (!check(first_id, first, first_id, 1) || pump.start(scene.draft, scene.key, {}) ||
			!check(first_id, first, first_id, 1)) {
		return false;
	}
	if (!exhaust) {
		// Scheduled room is limit - 2. A rejected charge still consumes ID 2.
		return !pump.pump(2, limit) && check(2, first, 1, 1) && !pump.pump(2, 0) && check(2, first, 1, 1) &&
				pump.pump(3, 0) && pump.latest() != first && check(3, pump.latest(), 3, 2);
	}
	if (!pump.pump(limit, 0)) {
		return false;
	}
	const auto last = pump.latest();
	if (last == first || !check(limit, last, limit, 2)) {
		return false;
	}
	// A tick remains owed, but no greater ordinal exists.
	for (Count id : { limit, limit - 1, Count{ 0 }, Count{ 1 } }) {
		if (pump.pump(id, 0) || !check(limit, last, limit, 2)) {
			return false;
		}
	}
	return true;
}

inline bool shutdown(const Scene &scene, bool request_stop) {
	const auto root = scene.draft.id(scene.key);
	const auto child = scene.draft.id(scene.leaf);
	if (!root || !child || *root >= *child) {
		return false;
	}
	std::atomic<bool> requested{ false };
	std::atomic<unsigned> calls{ 0 };
	RuntimeConfig config;
	config.duration = 10;
	config.systems = { { { Phase::Simulate, 1, [id = *child, request_stop, &requested, &calls](const Snapshot &) {
		++calls;
		if (request_stop) {
			requested.store(true);
		}
		// The second dispatch deliberately targets the already destroyed child.
		return Commands{ Destroy{ id } };
	} }, {}, {}, {} } };
	const Snapshot expected{ { *root, 0, { 2, 0, 0 } } };
	const std::vector<Event> journal{ { EventKind::Created, *root, 0 }, { EventKind::Created, *child, *root },
		{ EventKind::Destroyed, *child, *root } };
	Sample retained;
	std::uint64_t epoch = 0, hash = 0;
	const auto run = [&] {
		Sample held;
		{
			SessionPump pump;
			if (!pump.start(scene.draft, scene.key, std::move(config)) || !pump.pump(7, 25)) {
				return false;
			}
			held = pump.latest();
			const auto current = pump.outcome();
			if (!held || !current || !pump.running() || pump.last_update() != 7 || calls.load() != 1 ||
					held->records != expected || held->events != journal || !matches(*current, 2, 1, 5, held->outcome.state_hash) ||
					requested.load() != request_stop) {
				return false;
			}
			retained = held;
			epoch = held->epoch;
			hash = current->state_hash;
			if (requested.load()) {
				// Only the coordinator acts on the request, after the commit and publication.
				pump.stop();
				pump.stop();
			} else if (pump.pump(8, 0)) {
				return false;
			}
			const Count last = request_stop ? 7 : 8;
			if (!closed(pump, last) || pump.pump(8, 0) || pump.pump(9, 10) ||
					pump.start(scene.draft, scene.key, {}) || !closed(pump, last)) {
				return false;
			}
		}
		return calls.load() == (request_stop ? 1u : 2u) && held->epoch && held->update_id == 7 &&
				held->records == expected && held->events == journal && held->outcome.scheduled == 2 &&
				held->outcome.completed == 1 && held->outcome.outstanding == 1 && held->outcome.remainder == 5;
	};
	return run() && retained && retained->epoch == epoch && retained->outcome.state_hash == hash;
}

} // namespace egp::native_world_test::session_pump_failure_cases

inline bool run_session_pump_failure_cases() {
	namespace cases = egp::native_world_test::session_pump_failure_cases;
	const cases::Scene scene;
	const bool launch = cases::launches(scene);
	const bool overflow = cases::boundaries(scene, false);
	const bool exhausted = cases::boundaries(scene, true);
	const bool failure = cases::shutdown(scene, false);
	const bool stop = cases::shutdown(scene, true);
	return launch && overflow && exhausted && failure && stop;
}
