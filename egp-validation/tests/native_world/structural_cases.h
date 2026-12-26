#pragma once

#include "core/egp_world/structural_batch.h"

#include <algorithm>
#include <iostream>
#include <limits>
#include <vector>

namespace egp::native_world_test::structural_cases {

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world structural: " << description << '\n';
	}
	return condition;
}

inline constexpr TemporaryId tip_label{ 1 };
inline constexpr TemporaryId sibling_label{ 3 };
inline constexpr TemporaryId parent_label{ 9 };

inline std::vector<SpawnRow> fixture_rows(Handle anchor) {
	return {
		{ tip_label, 10, { 0, 0, 4 }, parent_label },
		{ sibling_label, 30, { 1, 0, 0 }, parent_label },
		{ parent_label, 20, { 0, 3, 0 }, anchor },
	};
}

inline bool check_committed(World &world, Handle anchor, const std::vector<SpawnRow> &rows) {
	if (!check(world.alive(anchor) && world.find(10) == Handle{} && world.find(20) == Handle{} &&
						world.find(30) == Handle{} && world.children(anchor).empty(),
				"constructing input rows publishes no pending handle or link")) {
		return false;
	}
	const auto result = commit_structural_batch(world, rows);
	if (!check(result.status == BatchStatus::Committed && result.bindings.size() == 3,
				"commit a forward parent reference shared by two children")) {
		return false;
	}
	const auto &tip = result.bindings[0];
	const auto &sibling = result.bindings[1];
	const auto &parent = result.bindings[2];
	return check(tip.temporary == tip_label && tip.id == 10 && world.id(tip.handle) == 10 && world.find(10) == tip.handle &&
							sibling.temporary == sibling_label && sibling.id == 30 && world.id(sibling.handle) == 30 &&
							world.find(30) == sibling.handle && parent.temporary == parent_label && parent.id == 20 &&
							world.id(parent.handle) == 20 && world.find(20) == parent.handle,
					"successful bindings are live and sorted by label rather than stable ID") &&
			check(world.find(50) == anchor && world.parent(parent.handle) == anchor &&
							world.parent(tip.handle) == parent.handle && world.parent(sibling.handle) == parent.handle &&
							world.children(parent.handle) == std::vector<Handle>{ tip.handle, sibling.handle } &&
							world.world_position(tip.handle) == Vec3{ 2, 3, 4 } &&
							world.world_position(sibling.handle) == Vec3{ 3, 3, 0 },
					"temporary links bind the committed forest to the original live anchor");
}

inline bool check_order() {
	World forward;
	World reverse;
	const Handle forward_anchor = forward.create(50, { 2, 0, 0 });
	const Handle reverse_anchor = reverse.create(50, { 2, 0, 0 });
	const auto rows = fixture_rows(forward_anchor);
	auto reversed_rows = fixture_rows(reverse_anchor);
	std::reverse(reversed_rows.begin(), reversed_rows.end());
	const Snapshot expected{
		{ 10, 20, { 0, 0, 4 } },
		{ 20, 50, { 0, 3, 0 } },
		{ 30, 20, { 1, 0, 0 } },
		{ 50, 0, { 2, 0, 0 } },
	};
	const std::vector<Event> events{
		{ EventKind::Created, 50, 0 },
		{ EventKind::Created, 20, 50 },
		{ EventKind::Created, 10, 20 },
		{ EventKind::Created, 30, 20 },
	};
	return check_committed(forward, forward_anchor, rows) && check_committed(reverse, reverse_anchor, reversed_rows) &&
			check(forward.snapshot() == expected && reverse.snapshot() == expected &&
							forward.events() == events && reverse.events() == events &&
							forward.state_hash() == reverse.state_hash(),
					"reversal preserves the expected logical snapshot, ordered journal and hash");
}

