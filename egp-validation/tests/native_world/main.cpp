#include "core/egp_world/scheduler.h"
#include "negative_cases.h"

#include <array>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <thread>
#include <vector>

#if !defined(__cpp_exceptions) && !defined(_CPPUNWIND)
#error "The native World fixture requires C++ exceptions in both the scheduler and fixture."
#endif

namespace {

using namespace egp;

const std::vector<Event> expected_trace{
	{ EventKind::Created, 1, 0 },
	{ EventKind::Created, 2, 1 },
	{ EventKind::Reparented, 2, 0 },
	{ EventKind::Destroyed, 1, 0 },
	{ EventKind::Created, 3, 0 },
	{ EventKind::Restored, 0, 0 },
};

bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world: " << description << '\n';
	}
	return condition;
}

struct Observation {
	Snapshot snapshot;
	std::uint64_t epoch;
	std::uint64_t hash;
	std::vector<Event> events;

	explicit Observation(const World &world) :
			snapshot(world.snapshot()), epoch(world.epoch()), hash(world.state_hash()), events(world.events()) {}

	bool unchanged(const World &world) const {
		return snapshot == world.snapshot() && epoch == world.epoch() &&
				hash == world.state_hash() && events == world.events();
	}
};

bool check_world_trace() {
	World world;
	const Handle parent = world.create(1, { 2, 0, 0 });
	const Handle child = world.create(2, { 0, 3, 0 }, parent);
	if (!check(world.alive(parent) && world.alive(child), "create parent and child") ||
			!check(world.parent(child) == parent && world.children(parent) == std::vector<Handle>{ child },
					"parent and child links agree") ||
			!check(world.world_position(parent) == Vec3{ 2, 0, 0 } &&
							world.local_position(child) == Vec3{ 0, 3, 0 } &&
							world.world_position(child) == Vec3{ 2, 3, 0 },
					"child translation composes with parent")) {
		return false;
	}

	const Observation before_cycle(world);
	if (!check(!world.reparent(parent, child, Preserve::Local), "refuse cyclic reparent") ||
			!check(before_cycle.unchanged(world) && world.alive(parent) && world.alive(child) &&
							world.find(1) == parent && world.find(2) == child &&
							world.parent(parent) == Handle{} && world.parent(child) == parent &&
							world.children(parent) == std::vector<Handle>{ child } && world.children(child).empty() &&
							world.world_position(parent) == Vec3{ 2, 0, 0 } && world.world_position(child) == Vec3{ 2, 3, 0 },
					"cycle refusal preserves stable lookups, hierarchy, poses and journal") ||
			!check(world.reparent(child, {}, Preserve::World), "detach child preserving world translation") ||
			!check(world.parent(child) == Handle{} && world.children(parent).empty() &&
							world.local_position(child) == Vec3{ 2, 3, 0 } &&
							world.world_position(child) == Vec3{ 2, 3, 0 },
					"detached child retains world translation") ||
			!check(world.destroy(parent), "destroy detached parent")) {
		return false;
	}

	const Handle replacement = world.create(3);
	if (!check(world.alive(replacement) && replacement.slot == parent.slot &&
							replacement.generation > parent.generation,
					"reuse destroyed slot with increased generation") ||
			!check(!world.alive(parent) && !world.world_position(parent) && world.id(parent) == 0 &&
							world.find(1) == Handle{} && world.find(3) == replacement && world.id(replacement) == 3,
					"reused slot rejects the old handle and old stable ID")) {
		return false;
	}
	const Observation before_rejected_create(world);
	if (!check(world.create(1) == Handle{} && world.create(4, {}, parent) == Handle{} &&
							before_rejected_create.unchanged(world),
					"creation rejects a retired ID and a stale parent atomically")) {
		return false;
	}

	const Snapshot saved{ { 2, 0, { 2, 3, 0 } }, { 3, 0, {} } };
	if (!check(world.snapshot() == saved, "snapshot contains the expected stable IDs and local transforms") ||
			!check(world.restore(Snapshot(saved.rbegin(), saved.rend())), "restore an unordered logical snapshot")) {
		return false;
	}
	const Handle restored_child = world.find(2);
	const Handle restored_replacement = world.find(3);
	const Observation restored(world);
	return check(world.epoch() != before_rejected_create.epoch && !world.alive(parent) &&
							!world.alive(child) && !world.alive(replacement),
					"restore invalidates all handles from the previous epoch") &&
			check(world.alive(restored_child) && world.alive(restored_replacement) &&
							world.find(1) == Handle{} && world.id(restored_child) == 2 && world.id(restored_replacement) == 3 &&
							world.world_position(restored_child) == Vec3{ 2, 3, 0 },
					"restore reacquires entities and pose by stable ID") &&
			check(world.snapshot() == saved && world.state_hash() == before_rejected_create.hash,
					"restore preserves logical state and hash") &&
			check(world.events() == expected_trace, "world journal matches the six-event trace") &&
			check(!world.destroy(child) && !world.reparent(restored_child, replacement, Preserve::Local) &&
							restored.unchanged(world) && world.alive(restored_child) && world.alive(restored_replacement),
					"mutation rejects handles from the previous epoch without side effects");
}

