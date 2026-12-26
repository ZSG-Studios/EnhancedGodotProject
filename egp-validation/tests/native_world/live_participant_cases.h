#pragma once

#include "core/egp_world/checkpoint.h"
#include "core/egp_world/physics_participant.h"
#include "core/egp_world/world_runtime.h"

#include <iostream>
#include <memory>
#include <thread>
#include <utility>
#include <vector>

namespace egp::native_world_test::live_participant_cases {

using Count = FixedStep::Count;
enum class Mode { absent, attached, reject_bind, throw_bind, reject_commit, throw_commit, stop_commit, failed_graph, retirement };

struct Trace {
	const std::thread::id coordinator = std::this_thread::get_id();
	const World *world = nullptr;
	const FixedStep *clock = nullptr;
	std::weak_ptr<int> worker;
	Count produced = 0, binds = 0, commits = 0, destroyed = 0;
	Count begun_at_release = 0, completed_at_release = 0;
	bool valid = true;
	bool inside_stop = false;
};

// The x coordinate marks publication order only. No solver is involved.
class Probe final : public PhysicsParticipant {
	Trace &trace;
	WorldRuntime &runtime;
	Mode mode;

public:
	Probe(Trace &state, WorldRuntime &owner, Mode scenario) :
			trace(state), runtime(owner), mode(scenario) {}

	bool bind(const World &world, const FixedStep &clock) override {
		++trace.binds;
		trace.valid = trace.valid && trace.coordinator == std::this_thread::get_id() &&
				trace.world == &world && trace.clock == &clock && world.alive(world.find(1)) &&
				clock.begun() == 0 && clock.completed() == 0 && trace.produced == 0;
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
		if (mode == Mode::throw_bind) {
			throw mode;
		}
#endif
		return mode != Mode::reject_bind;
	}

	bool commit(World &world, Count tick) override {
		++trace.commits;
		const Handle root = world.find(1);
		const Handle child = world.find(10 + tick);
		trace.valid = trace.valid && trace.coordinator == std::this_thread::get_id() &&
				trace.world == &world && trace.clock && trace.clock->begun() == tick &&
				trace.clock->completed() == tick - 1 && trace.commits == tick &&
				trace.produced == tick && !trace.worker.expired() &&
				world.alive(child) && world.parent(child) == root;
		if (mode == Mode::retirement) {
			trace.valid = trace.valid && world.retired_ids() == std::vector<StableId>{ 20 } &&
					!world.alive(world.find(20)) && world.local_position(root) == Vec3{};
		}
		if (tick == 2) {
			if (mode == Mode::reject_commit) {
				return false;
			}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
			if (mode == Mode::throw_commit) {
				throw mode;
			}
#endif
			if (mode == Mode::stop_commit) {
				// Deliberately exercise the live runtime's defensive stop path.
				Trace &state = trace;
				state.inside_stop = true;
				runtime.stop();
				state.inside_stop = false;
				return true;
			}
		}
		return world.apply_root_translations({ { 1, root, { static_cast<double>(tick), 0, 0 } } });
	}

