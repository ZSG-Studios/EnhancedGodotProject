#pragma once

#include "core/egp_world/dedicated_runtime.h"
#include "core/egp_world/physics_participant.h"

#include <array>
#include <cstddef>
#include <iostream>
#include <memory>
#include <thread>
#include <utility>
#include <vector>

namespace egp::native_world_test::dedicated_physics_cases {

enum class Mode { before_start, acquiring, making, binding, before_batch, during_batch, reject_second };
enum class Action { acquire_a, acquire_b, make, bind, bound, first, second, release, release_b, release_a };
using Count = FixedStep::Count;

struct Trace {
	const std::thread::id coordinator = std::this_thread::get_id();
	std::vector<Action> actions;
	std::array<std::weak_ptr<int>, 2> workers;
	Count jobs = 0, commits = 0;
	Count begun = 0, completed = 0;
	bool valid = true;
};

inline double marker(Count tick) {
	return 2.0 + static_cast<double>(tick) / 64.0;
}

class Probe final : public PhysicsParticipant {
	Trace &trace;
	DedicatedRuntime &runtime;
	Mode mode;
	Handle root;
	const World *scene = nullptr;
	const FixedStep *timer = nullptr;

public:
	Probe(Trace &state, DedicatedRuntime &owner, Mode scenario, Handle live_root) :
			trace(state), runtime(owner), mode(scenario), root(live_root) {}

	bool bind(const World &world, const FixedStep &clock) override {
		trace.actions.push_back(Action::bind);
		scene = &world;
		timer = &clock;
		trace.valid = trace.valid && trace.coordinator == std::this_thread::get_id() &&
				world.alive(root) && world.find(1) == root && !clock.begun() && !clock.completed() && !clock.scheduled();
		if (mode == Mode::binding) {
			runtime.request_stop();
		}
		trace.actions.push_back(Action::bound);
		return true;
	}

	bool commit(World &world, Count tick) override {
		++trace.commits;
		if (!timer || &world != scene || tick < 1 || tick > 2 || tick != trace.commits ||
				trace.jobs != tick || trace.coordinator != std::this_thread::get_id() ||
				trace.workers[tick - 1].expired() || timer->scheduled() != 2 ||
				timer->begun() != tick || timer->completed() != tick - 1 ||
				world.parent(world.find(10 + tick)) != root ||
				world.local_position(root) != Vec3{ marker(tick - 1), 0, 0 }) {
			trace.valid = false;
			return false;
		}
		trace.actions.push_back(tick == 1 ? Action::first : Action::second);
		if (mode == Mode::during_batch && tick == 1) {
			runtime.request_stop();
		}
		if (mode == Mode::reject_second && tick == 2) {
			return false;
		}
		// A deterministic publication marker for the following worker snapshot.
		return world.apply_root_translations({ { 1, root, { marker(tick), 0, 0 } } });
	}

