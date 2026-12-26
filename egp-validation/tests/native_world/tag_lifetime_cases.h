#pragma once

#include "core/egp_world/component_store.h"
#include "core/egp_world/sparse_tags.h"

#include <iostream>
#include <vector>

namespace egp::native_world_test::tag_lifetime_cases {

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world tag lifetime: " << description << '\n';
	}
	return condition;
}

inline bool check_barriers() {
	constexpr TypeId payload = 40;
	constexpr TagId first{ 41 }, last{ 42 };
	const ComponentValue value{ StableId{ 77 } };
	TypeRegistry registry;
	if (!check(registry.register_type({ payload, "test.tag_lifetime", 1, ValueKind::StableId }) ==
							RegistrationResult::Added && registry.freeze(),
				"freeze a registered component before declaring tags")) {
		return false;
	}

	World active;
	const Handle survivor = active.create(10);
	const Handle retired = active.create(20);
	ComponentStore components(active, registry);
	SparseTags tags(active, registry, { first, last }, 3);
	SparseTags collision(active, registry, { TagId{ payload } }, 1);
	if (!check(tags.valid() && !collision.valid() && components.insert(survivor, payload, value) &&
						components.insert(retired, payload, value) && tags.add(survivor, first) &&
						tags.add(retired, first) && tags.add(retired, last) && active.destroy(retired),
				"retire a member of both columns without pruning")) {
		return false;
	}

	const Handle reused = active.create(30);
	const auto events = active.events();
	if (!check(active.alive(reused) && reused.slot == retired.slot && reused.generation != retired.generation &&
						active.apply_root_translations({ { 10, survivor, { 7, 0, 0 } }, { 30, reused, { 8, 0, 0 } } }) &&
						!tags.add(retired, first) && !tags.remove(retired, last) &&
						!components.insert(retired, payload, value),
				"reuse a slot and move live roots without reviving a stale owner")) {
		return false;
	}

	const auto unchanged = [&] {
		return active.find(10) == survivor && active.find(30) == reused && !active.alive(retired) &&
				active.events() == events && active.world_position(survivor) == Vec3{ 7, 0, 0 } &&
				active.local_position(reused) == Vec3{ 8, 0, 0 } &&
				tags.size() == 1 && tags.members(first) == std::vector<StableId>{ 10 } && tags.members(last).empty() &&
				tags.contains(survivor, first) && !tags.contains(retired, first) && !tags.contains(reused, last) &&
				tags.revision() == 3 && tags.revision(first) == 2 && tags.revision(last) == 1 &&
				components.find(survivor, payload) == value && !components.find(retired, payload) &&
				!components.find(reused, payload);
	};
	if (!check(unchanged(), "stale pairs are invisible before the cleanup barrier")) {
		return false;
	}

	// The candidate has the same stable ID under a different World. A late
	// column conflict must not reserve the free prefix or disturb either view.
	World candidate;
	const Handle other = candidate.create(10);
	ComponentStore staged(candidate, registry);
	if (!check(staged.insert(other, payload, value), "stage the candidate component first")) {
		return false;
	}
	{
		SparseTags held(candidate, registry, { last }, 1);
		if (!check(held.valid() && held.add(other, last), "hold the candidate's last column")) {
			return false;
		}
		SparseTags rejected(candidate, registry, { first, last }, 2);
		SparseTags prefix(candidate, registry, { first }, 1);
		if (!check(!rejected.valid() && !rejected.add(other, first) && rejected.revision() == 0 &&
							prefix.valid() && prefix.add(other, first) && held.contains(other, last) &&
							held.revision() == 1 && staged.find(other, payload) == value && unchanged(),
					"failed multi-column acquisition leaves the free prefix available")) {
			return false;
		}
	}
	{
		SparseTags pending(candidate, registry, { first, last }, 2);
		if (!check(pending.valid() && pending.add(other, first) && !pending.add(survivor, last) &&
							!tags.contains(other, first) && unchanged(),
					"discard private partial membership after a foreign handle fails")) {
			return false;
		}
	}
	SparseTags retry(candidate, registry, { first, last }, 2);
	SparseTags overlap(active, registry, { first }, 1);
	return check(retry.valid() && retry.size() == 0 && retry.revision() == 0 && !overlap.valid() && unchanged() &&
							tags.prune_stale() == 2 && tags.prune_stale() == 0 && tags.revision() == 5 &&
							tags.revision(first) == 3 && tags.revision(last) == 2 &&
							components.prune_stale() == 1 && components.prune_stale() == 0 &&
							tags.add(reused, last) && tags.revision() == 6 && tags.contains(reused, last) &&
							components.insert(reused, payload, value) && components.find(reused, payload) == value &&
							tags.contains(survivor, first) && retry.size() == 0,
			"release only candidate claims and prune each stale row exactly once before explicit reassignment");
}

} // namespace egp::native_world_test::tag_lifetime_cases

inline bool run_tag_lifetime_cases() {
	return egp::native_world_test::tag_lifetime_cases::check_barriers();
}