bool check_world_boundaries() {
	World world(2);
	const Handle first = world.create(1);
	if (!check(world.alive(first) && world.destroy(first), "free first generation")) {
		return false;
	}
	const Handle second = world.create(2);
	if (!check(world.alive(second) && second.slot == first.slot && second.generation > first.generation &&
							!world.alive(first) && world.destroy(second),
					"reuse the slot for its second and final generation")) {
		return false;
	}
	const Handle third = world.create(3);
	if (!check(world.alive(third) && third.slot != first.slot && !world.alive(second),
					"retire exhausted slot without reviving stale handles")) {
		return false;
	}

	World other;
	const Handle foreign = other.create(1);
	const Observation before_invalid(world);
	return check(other.alive(foreign) && world.create(4, {}, foreign) == Handle{},
					"reject a live handle issued by another world") &&
			check(!world.restore({ { 3, 4, {} } }) &&
							!world.restore({ { 3, 0, {} }, { 3, 0, {} } }) &&
							!world.restore({ { 3, 4, {} }, { 4, 3, {} } }),
					"reject snapshots with missing parents, duplicate IDs or cycles") &&
			check(before_invalid.unchanged(world) && world.alive(third),
					"failed writes preserve logical state, epoch, journal and live handles");
}

bool check_scheduled_trace(World &world, std::size_t workers) {
	Scheduler scheduler(workers);
	if (!check(scheduler.started() == workers && scheduler.joined() == 0,
				"scheduler starts the requested workers before dispatch")) {
		return false;
	}
	const auto coordinator = std::this_thread::get_id();
	std::array<std::thread::id, 2> observed_workers{};
	std::array<bool, 2> saw_empty_world{};
	bool saw_prepared_world = false;
	const Snapshot prepared{ { 1, 0, { 2, 0, 0 } }, { 2, 1, { 0, 3, 0 } } };

	// Each Prepare job writes its own observation slot. The phase barrier publishes both.
	const std::vector<Job> create_jobs{
		{ Phase::Decide, 1, [&](const Snapshot &snapshot) {
				saw_prepared_world = snapshot == prepared;
				return Commands{};
			} },
		{ Phase::Prepare, 2, [&](const Snapshot &snapshot) {
				observed_workers[1] = std::this_thread::get_id();
				saw_empty_world[1] = snapshot.empty();
				return Commands{ Spawn{ { prepared[1] } } };
			} },
		{ Phase::Prepare, 1, [&](const Snapshot &snapshot) {
				observed_workers[0] = std::this_thread::get_id();
				saw_empty_world[0] = snapshot.empty();
				return Commands{ Spawn{ { prepared[0] } } };
			} },
	};
	if (!check(scheduler.run(world, create_jobs), "scheduler commits parent before child despite submission order") ||
			!check(saw_empty_world[0] && saw_empty_world[1] && saw_prepared_world,
					"same-phase jobs share a pre-commit view and the next phase sees both commits") ||
			!check(observed_workers[0] != std::thread::id{} && observed_workers[1] != std::thread::id{} &&
							observed_workers[0] != coordinator && observed_workers[1] != coordinator &&
							((observed_workers[0] == observed_workers[1]) == (workers == 1)),
					"scheduled jobs ran on the requested number of actual worker threads")) {
		return false;
	}

	const Handle parent = world.find(1);
	const Handle child = world.find(2);
	const Observation before_cycle(world);
	bool attempted_cycle = false;
	if (!check(world.alive(parent) && world.alive(child) && world.world_position(child) == Vec3{ 2, 3, 0 },
					"scheduled creation yields the expected world transform") ||
			!check(!scheduler.run(world, { { Phase::Simulate, 1, [&](const Snapshot &) {
				attempted_cycle = true;
				return Commands{ Reparent{ 1, 2, Preserve::Local }, Spawn{ { { 4, 0, {} } } } };
			} } }), "scheduler rejects a cyclic reparent") ||
			!check(attempted_cycle && before_cycle.unchanged(world) && world.find(1) == parent &&
							world.find(2) == child && world.find(4) == Handle{} &&
							world.parent(parent) == Handle{} && world.parent(child) == parent &&
							world.children(parent) == std::vector<Handle>{ child } && world.children(child).empty() &&
							world.world_position(child) == Vec3{ 2, 3, 0 },
					"rejected scheduled cycle leaves state unchanged and skips the following spawn")) {
		return false;
	}

	if (!check(scheduler.run(world, { { Phase::Simulate, 1, [](const Snapshot &) {
				return Commands{ Reparent{ 2, 0, Preserve::World }, Destroy{ 1 }, Spawn{ { { 3, 0, {} } } } };
			} } }), "scheduler commits detach, destroy, and spawn in command order")) {
		return false;
	}
	const Handle replacement = world.find(3);
	const Observation saved(world);
	if (!check(world.alive(replacement) && !world.alive(parent) && replacement.slot == parent.slot &&
							replacement.generation > parent.generation,
					"scheduled spawn reuses slot with an invalidated old handle") ||
			!check(saved.snapshot == Snapshot{ { 2, 0, { 2, 3, 0 } }, { 3, 0, {} } } &&
							world.world_position(child) == Vec3{ 2, 3, 0 },
					"scheduled detach preserves world pose and stable IDs") ||
			!check(saved.hash != before_cycle.hash, "committed logical changes affect the World hash") ||
			!check(scheduler.run(world, { { Phase::Publish, 1, [](const Snapshot &snapshot) {
				return Commands{ Restore{ Snapshot(snapshot.rbegin(), snapshot.rend()) } };
			} } }), "scheduler restores an unordered copy of its snapshot") ||
			!check(world.epoch() != saved.epoch && !world.alive(child) && !world.alive(replacement) &&
							world.find(1) == Handle{} && world.id(world.find(2)) == 2 && world.id(world.find(3)) == 3,
					"scheduled restore replaces runtime handles while preserving stable IDs") ||
			!check(world.snapshot() == saved.snapshot && world.state_hash() == saved.hash &&
							world.events() == expected_trace,
					"scheduled restore preserves logical state and produces the six-event trace")) {
		return false;
	}

	scheduler.stop();
	if (!check(scheduler.started() == workers && scheduler.joined() == workers,
				"first stop joins every started worker")) {
		return false;
	}
	scheduler.stop();
	const Observation stopped(world);
	bool dispatched_after_stop = false;
	const std::vector<Job> after_stop{ { Phase::Collect, 1, [&](const Snapshot &) {
			dispatched_after_stop = true;
			return Commands{};
		} } };
	return check(scheduler.started() == workers && scheduler.joined() == workers,
					"second stop leaves worker counters unchanged") &&
			check(!scheduler.run(world, after_stop) && !dispatched_after_stop && stopped.unchanged(world),
					"stopped scheduler rejects new work before dispatch and preserves world state");
}

