#pragma once

#include "core/egp_world/lifecycle.h"
#include "core/egp_world/scheduler.h"

#include <algorithm>
#include <array>
#include <cstddef>
#include <iostream>
#include <optional>
#include <string_view>
#include <utility>
#include <vector>

namespace egp::native_world_test::lifecycle_cases {

using State = Lifecycle::State;
using Trace = std::vector<std::string_view>;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world lifecycle: " << description << '\n';
	}
	return condition;
}

struct Services {
	std::optional<World> world;
	std::optional<Scheduler> scheduler;
	std::optional<Snapshot> snapshot;
	Trace trace;
	bool joined_before_world_shutdown = false;

	std::array<Lifecycle::Service, 3> registrations(bool fail_snapshot = false) {
		return { {
			{ "world", {}, [this] {
					trace.push_back("+world");
					world.emplace();
					if (!world->alive(world->create(1))) {
						world.reset();
						return false;
					}
					return true;
				}, [this] {
					trace.push_back("-world");
					world.reset();
				} },
			{ "scheduler", { "world" }, [this] {
					trace.push_back("+scheduler");
					if (!world) {
						return false;
					}
					scheduler.emplace(1);
					const std::vector<Job> jobs{ { Phase::Prepare, 1, [](const Snapshot &) {
						return Commands{ Spawn{ { { 2, 1, {} } } } };
					} } };
					if (scheduler->started() != 1 || !scheduler->run(*world, jobs)) {
						scheduler.reset();
						return false;
					}
					return true;
				}, [this] {
					trace.push_back("-scheduler");
					scheduler->stop();
					joined_before_world_shutdown = world.has_value() && scheduler->joined() == 1;
					scheduler.reset();
				} },
			{ "baseline", { "world" }, [this, fail_snapshot] {
					trace.push_back("+baseline");
					if (!world || fail_snapshot) {
						return false;
					}
					snapshot = world->snapshot();
					return true;
				}, [this] {
					trace.push_back("-baseline");
					snapshot.reset();
				} },
		} };
	}

	bool released() const {
		return !world && !scheduler && !snapshot && joined_before_world_shutdown;
	}
};

inline bool check_success_order() {
	const Trace startup{ "+world", "+baseline", "+scheduler" };
	const Trace shutdown{ "+world", "+baseline", "+scheduler", "-scheduler", "-baseline", "-world" };
	const Snapshot initial_snapshot{ { 1, 0, {} } };
	const Snapshot scheduled_world{ { 1, 0, {} }, { 2, 1, {} } };
	std::array<std::size_t, 3> order{ 0, 1, 2 };

	do {
		Services services;
		auto registrations = services.registrations();
		{
			Lifecycle lifecycle({ std::move(registrations[order[0]]), std::move(registrations[order[1]]),
				std::move(registrations[order[2]]) });
			if (!check(lifecycle.state() == State::Ready && lifecycle.start() && lifecycle.state() == State::Running,
						"valid services start and reach Running") ||
					!check(services.trace == startup, "all registration permutations start in the same dependency and lexical order") ||
					!check(services.snapshot == initial_snapshot && services.world &&
									services.world->snapshot() == scheduled_world,
							"baseline service captures the World before the scheduler commits its child entity") ||
					!check(!lifecycle.start() && lifecycle.state() == State::Running && services.trace == startup,
							"a second start while Running leaves state and callbacks unchanged")) {
				return false;
			}
			lifecycle.stop();
			if (!check(lifecycle.state() == State::Stopped && services.trace == shutdown && services.released(),
						"stop reverses startup and joins the scheduler before releasing the World")) {
				return false;
			}
			lifecycle.stop();
			if (!check(!lifecycle.start() && lifecycle.state() == State::Stopped && services.trace == shutdown,
						"duplicate stop and start after stop leave the stopped graph unchanged")) {
				return false;
			}
		}
		if (!check(services.trace == shutdown && services.released(), "destruction after explicit stop invokes no callbacks")) {
			return false;
		}
	} while (std::next_permutation(order.begin(), order.end()));

	return true;
}

