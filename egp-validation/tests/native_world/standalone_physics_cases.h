#pragma once

#include "standalone_cases.h"

#include "core/egp_world/physics_participant.h"
#include "core/egp_world/standalone.h"

#include <iostream>
#include <memory>
#include <thread>
#include <utility>
#include <vector>

namespace egp::native_world_test::standalone_physics_cases {

using Count = FixedStep::Count;
enum class Mode { inert, attached, bad_root, empty, refused, reject_bind, reject_commit, graph_failure, throw_factory, throw_bind };

struct Trace {
	const std::thread::id coordinator = std::this_thread::get_id();
	Handle root, child;
	std::weak_ptr<int> worker;
	std::vector<Vec3> inputs;
	Count factories = 0, binds = 0, commits = 0, releases = 0;
	Count begun = 0, completed = 0;
	bool valid = true;
};

inline Vec3 position(Count tick) {
	return { 2 + static_cast<double>(tick) / 64, 0, 0 };
}

class Probe final : public PhysicsParticipant {
	Trace &trace;
	Mode mode;
	const World *bound = nullptr;
	const FixedStep *timer = nullptr;

public:
	Probe(Trace &state, Mode scenario) : trace(state), mode(scenario) {}

	bool bind(const World &world, const FixedStep &clock) override {
		bound = &world;
		timer = &clock;
		++trace.binds;
		trace.valid = trace.valid && trace.factories == 1 && trace.inputs.empty() &&
				trace.coordinator == std::this_thread::get_id() && !clock.begun() && !clock.completed() &&
				clock.duration() == 10 && world.alive(trace.root) && world.parent(trace.child) == trace.root;
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
		if (mode == Mode::throw_bind) {
			throw mode;
		}
#endif
		return mode != Mode::reject_bind;
	}

	bool commit(World &world, Count tick) override {
		++trace.commits;
		if (&world != bound || !timer || trace.coordinator != std::this_thread::get_id() ||
				tick != trace.commits || timer->begun() != tick || timer->completed() != tick - 1 ||
				trace.inputs.size() != tick || trace.inputs.back() != position(tick - 1) ||
				trace.worker.expired() || world.local_position(trace.root) != position(tick - 1) ||
				world.parent(world.find(100 + tick)) != trace.root) {
			trace.valid = false;
			return false;
		}
		if (mode == Mode::reject_commit && tick == 2) {
			return false;
		}
		return world.apply_root_translations({ { world.id(trace.root), trace.root, position(tick) } });
	}