	~Probe() override {
		trace.actions.push_back(Action::release);
		trace.valid = trace.valid && trace.coordinator == std::this_thread::get_id() &&
				trace.workers[0].expired() && trace.workers[1].expired();
		if (timer) {
			trace.begun = timer->begun();
			trace.completed = timer->completed();
			trace.valid = trace.valid && scene->alive(root) &&
					scene->local_position(root) == Vec3{ marker(trace.completed), 0, 0 };
		}
	}
};

inline bool exercise(Mode mode, std::size_t workers) {
	using namespace documents;
	using enum Action;
	const Pin pin{ Doc{ 1 }, 1 };
	const Key root{ Instance{ 1 }, {}, Object{ 1 } };
	const Draft draft(Scene{ pin, root.scene, { { pin, { { root.object, {}, { 2, 0, 0 }, "root" } }, {} } } });
	const bool batch = mode == Mode::during_batch || mode == Mode::reject_second;
	const bool starts = batch || mode == Mode::before_batch;
	const bool clean = mode == Mode::before_batch || mode == Mode::during_batch;
	Trace trace;
	trace.actions.reserve(16);
	DedicatedRuntime *owner = nullptr;
	{
		DedicatedRuntime runtime({ "local-a", "local-b" }, {
			{ "local-b", { "local-a" }, [&] {
				trace.actions.push_back(acquire_b);
				if (mode == Mode::acquiring) {
					owner->request_stop();
				}
				return true;
			}, [&] { trace.actions.push_back(release_b); } },
			{ "local-a", {}, [&] { trace.actions.push_back(acquire_a); return true; },
					[&] { trace.actions.push_back(release_a); } },
		});
		owner = &runtime;
		RuntimeConfig config;
		config.workers = workers;
		config.duration = 10;
		config.max_ticks_per_batch = 2;
		config.systems = {
			{ { Phase::Simulate, 1, [&trace](const Snapshot &view) {
				// Each executing worker holds its token until thread exit.
				thread_local auto token = std::make_shared<int>(0);
				const Count tick = ++trace.jobs;
				if (tick > 2 || view.size() != tick || view.front().id != 1 ||
						view.front().local.x != marker(tick - 1) || trace.coordinator == std::this_thread::get_id()) {
					trace.valid = false;
					return Commands{};
				}
				trace.workers[tick - 1] = token;
				return Commands{ Spawn{ { { 10 + tick, 1, { 0, 1, 0 } } } } };
			} }, {}, {}, {} },
		};
		const PhysicsFactory factory = [&](const World &world) {
			trace.actions.push_back(make);
			trace.valid = trace.valid && trace.coordinator == std::this_thread::get_id() &&
					world.size() == 1 && world.alive(world.find(1));
			auto candidate = std::make_unique<Probe>(trace, runtime, mode, world.find(1));
			if (mode == Mode::making) {
				runtime.request_stop();
			}
			return candidate;
		};
		if (mode == Mode::before_start) {
			runtime.request_stop();
		}
		if (runtime.start_with_physics(draft, root, std::move(config), factory) != starts ||
				trace.jobs || trace.commits || runtime.running() != starts) {
			return false;
		}
		if (starts) {
			const auto initial = runtime.outcome();
			if (!runtime.world() || !initial || initial->scheduled || initial->completed ||
					runtime.start_with_physics(draft, root, {}, factory)) {
				return false;
			}
			if (mode == Mode::before_batch) {
				runtime.request_stop();
			}
			if (runtime.advance(20) != (mode == Mode::during_batch)) {
				return false;
			}
		}
		if (runtime.running() || runtime.world() || runtime.outcome() || runtime.clean_exit() != clean ||
				runtime.advance(0) || runtime.advance(20)) {
			return false;
		}
		runtime.stop();
		runtime.stop();
	}

	std::vector<Action> expected;
	if (mode != Mode::before_start) {
		expected = { acquire_a, acquire_b };
		if (mode != Mode::acquiring) {
			expected.push_back(make);
			if (mode != Mode::making) {
				expected.insert(expected.end(), { bind, bound });
			}
			if (batch) {
				expected.insert(expected.end(), { first, second });
			}
			expected.push_back(release);
		}
		expected.insert(expected.end(), { release_b, release_a });
	}
	const Count ticks = batch ? 2 : 0;
	return trace.valid && trace.actions == expected && trace.jobs == ticks && trace.commits == ticks &&
			trace.begun == ticks && trace.completed == (mode == Mode::reject_second ? 1 : ticks);
}

} // namespace egp::native_world_test::dedicated_physics_cases

inline bool run_dedicated_physics_cases() {
	using namespace egp::native_world_test::dedicated_physics_cases;
	constexpr std::pair<Mode, const char *> cases[] = {
		{ Mode::before_start, "before start" },
		{ Mode::acquiring, "provider acquisition" },
		{ Mode::making, "factory cancellation" },
		{ Mode::binding, "bind cancellation" },
		{ Mode::before_batch, "before batch" },
		{ Mode::during_batch, "stop during first commit" },
		{ Mode::reject_second, "refused second commit" },
	};
	for (const auto &[mode, name] : cases) {
		for (std::size_t workers : { 1u, 2u }) {
			if (!exercise(mode, workers)) {
				std::cerr << "native_world dedicated physics: " << name << " with " << workers << " workers\n";
				return false;
			}
		}
	}
	return true;
}
