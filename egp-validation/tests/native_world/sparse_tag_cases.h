#pragma once

#include "core/egp_world/sparse_tags.h"

#include <iostream>
#include <utility>
#include <vector>

namespace egp::native_world_test::sparse_tag_cases {

inline constexpr TagId visible{ 41 };
inline constexpr TagId selected{ 42 };
inline constexpr TagId unknown{ 43 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world sparse_tag: " << description << '\n';
	}
	return condition;
}

inline bool check_declarations() {
	World world;
	const auto owner = world.create(1);
	TypeRegistry registry;
	const SparseTags unfrozen(world, registry, { visible }, 1);
	if (!check(world.alive(owner) && !unfrozen.valid() &&
						registry.register_type({ 50, "test.payload", 1, ValueKind::StableId }) == RegistrationResult::Added &&
						registry.freeze(),
				"require a frozen payload registry for sparse tag declaration")) {
		return false;
	}
	SparseTags duplicate(world, registry, { visible, visible }, 1);
	const SparseTags zero_label(world, registry, { TagId{} }, 1);
	const SparseTags built_in(world, registry, { TagId{ parent_type_id } }, 1);
	const SparseTags payload(world, registry, { TagId{ 50 } }, 1);
	SparseTags zero_capacity(world, registry, { visible }, 0);
	SparseTags no_columns(world, registry, {}, 2);
	std::vector<TagId> budget;
	for (std::size_t i = 0; i <= TypeRegistry::max_types - registry.size(); ++i) {
		budget.push_back(TagId{ 1000 + i });
	}
	const SparseTags over_budget(world, registry, budget, 1);
	budget.pop_back();
	const SparseTags exact_budget(world, registry, budget, 1);
	return check(!duplicate.valid() && !duplicate.add(owner, visible) && duplicate.members(visible).empty() &&
							duplicate.revision() == 0 && !zero_label.valid() && !built_in.valid() && !payload.valid() &&
							!over_budget.valid() && exact_budget.valid(),
					"invalid declarations publish no columns and share the payload registry's type budget") &&
			check(zero_capacity.valid() && zero_capacity.capacity() == 0 && !zero_capacity.add(owner, visible) &&
							zero_capacity.size() == 0 && zero_capacity.revision() == 0 &&
							no_columns.valid() && !no_columns.add(owner, visible),
					"empty declarations and zero pair capacity are valid but admit no membership");
}

inline bool check_live_store_overlap() {
	World world;
	World other;
	TypeRegistry registry;
	if (!check(registry.freeze(), "freeze the shared schema")) {
		return false;
	}
	const auto owner = world.create(10);
	const auto foreign = other.create(10);
	SparseTags peer(other, registry, { selected, visible }, 2);
	{
		SparseTags original(world, registry, { visible, selected }, 2);
		SparseTags exact_duplicate(world, registry, { selected, visible }, 2);
		SparseTags partial_duplicate(world, registry, { unknown, visible }, 2);
		SparseTags disjoint(world, registry, { unknown }, 1);
		SparseTags probe(world, registry, { visible }, 0);
		if (!check(original.valid() && original.add(owner, visible) &&
							!exact_duplicate.valid() && !partial_duplicate.valid() &&
							!partial_duplicate.add(owner, unknown) && partial_duplicate.revision() == 0 &&
							disjoint.valid() && disjoint.add(owner, unknown) &&
							probe.valid() && !probe.add(owner, visible) &&
							peer.valid() && peer.add(foreign, selected) && !peer.contains(foreign, visible) &&
							!original.contains(owner, selected) && original.contains(owner, visible),
					"reject overlapping writers atomically and isolate membership in separate Worlds")) {
			return false;
		}
	}
	SparseTags reopened(world, registry, { visible }, 1);
	return check(reopened.valid() && !reopened.contains(owner, visible) && reopened.add(owner, visible) &&
							peer.contains(foreign, selected) && !peer.contains(foreign, visible),
					"release a same-World claim on destruction while the peer World stays live");
}

