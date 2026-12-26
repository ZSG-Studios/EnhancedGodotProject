#pragma once

#include "core/egp_world/lifecycle.h"
#include "core/egp_world/scheduler.h"
#include "oracle_cases.h"

#include <array>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <iostream>
#include <mutex>
#include <optional>
#include <thread>
#include <vector>

namespace egp::scheduler_parity_cases {

// Supplement the existing seven-checkpoint oracle only at its attached barrier.
inline bool exercise(std::size_t count, std::size_t first, std::uint64_t &hash) {
	const Snapshot attached{ { 1, 0, { 2, 0, 0 } }, { 2, 1, { 0, 3, 0 } } };
	std::optional<World> world;
	std::optional<Scheduler> pool;
	std::array<unsigned, 2> starts{}, stops{};
	bool joined = false;
	Lifecycle services({
			{ "world", {}, [&] {
				world.emplace();
				++starts[0];
				return true;
			}, [&] {
				++stops[0];
				world.reset();
			} },
			{ "scheduler", { "world" }, [&] {
				pool.emplace(count);
				if (pool->started() != count || pool->joined()) {
					pool.reset();
					return false;
				}
				++starts[1];
				return true;
			}, [&] {
				++stops[1];
				if (pool) {
					pool->stop();
					joined = world.has_value() && pool->joined() == count;
					pool.reset();
				}
			} },
	});
	const auto fail = [&](const char *stage) {
		std::cerr << "native_world: scheduler_parity workers=" << count
				  << " first=" << (first == 0 ? "left" : "right") << " stage=" << stage << '\n';
		return false;
	};
	if (!services.start()) {
		return fail("lifecycle-start");
	}
	if (!world->spawn_batch(attached)) {
		return fail("spawn-attached");
	}
	hash = world->state_hash();
	const auto journal = world->events();
	const auto caller = std::this_thread::get_id();
	std::array<std::thread::id, 2> threads{}, witnesses{};
	std::array<StableId, 2> ids{};
	std::array<Vec3, 2> positions{};
	std::mutex mutex;
	std::condition_variable returned;
	std::vector<std::size_t> order;
	bool wrong_view = false;
	bool timed_out = false;
	const auto probe = [&](std::size_t index, const Snapshot &view) {
		std::unique_lock lock(mutex);
		if (view != attached) {
			wrong_view = true;
			return Commands{};
		}
		if (index != first && !returned.wait_for(lock, std::chrono::seconds(5),
				[&] { return !order.empty(); })) {
			timed_out = true;
			return Commands{};
		}
		threads[index] = std::this_thread::get_id();
		ids[index] = view[index].id;
		positions[index] = view[index].local;
		if (view[index].parent == view[0].id) {
			const auto &a = view[0].local;
			const auto &b = view[index].local;
			positions[index] = { a.x + b.x, a.y + b.y, a.z + b.z };
		}
		return Commands{};
	};
	// The next callback on the same worker runs only after the preceding
	// callback returned. In serial the left witness must precede the waiting
	// right probe. With stride two it must instead follow both probe slots.
	const std::uint64_t left_witness = count == 1 ? 15 : 30;
	const auto witness = [&](std::size_t index) {
		std::lock_guard lock(mutex);
		witnesses[index] = std::this_thread::get_id();
		order.push_back(index);
		returned.notify_all();
		return Commands{};
	};
	const bool ran = pool->run(*world, {
			{ Phase::Decide, 10, [&](const Snapshot &s) { return probe(0, s); } },
			{ Phase::Decide, 20, [&](const Snapshot &s) { return probe(1, s); } },
			{ Phase::Decide, left_witness, [&](const Snapshot &) { return witness(0); } },
			{ Phase::Decide, 40, [&](const Snapshot &) { return witness(1); } },
	});
	const bool unchanged = world->snapshot() == attached && world->events() == journal && world->state_hash() == hash;
	services.stop();
	services.stop();
	if (!ran) {
		return fail("dispatch");
	}
	if (wrong_view || timed_out) {
		return fail(wrong_view ? "probe-view" : "witness-timeout");
	}
	if (order != std::vector<std::size_t>{ first, 1 - first }) {
		return fail("return-order");
	}
	if (threads != witnesses || threads[0] == caller || threads[1] == caller ||
			(threads[0] == threads[1]) != (count == 1)) {
		return fail("worker-identity");
	}
	if (ids != std::array<StableId, 2>{ 1, 2 } ||
			positions[0] != Vec3{ 2, 0, 0 } || positions[1] != Vec3{ 2, 3, 0 }) {
		return fail("probe-output");
	}
	if (!unchanged) {
		return fail("attached-state");
	}
	if (services.state() != Lifecycle::State::Stopped || !joined || pool || world ||
			starts != std::array<unsigned, 2>{ 1, 1 } || starts != stops) {
		return fail("shutdown");
	}
	return true;
}

} // namespace egp::scheduler_parity_cases

inline bool run_scheduler_parity_cases() {
	using egp::scheduler_parity_cases::exercise;
	std::uint64_t serial{}, left{}, right{};
	if (!exercise(1, 0, serial) || !exercise(2, 0, left) || !exercise(2, 1, right)) {
		std::cerr << "native_world: attached probe return order, outputs, hash or lifetime mismatch\n";
		return false;
	}

	egp::oracle_test_detail::CheckpointHashes reference{};
	if (!egp::oracle_test_detail::run_trace(1, false, reference)) {
		return false;
	}
	// The oracle samples attached A/B before rejecting the cycle or creating C.
	if (serial != reference[1] || left != reference[1] || right != reference[1]) {
		std::cerr << "native_world: attached probe hash differs from oracle checkpoint\n";
		return false;
	}
	std::cout << "scheduler parity: attached hashes " << serial << ' ' << left << ' ' << right << '\n';
	std::cout << "scheduler parity: reference hashes";
	for (const auto hash : reference) {
		std::cout << ' ' << hash;
	}
	std::cout << '\n';
	return true;
}