	~Probe() override {
		++trace.destroyed;
		if (trace.binds) {
			trace.valid = trace.valid && !trace.inside_stop && trace.worker.expired() &&
					trace.coordinator == std::this_thread::get_id() && trace.world && trace.clock &&
					trace.world->alive(trace.world->find(1));
			if (trace.clock) {
				trace.begun_at_release = trace.clock->begun();
				trace.completed_at_release = trace.clock->completed();
			}
		}
	}
};

inline bool retirement() {
	const TypeDescriptor velocity{ 41, "test.velocity", 1, ValueKind::Vec3 };
	const TagId shared{ 42 };
	const Vec3 kept{ 3, 4, 5 }, removed{ 6, 7, 8 };
	Trace trace;
	WorldRuntime runtime;
	RuntimeConfig config;
	config.duration = 10;
	config.scene = { { 1, 0, {} }, { 11, 1, { 0, 1, 0 } }, { 20, 1, {} } };
	config.types = { velocity };
	config.components = { { 11, velocity.id, kept }, { 20, velocity.id, removed } };
	config.tags = RuntimeTags{ { { shared }, 2 }, { { shared, 11 }, { shared, 20 } } };
	config.systems = {
		{ { Phase::Simulate, 1, [&trace](const Snapshot &view) {
			thread_local auto token = std::make_shared<int>(0);
			trace.worker = token;
			++trace.produced;
			trace.valid = trace.valid && std::this_thread::get_id() != trace.coordinator &&
					view.size() == 3 && view.back().id == 20;
			return Commands{ Destroy{ 20 } };
		} }, {}, {}, {} },
	};
	const WorldCheckpoint before{ 0, config.scene, { { velocity, { { 11, kept }, { 20, removed } } } },
		{}, TagSnapshot{ { shared, { 11, 20 } } } };
	if (!runtime.start(std::move(config)) || capture_runtime_checkpoint(runtime) != before) {
		return false;
	}
	trace.world = runtime.world();
	trace.clock = runtime.clock();
	const Handle child = trace.world->find(11);
	const Handle retired = trace.world->find(20);
	if (!runtime.attach_physics(std::make_unique<Probe>(trace, runtime, Mode::retirement)) ||
			!runtime.advance(10) || !trace.valid || trace.commits != 1 || !runtime.running()) {
		return false;
	}
	const WorldCheckpoint after{ 1, { { 1, 0, { 1, 0, 0 } }, { 11, 1, { 0, 1, 0 } } },
		{ { velocity, { { 11, kept } } } }, { 20 }, TagSnapshot{ { shared, { 11 } } } };
	if (capture_runtime_checkpoint(runtime) != after || runtime.world()->alive(retired) ||
			runtime.world()->world_position(child) != Vec3{ 1, 1, 0 } ||
			runtime.components()->find(retired, velocity.id) || !runtime.tag_state() ||
			runtime.tag_state()->store().contains(retired, shared) ||
			runtime.tag_state()->store().revision(shared) != 3) {
		return false;
	}
	runtime.stop();
	return trace.valid && trace.destroyed == 1 && trace.binds == 1 &&
			trace.begun_at_release == 1 && trace.completed_at_release == 1;
}

inline bool exercise(Mode mode) {
	if (mode == Mode::retirement) {
		return retirement();
	}
	Trace trace, refused;
	WorldRuntime runtime;
	RuntimeConfig config;
	config.duration = 10;
	config.max_ticks_per_batch = 2;
	config.scene = { { 1, 0, {} } };
	config.systems = {
		{ { Phase::Simulate, 1, [&trace, mode](const Snapshot &view) {
			thread_local auto token = std::make_shared<int>(0);
			trace.worker = token;
			const Count tick = ++trace.produced;
			const double previous = mode == Mode::absent ? 0.0 : static_cast<double>(tick - 1);
			trace.valid = trace.valid && std::this_thread::get_id() != trace.coordinator &&
					view.size() == tick && view.front().id == 1 && view.front().local.x == previous;
			const StableId parent = mode == Mode::failed_graph ? 99 : 1;
			return Commands{ Spawn{ { { 10 + tick, parent, { 0, 1, 0 } } } } };
		} }, {}, {}, {} },
	};
	if (!runtime.start(std::move(config)) || runtime.attach_physics(nullptr)) {
		return false;
	}
	trace.world = runtime.world();
	trace.clock = runtime.clock();
	const auto closed = [&](Count begun, Count completed) {
		return !runtime.running() && !runtime.world() && !runtime.clock() &&
				!capture_runtime_checkpoint(runtime) && !runtime.advance(0) && trace.valid &&
				trace.binds == 1 && trace.destroyed == 1 && trace.begun_at_release == begun &&
				trace.completed_at_release == completed;
	};
	if (mode != Mode::absent) {
		const bool attached = runtime.attach_physics(std::make_unique<Probe>(trace, runtime, mode));
		if (mode == Mode::reject_bind || mode == Mode::throw_bind) {
			return !attached && closed(0, 0) && !trace.produced && !trace.commits;
		}
		if (!attached || trace.binds != 1 || trace.destroyed || !trace.valid) {
			return false;
		}
	}
	const auto refuse = [&] {
		// The by-value candidate may be destroyed at the end of the call's full-expression.
		const bool accepted = runtime.attach_physics(std::make_unique<Probe>(refused, runtime, mode));
		return !accepted && !refused.binds && !refused.commits && refused.destroyed == 1 && !trace.destroyed;
	};
	if (mode != Mode::absent && !refuse()) {
		return false;
	}
	if (!runtime.advance(0) || trace.produced || trace.commits ||
			capture_runtime_checkpoint(runtime) != WorldCheckpoint{ 0, { { 1, 0, {} } }, {} }) {
		return false;
	}
	if (mode == Mode::absent && !refuse()) {
		return false; // Even a zero-work advance closes admission.
	}
	const bool advanced = runtime.advance(35);
	if (mode == Mode::failed_graph) {
		return !advanced && closed(1, 0) && trace.produced == 1 && !trace.commits;
	}
	if (mode != Mode::attached && mode != Mode::absent) {
		return !advanced && closed(2, 1) && trace.produced == 2 && trace.commits == 2;
	}
	const auto published = [&](Count tick) {
		const Count commits = mode == Mode::attached ? tick : 0;
		WorldCheckpoint expected{ tick, { { 1, 0, { static_cast<double>(commits), 0, 0 } } }, {} };
		for (Count i = 1; i <= tick; ++i) {
			expected.records.push_back({ 10 + i, 1, { 0, 1, 0 } });
		}
		return trace.valid && trace.produced == tick && trace.commits == commits &&
				runtime.clock() && runtime.clock()->completed() == tick &&
				runtime.clock()->outstanding() == 3 - tick && runtime.clock()->remainder() == 5 &&
				capture_runtime_checkpoint(runtime) == expected;
	};
	if (!advanced || !published(2) || !runtime.advance(0) || !published(3) ||
			!runtime.advance(0) || !published(3)) {
		return false;
	}
	runtime.stop();
	return mode == Mode::attached ? closed(3, 3) :
			!runtime.running() && !capture_runtime_checkpoint(runtime) && trace.worker.expired() &&
					!trace.binds && !trace.commits && !trace.destroyed;
}

} // namespace egp::native_world_test::live_participant_cases

inline bool run_live_participant_cases() {
	using namespace egp::native_world_test::live_participant_cases;
	constexpr std::pair<Mode, const char *> cases[] = {
		{ Mode::absent, "no participant" },
		{ Mode::attached, "attached publication" },
		{ Mode::reject_bind, "failed bind" },
		{ Mode::reject_commit, "failed commit" },
		{ Mode::stop_commit, "stop during commit" },
		{ Mode::failed_graph, "failed graph" },
		{ Mode::retirement, "retired ID and surviving rows" },
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
		{ Mode::throw_bind, "throwing bind" },
		{ Mode::throw_commit, "throwing commit" },
#endif
	};
	for (const auto &[mode, name] : cases) {
		if (!exercise(mode)) {
			std::cerr << "native_world live_participant failed: " << name << '\n';
			return false;
		}
	}
	return true;
}