inline bool check_running_destruction() {
	// Keep callback state alive beyond the owner, including the worker join witness.
	Services services;
	const Trace startup{ "+world", "+baseline", "+scheduler" };
	const Trace shutdown{ "+world", "+baseline", "+scheduler", "-scheduler", "-baseline", "-world" };
	services.trace.reserve(shutdown.size());
	{
		auto registrations = services.registrations();
		Lifecycle lifecycle({ std::move(registrations[0]), std::move(registrations[1]), std::move(registrations[2]) });
		if (!check(lifecycle.start() && lifecycle.state() == State::Running && services.trace == startup &&
							services.world && services.snapshot && services.scheduler &&
							services.scheduler->started() == 1 && services.scheduler->joined() == 0,
					"all providers and one unjoined worker remain live until scope exit")) {
			return false;
		}
	}
	return check(services.trace == shutdown && services.released(),
			"destruction alone joins the worker and releases each service once in reverse order");
}

inline bool check_dependent_shutdown(bool fail) {
	struct ShutdownFailure {};
	Services services;
	const Snapshot rows{ { 1, 0, {} }, { 2, 1, {} } };
	const Trace startup{ "+world", "+scheduler", "+baseline" };
	const Trace shutdown{ "+world", "+scheduler", "+baseline", "-baseline", "-scheduler", "-world" };
	services.trace.reserve(shutdown.size());
	const State terminal = fail ? State::Failed : State::Stopped;
	unsigned calls = 0;
	bool before_join = false;
	bool threw = false;
	const auto live = [&] {
		return services.world && services.snapshot == rows && services.world->snapshot() == rows &&
				services.scheduler && services.scheduler->started() == 1 && services.scheduler->joined() == 0;
	};
	const auto released = [&] {
		return calls == 1 && before_join && threw == fail && services.trace == shutdown && services.released();
	};
	{
		auto registrations = services.registrations();
		registrations[2].dependencies.push_back("scheduler");
		auto &baseline = registrations[2].shutdown;
		baseline = [&, cleanup = std::move(baseline)] {
			++calls;
			before_join = live();
			cleanup();
			if (fail) {
				threw = true;
				throw ShutdownFailure{};
			}
		};
		Lifecycle lifecycle({ std::move(registrations[0]), std::move(registrations[1]), std::move(registrations[2]) });
		if (!check(lifecycle.start() && lifecycle.state() == State::Running && services.trace == startup && live(),
					"baseline observes the committed child before shutdown")) {
			return false;
		}
		lifecycle.stop();
		if (!check(lifecycle.state() == terminal && released(),
					"dependent shutdown reports its outcome and still joins before World release")) {
			return false;
		}
		lifecycle.stop();
		if (!check(!lifecycle.start() && lifecycle.state() == terminal && released(),
					"stop and retry preserve the dependent shutdown outcome")) {
			return false;
		}
	}
	return check(released(), "destruction preserves the completed unwind");
}

inline bool check_rollback() {
	Services services;
	auto registrations = services.registrations(true);
	// For this case baseline service runs after the scheduler, then fails before assigning its snapshot.
	registrations[2].dependencies.push_back("scheduler");
	const Trace expected{ "+world", "+scheduler", "+baseline", "-scheduler", "-world" };
	{
		Lifecycle lifecycle({ std::move(registrations[2]), std::move(registrations[1]), std::move(registrations[0]) });
		if (!check(!lifecycle.start() && lifecycle.state() == State::Failed &&
							services.trace == expected && services.released(),
					"failed snapshot service rolls back exactly the completed services in reverse order")) {
			return false;
		}
		lifecycle.stop();
		if (!check(!lifecycle.start() && lifecycle.state() == State::Failed && services.trace == expected,
					"stop and retry after failure leave callbacks untouched")) {
			return false;
		}
	}
	return check(services.trace == expected && services.released(), "destruction after rollback invokes no callbacks") &&
			check_dependent_shutdown(false) && check_dependent_shutdown(true);
}

inline bool check_invalid_graph() {
	Services services;
	auto registrations = services.registrations();
	registrations[2].dependencies.push_back("missing");
	Lifecycle lifecycle({ std::move(registrations[0]), std::move(registrations[1]), std::move(registrations[2]) });
	return check(!lifecycle.start() && lifecycle.state() == State::Failed && services.trace.empty() &&
						!services.world && !services.scheduler && !services.snapshot,
			"a missing dependency rejects the whole graph before callbacks run");
}

} // namespace egp::native_world_test::lifecycle_cases

inline bool run_lifecycle_cases() {
	namespace cases = egp::native_world_test::lifecycle_cases;
	return cases::check_success_order() && cases::check_rollback() && cases::check_invalid_graph() &&
			cases::check_running_destruction();
}