inline bool check_rejections() {
	World world;
	const Handle anchor = world.create(50, { 2, 0, 0 });
	const Handle retired = world.create(60);
	World other;
	const Handle foreign = other.create(50);
	if (!check(world.alive(anchor) && world.alive(retired) && world.destroy(retired) && other.alive(foreign),
				"seed a live anchor, retired ID and live foreign parent")) {
		return false;
	}
	const Snapshot snapshot = world.snapshot();
	const auto events = world.events();
	const auto hash = world.state_hash();
	const auto epoch = world.epoch();
	const auto reservations = world.retired_ids();
	const auto unchanged = [&] {
		return world.snapshot() == snapshot && world.events() == events && world.state_hash() == hash &&
				world.epoch() == epoch && world.retired_ids() == reservations && world.find(50) == anchor &&
				world.alive(anchor) && world.children(anchor).empty() && world.world_position(anchor) == Vec3{ 2, 0, 0 } &&
				world.find(10) == Handle{} && world.find(20) == Handle{} && world.find(30) == Handle{} &&
				!world.alive(retired);
	};
	const auto rejects = [&](const std::vector<SpawnRow> &rows, BatchStatus status, const char *description) {
		const auto result = commit_structural_batch(world, rows);
		return check(result.status == status && result.bindings.empty() && unchanged(), description);
	};
	const SpawnRow valid{ tip_label, 10, { 0, 0, 4 }, anchor };
	const std::vector<SpawnRow> cycle{
		valid, { sibling_label, 20, {}, parent_label }, { parent_label, 30, {}, sibling_label }
	};
	const auto empty = commit_structural_batch(world, {});
	return check(empty.status == BatchStatus::Committed && empty.bindings.empty() && unchanged(),
				   "empty batch changes no World state") &&
			rejects({ valid, { tip_label, 20, {}, anchor }, { parent_label, 30, {}, tip_label } },
					BatchStatus::DuplicateTemporary, "duplicate label makes a reference ambiguous and publishes nothing") &&
			rejects({ valid, { sibling_label, 20, {}, TemporaryId{ 50 } } },
					BatchStatus::MissingTemporary, "a missing temporary reference cannot resolve to a same-numbered live ID") &&
			rejects({ valid, { sibling_label, 20, {}, TemporaryId{} } },
					BatchStatus::InvalidTemporary, "zero temporary reference rejects the entire batch") &&
			rejects({ valid, { TemporaryId{}, 20, {}, anchor } },
					BatchStatus::InvalidTemporary, "zero temporary definition rejects the entire batch") &&
			rejects({ valid, { sibling_label, 20, {}, foreign } },
					BatchStatus::InvalidParent, "a live foreign parent handle rejects the entire batch") &&
			rejects({ valid, { sibling_label, 20, {}, retired } },
					BatchStatus::InvalidParent, "a stale parent handle rejects the entire batch") &&
			rejects({ valid, { sibling_label, 20, {}, Handle{} } },
					BatchStatus::InvalidParent, "empty handle is not the root sentinel") &&
			rejects(cycle, BatchStatus::WorldRejected, "a disconnected cycle publishes neither the cycle nor the valid sibling") &&
			rejects(std::vector<SpawnRow>(cycle.rbegin(), cycle.rend()), BatchStatus::WorldRejected,
					"reordering the cyclic request leaves the result and World unchanged") &&
			rejects({ valid, { sibling_label, 50, {}, anchor } },
					BatchStatus::WorldRejected, "live stable-ID collision rejects the entire batch") &&
			rejects({ valid, { sibling_label, 60, {}, anchor } },
					BatchStatus::WorldRejected, "retired stable-ID collision rejects the entire batch") &&
			check_committed(world, anchor, fixture_rows(anchor));
}

