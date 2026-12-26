#pragma once

#include "core/egp_world/dedicated_bootstrap.h"

#include <algorithm>
#include <array>
#include <iostream>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace egp::native_world_test::dedicated_bootstrap_cases {

using namespace documents;

inline constexpr std::array<std::string_view, 9> provider_ids{
	"jolt", "navigation", "networking", "guest_broker", "validation",
	"storage", "cli", "administration", "update_supervisor",
};
inline const Key root{ Instance{ 1 }, {}, Object{ 1 } };

struct Callback {
	std::size_t provider;
	bool release;

	bool operator==(const Callback &) const = default;
};

using Trace = std::vector<Callback>;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world dedicated_bootstrap: " << description << '\n';
	}
	return condition;
}

inline Draft fixture_draft() {
	const Pin pin{ Doc{ 1 }, 1 };
	return Draft(Scene{ pin, root.scene, { { pin, { { root.object, {}, { 2, 0, 0 }, "root" } }, {} } } });
}

// The IDs match the bootstrap contract. All providers do only local trace writes.
inline std::vector<Lifecycle::Service> stubs(Trace &trace, std::optional<std::size_t> fail_start = {},
		std::optional<std::size_t> fail_stop = {}) {
	trace.reserve(2 * provider_ids.size());
	std::vector<Lifecycle::Service> result;
	for (std::size_t i = 0; i < provider_ids.size(); ++i) {
		std::vector<std::string> dependencies;
		if (i != 0) {
			dependencies.emplace_back(provider_ids[i - 1]);
		}
		result.push_back({ std::string(provider_ids[i]), std::move(dependencies),
			[&trace, i, fail_start] {
				trace.push_back({ i, false });
				return fail_start != i;
			},
			[&trace, i, fail_stop] {
				trace.push_back({ i, true });
				if (fail_stop == i) {
					throw std::runtime_error("intentional stub shutdown failure");
				}
			},
		});
	}
	std::reverse(result.begin(), result.end());
	return result;
}

inline Trace full_trace() {
	Trace result;
	for (std::size_t i = 0; i < provider_ids.size(); ++i) {
		result.push_back({ i, false });
	}
	for (std::size_t i = provider_ids.size(); i != 0; --i) {
		result.push_back({ i - 1, true });
	}
	return result;
}

inline bool check_failed_admission() {
	const auto draft = fixture_draft();
	Trace trace;
	auto missing = stubs(trace);
	missing.pop_back(); // Omit the dependency-chain root after reversing registration.
	unsigned controls = 0;
	unsigned ticks = 0;
	RuntimeConfig config;
	config.systems = {
		{ { Phase::Simulate, 1, [&](const Snapshot &) { ++ticks; return Commands{}; } }, {}, {}, {} },
	};
	const DedicatedControl control = [&] {
		++controls;
		return DedicatedStop{};
	};
	const auto result = run_dedicated(draft, root, config, std::move(missing), control);
	if (!check(result == DedicatedExit::MissingProvider && trace.empty() && controls == 0 && ticks == 0,
				"absent required stub rejects before provider acquisition, control or World dispatch")) {
		return false;
	}

	auto partial = stubs(trace, 2);
	const Trace expected{ { 0, false }, { 1, false }, { 2, false }, { 1, true }, { 0, true } };
	return check(run_dedicated(draft, root, std::move(config), std::move(partial), control) == DedicatedExit::StartupFailed &&
							trace == expected && controls == 0 && ticks == 0,
					"failed third acquisition unwinds only successful providers in reverse order before any control");
}