inline bool check_registry_schema() {
	const TypeDescriptor descriptor{ 50, "test.payload", 1, ValueKind::StableId };
	TypeRegistry registry;
	World world;
	const auto owner = world.create(10);
	if (!check(registry.register_type(descriptor) == RegistrationResult::Added && registry.freeze(),
				"freeze the payload descriptor before creating tag stores")) {
		return false;
	}
	const auto schema = registry.view();
	const auto frozen = std::vector<TypeDescriptor>(schema.begin(), schema.end());
	const auto *published = registry.find(descriptor.id);
	SparseTags collision(world, registry, { visible, TagId{ descriptor.id } }, 1, schema);
	SparseTags builtin_collision(world, registry, { TagId{ local_position_type_id } }, 1);
	if (!check(!collision.valid() && !collision.add(owner, visible) && !builtin_collision.valid(),
				"payload and built-in IDs cannot claim tag columns, even in a mixed declaration")) {
		return false;
	}

	auto wrong_name = frozen;
	auto wrong_version = frozen;
	auto wrong_kind = frozen;
	auto wrong_order = frozen;
	wrong_name.back().name = "test.other";
	++wrong_version.back().version;
	wrong_kind.back().kind = ValueKind::Vec3;
	std::swap(wrong_order[0], wrong_order[1]);
	for (const auto &mismatch : { wrong_name, wrong_version, wrong_kind, wrong_order }) {
		SparseTags rejected(world, registry, { visible }, 1, mismatch);
		if (!check(!rejected.valid() && !rejected.add(owner, visible),
					"reject a different name, version, kind or descriptor order")) {
			return false;
		}
	}
	SparseTags short_schema(world, registry, { visible }, 1, schema.first(schema.size() - 1));
	SparseTags accepted(world, registry, { visible }, 1, frozen);
	return check(!short_schema.valid() && accepted.valid() && accepted.add(owner, visible) &&
							registry.register_type({ static_cast<TypeId>(visible), "test.late", 1, ValueKind::StableId }) ==
									RegistrationResult::Frozen &&
							registry.size() == frozen.size() && registry.view().data() == schema.data() &&
							registry.find(descriptor.id) == published && published && *published == descriptor &&
							!registry.find(static_cast<TypeId>(visible)),
					"exact schema claims succeed after rejection and preserve the frozen payload view");
}

inline bool check_shared_descriptor_capacity() {
	World world;
	World other;
	TypeRegistry registry;
	if (!check(registry.freeze(), "freeze built-in descriptors for shared capacity")) {
		return false;
	}
	std::vector<TagId> bulk;
	const std::size_t free_ids = TypeRegistry::max_types - registry.size();
	for (std::size_t i = 0; i + 1 < free_ids; ++i) {
		bulk.push_back(TagId{ 1000 + i });
	}
	SparseTags remaining(world, registry, bulk, 1);
	{
		SparseTags first(world, registry, { visible }, 1);
		{
			SparseTags shared(other, registry, { visible }, 1);
			SparseTags over_budget(other, registry, { selected }, 1);
			if (!check(remaining.valid() && first.valid() && shared.valid() && !over_budget.valid(),
						"count shared identities once across Worlds and reject a new ID at the exact limit")) {
				return false;
			}
		}
		SparseTags still_full(other, registry, { selected }, 1);
		if (!check(!still_full.valid(), "dropping one of two claimants does not free a live descriptor")) {
			return false;
		}
	}
	SparseTags reclaimed(other, registry, { selected }, 1);
	SparseTags full_again(world, registry, { visible }, 1);
	return check(reclaimed.valid() && !full_again.valid(),
			"the last claimant releases exactly one descriptor for reuse");
}