	~Probe() override {
		++trace.releases;
		trace.valid = trace.valid && trace.worker.expired() && trace.coordinator == std::this_thread::get_id() &&
				bound && bound->alive(trace.root) && timer;
		if (timer) {
			trace.begun = timer->begun();
			trace.completed = timer->completed();
		}
	}
};

inline bool exercise(std::size_t workers, Mode mode) {
	using namespace standalone_cases;
	const auto draft = make_draft();
	const auto root = draft.id(root_key);
	const auto child = draft.id(child_key);
	if (!root || !child || *root >= *child || *child >= 100) {
		return false;
	}
	Trace trace;
	RuntimeConfig config;
	config.workers = workers;
	config.duration = 10;
	config.max_ticks_per_batch = 2;
	config.systems = {
		{ { Phase::Simulate, 1, [&](const Snapshot &rows) {
			thread_local auto worker = std::make_shared<int>(0);
			trace.worker = worker;
			if (rows.empty() || rows.front().id != *root) {
				trace.valid = false;
				return Commands{ Destroy{ 999 } };
			}
			trace.inputs.push_back(rows.front().local);
			const StableId tick = trace.inputs.size();
			if (mode == Mode::graph_failure && tick == 2) {
				return Commands{ Destroy{ 999 } };
			}
			return Commands{ Spawn{ { { 100 + tick, *root, {} } } } };
		} }, {}, {}, {} },
	};
	const PhysicsFactory make = [&](const World &world) -> std::unique_ptr<PhysicsParticipant> {
		++trace.factories;
		trace.root = world.find(*root);
		trace.child = world.find(*child);
		trace.valid = trace.valid && trace.coordinator == std::this_thread::get_id() &&
				world.size() == 2 && world.local_position(trace.root) == position(0) &&
				world.parent(trace.child) == trace.root && trace.inputs.empty();
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
		if (mode == Mode::throw_factory) {
			throw mode;
		}
#endif
		if (mode == Mode::refused) {
			return nullptr;
		}
		return std::make_unique<Probe>(trace, mode);
	};
	Standalone session;
	const bool inert = mode == Mode::inert;
	// Rejecting a child entry happens before acquisition. Retry on this same owner.
	if (mode == Mode::bad_root &&
			(session.start_with_physics(draft, child_key, config, make) || !closed(session) || session.advance(10) ||
					trace.factories || trace.binds || trace.releases || trace.commits || !trace.inputs.empty())) {
		return false;
	}
	const bool started = inert ? session.start(draft, root_key, config) :
			session.start_with_physics(draft, root_key, config, mode == Mode::empty ? PhysicsFactory{} : make);
	const bool failed_bind = mode == Mode::reject_bind || mode == Mode::throw_bind;
	const bool failed_factory = mode == Mode::refused || mode == Mode::throw_factory;
	const bool skipped = mode == Mode::empty;
	if (skipped || failed_factory || failed_bind) {
		if (started || !closed(session) || session.advance(10) ||
				session.start_with_physics(draft, root_key, config, make)) {
			return false;
		}
		session.stop();
		return trace.valid && trace.factories == (skipped ? 0u : 1u) && trace.binds == (failed_bind ? 1u : 0u) &&
				trace.releases == trace.binds && !trace.begun && !trace.completed && !trace.commits && trace.inputs.empty();
	}
	if (!started || !session.world() || !tick_counts(session, 0, 0, 0, 0) ||
			session.start_with_physics(draft, root_key, config, make) || session.start(draft, root_key, config) ||
			session.start_with_physics(draft, root_key, config, PhysicsFactory{}) ||
			!session.world() || trace.factories != (inert ? 0u : 1u) || trace.binds != trace.factories ||
			trace.releases || trace.commits || !trace.inputs.empty() ||
			(!inert && session.world()->find(*root) != trace.root)) {
		return false;
	}
	const bool advanced = session.advance(35);
	if (mode == Mode::reject_commit || mode == Mode::graph_failure) {
		return !advanced && closed(session) && !session.advance(0) && !session.advance(10) &&
				trace.valid && trace.inputs == std::vector<Vec3>{ position(0), position(1) } &&
				trace.commits == (mode == Mode::reject_commit ? 2u : 1u) && trace.releases == 1 &&
				trace.begun == 2 && trace.completed == 1 && trace.worker.expired();
	}
	const auto matches = [&](Count tick) {
		const auto *world = session.world();
		const auto expected = position(inert ? 0 : tick);
		return world && world->size() == 2 + tick && world->local_position(world->find(*root)) == expected &&
				world->local_position(world->find(*child)) == Vec3{ 0, 3, 0 } &&
				world->world_position(world->find(*child)) == Vec3{ expected.x, 3, 0 } &&
				trace.commits == (inert ? 0 : tick) && !trace.releases && !trace.worker.expired();
	};
	if (!advanced || !matches(2) || !tick_counts(session, 3, 2, 1, 5)) {
		return false;
	}
	// Duplicate admission must preserve both the pending tick and the original binding.
	const auto before = observe(*session.world());
	const Handle live_root = session.world()->find(*root);
	const Handle live_child = session.world()->find(*child);
	const auto unchanged = [&] {
		const auto outcome = session.outcome();
		return matches(2) && tick_counts(session, 3, 2, 1, 5) && outcome && outcome->state_hash == before.hash &&
				session.world()->find(*root) == live_root && session.world()->find(*child) == live_child &&
				observe(*session.world()) == before && trace.inputs.size() == 2 && trace.valid &&
				trace.factories == (inert ? 0u : 1u) && trace.binds == trace.factories;
	};
	if (!unchanged() || session.start_with_physics(draft, root_key, config, make) || !unchanged() ||
			session.start(draft, root_key, config) || !unchanged() ||
			session.start_with_physics(draft, root_key, config, PhysicsFactory{}) || !unchanged() ||
			!session.advance(0) || !matches(3) || !tick_counts(session, 3, 3, 0, 5) ||
			!session.advance(0) || !matches(3) || !tick_counts(session, 3, 3, 0, 5)) {
		return false;
	}
	session.stop();
	session.stop();
	return closed(session) && !session.advance(10) && trace.valid && trace.worker.expired() &&
			trace.inputs == std::vector<Vec3>{ position(0), position(inert ? 0 : 1), position(inert ? 0 : 2) } &&
			trace.releases == trace.binds && trace.begun == trace.commits && trace.completed == trace.commits;
}

} // namespace egp::native_world_test::standalone_physics_cases

inline bool run_standalone_physics_cases() {
	using namespace egp::native_world_test::standalone_physics_cases;
	for (const auto workers : { 1u, 2u }) {
		for (const auto mode : { Mode::inert, Mode::attached, Mode::bad_root, Mode::empty, Mode::refused,
				 Mode::reject_bind, Mode::reject_commit, Mode::graph_failure,
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
				 Mode::throw_factory, Mode::throw_bind,
#endif
			 }) {
			if (!exercise(workers, mode)) {
				std::cerr << "native_world standalone physics failed case " << static_cast<int>(mode)
						  << " workers " << workers << '\n';
				return false;
			}
		}
	}
	return true;
}
