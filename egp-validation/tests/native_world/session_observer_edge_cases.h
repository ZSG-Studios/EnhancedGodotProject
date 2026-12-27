#pragma once

#include "core/egp_world/dedicated_runtime.h"
#include "core/egp_world/runtime_timers.h"

#include <atomic>
#include <cstdint>
#include <memory>
#include <optional>
#include <thread>
#include <utility>
#include <vector>

namespace egp::native_world_test::observer_edges {

using Count = FixedStep::Count;

struct Scene {
	const documents::Pin entry{ documents::Doc{ 1 }, 1 };
	const documents::Key root{ documents::Instance{ 1 }, {}, documents::Object{ 1 } };
	const documents::Key leaf{ root.scene, {}, documents::Object{ 2 } };
	const documents::Draft draft{ documents::Scene{ entry, root.scene, { { entry,
			{ { root.object, std::nullopt, { 2, 0, 0 }, "Root" },
					{ leaf.object, root.object, { 0, 3, 0 }, "Leaf" } }, {} } } } };
};

enum class Route { PlainRestore, TimedRestore, RejectCommit, DedicatedStop,
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	ThrowObserver,
#endif
};

struct Trace {
	const std::thread::id owner = std::this_thread::get_id();
	Count commits = 0, begun_at_release = 0, completed_at_release = 0;
	bool valid = true, released = false, requested = false;
};

// Only the dedicated wrapper exposes a callback-safe request. Never call
// WorldRuntime, Standalone or the sink from this participant.
struct Participant final : PhysicsParticipant {
	Trace &trace;
	Route route;
	DedicatedRuntime *dedicated;
	const FixedStep *clock = nullptr;

	Participant(Trace &state, Route path, DedicatedRuntime *host) :
			trace(state), route(path), dedicated(host) {}

	bool bind(const World &, const FixedStep &value) override {
		clock = &value;
		return value.completed() == 0 && value.begun() == 0;
	}

	bool commit(World &, Count tick) override {
		if (trace.owner != std::this_thread::get_id() || tick != trace.commits + 1 ||
				clock->begun() != tick || clock->completed() != tick - 1) {
			trace.valid = false;
			return false;
		}
		++trace.commits;
		if (tick == 2 && dedicated) {
			dedicated->request_stop();
			trace.requested = true;
		}
		return route != Route::RejectCommit || tick != 2;
	}

	~Participant() override {
		if (clock) {
			trace.begun_at_release = clock->begun();
			trace.completed_at_release = clock->completed();
		}
		trace.released = true;
	}
};

struct Probe final : CompletedTickSink {
	const std::thread::id owner = std::this_thread::get_id();
	Route route;
	Snapshot expected;
	std::vector<Event> journal;
	std::uint64_t initial_epoch, hash;
	Count observed = 0;
	bool valid = true, threw = false;

	Probe(Route path, const World &world) :
			route(path), expected(world.snapshot()), journal(world.events()),
			initial_epoch(world.epoch()), hash(world.state_hash()) {}