inline bool check_component_batches() {
	constexpr TypeId velocity = 41;
	constexpr TypeId tag = 42;
	TypeRegistry registry;
	if (!check(registry.register_type({ velocity, "test.velocity", 1, ValueKind::Vec3 }) == RegistrationResult::Added &&
						registry.register_type({ tag, "test.tag", 1, ValueKind::StableId }) == RegistrationResult::Added &&
						registry.freeze(),
				"register and freeze the structural component schema")) {
		return false;
	}
	World world;
	World control;
	ComponentStore store(world, registry);
	ComponentStore control_store(control, registry);
	const Handle anchor = world.create(50, { 2, 0, 0 });
	const Handle control_anchor = control.create(50, { 2, 0, 0 });
	const Handle retired = world.create(60);
	const Handle control_retired = control.create(60);
	const Vec3 original{ 9, 8, 7 };
	if (!check(world.alive(anchor) && control.alive(control_anchor) &&
						world.destroy(retired) && control.destroy(control_retired) &&
						store.insert(anchor, velocity, original) && control_store.insert(control_anchor, velocity, original),
				"seed a live component and a reusable slot in both Worlds")) {
		return false;
	}

	const auto rows = fixture_rows(anchor);
	const SpawnSeed valid{ tip_label, velocity, Vec3{ 1, 2, 3 } };
	const std::vector<SpawnSeed> seeds{
		{ parent_label, velocity, Vec3{ (std::numeric_limits<double>::max)(), -1, 0 } },
		valid,
		{ sibling_label, tag, StableId{ 50 } },
	};
	const auto before = world.snapshot();
	const auto journal = world.events();
	const auto epoch = world.epoch();
	const auto hash = world.state_hash();
	const auto reservations = world.retired_ids();
	const auto components = store.snapshot(velocity);
	const auto unchanged = [&] {
		return world.snapshot() == before && world.events() == journal && world.epoch() == epoch &&
				world.state_hash() == hash && world.retired_ids() == reservations && world.find(50) == anchor &&
				world.children(anchor).empty() && world.find(10) == Handle{} && world.find(20) == Handle{} &&
				world.find(30) == Handle{} && store.snapshot(velocity) == components &&
				store.snapshot(tag).empty() && store.find(anchor, velocity) == ComponentValue{ original };
	};
	const auto rejects = [&](const std::vector<SpawnSeed> &candidate, const char *description) {
		const auto result = commit_structural_batch(world, store, rows, candidate);
		return check(result.status == BatchStatus::ComponentRejected && result.bindings.empty() && unchanged(), description);
	};

	const double infinity = std::numeric_limits<double>::infinity();
	const double nan = std::numeric_limits<double>::quiet_NaN();
	if (!rejects({ valid, { parent_label, velocity, StableId{ 10 } } },
				"wrong payload kind rejects both entity and component publication") ||
			!rejects({ valid, { parent_label, velocity, Vec3{ nan, 1, 2 } } }, "reject a NaN X coordinate") ||
			!rejects({ valid, { parent_label, velocity, Vec3{ 1, infinity, 2 } } }, "reject a positive infinite Y coordinate") ||
			!rejects({ valid, { parent_label, velocity, Vec3{ 1, 2, -infinity } } }, "reject a negative infinite Z coordinate") ||
			!rejects({ valid, { TemporaryId{ 50 }, velocity, original } },
					"a component owner cannot target the existing anchor by its numeric stable ID") ||
			!rejects({ valid, { {}, velocity, original } }, "reject a zero temporary component owner") ||
			!rejects({ valid, { tip_label, velocity, original } }, "reject duplicate component keys after a valid seed") ||
			!rejects({ valid, { parent_label, local_position_type_id, original } },
					"reject component writes to built-in World position storage")) {
		return false;
	}

	auto stale_parent_rows = rows;
	stale_parent_rows.back().parent = retired;
	const auto stale_parent = commit_structural_batch(world, store, stale_parent_rows, seeds);
	if (!check(stale_parent.status == BatchStatus::InvalidParent && stale_parent.bindings.empty() && unchanged(),
				"a stale hierarchy parent rejects a combined batch even when every seed is valid")) {
		return false;
	}

	const auto wrong_store = commit_structural_batch(world, control_store, rows, seeds);
	const auto cycle = commit_structural_batch(world, store, {
		{ tip_label, 10, {}, anchor },
		{ parent_label, 20, {}, sibling_label },
		{ sibling_label, 30, {}, parent_label },
	}, seeds);
	if (!check(wrong_store.status == BatchStatus::ComponentRejected && wrong_store.bindings.empty() &&
						control_store.snapshot(velocity) == std::vector<ComponentRow>{ { 50, control_anchor, original } } &&
						control_store.snapshot(tag).empty(),
				"reject a store paired to a different World without modifying it") ||
			!check(cycle.status == BatchStatus::WorldRejected && cycle.bindings.empty() && unchanged(),
					"World cycle rejection publishes none of the otherwise valid component seeds")) {
		return false;
	}

	const auto result = commit_structural_batch(world, store, rows, seeds);
	auto reversed = fixture_rows(control_anchor);
	std::reverse(reversed.begin(), reversed.end());
	const auto comparison = commit_structural_batch(control, control_store, reversed,
			std::vector<SpawnSeed>(seeds.rbegin(), seeds.rend()));
	if (!check(result.status == BatchStatus::Committed && comparison.status == BatchStatus::Committed &&
						result.bindings.size() == 3 && comparison.bindings.size() == result.bindings.size() &&
						world.epoch() == epoch && world.find(50) == anchor && world.retired_ids() == reservations &&
						world.snapshot() == control.snapshot() && world.events() == control.events() &&
						world.events().size() == journal.size() + 3 && world.state_hash() == control.state_hash(),
				"corrected retry and reversed clean control publish the same entity trace")) {
		return false;
	}
	for (std::size_t i = 0; i < result.bindings.size(); ++i) {
		const auto &binding = result.bindings[i];
		const auto &other = comparison.bindings[i];
		if (!check(binding.temporary == other.temporary && binding.id == other.id &&
							binding.handle == world.find(binding.id) && other.handle == control.find(other.id) &&
							world.alive(binding.handle) && control.alive(other.handle) &&
							binding.handle.slot == other.handle.slot && binding.handle.generation == other.handle.generation,
					"rejected requests consumed no slot or generation")) {
			return false;
		}
	}
	for (const SpawnSeed &seed : seeds) {
		const StableId id = seed.owner == tip_label ? 10 : seed.owner == parent_label ? 20 : 30;
		if (!check(store.find(world.find(id), seed.type) == seed.value &&
							control_store.find(control.find(id), seed.type) == seed.value,
					"seed is bound only to the live owner named by its temporary label")) {
			return false;
		}
	}
	return check(store.snapshot(velocity).size() == 3 && store.snapshot(tag).size() == 1 &&
							store.find(anchor, velocity) == ComponentValue{ original },
					"no extra component rows were published and the original component survives");
}

} // namespace egp::native_world_test::structural_cases

inline bool run_structural_cases() {
	using namespace egp::native_world_test::structural_cases;
	return check_order() && check_rejections() && check_component_batches();
}
