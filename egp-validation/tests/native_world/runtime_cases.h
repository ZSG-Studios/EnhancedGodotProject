#pragma once

#include "core/egp_world/world_runtime.h"

#include <array>
#include <cstdint>
#include <iostream>
#include <thread>
#include <utility>
#include <vector>

namespace egp::native_world_test::runtime_cases {

inline bool check(bool condition, std::size_t workers, const char *description) {
	if (!condition) {
		std::cerr << "native_world runtime (" << workers << " workers): " << description << '\n';
	}
	return condition;
}

inline bool closed(const WorldRuntime &runtime) {
	return !runtime.running() && !runtime.world() && !runtime.components() && !runtime.registry() && !runtime.clock();
}

inline constexpr TypeId fixture_type = 64;

inline RuntimeConfig fixture_config(std::size_t workers) {
	RuntimeConfig config;
	config.workers = workers;
	config.duration = 10;
	config.max_ticks_per_batch = 2;
	config.scene = { { 10, 0, { 1, 0, 0 } } };
	config.types = { { fixture_type, "fixture", 1, ValueKind::StableId } };
	config.components = { { 10, fixture_type, StableId{ 42 } } };
	return config;
}

template <typename Change>
inline bool rejects_start(std::size_t workers, Change change, const char *description) {
	WorldRuntime runtime;
	auto config = fixture_config(workers);
	change(config);
	return check(!runtime.start(std::move(config)) && closed(runtime) && !runtime.advance(10) &&
							!runtime.start(fixture_config(workers)),
					workers, description);
}

inline bool check_startup_failures(std::size_t workers) {
	return rejects_start(workers, [](RuntimeConfig &config) { config.types[0].version = 0; },
				   "invalid schema leaves the runtime closed") &&
			rejects_start(workers, [](RuntimeConfig &config) { config.scene[0].parent = 99; },
					"invalid scene leaves the runtime closed") &&
			rejects_start(workers, [](RuntimeConfig &config) { config.components[0].owner = 99; },
					"invalid component owner leaves the runtime closed") &&
			rejects_start(workers, [](RuntimeConfig &config) {
				config.systems = { { { Phase::Prepare, 1, [](const Snapshot &) { return Commands{}; } }, {}, {}, { 9 } } };
			}, "missing system dependency leaves the runtime closed") &&
			rejects_start(workers, [](RuntimeConfig &config) { config.duration = 0; },
					"invalid clock leaves the runtime closed") &&
			rejects_start(workers, [](RuntimeConfig &config) { config.workers = 65; },
					"invalid worker count leaves the runtime closed");
}

struct Trace {
	Snapshot snapshot;
	std::vector<Event> events;
	std::uint64_t hash = 0;

