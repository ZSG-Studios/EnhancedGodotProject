#pragma once

#include "core/egp_world/scheduler.h"

#include <array>
#include <chrono>
#include <condition_variable>
#include <cstddef>
#include <cstdint>
#include <iostream>
#include <mutex>
#include <thread>
#include <utility>
#include <vector>

namespace egp::oracle_test_detail {

inline bool expect(bool condition, const char *message) {
	if (!condition) {
		std::cerr << "native_world oracle: " << message << '\n';
	}
	return condition;
}

inline bool submit(Scheduler &scheduler, World &world, const Commands &commands) {
	return scheduler.run(world, { { Phase::Prepare, 1, [&commands](const Snapshot &) { return commands; } } });
}

enum class RouteFailure { None, OrderMismatch, Other };

struct RouteObservation {
	std::size_t expected_first = 0;
	std::vector<std::size_t> observed;
	RouteFailure failure = RouteFailure::Other;
	std::size_t started = 0;
	std::size_t joined = 0;
};

inline bool probe_attached_snapshot(Scheduler &scheduler, World &world, const Snapshot &expected,
		std::size_t worker_count, bool reverse, RouteObservation *observation = nullptr) {
	std::mutex mutex;
	std::condition_variable completed;
	std::array<std::thread::id, 2> workers{}, witnesses{};
	std::array<bool, 2> matched_view{};
	std::array<StableId, 2> ids{};
	std::array<Vec3, 2> positions{};
	std::vector<std::size_t> completion_order;
	bool timed_out = false;

	const auto probe = [&](std::size_t index, const Snapshot &view) {
		std::unique_lock<std::mutex> lock(mutex);
		workers[index] = std::this_thread::get_id();
		matched_view[index] = view == expected;
		if (!matched_view[index]) {
			return Commands{};
		}
		const std::size_t first = reverse ? 1 : 0;
		if (index != first && !completed.wait_for(lock, std::chrono::seconds(5),
								   [&] { return !completion_order.empty(); })) {
			timed_out = true;
			return Commands{};
		}
		ids[index] = view[index].id;
		positions[index] = view[index].local;
		if (view[index].parent == view[0].id) {
			const auto &a = view[0].local;
			const auto &b = view[index].local;
			positions[index] = { a.x + b.x, a.y + b.y, a.z + b.z };
		}
		return Commands{};
	};

	// A worker can enter its next job only after its probe returned. Sort the
	// serial witness before probe 1, or stride the two pairs across workers.
	const std::uint64_t left_witness = worker_count == 1 ? 15 : 30;
	const auto witness = [&](std::size_t index) {
		std::lock_guard<std::mutex> lock(mutex);
		witnesses[index] = std::this_thread::get_id();
		completion_order.push_back(index);
		completed.notify_all();
		return Commands{};
	};
	const std::vector<Job> jobs{
		{ Phase::Decide, 10, [&](const Snapshot &view) { return probe(0, view); } },
		{ Phase::Decide, 20, [&](const Snapshot &view) { return probe(1, view); } },
		{ Phase::Decide, left_witness, [&](const Snapshot &) { return witness(0); } },
		{ Phase::Decide, 40, [&](const Snapshot &) { return witness(1); } },
	};
	const auto caller = std::this_thread::get_id();
	const auto journal = world.events();
	const auto hash = world.state_hash();
	const bool valid = expect(scheduler.run(world, jobs), "dispatch attached snapshot probes") &&
			expect(!timed_out, "timed out waiting for the first probe return witness") &&
			expect(matched_view[0] && matched_view[1], "both probes read the specified attached snapshot") &&
			expect(workers == witnesses && workers[0] != caller && workers[1] != caller &&
							(workers[0] != workers[1]) == (worker_count == 2),
					"each probe and witness must share the expected worker") &&
			expect(ids == std::array<StableId, 2>{ 1, 2 } &&
							positions[0] == Vec3{ 2, 0, 0 } && positions[1] == Vec3{ 2, 3, 0 },
					"attached probes must report A and B with their composed positions") &&
			expect(world.snapshot() == expected && world.events() == journal && world.state_hash() == hash,
					"attached probes preserve the snapshot, journal and hash");
	if (!valid) {
		return false;
	}

	// Only the comparison consumes the control expectation. The workers
	// always follow the requested schedule, including on a rejected trace.
	const std::size_t first = observation ? observation->expected_first : (reverse ? 1 : 0);
	const bool ordered = completion_order == std::vector<std::size_t>{ first, 1 - first };
	if (observation) {
		observation->observed = completion_order;
		if (!ordered) {
			observation->failure = RouteFailure::OrderMismatch;
		}
		return ordered;
	}
	return expect(ordered, "snapshot probes return in the requested order");
}

inline bool check_phase_order(Scheduler &scheduler, World &world, const Snapshot &expected) {
	std::mutex mutex;
	std::vector<std::pair<int, Phase>> observed;
	bool matched_views = true;
	// Submit in reverse order. Each Simulate callback is one scheduler probe.
	const std::array<Phase, 6> submitted{
		Phase::Publish, Phase::Finish, Phase::Simulate, Phase::Decide, Phase::Prepare, Phase::Collect,
	};

	for (int tick : { 1, 2 }) {
		std::vector<Job> jobs;
		for (Phase phase : submitted) {
			jobs.push_back({ phase, 1, [&, phase, tick](const Snapshot &view) {
				std::lock_guard<std::mutex> lock(mutex);
				matched_views = matched_views && view == expected;
				observed.emplace_back(tick, phase);
				return Commands{};
			} });
		}
		if (!expect(scheduler.run(world, jobs), "dispatch each of two logical ticks")) {
			return false;
		}
	}

	const std::vector<std::pair<int, Phase>> expected_trace{
		{ 1, Phase::Collect }, { 1, Phase::Prepare }, { 1, Phase::Decide },
		{ 1, Phase::Simulate }, { 1, Phase::Finish }, { 1, Phase::Publish },
		{ 2, Phase::Collect }, { 2, Phase::Prepare }, { 2, Phase::Decide },
		{ 2, Phase::Simulate }, { 2, Phase::Finish }, { 2, Phase::Publish },
	};
	return expect(matched_views && world.snapshot() == expected, "phase probes preserve the published entities") &&
			expect(observed == expected_trace, "each tick visits all six phases once in the specified order");
}

using CheckpointHashes = std::array<std::uint64_t, 7>;

inline bool run_trace(std::size_t worker_count, bool reverse, CheckpointHashes &hashes, RouteObservation *observation = nullptr) {
	if (observation) {
		observation->failure = RouteFailure::Other;
		observation->observed.clear();
	}
	World world;
	Scheduler scheduler(worker_count);
	const auto finish = [&](bool passed) {
		scheduler.stop();
		const bool joined = expect(scheduler.started() == worker_count && scheduler.joined() == worker_count,
				"shutdown joins every started worker");
		if (observation) {
			observation->started = scheduler.started();
			observation->joined = scheduler.joined();
			if (!joined) {
				observation->failure = RouteFailure::Other;
			} else if (passed) {
				observation->failure = RouteFailure::None;
			}
		}
		if (!joined || (!passed && (!observation || observation->failure != RouteFailure::OrderMismatch))) {
			std::cerr << "native_world oracle: workers=" << worker_count << " first=" << (reverse ? "right" : "left")
					  << " started=" << scheduler.started() << " joined=" << scheduler.joined() << '\n';
		}
		return passed && joined;
	};
	constexpr StableId a = 1;
	constexpr StableId b = 2;
	constexpr StableId c = 3;
	constexpr Vec3 a_pose{ 2, 0, 0 };
	constexpr Vec3 b_local{ 0, 3, 0 };
	constexpr Vec3 b_world{ 2, 3, 0 };
	constexpr Vec3 c_pose{ -1, 0, 4 };
	const Snapshot attached{ { a, 0, a_pose }, { b, a, b_local } };
	const Snapshot detached{ { a, 0, a_pose }, { b, 0, b_world } };
	const Snapshot saved_expected{ { b, 0, b_world }, { c, 0, c_pose } };

	if (!expect(scheduler.started() == worker_count, "start requested workers") ||
			!expect(submit(scheduler, world, { Spawn{ { { a, 0, a_pose } } } }), "create A")) {
		return finish(false);
	}
	const Handle a0 = world.find(a);
	if (!expect(world.snapshot() == Snapshot{ { a, 0, a_pose } } && world.world_position(a0) == a_pose,
				"A is the only root after its creation")) {
		return finish(false);
	}
	hashes[0] = world.state_hash();

	if (!expect(submit(scheduler, world, { Spawn{ { { b, a, b_local } } } }), "create B under A")) {
		return finish(false);
	}
	const Handle b0 = world.find(b);
	if (!expect(world.snapshot() == attached && world.parent(b0) == a0 && world.world_position(b0) == b_world,
				"B composes to the expected world translation") ||
			!(observation ? probe_attached_snapshot(scheduler, world, attached, worker_count, reverse, observation)
						  : probe_attached_snapshot(scheduler, world, attached, worker_count, reverse))) {
		return finish(false);
	}
	hashes[1] = world.state_hash();
	const auto attached_events = world.events();
	const auto original_epoch = world.epoch();
	if (!expect(!submit(scheduler, world, { Reparent{ a, b, Preserve::World } }) &&
						world.snapshot() == attached && world.events() == attached_events &&
						world.state_hash() == hashes[1] && world.epoch() == original_epoch &&
						world.find(a) == a0 && world.find(b) == b0 && world.parent(b0) == a0 &&
						world.world_position(b0) == b_world,
				"cycle rejection preserves the snapshot, journal, handles and pose")) {
		return finish(false);
	}
	hashes[2] = world.state_hash();

	if (!expect(submit(scheduler, world, { Reparent{ b, 0, Preserve::World } }) &&
						world.snapshot() == detached && world.find(b) == b0 && world.world_position(b0) == b_world,
				"detach B without changing its stable identity or world pose")) {
		return finish(false);
	}
	hashes[3] = world.state_hash();

	if (!expect(submit(scheduler, world, { Destroy{ a } }) &&
						world.snapshot() == Snapshot{ { b, 0, b_world } } && world.find(a) == Handle{},
				"destroy A and keep B")) {
		return finish(false);
	}
	hashes[4] = world.state_hash();

	if (!expect(submit(scheduler, world, { Spawn{ { { c, 0, c_pose } } } }), "create C")) {
		return finish(false);
	}
	const Handle c0 = world.find(c);
	if (!expect(world.id(c0) == c && world.world_position(c0) == c_pose &&
						c0.slot == a0.slot && c0.generation != a0.generation &&
						!world.alive(a0) && !world.world_position(a0),
				"C reuses A's slot with a new generation and the old handle cannot resolve")) {
		return finish(false);
	}
	const Snapshot saved = world.snapshot();
	if (!expect(saved == saved_expected, "saved snapshot contains detached B and replacement C")) {
		return finish(false);
	}
	hashes[5] = world.state_hash();

	if (!expect(submit(scheduler, world, { Restore{ saved } }), "restore saved in-memory state")) {
		return finish(false);
	}
	const Handle b1 = world.find(b);
	const Handle c1 = world.find(c);
	hashes[6] = world.state_hash();
	const std::vector<Event> expected_journal{
		{ EventKind::Created, a, 0 }, { EventKind::Created, b, a }, { EventKind::Reparented, b, 0 },
		{ EventKind::Destroyed, a, 0 }, { EventKind::Created, c, 0 }, { EventKind::Restored, 0, 0 },
	};
	if (!expect(world.epoch() != original_epoch && b1.epoch == world.epoch() && c1.epoch == world.epoch() &&
						!world.alive(a0) && !world.alive(b0) && !world.alive(c0) && world.find(a) == Handle{} &&
						world.id(b1) == b && world.id(c1) == c && world.snapshot() == saved_expected &&
						world.world_position(b1) == b_world && world.world_position(c1) == c_pose &&
						hashes[6] == hashes[5],
				"restore keeps the saved logical state and rejects every old handle") ||
			!expect(world.events() == expected_journal, "committed world events follow the specified order") ||
			!check_phase_order(scheduler, world, saved_expected)) {
		return finish(false);
	}

	return finish(true);
}

inline bool check_serial_order_control() {
	const std::vector<std::size_t> left_first{ 0, 1 };
	CheckpointHashes hashes{};
	RouteObservation accepted;
	if (!expect(run_trace(1, false, hashes, &accepted) && accepted.failure == RouteFailure::None &&
						accepted.observed == left_first && accepted.started == 1 && accepted.joined == 1,
				"serial control must observe left first and join its worker")) {
		return false;
	}

	RouteObservation rejected;
	rejected.expected_first = 1;
	return expect(!run_trace(1, false, hashes, &rejected) && rejected.failure == RouteFailure::OrderMismatch &&
					rejected.observed == left_first && rejected.started == 1 && rejected.joined == 1,
			"serial control must reject only the mismatched expectation and join its worker");
}

} // namespace egp::oracle_test_detail

inline bool run_oracle_cases() {
	using namespace egp::oracle_test_detail;
	CheckpointHashes single_worker{};
	CheckpointHashes two_workers{};
	CheckpointHashes reversed{};
	if (!run_trace(1, false, single_worker) || !run_trace(2, false, two_workers) || !run_trace(2, true, reversed)) {
		return false;
	}
	for (std::size_t i = 0; i < single_worker.size(); ++i) {
		if (single_worker[i] != two_workers[i] || single_worker[i] != reversed[i]) {
			std::cerr << "native_world oracle: checkpoint=" << i << " serial=" << single_worker[i]
					  << " left=" << two_workers[i] << " right=" << reversed[i] << '\n';
			return false;
		}
	}
	return check_serial_order_control();
}
