#pragma once

#include "core/egp_world/dedicated_runtime.h"

#include <iostream>
#include <string_view>
#include <utility>
#include <vector>

namespace egp::native_world_test::dedicated_runtime_cases {

enum class Callback { AcquireA, AcquireB, AcquireC, AcquireD, ReleaseA, ReleaseB, ReleaseC, ReleaseD };
using Trace = std::vector<Callback>;

inline bool check(bool condition, std::string_view description) {
	if (!condition) {
		std::cerr << "native_world dedicated_runtime: " << description << '\n';
	}
	return condition;
}

inline const documents::Key root{ documents::Instance{ 1 }, {}, documents::Object{ 1 } };

inline documents::Draft draft() {
	using namespace documents;
	const Pin pin{ Doc{ 1 }, 1 };
	return Draft(Scene{ pin, root.scene, { { pin, { { root.object, {}, { 2, 0, 0 }, "root" } }, {} } } });
}

inline bool closed(const DedicatedRuntime &runtime) {
	return !runtime.running() && !runtime.world() && !runtime.outcome();
}

inline bool check_missing_provider() {
	Trace trace;
	trace.reserve(2);
	const auto scene = draft();
	{
		DedicatedRuntime runtime({ "local-a", "local-b" }, {
			{ "local-a", {}, [&] { trace.push_back(Callback::AcquireA); return true; },
					[&] { trace.push_back(Callback::ReleaseA); } },
		});
		if (!check(!runtime.start(scene, root, {}) && closed(runtime) && !runtime.clean_exit() &&
							!runtime.advance(10) && trace.empty(),
					"missing required provider blocks all callbacks and runtime publication")) {
			return false;
		}
		runtime.stop();
		runtime.stop();
	}
	return check(trace.empty(), "repeated stop and destruction leave missing-provider trace empty");
}

inline bool check_startup_rollback() {
	Trace trace;
	trace.reserve(8);
	const auto scene = draft();
	const Trace expected{
		Callback::AcquireA, Callback::AcquireB, Callback::AcquireC, Callback::ReleaseB, Callback::ReleaseA
	};
	{
		DedicatedRuntime runtime({ "local-a", "local-b", "local-c", "local-d" }, {
			{ "local-d", { "local-c" }, [&] { trace.push_back(Callback::AcquireD); return true; },
					[&] { trace.push_back(Callback::ReleaseD); } },
			{ "local-c", { "local-b" }, [&] { trace.push_back(Callback::AcquireC); return false; },
					[&] { trace.push_back(Callback::ReleaseC); } },
			{ "local-b", { "local-a" }, [&] { trace.push_back(Callback::AcquireB); return true; },
					[&] { trace.push_back(Callback::ReleaseB); } },
			{ "local-a", {}, [&] { trace.push_back(Callback::AcquireA); return true; },
					[&] { trace.push_back(Callback::ReleaseA); } },
		});
		if (!check(!runtime.start(scene, root, {}) && closed(runtime) && !runtime.clean_exit() &&
							!runtime.advance(10) && trace == expected,
					"failed third initializer releases B then A and never acquires D or releases C")) {
			return false;
		}
		runtime.stop();
		runtime.stop();
		if (!check(!runtime.start(scene, root, {}) && trace == expected,
					"failed startup cannot be retried or unwind providers twice")) {
			return false;
		}
	}
	return check(trace == expected, "destruction leaves failed startup rollback complete");
}

inline bool check_stepped_session() {
	Trace trace;
	trace.reserve(4);
	unsigned ticks = 0;
	DedicatedRuntime *active = nullptr;
	bool releases_after_close = true;
	const auto scene = draft();
	const Trace acquired{ Callback::AcquireA, Callback::AcquireB };
	const Trace released{ Callback::AcquireA, Callback::AcquireB, Callback::ReleaseB, Callback::ReleaseA };
	const auto release = [&](Callback callback) {
		releases_after_close = releases_after_close && active && closed(*active);
		trace.push_back(callback);
	};
	{
		DedicatedRuntime runtime({ "local-b" }, {
			{ "local-b", { "local-a" }, [&] { trace.push_back(Callback::AcquireB); return true; },
					[&] { release(Callback::ReleaseB); } },
			{ "local-a", {}, [&] { trace.push_back(Callback::AcquireA); return true; },
					[&] { release(Callback::ReleaseA); } },
		});
		active = &runtime;
		RuntimeConfig config;
		config.duration = 10;
		config.max_ticks_per_batch = 2;
		config.systems = {
			{ { Phase::Simulate, 1, [&](const Snapshot &) {
					++ticks;
					return Commands{ Spawn{ { { 10 + ticks, 1, { 0, 1, 0 } } } } };
				} }, {}, {}, {} },
		};
		const auto counts = [&](FixedStep::Count scheduled, FixedStep::Count completed,
									FixedStep::Count outstanding, FixedStep::Count remainder) {
			const auto result = runtime.outcome();
			return result && result->scheduled == scheduled && result->completed == completed &&
					result->outstanding == outstanding && result->remainder == remainder && ticks == completed;
		};
		if (!check(runtime.start(scene, root, std::move(config)) && runtime.running() && runtime.world() &&
							!runtime.clean_exit() && trace == acquired && counts(0, 0, 0, 0),
					"publish the local session only after dependency-ordered acquisition") ||
				!check(runtime.advance(35) && counts(3, 2, 1, 5) &&
								runtime.advance(0) && counts(3, 3, 0, 5) &&
								runtime.advance(5) && counts(4, 4, 0, 0) && trace == acquired,
						"step bounded ticks, drain existing debt and carry elapsed remainder exactly once")) {
			return false;
		}
		const Snapshot expected{
			{ 1, 0, { 2, 0, 0 } }, { 11, 1, { 0, 1, 0 } }, { 12, 1, { 0, 1, 0 } },
			{ 13, 1, { 0, 1, 0 } }, { 14, 1, { 0, 1, 0 } },
		};
		const std::vector<Event> journal{
			{ EventKind::Created, 1, 0 }, { EventKind::Created, 11, 1 }, { EventKind::Created, 12, 1 },
			{ EventKind::Created, 13, 1 }, { EventKind::Created, 14, 1 },
		};
		const auto outcome = runtime.outcome();
		if (!check(runtime.world()->snapshot() == expected && runtime.world()->events() == journal &&
							outcome && outcome->state_hash == runtime.world()->state_hash(),
					"exactly one authored mutation commits per completed tick")) {
			return false;
		}
		runtime.request_stop();
		if (!check(!runtime.advance(10) && closed(runtime) && runtime.clean_exit() && ticks == 4 &&
							releases_after_close && trace == released,
					"a pending stop closes before dispatch and releases local providers after hiding the World")) {
			return false;
		}
		runtime.stop();
		runtime.stop();
		if (!check(!runtime.advance(10) && !runtime.start(scene, root, {}) && closed(runtime) &&
							runtime.clean_exit() && ticks == 4 && trace == released,
					"repeated stop does not dispatch, restart or release providers again")) {
			return false;
		}
	}
	return check(ticks == 4 && trace == released, "destruction preserves the completed shutdown trace");
}

} // namespace egp::native_world_test::dedicated_runtime_cases

inline bool run_dedicated_runtime_cases() {
	using namespace egp::native_world_test::dedicated_runtime_cases;
	return check_missing_provider() && check_startup_rollback() && check_stepped_session();
}
