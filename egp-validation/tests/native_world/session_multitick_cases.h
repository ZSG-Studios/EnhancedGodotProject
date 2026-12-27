#pragma once

#include "core/egp_world/runtime_timers.h"
#include "core/egp_world/standalone.h"

#include <atomic>
#include <cstdint>
#include <optional>
#include <thread>
#include <utility>
#include <vector>

namespace egp::native_world_test::multitick {

using Count = FixedStep::Count;
using Due = std::vector<TimerDelivery>;

struct Scene {
	const documents::Pin entry{ documents::Doc{ 1 }, 1 };
	const documents::Key root{ documents::Instance{ 1 }, {}, documents::Object{ 1 } };
	const documents::Key leaf{ root.scene, {}, documents::Object{ 2 } };
	const documents::Draft draft{ documents::Scene{ entry, root.scene, { { entry,
			{ { root.object, std::nullopt, { 2, 0, 0 }, "Parent" },
					{ leaf.object, root.object, { 0, 3, 0 }, "Child" } }, {} } } } };
};

struct Point {
	Count scheduled, completed, outstanding, remainder;
	std::uint64_t hash;
	Snapshot rows;
	std::vector<Event> journal;
	bool operator==(const Point &) const = default;
};

using Trace = std::vector<Point>;

struct Probe final : CompletedTickSink {
	const std::thread::id coordinator = std::this_thread::get_id();
	Trace points;
	std::uint64_t epoch = 0;
	bool refuse = false;
	bool refused = false;
	bool valid = true;

	bool observe(const World &world, const FixedStep &clock, Count tick) override {
		if (std::this_thread::get_id() != coordinator || !epoch || world.epoch() != epoch ||
				tick != points.size() + 1 || clock.begun() != tick || clock.completed() != tick) {
			valid = false;
			return false;
		}
		points.push_back({ clock.scheduled(), tick, clock.outstanding(), clock.remainder(),
				world.state_hash(), world.snapshot(), world.events() });
		if (refuse) {
			refused = true;
			return false;
		}
		return true;
	}
};

enum class Path { Reference, Timed, Plain, GraphFailure, SinkFailure };

inline bool exercise(const Scene &scene, StableId root, StableId child, Path path, Trace &result) {
	const bool reference = path == Path::Reference;
	const bool fail_graph = path == Path::GraphFailure;
	const bool refuse = path == Path::SinkFailure;
	std::atomic<unsigned> jobs{ 0 };
	Probe probe;
	probe.refuse = refuse;
	RuntimeConfig config;
	config.duration = 10;
	config.max_ticks_per_batch = reference ? 1 : 2;
	config.workers = 1;
	config.systems = { { { Phase::Simulate, 1, [root, child, fail_graph, &jobs](const Snapshot &rows) {
		const auto call = ++jobs;
		if (fail_graph && call == 2) {
			return Commands{ Destroy{ 999 } };
		}
		const StableId parent = rows.at(1).parent ? 0 : root;
		return Commands{ Reparent{ child, parent, Preserve::Local } };
	} }, {}, {}, {} } };

	Standalone session;
	if (!session.start(scene.draft, scene.root, std::move(config)) || !session.world()) {
		return false;
	}
	probe.epoch = session.world()->epoch();
	std::optional<RuntimeTimers> timers;
	if (path != Path::Plain) {
		timers = RuntimeTimers::attach_bounded(session, 2);
		const Count second = fail_graph || refuse ? 2 : 3;
		if (!timers || timers->schedule(root, child, 1, 11, 1) != 1 ||
				timers->schedule(root, child, 1, 33, second) != 2 ||
				timers->schedule(root, child, 1, 22, 2) != 0) {
			return false;
		}
	}
	const auto alias = timers;
	const TimerDelivery first{ 1, { 1, root, child, 1, 11 } };
	const TimerDelivery third{ 3, { 2, root, child, 1, 33 } };
	if (fail_graph || refuse) {
		if (session.advance_observed(35, probe) || session.running() || session.world() || session.outcome() ||
				!probe.valid || probe.refused != refuse || probe.points.size() != 1 ||
				jobs.load() != (refuse ? 1u : 2u) || !alias || alias->take_due() != Due{ first } ||
				timers->take_due() || session.advance_observed(0, probe) || probe.points.size() != 1 ||
				!probe.valid || jobs.load() != (refuse ? 1u : 2u)) {
			return false;
		}
	} else {
		for (Count batch = 0; batch < 3; ++batch) {
			const Count elapsed = batch == 0 ? 35 : 0;
			const Count expected = reference ? batch + 1 : (batch == 0 ? 2 : 3);
			if (!(reference ? session.advance(elapsed) : session.advance_observed(elapsed, probe))) {
				return false;
			}
			const auto outcome = session.outcome();
			const auto *world = session.world();
			if (!outcome || !world || world->epoch() != probe.epoch || jobs.load() != expected) {
				return false;
			}
			const Point end{ outcome->scheduled, outcome->completed, outcome->outstanding, outcome->remainder,
				outcome->state_hash, world->snapshot(), world->events() };
			if (reference) {
				probe.points.push_back(end);
			}
			if (!probe.valid || probe.refused || probe.points.size() != expected || probe.points.back() != end) {
				return false;
			}
		}
		if (alias && (alias->take_due() != Due{ first, third } || timers->take_due() != Due{})) {
			return false;
		}
		session.stop();
		if (session.running() || session.world() || session.outcome() || (alias && alias->take_due())) {
			return false;
		}
	}
	result = std::move(probe.points);
	return true;
}

inline bool verify() {
	const Scene scene;
	const auto root = scene.draft.id(scene.root);
	const auto child = scene.draft.id(scene.leaf);
	if (!root || !child || *root >= *child || *root == 999 || *child == 999) {
		return false;
	}
	Trace reference, timed, plain, graph, sink;
	if (!exercise(scene, *root, *child, Path::Reference, reference) || reference.size() != 3 ||
			!exercise(scene, *root, *child, Path::Timed, timed) || timed != reference ||
			!exercise(scene, *root, *child, Path::Plain, plain) || plain != reference ||
			!exercise(scene, *root, *child, Path::GraphFailure, graph) || graph != Trace{ reference.front() } ||
			!exercise(scene, *root, *child, Path::SinkFailure, sink) || sink != graph) {
		return false;
	}
	std::vector<Event> journal{ { EventKind::Created, *root, 0 }, { EventKind::Created, *child, *root } };
	for (Count tick = 1; tick <= 3; ++tick) {
		const StableId parent = tick == 2 ? *root : 0;
		journal.push_back({ EventKind::Reparented, *child, parent });
		const Snapshot rows{ { *root, 0, { 2, 0, 0 } }, { *child, parent, { 0, 3, 0 } } };
		const auto &point = reference[tick - 1];
		if (point.scheduled != 3 || point.completed != tick || point.outstanding != 3 - tick ||
				point.remainder != 5 || point.rows != rows || point.journal != journal) {
			return false;
		}
	}
	return reference[0].hash != reference[1].hash && reference[0].hash == reference[2].hash;
}

} // namespace egp::native_world_test::multitick

inline bool run_session_multitick_cases() {
	return egp::native_world_test::multitick::verify();
}
