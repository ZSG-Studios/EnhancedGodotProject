#pragma once

#include "core/egp_world/system_graph.h"

#include <algorithm>
#include <array>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <iostream>
#include <vector>

namespace egp::native_world_test::system_cases {

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world system graph: " << description << '\n';
	}
	return condition;
}

inline bool check_rejections(const TypeRegistry &registry) {
	std::atomic<unsigned> calls{ 0 };
	const auto probe = [&calls](const Snapshot &) {
		++calls;
		return Commands{};
	};
	const SystemDeclaration prefix{ { Phase::Collect, 90, probe }, {}, {}, {} };
	const SystemDeclaration independent{ { Phase::Prepare, 30, probe }, {}, {}, {} };
	const SystemDeclaration reader{ { Phase::Prepare, 20, probe }, { parent_type_id }, {}, {} };
	const SystemDeclaration writer{ { Phase::Prepare, 10, probe }, {}, { parent_type_id }, {} };

	World world;
	const Handle seed = world.create(1);
	const Snapshot before = world.snapshot();
	const auto hash = world.state_hash();
	const auto events = world.events();
	Scheduler scheduler(2);
	const auto rejects = [&](const SystemGraph &graph, GraphStatus status, const char *description) {
		return check(graph.status() == status && graph.stages().empty() && !graph.run(world, scheduler) &&
							calls.load() == 0 && world.alive(seed) && world.snapshot() == before &&
							world.state_hash() == hash && world.events() == events,
				description);
	};

	const SystemGraph cycle(registry, {
		prefix,
		{ { Phase::Prepare, 1, probe }, {}, {}, { 2 } },
		{ { Phase::Prepare, 2, probe }, {}, {}, { 1 } },
	});
	// A single edge against the phase barrier is invalid even without a reciprocal edge.
	const SystemGraph backward(registry, {
		{ { Phase::Publish, 2, probe }, {}, {}, {} },
		{ { Phase::Prepare, 1, probe }, {}, {}, { 2 } },
		prefix,
	});
	const SystemGraph forward(registry, {
		{ { Phase::Publish, 2, probe }, {}, {}, { 1 } },
		{ { Phase::Prepare, 1, probe }, {}, {}, {} },
		prefix,
	});
	const auto &stages = forward.stages();
	const SystemGraph same_stage_conflict(registry, { reader, prefix, writer });
	const SystemGraph later_stage_conflict(registry, {
		reader, independent, prefix,
		{ { Phase::Prepare, 10, probe }, {}, { parent_type_id }, { 30 } },
	});
	const SystemGraph write_conflict(registry, {
		writer, prefix,
		{ { Phase::Prepare, 20, probe }, {}, { parent_type_id }, {} },
	});

	return rejects(cycle, GraphStatus::Cycle, "cycle rejects the graph before dispatch, including the valid earlier phase") &&
			rejects(backward, GraphStatus::InvalidDependency, "Prepare cannot depend on Publish") &&
			rejects(same_stage_conflict, GraphStatus::Conflict, "unordered writer and reader in one stage are rejected") &&
			rejects(later_stage_conflict, GraphStatus::Conflict, "an unrelated dependency does not order a reader and writer in different stages") &&
			rejects(write_conflict, GraphStatus::Conflict, "unordered writers of the same type are rejected") &&
			check(forward.status() == GraphStatus::Ready && stages.size() == 3 &&
							stages[0].size() == 1 && stages[0][0].producer == 90 &&
							stages[1].size() == 1 && stages[1][0].producer == 1 &&
							stages[2].size() == 1 && stages[2][0].producer == 2 &&
							forward.run(world, scheduler) && calls.load() == 3,
					"Publish after Prepare runs in phase order despite reversed registration");
}