bool check_restore_boundary(World &world, std::size_t workers) {
	Scheduler scheduler(workers);
	const Handle original = world.create(7, { 1, 0, 0 });
	const Observation before(world);
	const Snapshot replacement{ { 7, 0, { 9, 0, 0 } } };
	const auto restore = [&](const Snapshot &) { return Commands{ Restore{ replacement } }; };
	const auto destroy = [](const Snapshot &) { return Commands{ Destroy{ 7 } }; };

	const auto rejects_mixed_phase = [&](std::vector<Job> jobs, const char *description) {
		bool later_phase_ran = false;
		jobs.push_back({ Phase::Decide, 1, [&](const Snapshot &) {
				later_phase_ran = true;
				return Commands{};
			} });
		return check(!scheduler.run(world, jobs), description) &&
				check(before.unchanged(world) && world.find(7) == original && world.alive(original) &&
								world.world_position(original) == Vec3{ 1, 0, 0 } && !later_phase_ran,
						"rejected restore phase preserves the original handle and state and blocks later phases");
	};
	if (!check(world.alive(original), "create the original stable ID for the restore boundary") ||
			!rejects_mixed_phase({ { Phase::Prepare, 2, destroy }, { Phase::Prepare, 1, restore } },
					"reject a same-phase destroy ordered after a restore of the same stable ID") ||
			!rejects_mixed_phase({ { Phase::Prepare, 1, destroy }, { Phase::Prepare, 2, restore } },
					"reject a same-phase destroy ordered before restore without committing it") ||
			!rejects_mixed_phase({ { Phase::Prepare, 1, [&](const Snapshot &) {
				return Commands{ Restore{ replacement }, Destroy{ 7 } };
			} } }, "reject restore and destroy issued in one command list") ||
			!rejects_mixed_phase({ { Phase::Prepare, 1, restore }, { Phase::Prepare, 2, restore } },
					"reject two same-phase restores")) {
		return false;
	}

	bool saw_restored_snapshot = false;
	const std::vector<Job> standalone{
		{ Phase::Prepare, 1, restore },
		{ Phase::Prepare, 2, [](const Snapshot &) { return Commands{}; } },
		{ Phase::Decide, 1, [&](const Snapshot &snapshot) {
				saw_restored_snapshot = snapshot == replacement;
				return Commands{};
			} },
	};
	if (!check(scheduler.run(world, standalone) && saw_restored_snapshot,
				"standalone restore permits empty sibling output and publishes the replacement to the next phase")) {
		return false;
	}
	auto events = before.events;
	events.push_back({ EventKind::Restored, 0, 0 });
	const Handle restored = world.find(7);
	return check(world.epoch() != before.epoch && !world.alive(original) && world.id(restored) == 7 &&
							world.world_position(restored) == Vec3{ 9, 0, 0 },
					"standalone restore replaces the epoch and resolves the stable ID to the new pose") &&
			check(world.snapshot() == replacement && world.state_hash() != before.hash && world.events() == events,
					"standalone restore commits only the replacement and one restore event");
}