	bool operator==(const Trace &) const = default;
};

inline bool check_ticks(std::size_t workers, Trace &trace) {
	std::array<std::thread::id, 2> threads{};
	std::array<unsigned int, 2> calls{};
	const auto coordinator = std::this_thread::get_id();
	auto config = fixture_config(workers);
	const Snapshot initial = config.scene;
	config.systems = {
		{ { Phase::Prepare, 1, [&](const Snapshot &snapshot) {
				threads[0] = std::this_thread::get_id();
				++calls[0];
				const StableId id = 10 + snapshot.size();
				return Commands{ Spawn{ { { id, 10, { 0, 2, 0 } } } } };
			} }, {}, {}, {} },
		{ { Phase::Prepare, 2, [&](const Snapshot &) {
				threads[1] = std::this_thread::get_id();
				++calls[1];
				return Commands{};
			} }, {}, {}, {} },
	};

	WorldRuntime runtime;
	if (!check(closed(runtime) && !runtime.advance(10), workers, "unstarted runtime rejects elapsed time") ||
			!check(runtime.start(std::move(config)) && runtime.running() && runtime.world() &&
							runtime.components() && runtime.registry() && runtime.clock(),
					workers, "valid startup exposes all services") ||
			!check(runtime.registry()->frozen() && runtime.registry()->find(fixture_type) &&
							runtime.world()->snapshot() == initial && runtime.clock()->completed() == 0 &&
							runtime.components()->find(runtime.world()->find(10), fixture_type) == ComponentValue{ StableId{ 42 } },
					workers, "startup freezes schema and seeds the World and component store") ||
			!check(!runtime.start(fixture_config(workers)) && runtime.running(),
					workers, "duplicate start preserves the running instance") ||
			!check(runtime.advance(5) && runtime.clock()->remainder() == 5 && runtime.clock()->completed() == 0 &&
							calls == std::array<unsigned int, 2>{ 0, 0 } && runtime.world()->snapshot() == initial,
					workers, "subtick elapsed time accrues without dispatch") ||
			!check(runtime.advance(30) && runtime.clock()->scheduled() == 3 && runtime.clock()->completed() == 2 &&
							runtime.clock()->outstanding() == 1 && runtime.clock()->remainder() == 5 &&
							calls == std::array<unsigned int, 2>{ 2, 2 },
					workers, "bounded advance completes two ticks and retains one tick of debt") ||
			!check(runtime.advance(0) && runtime.clock()->completed() == 3 && runtime.clock()->outstanding() == 0 &&
							runtime.clock()->remainder() == 5 && calls == std::array<unsigned int, 2>{ 3, 3 },
					workers, "zero elapsed drains debt without changing remainder") ||
			!check(threads[0] != std::thread::id{} && threads[1] != std::thread::id{} &&
							threads[0] != coordinator && threads[1] != coordinator &&
							(threads[0] == threads[1]) == (workers == 1),
					workers, "same-stage systems execute on the requested number of real workers")) {
		return false;
	}
	trace = { runtime.world()->snapshot(), runtime.world()->events(), runtime.world()->state_hash() };
	const Snapshot expected{ { 10, 0, { 1, 0, 0 } }, { 11, 10, { 0, 2, 0 } }, { 12, 10, { 0, 2, 0 } }, { 13, 10, { 0, 2, 0 } } };
	const std::vector<Event> expected_events{
		{ EventKind::Created, 10, 0 }, { EventKind::Created, 11, 10 }, { EventKind::Created, 12, 10 }, { EventKind::Created, 13, 10 }
	};
	runtime.stop();
	runtime.stop();
	return check(trace.snapshot == expected && trace.events == expected_events,
				   workers, "one child per tick commits in stable event order") &&
			check(closed(runtime) && !runtime.advance(10) && !runtime.start(fixture_config(workers)) &&
							calls == std::array<unsigned int, 2>{ 3, 3 },
					workers, "repeated stop clears views and excludes dispatch and restart");
}

inline bool check_restore_and_failed_tick(std::size_t workers) {
	auto config = fixture_config(workers);
	unsigned int later_stage_calls = 0;
	bool saw_replacement = false;
	const Snapshot replacement{ { 10, 0, { 7, 0, 0 } } };
	config.systems = {
		{ { Phase::Prepare, 1, [&](const Snapshot &snapshot) {
				if (snapshot == replacement) {
					return Commands{ Destroy{ 999 } };
				}
				return Commands{ Restore{ replacement } };
			} }, {}, {}, {} },
		{ { Phase::Decide, 2, [&](const Snapshot &snapshot) {
				++later_stage_calls;
				saw_replacement = snapshot == replacement;
				return Commands{};
			} }, {}, {}, { 1 } },
	};

	WorldRuntime runtime;
	if (!check(runtime.start(std::move(config)) && runtime.running(), workers, "start restore and failure scenario")) {
		return false;
	}
	const Handle original = runtime.world()->find(10);
	if (!check(runtime.advance(10) && runtime.running() && later_stage_calls == 1 && saw_replacement && runtime.clock()->completed() == 1,
				workers, "restore commits and later stage sees the new snapshot")) {
		return false;
	}
	const Handle restored = runtime.world()->find(10);
	if (!check(runtime.world()->id(restored) == 10 && !runtime.world()->alive(original) &&
						runtime.world()->snapshot() == replacement && runtime.components()->snapshot(fixture_type).empty(),
				workers, "restore keeps the stable ID, invalidates its old handle and removes transient components")) {
		return false;
	}
	if (!check(!runtime.advance(10) && closed(runtime) && later_stage_calls == 1,
				workers, "rejected World command closes the runtime and blocks later stages")) {
		return false;
	}
	runtime.stop();
	return check(!runtime.advance(10) && closed(runtime), workers, "failed tick cannot resume after explicit stop");
}

inline bool check_same_phase_restore(std::size_t workers, bool restore_first, Trace &trace) {
	auto config = fixture_config(workers);
	const Snapshot initial = config.scene;
	const Snapshot replacement{ { 10, 0, { 7, 0, 0 } } };
	const Snapshot committed{ { 10, 0, { 7, 0, 0 } }, { 20, 10, { 0, 3, 0 } } };
	const Snapshot refused{ { 30, 0, { 9, 0, 0 } } };
	const std::uint64_t restore_producer = restore_first ? 10 : 20;
	const std::uint64_t peer_producer = restore_first ? 20 : 10;
	std::vector<Snapshot> restore_views;
	std::vector<Snapshot> peer_views;
	std::vector<Snapshot> dependent_views;
	std::vector<Snapshot> decide_views;
	std::thread::id restore_worker;
	std::thread::id peer_worker;
	const auto coordinator = std::this_thread::get_id();

	// Producer 1 sorts before both peers but must run in their successor stage.
	config.systems = {
		{ { Phase::Prepare, 1, [&](const Snapshot &snapshot) {
			dependent_views.push_back(snapshot);
			return Commands{ Spawn{ { { 20, 10, { 0, 3, 0 } } } } };
		} }, {}, {}, { restore_producer, peer_producer } },
		{ { Phase::Prepare, peer_producer, [&](const Snapshot &snapshot) {
			peer_views.push_back(snapshot);
			peer_worker = std::this_thread::get_id();
			return peer_views.size() == 1 ? Commands{} : Commands{ Destroy{ 20 } };
		} }, {}, {}, {} },
		{ { Phase::Prepare, restore_producer, [&](const Snapshot &snapshot) {
			restore_views.push_back(snapshot);
			restore_worker = std::this_thread::get_id();
			return Commands{ Restore{ restore_views.size() == 1 ? replacement : refused } };
		} }, {}, {}, {} },
		{ { Phase::Decide, 2, [&](const Snapshot &snapshot) {
			decide_views.push_back(snapshot);
			return Commands{};
		} }, {}, {}, { 1 } },
	};

	WorldRuntime runtime;
	if (!check(runtime.start(std::move(config)) && runtime.world(), workers,
				"start same-phase restore graph")) {
		return false;
	}
	const Handle original = runtime.world()->find(10);
	if (!check(runtime.advance(10) && runtime.running() && runtime.clock()->completed() == 1,
				workers, "restore with an empty peer commits one tick") ||
			!check(restore_views == std::vector<Snapshot>{ initial } && peer_views == restore_views &&
							dependent_views == std::vector<Snapshot>{ replacement } &&
							decide_views == std::vector<Snapshot>{ committed },
					workers, "same-phase dependent sees the restored snapshot and Decide sees its committed spawn") ||
			!check(restore_worker != std::thread::id{} && peer_worker != std::thread::id{} &&
							restore_worker != coordinator && peer_worker != coordinator &&
							(restore_worker == peer_worker) == (workers == 1),
					workers, "both same-stage producers run on the requested number of workers")) {
		return false;
	}

	{
		const auto &world = *runtime.world();
		const Handle restored = world.find(10);
		const Handle child = world.find(20);
		trace = { world.snapshot(), world.events(), world.state_hash() };
		const std::vector<Event> expected_events{
			{ EventKind::Created, 10, 0 }, { EventKind::Restored, 0, 0 }, { EventKind::Created, 20, 10 }
		};
		if (!check(trace.snapshot == committed && trace.events == expected_events &&
							world.alive(restored) && !world.alive(original) && restored.epoch != original.epoch &&
							world.parent(child) == restored && world.world_position(child) == Vec3{ 7, 3, 0 } &&
							runtime.components()->snapshot(fixture_type).empty(),
					workers, "restore replaces handles and transient components before the dependent spawn")) {
			return false;
		}
	}

	// Request two ticks. The first combines Restore with a nonempty peer and must close the scene.
	if (!check(!runtime.advance(20) && closed(runtime), workers,
				"mixed restore stage closes the runtime with a second tick still due")) {
		return false;
	}
	runtime.stop();
	return check(!runtime.advance(0) && !runtime.advance(10) && !runtime.start(fixture_config(workers)) &&
							closed(runtime) && restore_views == std::vector<Snapshot>{ initial, committed } &&
							peer_views == restore_views && dependent_views == std::vector<Snapshot>{ replacement } &&
							decide_views == std::vector<Snapshot>{ committed },
			workers, "failure runs both peers once, skips dependent stages and prevents tick replay or restart");
}

inline bool check_same_phase_restore_across_workers() {
	for (bool restore_first : { true, false }) {
		Trace serial;
		Trace parallel;
		if (!check_same_phase_restore(1, restore_first, serial) ||
				!check_same_phase_restore(2, restore_first, parallel) ||
				!check(serial == parallel, 2, "same-phase restore trace agrees across worker counts")) {
			return false;
		}
	}
	return true;
}

} // namespace egp::native_world_test::runtime_cases

inline bool run_runtime_cases() {
	using namespace egp::native_world_test::runtime_cases;
	Trace serial;
	Trace parallel;
	return check_startup_failures(1) && check_startup_failures(2) &&
			check_ticks(1, serial) && check_ticks(2, parallel) &&
			check(serial == parallel, 2, "one and two workers produce identical snapshots, journals and hashes") &&
			check_restore_and_failed_tick(1) && check_restore_and_failed_tick(2) &&
			check_same_phase_restore_across_workers();
}
