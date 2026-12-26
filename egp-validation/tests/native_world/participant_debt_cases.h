#pragma once

#include "core/egp_world/physics_participant.h"
#include "core/egp_world/runtime_restore.h"

#include <iostream>
#include <memory>
#include <optional>
#include <thread>
#include <vector>

namespace egp::native_world_test::participant_debt_cases {

inline bool indebted(const FixedStep &clock, FixedStep::Count begun) {
	return clock.duration() == 10 && clock.scheduled() == 2 && clock.begun() == begun &&
			clock.completed() == 1 && clock.outstanding() == 1 && clock.remainder() == 7;
}

struct Trace {
	const std::thread::id coordinator = std::this_thread::get_id();
	std::weak_ptr<int> worker;
	unsigned binds = 0, jobs = 0, commits = 0, releases = 0;
	bool input_valid = false, saw_retirement = false, released_after_join = false;
};

class RejectRetirement final : public PhysicsParticipant {
	Trace &trace;
	const FixedStep *clock = nullptr;
	const World *scene = nullptr;
	Handle root, leaf;

public:
	explicit RejectRetirement(Trace &state) : trace(state) {}

	bool bind(const World &world, const FixedStep &timer) override {
		++trace.binds;
		clock = &timer;
		scene = &world;
		root = world.find(1);
		leaf = world.find(20);
		return std::this_thread::get_id() == trace.coordinator && timer.paused() && indebted(timer, 1) &&
				world.alive(root) && world.alive(leaf) && world.parent(leaf) == root &&
				world.retired_ids().empty();
	}

	bool commit(World &world, FixedStep::Count tick) override {
		++trace.commits;
		trace.saw_retirement = std::this_thread::get_id() == trace.coordinator &&
				&world == scene && tick == 2 && clock && !clock->paused() && indebted(*clock, 2) &&
				trace.jobs == 1 && trace.input_valid && !trace.worker.expired() &&
				world.size() == 1 && world.alive(root) && !world.alive(leaf) &&
				world.retired_ids() == std::vector<StableId>{ 20 };
		return false; // Reject after the graph committed the leaf removal.
	}

	~RejectRetirement() override {
		++trace.releases;
		trace.released_after_join = std::this_thread::get_id() == trace.coordinator &&
				trace.worker.expired() && clock && indebted(*clock, 2) && scene && scene->alive(root) && !scene->alive(leaf);
	}
};

inline bool exercise() {
	TypeRegistry registry;
	if (!registry.freeze()) {
		return false;
	}
	auto clock = std::make_unique<FixedStep>(10, 1);
	const FixedStep *identity = clock.get();
	std::optional<WorldCheckpoint> saved;
	Handle original;
	{
		CheckpointScene source(registry);
		Scheduler pool(1);
		if (!source.world().spawn_batch({ { 1, 0, {} } }) ||
				!clock->advance(27) || clock->begin_tick() != 1 ||
				!pool.run(source.world(), { { Phase::Prepare, 1, [](const Snapshot &) {
					return Commands{ Spawn{ { { 20, 1, { 0, 3, 0 } } } } };
				} } }) || !clock->complete_tick(1) || !indebted(*clock, 1)) {
			return false;
		}
		pool.stop();
		clock->pause();
		original = source.world().find(20);
		saved = source.capture(clock->completed());
		if (!source.world().alive(original) ||
				saved != WorldCheckpoint{ 1, { { 1, 0, {} }, { 20, 1, { 0, 3, 0 } } }, {} }) {
			return false;
		}
	}

	Trace trace;
	auto runtime = RestoredRuntime::create(registry, *saved, clock, 1, {
		{ Phase::Simulate, 1, [&](const TickInput &input) {
			// Only this thread owns the strong reference, through thread exit.
			thread_local auto lifetime = std::make_shared<int>(0);
			trace.worker = lifetime;
			++trace.jobs;
			trace.input_valid = std::this_thread::get_id() != trace.coordinator &&
					input.tick == 2 && input.delta == 10 && input.snapshot == saved->records;
			return Commands{ Destroy{ 20 } };
		}, {}, {}, {} },
	});
	if (!runtime || clock || &runtime->clock() != identity || !runtime->world() ||
			runtime->world()->alive(original) || !runtime->components() ||
			!runtime->attach_physics(std::make_unique<RejectRetirement>(trace)) ||
			!runtime->advance(0) || !runtime->clock().paused() || !indebted(runtime->clock(), 1) ||
			trace.binds != 1 || trace.jobs || trace.commits || trace.releases || runtime->capture() != saved) {
		return false;
	}
	runtime->resume();
	if (runtime->advance(0) || !trace.saw_retirement || !trace.released_after_join ||
			trace.releases != 1 || runtime->running() || runtime->world() || runtime->components() ||
			runtime->capture() || !indebted(runtime->clock(), 2)) {
		return false;
	}
	if (runtime->advance(0) || runtime->advance(10) || runtime->capture() || !indebted(runtime->clock(), 2)) {
		return false;
	}
	runtime.reset();
	return trace.binds == 1 && trace.jobs == 1 && trace.commits == 1 && trace.releases == 1;
}

} // namespace egp::native_world_test::participant_debt_cases

inline bool run_participant_debt_cases() {
	if (!egp::native_world_test::participant_debt_cases::exercise()) {
		std::cerr << "native_world participant debt: restored retirement rejection failed\n";
		return false;
	}
	return true;
}
