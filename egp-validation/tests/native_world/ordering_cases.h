#pragma once

#include "core/egp_world/scheduler.h"

#include <array>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <iostream>
#include <mutex>
#include <thread>
#include <vector>

namespace egp::ordering_cases {

struct Checkpoint {
	Snapshot records;
	std::vector<Event> events;
	std::uint64_t hash;

	bool operator==(const Checkpoint &) const = default;
};

using Trace = std::vector<Checkpoint>;

inline bool exercise(std::size_t workers, std::size_t first, Trace &trace) {
	World world;
	Scheduler scheduler(workers);
	const auto caller = std::this_thread::get_id();
	const auto check = [&](bool ok, const char *what) {
		if (!ok) {
			std::cerr << "ordering workers=" << workers << " first=" << first + 1 << ": " << what << '\n';
		}
		return ok;
	};

	const Snapshot attached{ { 1, 0, { 2, 0, 0 } }, { 2, 1, { 0, 3, 0 } } };
	const Snapshot detached{ attached[0], { 2, 0, { 2, 3, 0 } } };
	const Snapshot reused{ detached[1], { 3, 0, {} } };
	const std::vector<Event> journal{
		{ EventKind::Created, 1, 0 },
		{ EventKind::Created, 2, 1 },
		{ EventKind::Reparented, 2, 0 },
		{ EventKind::Destroyed, 1, 0 },
		{ EventKind::Created, 3, 0 },
		{ EventKind::Restored, 0, 0 },
	};
	const auto checkpoint = [&](const Snapshot &expected, std::size_t count) {
		trace.push_back({ world.snapshot(), world.events(), world.state_hash() });
		return trace.back().records == expected &&
				trace.back().events == std::vector<Event>(journal.begin(), journal.begin() + count);
	};

	std::mutex mutex;
	std::condition_variable completed;
	std::array<std::thread::id, 2> producers{};
	std::array<std::thread::id, 2> witnesses{};
	std::vector<std::size_t> staged;
	std::vector<std::size_t> witnessed;
	bool empty_inputs = true;
	bool timed_out = false;
	bool saw_attached = false;

	const auto produce = [&](std::size_t index, const Snapshot &view) {
		std::unique_lock<std::mutex> lock(mutex);
		producers[index] = std::this_thread::get_id();
		empty_inputs = empty_inputs && view.empty();
		if (workers == 2 && index != first &&
				!completed.wait_for(lock, std::chrono::seconds(5), [&] { return !witnessed.empty(); })) {
			timed_out = true;
			return Commands{};
		}
		Commands result{ Spawn{ { attached[index] } } };
		staged.push_back(index);
		return result;
	};

	// With stride two, jobs 30 and 40 follow 10 and 20 on their respective
	// workers. Observe callback completion without reading private result slots.
	const auto witness = [&](std::size_t index) {
		std::lock_guard<std::mutex> lock(mutex);
		witnesses[index] = std::this_thread::get_id();
		witnessed.push_back(index);
		completed.notify_all();
		return Commands{};
	};

	const bool ran = scheduler.run(world, {
			{ Phase::Decide, 1, [&](const Snapshot &view) {
				saw_attached = view == attached;
				return Commands{};
			} },
			{ Phase::Prepare, 40, [&](const Snapshot &) { return witness(1); } },
			{ Phase::Prepare, 30, [&](const Snapshot &) { return witness(0); } },
			{ Phase::Prepare, 20, [&](const Snapshot &view) { return produce(1, view); } },
			{ Phase::Prepare, 10, [&](const Snapshot &view) { return produce(0, view); } },
	});
	const std::vector<std::size_t> expected_order{ first, 1 - first };
	const Handle parent = world.find(1);
	const Handle child = world.find(2);
	const Vec3 pose{ 2, 3, 0 };
	if (!check(!timed_out, "timed out waiting for first producer to return") ||
			!check(ran && empty_inputs && saw_attached, "Prepare inputs or Decide publication") ||
			!check(staged == expected_order && witnessed == expected_order, "unexpected staging or witness order") ||
			!check(producers == witnesses && producers[0] != caller && producers[1] != caller &&
							(producers[0] == producers[1]) == (workers == 1),
					"producer and witness worker identities") ||
			!check(checkpoint(attached, 2) && world.parent(child) == parent && world.world_position(child) == pose,
					"attached pose or creation journal")) {
		return false;
	}

	const auto submit = [&](Commands commands) {
		return scheduler.run(world, { { Phase::Prepare, 10, [&](const Snapshot &) { return commands; } } });
	};
	if (!check(!submit({ Reparent{ 1, 2, Preserve::Local } }) && checkpoint(attached, 2) &&
							trace[0] == trace[1] && world.alive(parent) && world.alive(child),
					"cycle changed attached state") ||
			!check(submit({ Reparent{ 2, 0, Preserve::World } }) && checkpoint(detached, 3) &&
							world.world_position(child) == pose,
					"detach failed to preserve pose") ||
			!check(submit({ Destroy{ 1 }, Spawn{ { reused[1] } } }) && checkpoint(reused, 5),
					"destroy and respawn order")) {
		return false;
	}
	const Handle replacement = world.find(3);
	if (!check(!world.alive(parent) && replacement.slot == parent.slot && replacement.generation > parent.generation,
				"replacement slot or generation") ||
			!check(submit({ Restore{ trace.back().records } }) && checkpoint(reused, 6) &&
							trace[3].hash == trace[4].hash && !world.alive(child) && !world.alive(replacement) &&
							world.world_position(world.find(2)) == pose && world.alive(world.find(3)),
					"restore changed logical state or retained handles")) {
		return false;
	}
	scheduler.stop();
	return check(scheduler.started() == workers && scheduler.joined() == workers, "unbalanced worker lifetime");
}

} // namespace egp::ordering_cases

inline bool run_ordering_cases() {
	using namespace egp::ordering_cases;
	Trace serial, parent_first, child_first;
	if (!exercise(1, 0, serial) || !exercise(2, 0, parent_first) || !exercise(2, 1, child_first)) {
		return false;
	}
	if (serial != parent_first || serial != child_first) {
		std::cerr << "ordering: snapshot, journal or hash differs across producer orders\n";
		return false;
	}
	std::cout << "ordering: attached rejected detached reused restored hashes";
	for (const auto &point : serial) {
		std::cout << ' ' << point.hash;
	}
	std::cout << '\n';
	return true;
}
