#pragma once

#include "core/egp_world/runtime_restore.h"
#include "participant_debt_cases.h"

#include <iostream>
#include <memory>
#include <thread>

namespace egp::native_world_test::restored_participant_cases {

using Count = FixedStep::Count;
enum class Case { attached, absent, zero_late, paused_late, reject_bind, reject_graph, reject_commit, throw_bind, throw_commit };

struct Trace {
	const std::thread::id coordinator = std::this_thread::get_id();
	const World *world = nullptr;
	const FixedStep *clock = nullptr;
	std::weak_ptr<int> worker;
	Count produced = 0;
	Count binds = 0;
	Count commits = 0;
	Count destroyed = 0;
	Count last_begun = 0;
	Count last_completed = 0;
	bool valid = true;
};

// A CPU ordering observer. It never advances the clock or changes World state.
class Observer final : public PhysicsParticipant {
	Trace &trace;
	const Case mode;
	bool bound = false;

public:
	Observer(Trace &state, Case scenario) : trace(state), mode(scenario) {}

	bool bind(const World &world, const FixedStep &clock) override {
		++trace.binds;
		bound = true;
		trace.valid = trace.valid && std::this_thread::get_id() == trace.coordinator &&
				&world == trace.world && &clock == trace.clock && world.alive(world.find(1)) &&
				clock.begun() == 4 && clock.completed() == 4 && !trace.produced;
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
		if (mode == Case::throw_bind) {
			throw mode;
		}
#endif
		return mode != Case::reject_bind;
	}

	bool commit(World &world, Count tick) override {
		++trace.commits;
		const Handle child = world.find(100 + tick);
		trace.valid = trace.valid && bound && &world == trace.world &&
				std::this_thread::get_id() == trace.coordinator && !trace.worker.expired() &&
				tick == 4 + trace.commits && trace.produced == trace.commits &&
				trace.clock->begun() == tick && trace.clock->completed() == tick - 1 &&
				world.alive(child) && world.parent(child) == world.find(1);
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
		if (mode == Case::throw_commit && tick == 6) {
			throw mode;
		}
#endif
		return mode != Case::reject_commit || tick != 6;
	}

	~Observer() override {
		++trace.destroyed;
		if (bound) {
			// The bound borrows must still be live, but the producer thread
			// must have exited, releasing its only strong reference.
			trace.valid = trace.valid && std::this_thread::get_id() == trace.coordinator &&
					trace.worker.expired() && trace.world->alive(trace.world->find(1));
			if (!trace.clock) {
				trace.valid = false;
				return;
			}
			trace.last_begun = trace.clock->begun();
			trace.last_completed = trace.clock->completed();
		}
	}
};

inline bool exercise(TypeRegistry &registry, Case mode) {
	Trace trace, rejected;
	const WorldCheckpoint saved{ 4, { { 1, 0, {} } }, {} };
	auto runtime = RestoredRuntime::from_checkpoint(registry, saved, 10, 3, 1, {
		{ Phase::Publish, 1, [&](const TickInput &input) {
			// Only this worker owns the token. The graph closure holds no copy.
			thread_local auto lifetime = std::make_shared<int>(0);
			trace.worker = lifetime;
			++trace.produced;
			const bool fail = mode == Case::reject_graph && input.tick == 6;
			const StableId id = fail ? 1 : 100 + input.tick;
			return Commands{ Spawn{ { { id, 1, {} } } } };
		}, {}, {}, {} },
	});
	if (!runtime || runtime->capture() != saved || (mode != Case::absent && runtime->attach_physics(nullptr))) {
		return false;
	}
	trace.world = runtime->world();
	trace.clock = &runtime->clock();
	auto refuse = [&] {
		const auto before = rejected.destroyed;
		const bool accepted = runtime->attach_physics(std::make_unique<Observer>(rejected, Case::attached));
		return !accepted && !rejected.binds && rejected.destroyed == before + 1;
	};
	const bool absent = mode == Case::absent || mode == Case::zero_late || mode == Case::paused_late;
	const bool bind_failure = mode == Case::reject_bind || mode == Case::throw_bind;
	if (!absent) {
		const bool accepted = runtime->attach_physics(std::make_unique<Observer>(trace, mode));
		if (accepted == bind_failure || trace.binds != 1 || !trace.valid || !refuse()) {
			return false;
		}
	}

	const bool graph_failure = mode == Case::reject_graph;
	const bool commit_failure = mode == Case::reject_commit || mode == Case::throw_commit;
	if (!bind_failure) {
		if (mode != Case::absent) {
			if (mode != Case::zero_late) {
				runtime->pause();
			}
			if (!runtime->advance(mode == Case::zero_late ? 0 : 100) || !refuse() ||
					runtime->capture() != saved || trace.commits || trace.produced || trace.destroyed) {
				return false;
			}
			runtime->resume();
		}
		if (runtime->advance(35) == (graph_failure || commit_failure)) {
			return false;
		}
	}

	if (bind_failure || graph_failure || commit_failure) {
		const Count begun = bind_failure ? 4 : 6;
		const Count completed = bind_failure ? 4 : 5;
		if (runtime->running() || runtime->world() || runtime->components() || runtime->tags() ||
				runtime->capture() || trace.destroyed != 1 || !trace.valid || !refuse() ||
				runtime->advance(0) || runtime->advance(10) || trace.last_begun != begun ||
				trace.last_completed != completed || runtime->clock().begun() != begun ||
				runtime->clock().completed() != completed || trace.produced != begun - 4 ||
				trace.commits != (bind_failure ? 0u : graph_failure ? 1u : 2u)) {
			return false;
		}
		runtime.reset();
		return trace.destroyed == 1;
	}

	const WorldCheckpoint expected{ 7, { { 1, 0, {} }, { 105, 1, {} }, { 106, 1, {} }, { 107, 1, {} } }, {} };
	if (!runtime->running() || runtime->capture() != expected || runtime->clock().remainder() != 5 ||
			runtime->clock().outstanding() || trace.destroyed || trace.produced != 3 ||
			trace.commits != (absent ? 0u : 3u) || trace.worker.expired()) {
		return false;
	}
	runtime.reset();
	return trace.valid && trace.worker.expired() && (absent ? !trace.binds && !trace.destroyed :
			trace.destroyed == 1 && trace.last_begun == 7 && trace.last_completed == 7);
}

inline bool run_original_cases() {
	egp::TypeRegistry registry;
	if (!registry.freeze()) {
		return false;
	}
	const auto check = [&](Case mode, const char *name) {
		if (!exercise(registry, mode)) {
			std::cerr << "native_world restored participant failed: " << name << '\n';
			return false;
		}
		return true;
	};
	return check(Case::attached, "single admission and three commits") &&
			check(Case::absent, "unchanged caller without attachment") &&
			check(Case::zero_late, "late attachment after zero elapsed") &&
			check(Case::paused_late, "late attachment after paused advance") &&
			check(Case::reject_bind, "terminal bind refusal") &&
			check(Case::reject_graph, "failed graph suppresses commit") &&
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
			check(Case::throw_bind, "terminal bind exception") &&
			check(Case::throw_commit, "terminal commit exception") &&
#endif
			check(Case::reject_commit, "terminal commit refusal");
}

} // namespace egp::native_world_test::restored_participant_cases

inline bool run_restored_participant_cases() {
	const bool original_passed = egp::native_world_test::restored_participant_cases::run_original_cases();
	const bool debt_passed = ::run_participant_debt_cases();
	return original_passed && debt_passed;
}
