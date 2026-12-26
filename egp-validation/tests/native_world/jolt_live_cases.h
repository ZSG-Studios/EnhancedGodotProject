#pragma once

#include "jolt_restored_cases.h"

#include "core/egp_world/world_runtime.h"

#include <memory>
#include <utility>
#include <vector>

namespace egp::native_world_test::jolt_live_cases {

template <class Fixture>
bool exercise() {
	Fixture fixture;
	auto &owner = fixture.physics;
	owner.SetGravity(JPH::Vec3::sZero());
	jolt_lifetime_cases::Steps steps(owner);
	jolt_restored_cases::Shutdown<Fixture> shutdown{ fixture };

	const Snapshot initial{ { 10, 0, { 2, 0, 0 } }, { 11, 10, { 0, 3, 0 } } };
	auto first = initial;
	first.front().local.x += 1.0 / 64;
	auto second = initial;
	second.front().local.x += 2.0 / 64;

	// One producer per joined batch. Track the graph closure and whichever
	// worker actually executes each call, without keeping either alive.
	std::vector<Snapshot> inputs;
	std::weak_ptr<int> graph;
	std::vector<std::weak_ptr<int>> workers;
	WorldRuntime runtime;
	RuntimeConfig config;
	config.workers = 2;
	config.duration = 10;
	config.max_ticks_per_batch = 2;
	config.scene = initial;
	config.systems = {
		{ { Phase::Simulate, 1, [&, token = std::make_shared<int>(0)](const Snapshot &view) {
			thread_local auto worker = std::make_shared<int>(0);
			graph = token;
			workers.emplace_back(worker);
			inputs.push_back(view);
			return Commands{};
		} }, {}, {}, {} },
	};
	if (!runtime.start(std::move(config)) || !runtime.world() || runtime.world()->snapshot() != initial) {
		return false;
	}

	const Handle root = runtime.world()->find(10);
	const Handle child = runtime.world()->find(11);
	shutdown.id = jolt_restored_cases::add_root(owner);
	if (shutdown.id.IsInvalid()) {
		return false;
	}
	auto participant = std::make_unique<JoltParticipant>(owner, fixture.scratch, fixture.jobs, 640,
			std::vector<JoltRoot>{ { restored_transfer_cases::west, 10 } },
			std::vector<JoltBinding>{ { root, shutdown.id } });
	const auto *active = participant.get();
	if (!runtime.attach_physics(std::move(participant)) || !steps.matches(0) || active->last_frame() ||
			!runtime.advance(20) || !runtime.running() || !steps.matches(2) ||
			inputs != std::vector<Snapshot>{ initial, first } || graph.expired() ||
			workers.size() != 2 || workers[0].expired() || workers[1].expired()) {
		return false;
	}

	// Tick two's input proves tick one was published inside the same advance.
	// Check tick two independently against the solver, frame and hierarchy.
	{
		const auto *world = runtime.world();
		const auto *clock = runtime.clock();
		const auto *frame = active->last_frame();
		const auto body = jolt_step_cases::sample(owner.system(), shutdown.id);
		if (!world || !clock || clock->completed() != 2 || clock->begun() != 2 ||
				clock->outstanding() || clock->remainder() || owner.GetNumBodies() != 1 ||
				!body || body->position != second.front().local || body->velocity != Vec3{ 1, 0, 0 } ||
				!frame || frame->epoch != world->epoch() || frame->tick != 2 || frame->poses.size() != 1 ||
				frame->poses.front().id != 10 || frame->poses.front().position != body->position ||
				world->find(10) != root || world->find(11) != child || world->snapshot() != second ||
				world->world_position(child) != Vec3{ second.front().local.x, 3, 0 }) {
			return false;
		}
	}
	if (!runtime.advance(0) || !steps.matches(2) || inputs.size() != 2 ||
			!runtime.world() || runtime.world()->snapshot() != second) {
		return false;
	}
	runtime.stop();
	runtime.stop();
	return !runtime.running() && !runtime.world() && !runtime.clock() && !runtime.components() &&
			!runtime.registry() && !runtime.tag_state() && graph.expired() &&
			workers[0].expired() && workers[1].expired() && !runtime.advance(10) &&
			inputs.size() == 2 && steps.matches(2) && !owner.GetNumBodies() &&
			!jolt_restored_cases::exists(owner, shutdown.id);
}

} // namespace egp::native_world_test::jolt_live_cases

template <class Fixture>
bool run_jolt_live_cases() {
	return egp::native_world_test::jolt_step_cases::check(
			egp::native_world_test::jolt_live_cases::exercise<Fixture>(), "live Jolt two-tick batch and shutdown");
}