	bool observe(const World &world, const FixedStep &clock, Count tick) override {
		const bool replaced = route == Route::PlainRestore && tick == 2;
		if (replaced) {
			journal.push_back({ EventKind::Restored, 0, 0 });
		}
		if (owner != std::this_thread::get_id() || tick != observed + 1 ||
				clock.begun() != tick || clock.completed() != tick || clock.scheduled() != 3 ||
				!world.epoch() || (world.epoch() != initial_epoch) != replaced ||
				world.snapshot() != expected || world.state_hash() != hash || world.events() != journal) {
			valid = false;
			return false;
		}
		++observed;
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
		if (route == Route::ThrowObserver && tick == 2) {
			threw = true;
			throw route;
		}
#endif
		return true;
	}
};

inline bool observed(const Scene &scene, StableId root, StableId child, Route route) {
	const bool plain = route == Route::PlainRestore;
	const bool restore = plain || route == Route::TimedRestore;
	bool throwing = false;
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	throwing = route == Route::ThrowObserver;
#endif
	Trace trace;
	std::atomic<unsigned> jobs{ 0 };
	RuntimeConfig config;
	config.duration = 10;
	config.max_ticks_per_batch = restore ? 2 : 3;
	config.systems = { { { Phase::Simulate, 1, [restore, &jobs](const Snapshot &rows) {
		const auto ordinal = ++jobs;
		return restore && ordinal == 2 ? Commands{ Restore{ rows } } : Commands{};
	} }, {}, {}, {} } };
	Standalone session;
	if (!session.start_with_physics(scene.draft, scene.root, std::move(config), [&](const World &) {
			return std::make_unique<Participant>(trace, route, nullptr);
		}) || !session.world()) {
		return false;
	}
	Probe probe(route, *session.world());
	const auto old = session.world()->find(child);
	if (!session.world()->alive(old) || !probe.initial_epoch) {
		return false;
	}
	std::optional<RuntimeTimers> timers;
	if (!plain) {
		timers = RuntimeTimers::attach_bounded(session, 3);
		if (!timers || timers->schedule(root, child, 1, 11, 1) != 1 ||
				timers->schedule(root, child, 1, 22, 2) != 2 || timers->schedule(root, child, 1, 33, 3) != 3) {
			return false;
		}
	}
	const auto alias = timers;
	const bool advanced = session.advance_observed(30, probe);
	if (advanced != plain || !probe.valid || probe.threw != throwing || jobs.load() != 2 ||
			probe.observed != (plain || throwing ? 2u : 1u) || !trace.valid ||
			trace.commits != (route == Route::TimedRestore ? 1u : 2u)) {
		return false;
	}
	if (plain) {
		const auto *world = session.world();
		if (!world || world->alive(old) || !world->alive(world->find(child)) || trace.released) {
			return false;
		}
		session.stop();
	}
	const Count completed = plain || throwing ? 2 : 1;
	if (!trace.released || trace.begun_at_release != 2 || trace.completed_at_release != completed ||
			session.running() || session.world() || session.outcome() || session.advance_observed(0, probe) ||
			jobs.load() != 2 || !probe.valid || probe.observed != completed) {
		return false;
	}
	if (plain) {
		return true;
	}
	std::vector<TimerDelivery> expected{ { 1, { 1, root, child, 1, 11 } } };
	if (throwing) {
		expected.push_back({ 2, { 2, root, child, 1, 22 } });
	}
	return alias && alias->take_due() == expected && !timers->take_due();
}

inline bool dedicated_stop(const Scene &scene) {
	Trace trace;
	bool provider_live = false, released_in_order = false;
	DedicatedRuntime host({ "observer_edge" }, { { "observer_edge", {}, [&] {
		provider_live = true;
		return true;
	}, [&] {
		released_in_order = provider_live && trace.released;
		provider_live = false;
	} } });
	RuntimeConfig config;
	config.duration = 10;
	config.max_ticks_per_batch = 3;
	if (!host.start_with_physics(scene.draft, scene.root, std::move(config), [&](const World &) {
			return std::make_unique<Participant>(trace, Route::DedicatedStop, &host);
		}) || !provider_live) {
		return false;
	}
	// The wrapper honors the request after the admitted batch, not mid-tick.
	return host.advance(30) && trace.valid && trace.requested && trace.commits == 3 &&
			trace.begun_at_release == 3 && trace.completed_at_release == 3 && released_in_order &&
			!provider_live && !host.running() && host.clean_exit() && !host.advance(0);
}

} // namespace egp::native_world_test::observer_edges

inline bool run_session_observer_edge_cases() {
	namespace edges = egp::native_world_test::observer_edges;
	using Route = edges::Route;
	const edges::Scene scene;
	const auto root = scene.draft.id(scene.root);
	const auto child = scene.draft.id(scene.leaf);
	if (!root || !child || *root == *child) {
		return false;
	}
	const bool plain = edges::observed(scene, *root, *child, Route::PlainRestore);
	const bool timed = edges::observed(scene, *root, *child, Route::TimedRestore);
	const bool rejected = edges::observed(scene, *root, *child, Route::RejectCommit);
	const bool stopped = edges::dedicated_stop(scene);
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	const bool thrown = edges::observed(scene, *root, *child, Route::ThrowObserver);
	return plain && timed && rejected && stopped && thrown;
#else
	return plain && timed && rejected && stopped;
#endif
}
