#pragma once

#include "dedicated_bootstrap_cases.h"

#include <memory>

namespace egp::native_world_test::dedicated_tag_success_cases {

inline bool check_seed_pair() {
	using namespace dedicated_bootstrap_cases;

	const auto draft = fixture_draft();
	const auto scene = draft.activation_snapshot();
	if (!check(scene && scene->size() == 1 && scene->front().id == 1 && draft.id(root) == StableId{ 1 },
				"tag control requires only the authored root")) {
		return false;
	}

	// A live graph retains the producer. Both exit paths must release every
	// runtime copy, leaving only this counter and the reusable input config.
	const auto ticks = std::make_shared<unsigned>(0);
	RuntimeConfig config;
	config.systems = {
		{ { Phase::Simulate, 1, [ticks](const Snapshot &) { ++*ticks; return Commands{}; } }, {}, {}, {} },
	};
	const auto idle_refs = ticks.use_count();
	constexpr TagId marked{ 41 };
	config.tags = RuntimeTags{ { { marked }, 2 }, { { marked, 1 }, { marked, 2 } } };

	const auto expected = full_trace();
	const Trace acquired(expected.begin(), expected.begin() + provider_ids.size());
	Trace trace;
	unsigned controls = 0;
	bool ready_at_control = false;
	const DedicatedControl control = [&] {
		++controls;
		ready_at_control = trace == acquired && ticks.use_count() > idle_refs;
		return DedicatedStop{};
	};

	const auto rejected = run_dedicated(draft, root, config, stubs(trace), control);
	if (!check(rejected == DedicatedExit::StartupFailed && trace == expected && controls == 0 &&
						*ticks == 0 && ticks.use_count() == idle_refs,
				"the missing second owner prevents control and leaves no acquired provider or producer")) {
		return false;
	}

	// Only remove the missing owner. Replacing it with 1 would duplicate the first seed.
	config.tags->seeds.pop_back();
	trace.clear();
	const auto accepted = run_dedicated(draft, root, config, stubs(trace), control);
	if (!check(accepted == DedicatedExit::Clean && ready_at_control && controls == 1 && *ticks == 0 &&
						trace == expected && ticks.use_count() == idle_refs,
				"the valid prefix reaches control once and stops cleanly before any tick")) {
		return false;
	}

	// Inspect the same successful input between coordinator calls. Bootstrap
	// keeps its runtime private, so its control callback cannot borrow these views.
	trace.clear();
	{
		std::vector<std::string> required(provider_ids.begin(), provider_ids.end());
		DedicatedRuntime runtime(std::move(required), stubs(trace));
		if (!check(runtime.start(draft, root, config) && runtime.running() && !runtime.clean_exit() &&
							trace == acquired && runtime.world() && runtime.world()->snapshot() == *scene,
					"the valid seed admits the authored scene with all providers active")) {
			return false;
		}
		const auto outcome = runtime.outcome();
		if (!check(outcome && !outcome->scheduled && !outcome->completed && !outcome->outstanding &&
							!outcome->remainder && ticks.use_count() > idle_refs,
					"the live producer starts at an empty clock boundary")) {
			return false;
		}
		runtime.request_stop();
		runtime.stop();
		if (!check(runtime.clean_exit() && !runtime.running() && !runtime.world() && !runtime.outcome() &&
							trace == expected && ticks.use_count() == idle_refs,
					"stop releases the graph and all providers and hides the session")) {
			return false;
		}
		runtime.stop();
		if (!check(!runtime.advance(1) && !runtime.start(draft, root, config) && runtime.clean_exit(),
					"a second stop cannot restart or advance the closed session")) {
			return false;
		}
	}
	return check(trace == expected && *ticks == 0 && controls == 1 && ticks.use_count() == idle_refs,
			"destruction cannot release twice, retain producers or dispatch work");
}

} // namespace egp::native_world_test::dedicated_tag_success_cases

inline bool run_dedicated_tag_success_cases() {
	return egp::native_world_test::dedicated_tag_success_cases::check_seed_pair();
}