inline bool check_membership() {
	World world;
	TypeRegistry registry;
	if (!check(registry.freeze(), "freeze built-in registry")) {
		return false;
	}
	const auto high = world.create(90);
	const auto low = world.create(10);
	World other;
	const auto foreign = other.create(10);
	const auto other_high = other.create(90);
	SparseTags tags(world, registry, { selected, visible }, 3);
	const auto before = world.snapshot();
	const auto events = world.events();
	const auto epoch = world.epoch();
	const auto hash = world.state_hash();
	const auto unchanged = [&] {
		return world.snapshot() == before && world.events() == events && world.epoch() == epoch &&
				world.state_hash() == hash && world.find(10) == low && world.find(90) == high;
	};
	if (!check(world.alive(high) && world.alive(low) && other.alive(foreign) && tags.valid() && tags.capacity() == 3 &&
						!registry.find(static_cast<TypeId>(visible)) && !registry.find(static_cast<TypeId>(selected)) &&
						tags.add(high, visible) && tags.add(low, visible) && tags.add(low, selected) && unchanged(),
				"non-payload membership consumes pairs without mutating the World or schema") ||
			!check(tags.size() == 3 && tags.members(visible) == std::vector<StableId>{ 10, 90 } &&
							tags.members(selected) == std::vector<StableId>{ 10 } &&
							tags.revision() == 3 && tags.revision(visible) == 2 && tags.revision(selected) == 1,
					"reads report ascending IDs and independent counts regardless of insertion order") ||
			!check(tags.add(high, visible) && tags.remove(high, selected) && !tags.add(high, selected) &&
							!tags.add(foreign, visible) && !tags.remove(foreign, visible) &&
							!tags.contains(foreign, visible) && !tags.add(low, unknown) && !tags.remove(low, unknown) &&
							!tags.contains(low, unknown) && tags.members(unknown).empty() && tags.revision(unknown) == 0 &&
							tags.size() == 3 && tags.contains(high, visible) && tags.contains(low, visible) &&
							tags.contains(low, selected) && !tags.contains(high, selected) &&
							tags.revision() == 3 && tags.revision(visible) == 2 && tags.revision(selected) == 1 && unchanged(),
					"full capacity refusal and invalid operations preserve all members, World state and counters")) {
		return false;
	}

	SparseTags reordered(other, registry, { visible, selected }, 3);
	if (!check(other.alive(other_high) && reordered.add(foreign, selected) && reordered.add(foreign, visible) &&
						reordered.add(other_high, visible) && reordered.members(visible) == tags.members(visible) &&
						reordered.members(selected) == tags.members(selected) && reordered.revision() == tags.revision() &&
						reordered.revision(visible) == tags.revision(visible) && reordered.revision(selected) == tags.revision(selected),
				"reversed entity creation, tag declaration and pair insertion produce identical member order and counters")) {
		return false;
	}

	if (!check(world.destroy(low), "retire the lower-ID owner")) {
		return false;
	}
	const auto reused = world.create(20);
	if (!check(world.alive(reused) && reused.slot == low.slot && reused.generation != low.generation &&
						!tags.contains(low, visible) && !tags.contains(reused, visible) && !tags.contains(reused, selected) &&
						!tags.add(low, visible) && !tags.remove(low, visible) &&
						tags.size() == 1 && tags.members(visible) == std::vector<StableId>{ 90 } &&
						tags.members(selected).empty() && tags.revision() == 3 &&
						tags.revision(visible) == 2 && tags.revision(selected) == 1,
				"stale membership is invisible before pruning and never transfers to a reused slot") ||
			!check(tags.prune_stale() == 2 && tags.prune_stale() == 0 && tags.revision() == 5 &&
							tags.revision(visible) == 3 && tags.revision(selected) == 2,
					"pruning charges one removal to each owner/tag pair, once") ||
			!check(tags.add(reused, selected) && tags.revision() == 6 && tags.revision(visible) == 3 &&
							tags.revision(selected) == 3 && tags.remove(reused, selected) &&
							tags.remove(reused, selected) && tags.revision() == 7 &&
							tags.revision(visible) == 3 && tags.revision(selected) == 4 && tags.size() == 1,
					"only the affected tag advances and repeated absent removal is a no-op")) {
		return false;
	}
	return true;
}

inline bool check_stale_capacity() {
	World world(1);
	TypeRegistry registry;
	if (!check(registry.freeze(), "freeze schema for stale-capacity case")) {
		return false;
	}
	const auto prior = world.create(90);
	SparseTags tags(world, registry, { visible, selected }, 1);
	const auto original = world.snapshot();
	if (!check(world.alive(prior) && tags.add(prior, visible) && world.restore(original),
				"restore the same stable ID into a fresh epoch with an unpruned tag")) {
		return false;
	}
	const auto restored = world.find(90);
	if (!check(world.alive(restored) && restored.epoch != prior.epoch &&
						!tags.contains(restored, visible) && tags.size() == 0 && tags.revision() == 1 &&
						tags.add(restored, visible) && !tags.remove(prior, visible) && tags.contains(restored, visible) &&
						tags.prune_stale() == 0 && tags.size() == 1 && tags.revision() == 3 &&
						tags.revision(visible) == 3 && tags.revision(selected) == 0,
				"same-ID replacement charges a removal and insertion and rejects old-epoch removal") ||
			!check(world.destroy(restored), "destroy at the generation limit")) {
		return false;
	}
	const auto replacement = world.create(20);
	return check(world.alive(replacement) && replacement.slot != restored.slot &&
							!tags.contains(replacement, visible) && tags.add(replacement, selected) &&
							tags.members(visible).empty() && tags.members(selected) == std::vector<StableId>{ 20 } &&
							tags.size() == 1 && tags.revision() == 5 && tags.revision(visible) == 4 &&
							tags.revision(selected) == 1 && tags.prune_stale() == 0,
					"capacity reclaims the retired owner's stale pair before adding the replacement");
}

} // namespace egp::native_world_test::sparse_tag_cases

inline bool run_sparse_tag_cases() {
	using namespace egp::native_world_test::sparse_tag_cases;
	return check_declarations() && check_membership() && check_stale_capacity() &&
			check_live_store_overlap() && check_registry_schema() && check_shared_descriptor_capacity();
}
