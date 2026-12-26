#pragma once

#include "core/egp_world/standalone.h"

#include <array>
#include <iostream>
#include <limits>
#include <optional>
#include <thread>
#include <utility>
#include <vector>

namespace egp::native_world_test::standalone_cases {

inline const documents::Key root_key{ documents::Instance{ 1 }, {}, documents::Object{ 1 } };
inline const documents::Key child_key{ documents::Instance{ 1 }, {}, documents::Object{ 2 } };

inline documents::Draft make_draft() {
	using namespace documents;
	const Pin entry{ Doc{ 1 }, 1 };
	return Draft(Scene{ entry, root_key.scene, { { entry,
			{ { root_key.object, std::nullopt, { 2, 0, 0 }, "Parent" },
					{ child_key.object, root_key.object, { 0, 3, 0 }, "Child" } }, {} } } });
}

inline bool check(bool condition, std::size_t workers, const char *description) {
	if (!condition) {
		std::cerr << "native_world standalone (" << workers << " workers): " << description << '\n';
	}
	return condition;
}

inline bool closed(const Standalone &simulation) {
	return !simulation.running() && !simulation.world() && !simulation.outcome();
}

inline bool tick_counts(const Standalone &simulation, FixedStep::Count scheduled, FixedStep::Count completed,
		FixedStep::Count outstanding, FixedStep::Count remainder) {
	const auto result = simulation.outcome();
	return result && result->scheduled == scheduled && result->completed == completed &&
			result->outstanding == outstanding && result->remainder == remainder;
}

struct Observation {
	Snapshot snapshot;
	std::vector<Event> events;
	std::uint64_t hash = 0;

