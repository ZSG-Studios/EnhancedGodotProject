#pragma once

#include "core/egp_world/world_runtime.h"

#include <iostream>
#include <utility>
#include <vector>

namespace egp::native_world_test::runtime_tag_start_cases {

inline constexpr TagId visible{ 41 };
inline constexpr TagId selected{ 42 };
inline constexpr TagId empty{ 43 };
inline constexpr TypeId payload_type = 50;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world runtime tags start: " << description << '\n';
	}
	return condition;
}

inline RuntimeConfig base_config() {
	RuntimeConfig config;
	config.scene = { { 20, 10, { 0, 3, 0 } }, { 10, 0, { 2, 0, 0 } } };
	config.types = { { payload_type, "test.tag_payload", 1, ValueKind::StableId } };
	config.components = { { 10, payload_type, StableId{ 77 } } };
	return config;
}

inline RuntimeConfig seeded_config() {
	auto config = base_config();
	config.tags = RuntimeTags{ { { empty, selected, visible }, 3 },
		{ { visible, 20 }, { selected, 10 }, { visible, 10 } } };
	return config;
}

inline bool closed(const WorldRuntime &runtime) {
	return !runtime.running() && !runtime.world() && !runtime.components() && !runtime.registry() &&
			!runtime.tag_state() && !runtime.clock();
}

inline bool check_seeds_and_teardown() {
	WorldRuntime runtime;
	if (!check(runtime.start(seeded_config()) && runtime.running() && runtime.world() && runtime.registry() &&
						runtime.components() && runtime.clock() && runtime.tag_state(),
				"publish the configured runtime after resolving all seed owners")) {
		return false;
	}
	const Handle low = runtime.world()->find(10);
	const Handle high = runtime.world()->find(20);
	const auto &members = runtime.tag_state()->store();
	const auto published = [&] {
		return runtime.world()->alive(low) && runtime.world()->alive(high) && runtime.world()->parent(high) == low &&
				runtime.registry()->frozen() && !runtime.registry()->find(static_cast<TypeId>(visible)) &&
				runtime.components()->find(low, payload_type) == ComponentValue{ StableId{ 77 } } &&
				runtime.clock()->completed() == 0 && members.capacity() == 3 && members.size() == 3 &&
				members.contains(low, visible) && members.contains(high, visible) && members.contains(low, selected) &&
				!members.contains(high, selected) && members.members(visible) == std::vector<StableId>{ 10, 20 } &&
				members.members(selected) == std::vector<StableId>{ 10 } && members.members(empty).empty() &&
				members.revision() == 3 && members.revision(empty) == 0;
	};
	if (!check(published(), "seed two tags on one stable ID and shared membership in ascending stable-ID order")) {
		return false;
	}

	{
		auto other_config = base_config();
		other_config.tags = RuntimeTags{ { { visible }, 1 }, { { visible, 20 } } };
		WorldRuntime scoped;
		if (!check(scoped.start(std::move(other_config)) && scoped.world() && scoped.tag_state() &&
							scoped.tag_state()->store().members(visible) == std::vector<StableId>{ 20 } &&
							!scoped.tag_state()->store().contains(high, visible) && published(),
					"a scoped runtime with the same stable IDs has separate handles and membership")) {
			return false;
		}
	}
	if (!check(published(), "scoped teardown leaves the other live runtime intact")) {
		return false;
	}
	runtime.stop();
	runtime.stop();
	return check(closed(runtime), "explicit and repeated stop leave all runtime providers inaccessible");
}

inline bool check_empty_policies() {
	WorldRuntime absent;
	WorldRuntime zero_columns;
	WorldRuntime declared;
	auto empty_config = base_config();
	empty_config.tags = RuntimeTags{};
	auto declared_config = base_config();
	declared_config.tags = RuntimeTags{ { { visible }, 1 }, {} };
	return check(absent.start(base_config()) && absent.running() && !absent.tag_state() &&
							zero_columns.start(std::move(empty_config)) && zero_columns.tag_state() &&
							zero_columns.tag_state()->store().valid() && zero_columns.tag_state()->store().capacity() == 0 &&
							zero_columns.tag_state()->store().size() == 0 &&
							declared.start(std::move(declared_config)) && declared.tag_state() &&
							declared.tag_state()->store().valid() && declared.tag_state()->store().capacity() == 1 &&
							declared.tag_state()->store().size() == 0 &&
							declared.tag_state()->store().members(visible).empty(),
					"absent policy exposes no provider while empty configurations are live with their declared capacity");
}

inline bool rejects_start(RuntimeConfig config, const char *description) {
	WorldRuntime runtime;
	if (!check(!runtime.start(std::move(config)) && closed(runtime) && !runtime.start(seeded_config()),
				description)) {
		return false;
	}
	runtime.stop();
	return check(closed(runtime), "failed startup and subsequent stop expose no providers");
}

inline bool check_rejected_starts() {
	auto missing = seeded_config();
	missing.tags->seeds.back().owner = 99;
	auto duplicate = seeded_config();
	duplicate.tags->seeds.back() = duplicate.tags->seeds.front();
	auto overflow = seeded_config();
	overflow.tags->policy.capacity = 2;
	auto undeclared = seeded_config();
	undeclared.tags->seeds.back().tag = TagId{ 99 };
	auto late_failure = seeded_config();
	late_failure.duration = 0;
	return rejects_start(std::move(missing), "reject a missing final owner after valid seeds") &&
			rejects_start(std::move(duplicate), "reject a repeated seed pair even with sufficient capacity") &&
			rejects_start(std::move(overflow), "reject otherwise valid seeds above pair capacity") &&
			rejects_start(std::move(undeclared), "reject a final seed outside the declared tag policy") &&
			rejects_start(std::move(late_failure), "reject an invalid clock after initializing valid tags");
}

} // namespace egp::native_world_test::runtime_tag_start_cases

inline bool run_runtime_tag_start_cases() {
	using namespace egp::native_world_test::runtime_tag_start_cases;
	const bool seeds = check_seeds_and_teardown();
	const bool empty_policies = check_empty_policies();
	const bool rejected = check_rejected_starts();
	return seeds && empty_policies && rejected;
}
