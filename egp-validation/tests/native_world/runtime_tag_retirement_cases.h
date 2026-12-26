#pragma once

#include "core/egp_world/runtime_restore.h"
#include "core/egp_world/world_runtime.h"

#include <cstddef>
#include <iostream>
#include <utility>
#include <vector>

namespace egp::native_world_test::runtime_tag_retirement_cases {

inline constexpr TagId shared{ 41 };
inline constexpr TagId retiring_only{ 42 };
inline constexpr StableId survivor_id = 10;
inline constexpr StableId retiring_id = 20;
inline constexpr FixedStep::Count step = 10;
inline constexpr FixedStep::Count saved_tick = 7;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world runtime tag retirement: " << description << '\n';
	}
	return condition;
}

inline bool initially_tagged(const World &world, const SparseTags &tags, Handle retiring) {
	return world.alive(retiring) && tags.contains(retiring, shared) &&
			tags.contains(retiring, retiring_only) && tags.contains(world.find(survivor_id), shared) &&
			tags.revision() == 3 && tags.revision(shared) == 2 && tags.revision(retiring_only) == 1;
}

inline bool exactly_two_pairs_pruned(const World &world, const SparseTags &tags, Handle retiring) {
	return !world.alive(retiring) && world.retired_ids() == std::vector<StableId>{ retiring_id } &&
			tags.contains(world.find(survivor_id), shared) && !tags.contains(retiring, shared) &&
			!tags.contains(retiring, retiring_only) && tags.members(shared) == std::vector<StableId>{ survivor_id } &&
			tags.members(retiring_only).empty() && tags.revision() == 5 &&
			tags.revision(shared) == 3 && tags.revision(retiring_only) == 2;
}

inline bool check_running_dispatch(std::size_t workers) {
	RuntimeConfig config;
	config.workers = workers;
	config.duration = step;
	config.scene = { { survivor_id, 0, {} }, { retiring_id, 0, {} } };
	config.tags = RuntimeTags{ { { shared, retiring_only }, 3 },
		{ { shared, survivor_id }, { shared, retiring_id }, { retiring_only, retiring_id } } };
	config.systems = {
		{ { Phase::Prepare, 1, [](const Snapshot &view) {
			return view.size() == 2 ? Commands{ Destroy{ retiring_id } } : Commands{};
		} }, {}, {}, {} },
	};

	WorldRuntime runtime;
	if (!check(runtime.start(std::move(config)) && runtime.world() && runtime.tag_state(),
				"start a configured WorldRuntime")) {
		return false;
	}
	const Handle retiring = runtime.world()->find(retiring_id);
	if (!check(initially_tagged(*runtime.world(), runtime.tag_state()->store(), retiring),
				"WorldRuntime begins with three live pairs and their initial revisions") ||
			!check(runtime.advance(step) && runtime.world() && runtime.tag_state() &&
							runtime.clock() && runtime.clock()->completed() == 1 &&
							exactly_two_pairs_pruned(*runtime.world(), runtime.tag_state()->store(), retiring),
					"WorldRuntime retires the owner and counts each removed pair by tick one")) {
		return false;
	}
	return check(runtime.advance(step) && runtime.world() && runtime.tag_state() &&
						runtime.clock() && runtime.clock()->completed() == 2 &&
						exactly_two_pairs_pruned(*runtime.world(), runtime.tag_state()->store(), retiring),
			"WorldRuntime leaves membership and revisions unchanged on the next tick");
}

inline bool check_restored_dispatch(std::size_t workers) {
	TypeRegistry registry;
	if (!check(registry.freeze(), "freeze the restored retirement fixture registry")) {
		return false;
	}
	const WorldCheckpoint saved{
		saved_tick, { { survivor_id, 0, {} }, { retiring_id, 0, {} } }, {}, {},
		TagSnapshot{ { shared, { survivor_id, retiring_id } }, { retiring_only, { retiring_id } } },
	};
	const TagPolicy policy{ { shared, retiring_only }, 3 };
	const auto runtime = RestoredRuntime::from_checkpoint(registry, saved, step, 1, workers, {
		{ Phase::Prepare, 1, [](const TickInput &input) {
			return input.tick == saved_tick + 1 ? Commands{ Destroy{ retiring_id } } : Commands{};
		}, {}, {}, {} },
	}, policy);
	if (!check(runtime && runtime->world() && runtime->tags() && runtime->capture() == saved,
				"restore the configured checkpoint at tick seven")) {
		return false;
	}
	const Handle retiring = runtime->world()->find(retiring_id);
	if (!check(initially_tagged(*runtime->world(), *runtime->tags(), retiring),
				"the restored owner starts with both memberships at their initial revisions") ||
			!check(runtime->advance(step) && runtime->world() && runtime->tags() &&
							runtime->clock().completed() == saved_tick + 1 &&
							exactly_two_pairs_pruned(*runtime->world(), *runtime->tags(), retiring),
					"RestoredRuntime retires the owner and counts both removals by tick eight")) {
		return false;
	}

	WorldCheckpoint expected{
		saved_tick + 1, { saved.records.front() }, {}, { retiring_id },
		TagSnapshot{ { shared, { survivor_id } }, { retiring_only, {} } },
	};
	if (!check(runtime->capture() == expected, "recapture the retired ID and both declared tag columns")) {
		return false;
	}
	++expected.tick;
	return check(runtime->advance(step) && runtime->world() && runtime->tags() &&
						exactly_two_pairs_pruned(*runtime->world(), *runtime->tags(), retiring) &&
						runtime->capture() == expected,
			"the next restored tick preserves the remaining membership and all tag revisions");
}

} // namespace egp::native_world_test::runtime_tag_retirement_cases

inline bool run_runtime_tag_retirement_cases() {
	using namespace egp::native_world_test::runtime_tag_retirement_cases;
	const bool running_serial = check_running_dispatch(1);
	const bool running_parallel = check_running_dispatch(2);
	const bool restored_serial = check_restored_dispatch(1);
	const bool restored_parallel = check_restored_dispatch(2);
	return running_serial && running_parallel && restored_serial && restored_parallel;
}