bool check_restore_boundary_across_workers() {
	World serial;
	World parallel;
	return check_restore_boundary(serial, 1) && check_restore_boundary(parallel, 2) &&
			check(serial.state_hash() == parallel.state_hash() && serial.events() == parallel.events(),
					"restore boundary yields identical hashes and journals across worker counts");
}

bool check_failed_producer(std::size_t workers) {
	World world;
	Scheduler scheduler(workers);
	std::array<unsigned int, 3> calls{};
	bool later_phase_ran = false;
	const Snapshot committed{ { 10, 0, { 1, 0, 0 } } };
	const std::vector<Job> failing_jobs{
		{ Phase::Collect, 1, [&](const Snapshot &) {
				return Commands{ Spawn{ committed } };
			} },
		{ Phase::Prepare, 1, [&](const Snapshot &) -> Commands {
				++calls[0];
				throw std::runtime_error("intentional producer failure");
			} },
		{ Phase::Prepare, 2, [&](const Snapshot &) {
				++calls[1];
				return Commands{ Destroy{ 10 } };
			} },
		{ Phase::Prepare, 3, [&](const Snapshot &) {
				++calls[2];
				return Commands{ Spawn{ { { 11, 0, {} } } } };
			} },
		{ Phase::Decide, 1, [&](const Snapshot &) {
				later_phase_ran = true;
				return Commands{};
			} },
	};
	if (!check(!scheduler.run(world, failing_jobs), "throwing producer causes the run to fail") ||
			!check(calls == std::array<unsigned int, 3>{ 1, 1, 1 } && !later_phase_ran,
					"every producer in the failed phase runs once and later phases do not dispatch") ||
			!check(world.snapshot() == committed && world.events() == std::vector<Event>{ { EventKind::Created, 10, 0 } },
					"producer failure discards its phase and preserves prior commits")) {
		return false;
	}

	bool saw_committed_state = false;
	const std::vector<Job> recovery_jobs{ { Phase::Prepare, 1, [&](const Snapshot &snapshot) {
			saw_committed_state = snapshot == committed;
			return Commands{ Spawn{ { { 11, 0, {} } } } };
		} } };
	return check(scheduler.run(world, recovery_jobs) && saw_committed_state &&
							world.snapshot() == Snapshot{ { 10, 0, { 1, 0, 0 } }, { 11, 0, {} } },
					"pool can commit new work from the preserved state after a producer failure");
}

bool check_scheduler() {
	World serial;
	World parallel;
	return check_scheduled_trace(serial, 1) && check_scheduled_trace(parallel, 2) &&
			check(serial.snapshot() == parallel.snapshot(), "worker counts yield identical snapshots") &&
			check(serial.state_hash() == parallel.state_hash(), "worker counts yield identical logical hashes") &&
			check(serial.events() == parallel.events(), "worker counts yield identical ordered journals");
}

} // namespace

int main() {
	if (!check_world_trace() || !check_world_boundaries() ||
			!egp::native_world_test::check_negative_cases(check) || !check_scheduler() ||
			!check_restore_boundary_across_workers() || !check_failed_producer(1) || !check_failed_producer(2)) {
		return 1;
	}
	std::cout << "native_world: world and scheduler checks passed\n";
	return 0;
}
