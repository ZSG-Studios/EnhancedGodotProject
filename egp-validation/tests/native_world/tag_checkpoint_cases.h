#pragma once

#include "core/egp_world/checkpoint.h"

#include <cstdint>
#include <iostream>
#include <vector>

namespace egp::native_world_test::tag_checkpoint_cases {

inline constexpr TagId visible{ 41 };
inline constexpr TagId selected{ 42 };
inline constexpr TagId extra{ 43 };
inline const TypeDescriptor marker{ 50, "test.tag_checkpoint", 1, ValueKind::StableId };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world tag checkpoint: " << description << '\n';
	}
	return condition;
}

inline bool check_configured_restore(TypeRegistry &registry) {
	constexpr std::uint64_t tick = 7;
	CheckpointScene scene(registry);
	const Handle high = scene.world().create(20);
	const Handle low = scene.world().create(10, { 2, 0, 0 });
	const Handle retired = scene.world().create(90);
	const ComponentValue payload{ StableId{ 77 } };
	const ComponentSwitch disabled{ false };
	if (!check(scene.world().alive(high) && scene.world().alive(low) && scene.world().alive(retired) &&
						scene.world().destroy(retired) && scene.components().insert(low, marker.id, payload, disabled) &&
						!scene.tags() && !scene.configure_tags({ visible, TagId{ marker.id } }, 2) && !scene.tags() &&
						scene.configure_tags({ selected, visible }, 2),
				"configure only after a declaration rejection while retaining a disabled component and reserved ID")) {
		return false;
	}
	SparseTags *const original_tags = scene.tags();
	if (!check(original_tags && !scene.configure_tags({ extra }, 3) && scene.tags() == original_tags &&
						original_tags->add(high, visible) && original_tags->add(low, visible),
				"keep the first configuration and populate it in reverse owner order")) {
		return false;
	}

	const WorldCheckpoint expected{
		tick,
		{ { 10, 0, { 2, 0, 0 } }, { 20, 0, {} } },
		{ { marker, { { 10, payload, disabled } } } },
		{ 90 },
		TagSnapshot{ { visible, { 10, 20 } }, { selected, {} } },
	};
	const auto saved = scene.capture(tick);
	if (!check(saved == expected && original_tags->remove(low, visible) && original_tags->add(low, selected),
				"capture every declared column then change the live membership")) {
		return false;
	}

	WorldCheckpoint before = expected;
	before.tags = TagSnapshot{ { visible, { 20 } }, { selected, { 10 } } };
	if (!check(scene.capture(tick) == before, "observe live state different from the saved checkpoint")) {
		return false;
	}
	const auto epoch = scene.world().epoch();
	const auto events = scene.world().events();
	const auto hash = scene.world().state_hash();
	const auto *world = &scene.world();
	const auto *components = &scene.components();
	const auto stable = [&] {
		return &scene.world() == world && &scene.components() == components && scene.tags() == original_tags &&
				&scene.types() == &registry && scene.world().epoch() == epoch && scene.world().events() == events &&
				scene.world().state_hash() == hash && scene.world().find(10) == low && scene.world().find(20) == high &&
				original_tags->revision() == 4 && original_tags->revision(visible) == 3 &&
				original_tags->revision(selected) == 1 && !scene.restored_tick() &&
				scene.capture(tick) == before && saved == expected;
	};
	const auto rejects = [&](const WorldCheckpoint &bad, const char *description) {
		return check(!scene.restore(bad, tick) && stable(), description);
	};
	WorldCheckpoint bad = *saved;
	bad.tags.reset();
	if (!rejects(bad, "reject absent tag metadata on a configured scene")) {
		return false;
	}
	bad.tags = TagSnapshot{ { visible, { 10, 20 } } };
	if (!rejects(bad, "reject the loss of the empty declared column")) {
		return false;
	}
	bad.tags = TagSnapshot{ { visible, { 10 } }, { selected, { 90 } } };
	if (!rejects(bad, "reject the retired ID in the final column without restoring earlier state")) {
		return false;
	}
	bad.tags = TagSnapshot{ { visible, { 10, 20 } }, { selected, { 20 } } };
	if (!rejects(bad, "reject all-live data above the configured pair limit")) {
		return false;
	}

	Handle previous_low = low;
	Handle previous_high = high;
	for (int attempt = 0; attempt < 2; ++attempt) {
		if (!check(scene.restore(*saved, tick), "restore a pristine populated checkpoint after refusal")) {
			return false;
		}
		const auto *restored_tags = scene.tags();
		const Handle fresh_low = scene.world().find(10);
		const Handle fresh_high = scene.world().find(20);
		if (!check(restored_tags && scene.world().alive(fresh_low) && scene.world().alive(fresh_high) &&
							fresh_low.epoch != previous_low.epoch && fresh_high.epoch != previous_high.epoch &&
							!scene.world().alive(previous_low) && !scene.world().alive(previous_high) &&
							!restored_tags->contains(previous_low, visible) && !restored_tags->contains(previous_high, visible) &&
							restored_tags->contains(fresh_low, visible) && restored_tags->contains(fresh_high, visible) &&
							restored_tags->members(visible) == std::vector<StableId>{ 10, 20 } &&
							restored_tags->members(selected).empty() && restored_tags->capacity() == 2 &&
							restored_tags->revision() == 2 && &scene.types() == &registry &&
							scene.components().find(fresh_low, marker.id) == payload &&
							scene.components().activation(fresh_low, marker.id) == disabled &&
							scene.world().events() == std::vector<Event>{ { EventKind::Restored, 0, 0 } } &&
							scene.restored_tick() == tick && scene.capture(tick) == saved,
					"rebind exact memberships and component state through fresh handles on every restore")) {
			return false;
		}
		previous_low = fresh_low;
		previous_high = fresh_high;
	}

	CheckpointScene destination(registry);
	const auto unconfigured = destination.capture(0);
	return check(unconfigured && !unconfigured->tags && !destination.restore(*saved, tick) &&
							destination.capture(0) == unconfigured && !destination.restored_tick() &&
							destination.configure_tags({ visible, selected }, 2) && destination.restore(*saved, tick) &&
							destination.capture(tick) == saved,
					"a fresh destination must supply policy before a populated checkpoint can replace it");
}

inline bool check_claim_release() {
	TypeRegistry registry;
	World other;
	if (!check(registry.register_type(marker) == RegistrationResult::Added && registry.freeze(),
				"freeze the registry for tag checkpoint claims")) {
		return false;
	}
	std::vector<TagId> remaining;
	const auto allowance = TypeRegistry::max_types - registry.size();
	for (std::size_t i = 0; i + 2 < allowance; ++i) {
		remaining.push_back(TagId{ 1000 + i });
	}
	SparseTags reserved(other, registry, remaining, 1);
	if (!check(reserved.valid(), "hold all but two tag descriptors while configured scenes restore") ||
			!check_configured_restore(registry)) {
		return false;
	}

	SparseTags reclaimed(other, registry, { extra, TagId{ 44 } }, 1);
	SparseTags full(other, registry, { TagId{ 45 } }, 1);
	return check(reclaimed.valid() && !full.valid(),
			"both restored and retired scene owners release their claims for two distinct replacement descriptors");
}

} // namespace egp::native_world_test::tag_checkpoint_cases

inline bool run_tag_checkpoint_cases() {
	return egp::native_world_test::tag_checkpoint_cases::check_claim_release();
}