inline bool check_inner_tag_failure() {
	const auto draft = fixture_draft();
	const auto scene = draft.activation_snapshot();
	if (!check(scene && scene->size() == 1 && scene->front().id == 1 && draft.id(root) == StableId{ 1 },
				"tag rollback requires one valid authored root and no second owner")) {
		return false;
	}

	unsigned ticks = 0;
	unsigned controls = 0;
	RuntimeConfig config;
	config.systems = {
		{ { Phase::Simulate, 1, [&](const Snapshot &) { ++ticks; return Commands{}; } }, {}, {}, {} },
	};
	// Both seeds fit. The first succeeds before the second references a missing owner.
	constexpr TagId marked{ 41 };
	config.tags = RuntimeTags{ { { marked }, 2 }, { { marked, 1 }, { marked, 2 } } };
	const DedicatedControl control = [&] {
		++controls;
		return DedicatedStop{};
	};
	const auto expected = full_trace();
	Trace bootstrap;
	const auto result = run_dedicated(draft, root, config, stubs(bootstrap), control);
	if (!check(result == DedicatedExit::StartupFailed && bootstrap == expected && controls == 0 && ticks == 0,
				"invalid inner tag seed releases every provider in reverse before control or simulation")) {
		return false;
	}

	// The bootstrap owns its runtime. Repeat directly to inspect the closed session
	// between coordinator calls, without reentering it from a provider callback.
	Trace direct;
	{
		std::vector<std::string> required(provider_ids.begin(), provider_ids.end());
		DedicatedRuntime runtime(std::move(required), stubs(direct));
		if (!check(!runtime.start(draft, root, config) && direct == expected && !runtime.running() &&
							!runtime.world() && !runtime.outcome() && !runtime.clean_exit() && !runtime.advance(1),
					"inner failure closes the session and hides the World and clock before start returns")) {
			return false;
		}
		runtime.stop();
		runtime.stop();
		if (!check(!runtime.start(draft, root, std::move(config)) && direct == expected,
					"stopped providers cannot be reacquired after inner failure")) {
			return false;
		}
	}
	return check(direct == expected && ticks == 0 && controls == 0,
			"repeated stop and destruction cannot release twice or dispatch work");
}

inline bool check_session(std::optional<std::size_t> fail_stop) {
	const auto draft = fixture_draft();
	Trace trace;
	std::vector<Snapshot> inputs;
	std::vector<std::size_t> at_boundary;
	std::size_t next_step = 0;
	RuntimeConfig config;
	config.duration = 10;
	config.max_ticks_per_batch = 2;
	config.systems = {
		{ { Phase::Simulate, 1, [&](const Snapshot &input) {
				inputs.push_back(input);
				return Commands{ Spawn{ { { 10 + inputs.size(), 1, { 0, 1, 0 } } } } };
			} }, {}, {}, {} },
	};

	const std::array<DedicatedStep, 5> steps{
		FixedStep::Count{ 35 }, FixedStep::Count{ 0 }, FixedStep::Count{ 5 }, FixedStep::Count{ 0 }, DedicatedStop{},
	};
	const DedicatedControl control = [&]() -> DedicatedStep {
		at_boundary.push_back(inputs.size());
		if (next_step == steps.size()) {
			return DedicatedFailure{};
		}
		return steps[next_step++];
	};
	const auto result = run_dedicated(draft, root, std::move(config), stubs(trace, {}, fail_stop), control);

	Snapshot committed{ { 1, 0, { 2, 0, 0 } } };
	std::vector<Snapshot> expected_inputs;
	for (StableId id = 11; id <= 14; ++id) {
		expected_inputs.push_back(committed);
		committed.push_back({ id, 1, { 0, 1, 0 } });
	}
	return check(at_boundary == std::vector<std::size_t>{ 0, 2, 3, 4, 4 } && next_step == steps.size() &&
							inputs == expected_inputs,
					"bootstrap starts the authored World, drains debt, observes prior commits and stops without an extra tick") &&
			check(trace == full_trace(), "all local providers unwind exactly once even when a middle shutdown throws") &&
			check(result == (fail_stop ? DedicatedExit::ShutdownFailed : DedicatedExit::Clean),
					"only an orderly stop with successful releases returns Clean");
}

} // namespace egp::native_world_test::dedicated_bootstrap_cases

inline bool run_dedicated_bootstrap_cases() {
	using namespace egp::native_world_test::dedicated_bootstrap_cases;
	return check_failed_admission() && check_session({}) && check_session(4) && check_inner_tag_failure();
}