inline bool check_ordered(const TypeRegistry &registry, World &world, std::size_t workers, bool reverse_registration) {
	const Snapshot root{ { 1, 0, { 1, 0, 0 } } };
	const Snapshot with_child{ root.front(), { 2, 1, { 0, 2, 0 } } };
	const Snapshot expected{ root.front(), with_child.back(), { 3, 2, { 0, 0, 3 } } };
	const std::vector<Event> expected_events{
		{ EventKind::Created, 1, 0 }, { EventKind::Created, 2, 1 }, { EventKind::Created, 3, 2 },
	};
	// Each producer writes its own counter. The coordinator reads them after the scheduler barrier.
	std::array<unsigned, 6> matching_views{};
	std::vector<SystemDeclaration> declarations{
		{ { Phase::Prepare, 10, [&](const Snapshot &view) {
				matching_views[0] += view == with_child;
				return Commands{ Spawn{ { expected.back() } } };
			} }, {}, { parent_type_id, local_position_type_id }, { 20 } },
		{ { Phase::Publish, 1, [&](const Snapshot &view) {
				matching_views[1] += view == expected;
				return Commands{};
			} }, { parent_type_id, local_position_type_id }, {}, { 10 } },
		{ { Phase::Prepare, 50, [&](const Snapshot &view) {
				matching_views[2] += view == root;
				return Commands{};
			} }, { parent_type_id }, {}, {} },
		{ { Phase::Collect, 60, [&](const Snapshot &view) {
				matching_views[3] += view.empty();
				return Commands{ Spawn{ root } };
			} }, {}, { parent_type_id, local_position_type_id }, {} },
		{ { Phase::Prepare, 20, [&](const Snapshot &view) {
				matching_views[4] += view == root;
				return Commands{ Spawn{ { with_child.back() } } };
			} }, {}, { parent_type_id, local_position_type_id }, { 30, 50 } },
		{ { Phase::Prepare, 30, [&](const Snapshot &view) {
				matching_views[5] += view == root;
				return Commands{};
			} }, { parent_type_id }, {}, {} },
	};
	if (reverse_registration) {
		std::reverse(declarations.begin(), declarations.end());
	}

	const SystemGraph graph(registry, declarations);
	std::vector<std::vector<std::uint64_t>> stages;
	for (const auto &stage : graph.stages()) {
		auto &producers = stages.emplace_back();
		for (const Job &job : stage) {
			producers.push_back(job.producer);
		}
	}
	const std::vector<std::vector<std::uint64_t>> expected_stages{ { 60 }, { 30, 50 }, { 20 }, { 10 }, { 1 } };
	if (!check(graph.status() == GraphStatus::Ready && stages == expected_stages,
				"phases, shared read stage and transitive writer dependencies produce the expected order")) {
		return false;
	}

	Scheduler scheduler(workers);
	return check(scheduler.started() == workers && graph.run(world, scheduler), "ordered graph runs with the requested worker count") &&
			check(matching_views == std::array<unsigned, 6>{ 1, 1, 1, 1, 1, 1 },
					"each producer sees the exact snapshot from its stage boundary") &&
			check(world.snapshot() == expected && world.events() == expected_events &&
							world.world_position(world.find(3)) == Vec3{ 1, 2, 3 },
					"ordered commits produce the expected entities, journal and composed position");
}

} // namespace egp::native_world_test::system_cases

inline bool run_system_cases() {
	namespace cases = egp::native_world_test::system_cases;
	egp::TypeRegistry registry;
	if (!cases::check(registry.freeze(), "freeze the built-in schema before graph construction")) {
		return false;
	}

	egp::World serial;
	egp::World parallel;
	return cases::check_rejections(registry) &&
			cases::check_ordered(registry, serial, 1, false) &&
			cases::check_ordered(registry, parallel, 2, true) &&
			cases::check(serial.snapshot() == parallel.snapshot() && serial.events() == parallel.events() &&
							serial.state_hash() == parallel.state_hash(),
					"one and two workers produce identical state and journal with reversed registration");
}