	bool operator==(const Observation &) const = default;
};

inline Observation observe(const World &world) {
	return { world.snapshot(), world.events(), world.state_hash() };
}

inline bool check_session(std::size_t workers, Observation &final) {
	std::array<std::thread::id, 2> threads{};
	std::array<unsigned int, 2> calls{};
	const auto coordinator = std::this_thread::get_id();
	std::optional<Standalone> simulation(std::in_place);
	StableId root_id = 0;
	StableId child_id = 0;

	{
		const auto draft = make_draft();
		const auto root = draft.id(root_key);
		const auto child = draft.id(child_key);
		if (!check(root && child && *root != *child, workers, "draft resolves distinct root and child IDs")) {
			return false;
		}
		root_id = *root;
		child_id = *child;

		RuntimeConfig config;
		config.workers = workers;
		config.duration = 10;
		config.max_ticks_per_batch = 2;
		const documents::Key missing{ root_key.scene, {}, documents::Object{ 99 } };
		auto supplied_scene = config;
		supplied_scene.scene = { { 20, 0, {} } };
		if (!check(!simulation->start(draft, missing, config) && !simulation->start(draft, child_key, config) &&
							!simulation->start(draft, root_key, supplied_scene) && closed(*simulation),
					workers, "missing root, child root and caller-owned scene are rejected without a session")) {
			return false;
		}

		config.systems = {
			{ { Phase::Prepare, 1, [&](const Snapshot &snapshot) {
					++calls[0];
					threads[0] = std::this_thread::get_id();
					const StableId id = 100 + snapshot.size();
					return Commands{ Spawn{ { { id, root_id, { 0, 0, 1 } } } } };
				} }, {}, {}, {} },
			{ { Phase::Prepare, 2, [&](const Snapshot &) {
					++calls[1];
					threads[1] = std::this_thread::get_id();
					return Commands{};
				} }, {}, {}, {} },
		};
		if (!check(simulation->start(draft, root_key, std::move(config)),
					workers, "start the standalone composition from the authored draft")) {
			return false;
		}
	}

	if (!check(simulation->running() && simulation->world() && tick_counts(*simulation, 0, 0, 0, 0),
				workers, "running World and initial outcome survive destruction of the draft")) {
		return false;
	}
	const Handle root = simulation->world()->find(root_id);
	const Handle child = simulation->world()->find(child_id);
	if (!check(simulation->world()->id(root) == root_id && simulation->world()->id(child) == child_id &&
						simulation->world()->parent(child) == root &&
						simulation->world()->world_position(child) == Vec3{ 2, 3, 0 },
				workers, "stable IDs, parent and authored world pose survive composition") ||
			!check(simulation->advance(35) && tick_counts(*simulation, 3, 2, 1, 5) &&
							calls == std::array<unsigned int, 2>{ 2, 2 },
					workers, "first advance commits two ticks and retains debt and remainder")) {
		return false;
	}

	const auto draft = make_draft();
	const auto before_restart = observe(*simulation->world());
	if (!check(!simulation->start(draft, root_key, {}) && simulation->running() &&
						observe(*simulation->world()) == before_restart && simulation->world()->find(root_id) == root &&
						tick_counts(*simulation, 3, 2, 1, 5),
				workers, "repeated live start preserves the current World and tick debt") ||
			!check(simulation->advance(0) && tick_counts(*simulation, 3, 3, 0, 5) &&
							simulation->advance(5) && tick_counts(*simulation, 4, 4, 0, 0) &&
							calls == std::array<unsigned int, 2>{ 4, 4 },
					workers, "zero drains debt and the next five units produce exactly one more tick") ||
			!check(threads[0] != std::thread::id{} && threads[1] != std::thread::id{} &&
							threads[0] != coordinator && threads[1] != coordinator &&
							(threads[0] == threads[1]) == (workers == 1),
					workers, "two same-phase systems observe the requested number of native worker threads")) {
		return false;
	}

	final = observe(*simulation->world());
	const Snapshot expected{
		{ root_id, 0, { 2, 0, 0 } }, { child_id, root_id, { 0, 3, 0 } },
		{ 102, root_id, { 0, 0, 1 } }, { 103, root_id, { 0, 0, 1 } },
		{ 104, root_id, { 0, 0, 1 } }, { 105, root_id, { 0, 0, 1 } }
	};
	const std::vector<Event> expected_events{
		{ EventKind::Created, root_id, 0 }, { EventKind::Created, child_id, root_id },
		{ EventKind::Created, 102, root_id }, { EventKind::Created, 103, root_id },
		{ EventKind::Created, 104, root_id }, { EventKind::Created, 105, root_id }
	};
	const auto copied = simulation->outcome();
	simulation->stop();
	simulation->stop();
	if (!check(final.snapshot == expected && final.events == expected_events && copied &&
						copied->state_hash == final.hash && copied->completed == 4,
				workers, "standalone commits the exact mutation trace and its copied outcome survives stop") ||
			!check(closed(*simulation) && !simulation->advance(10) && !simulation->start(draft, root_key, {}) &&
							calls == std::array<unsigned int, 2>{ 4, 4 },
					workers, "stopped instance exposes no session and cannot dispatch or restart")) {
		return false;
	}

	simulation.reset();
	simulation.emplace();
	RuntimeConfig next;
	next.workers = workers;
	return check(closed(*simulation) && simulation->start(draft, root_key, std::move(next)) && simulation->world() &&
							tick_counts(*simulation, 0, 0, 0, 0) && simulation->world()->size() == 2 &&
							simulation->world()->find(102) == Handle{} && !simulation->world()->alive(root) &&
							!simulation->world()->alive(child) &&
							simulation->world()->id(simulation->world()->find(root_id)) == root_id &&
							calls == std::array<unsigned int, 2>{ 4, 4 },
					workers, "fresh instance after reset has new handles and no previous tick or entity state");
}

inline bool check_advance_failures(std::size_t workers) {
	const auto draft = make_draft();
	RuntimeConfig config;
	config.workers = workers;
	Standalone overflow;
	const auto limit = (std::numeric_limits<FixedStep::Count>::max)();
	if (!check(overflow.start(draft, root_key, config) && overflow.advance(limit) &&
						tick_counts(overflow, limit, 1, limit - 1, 0),
				workers, "establish maximum tick debt with one completed tick") ||
			!check(!overflow.advance(1) && overflow.running() && tick_counts(overflow, limit, 1, limit - 1, 0),
					workers, "overflow rejects elapsed time without shutting down or changing debt")) {
		return false;
	}
	overflow.stop();

	config.systems = {
		{ { Phase::Prepare, 1, [](const Snapshot &) { return Commands{ Destroy{ 999 } }; } }, {}, {}, {} },
	};
	Standalone rejected;
	return check(rejected.start(draft, root_key, std::move(config)) && !rejected.advance(1) &&
							closed(rejected) && !rejected.advance(0),
					workers, "rejected graph command shuts down with no remaining outcome or World");
}

} // namespace egp::native_world_test::standalone_cases

inline bool run_standalone_cases() {
	using namespace egp::native_world_test::standalone_cases;
	Observation serial;
	Observation parallel;
	return check_session(1, serial) && check_session(2, parallel) &&
			check(serial == parallel, 2, "serial and parallel outcomes have identical snapshots, journals and hashes") &&
			check_advance_failures(1) && check_advance_failures(2);
}
