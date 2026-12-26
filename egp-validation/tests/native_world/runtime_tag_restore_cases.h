#pragma once

#include "core/egp_world/runtime_restore.h"

#include <iostream>
#include <optional>
#include <vector>

namespace egp::native_world_test::runtime_tag_restore_cases {

inline constexpr TagId marked{ 41 };
inline constexpr TagId empty{ 42 };
inline constexpr TagId wrong{ 43 };
inline constexpr FixedStep::Count tick = 7;
inline constexpr FixedStep::Count duration = 10;
inline constexpr FixedStep::Count batch = 1;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world runtime tag restore: " << description << '\n';
	}
	return condition;
}

inline std::optional<WorldCheckpoint> capture_tagged(CheckpointScene &source) {
	if (!source.world().spawn_batch({ { 3, 0, { 2, 0, 0 } }, { 9, 3, { 0, 1, 0 } } }) ||
			!source.configure_tags({ empty, marked }, 2)) {
		return {};
	}
	auto *tags = source.tags();
	if (!tags || !tags->add(source.world().find(9), marked) || !tags->add(source.world().find(3), marked)) {
		return {};
	}
	return source.capture(tick);
}

inline bool check_configured_capture() {
	TypeRegistry registry;
	if (!check(registry.freeze(), "freeze the tag fixture registry")) {
		return false;
	}
	CheckpointScene source(registry);
	const auto saved = capture_tagged(source);
	const TagSnapshot expected_tags{ { marked, { 3, 9 } }, { empty, {} } };
	if (!check(saved && saved->tags == expected_tags, "capture a tagged scene with an empty declared column")) {
		return false;
	}

	const Handle old_parent = source.world().find(3);
	const Handle old_child = source.world().find(9);
	// Capacity is supplied by the new owner and intentionally differs from
	// the source scene's capacity; it is not inferred from saved membership.
	const TagPolicy policy{ { empty, marked }, 4 };
	const auto restored = RestoredRuntime::from_checkpoint(registry, *saved, duration, batch, 1, {}, policy);
	if (!check(restored && restored->running() && restored->world() && restored->tags(),
				"matching explicit policy restores a configured checkpoint")) {
		return false;
	}
	const World &world = *restored->world();
	const SparseTags &tags = *restored->tags();
	const Handle parent = world.find(3);
	const Handle child = world.find(9);
	return check(world.epoch() != source.world().epoch() && world.alive(parent) && world.alive(child) &&
						world.parent(child) == parent && !world.alive(old_parent) && !world.alive(old_child) &&
						tags.contains(parent, marked) && tags.contains(child, marked) &&
						!tags.contains(old_parent, marked) && !tags.contains(old_child, marked) &&
						tags.members(empty).empty() && tags.members(marked) == std::vector<StableId>{ 3, 9 } &&
						tags.capacity() == 4 && restored->clock().completed() == tick && restored->capture() == saved &&
						source.capture(tick) == saved && source.world().alive(old_parent) && source.world().alive(old_child),
			"fresh handles bind both memberships, the requested capacity wins and capture preserves the scene");
}

inline bool check_refused_handoff() {
	TypeRegistry registry;
	if (!check(registry.freeze(), "freeze the rejected handoff registry")) {
		return false;
	}
	CheckpointScene source(registry);
	const auto saved = capture_tagged(source);
	auto clock = FixedStep::from_completed(duration, batch, tick);
	if (!check(saved && clock && clock->advance(25), "stage a checkpoint and a clock with tick debt and a fraction")) {
		return false;
	}
	clock->pause();
	const FixedStep *const original = clock.get();
	const auto unchanged = [&] {
		return clock.get() == original && clock->valid() && clock->duration() == duration &&
				clock->scheduled() == tick + 2 && clock->begun() == tick && clock->completed() == tick &&
				clock->outstanding() == 2 && clock->remainder() == 5 && clock->paused() &&
				source.capture(tick) == saved;
	};

	return check(!RestoredRuntime::create(registry, *saved, clock, 1, {}) && unchanged(),
				   "omitting a required tag policy preserves paused clock ownership, debt and fraction") &&
			check(!RestoredRuntime::create(registry, *saved, clock, 1, {}, TagPolicy{ { marked, wrong }, 4 }) &&
							unchanged(), "wrong tag columns preserve the same clock and checkpoint") &&
			check(!RestoredRuntime::create(registry, *saved, clock, 1, {}, TagPolicy{ { marked, empty }, 1 }) &&
							unchanged(), "insufficient tag capacity preserves the same clock and checkpoint");
}

inline bool check_unconfigured_compatibility() {
	TypeRegistry registry;
	if (!check(registry.freeze(), "freeze the compatibility registry")) {
		return false;
	}
	CheckpointScene plain(registry);
	CheckpointScene configured_empty(registry);
	if (!check(plain.world().alive(plain.world().create(3)) && configured_empty.configure_tags({}, 0),
				"stage separate plain and explicitly empty-policy scenes")) {
		return false;
	}
	const auto plain_saved = plain.capture(tick);
	const auto empty_saved = configured_empty.capture(tick);
	if (!check(plain_saved && !plain_saved->tags && empty_saved && empty_saved->tags == TagSnapshot{},
				"checkpoint distinguishes absent policy from present zero columns")) {
		return false;
	}
	const auto legacy = RestoredRuntime::from_checkpoint(registry, *plain_saved, duration, batch, 1, {});
	const auto explicitly_empty = RestoredRuntime::from_checkpoint(registry, *empty_saved, duration, batch, 1, {}, TagPolicy{});
	return check(legacy && legacy->running() && !legacy->tags() && legacy->capture() == plain_saved,
				   "old unconfigured checkpoint still resumes and captures without tags") &&
			check(!RestoredRuntime::from_checkpoint(registry, *plain_saved, duration, batch, 1, {}, TagPolicy{}) &&
							!RestoredRuntime::from_checkpoint(registry, *empty_saved, duration, batch, 1, {}),
					"policy presence must match even when declarations are empty") &&
			check(explicitly_empty && explicitly_empty->tags() && explicitly_empty->tags()->capacity() == 0 &&
							explicitly_empty->capture() == empty_saved,
					"an explicitly configured empty policy stays present after restore");
}

} // namespace egp::native_world_test::runtime_tag_restore_cases

inline bool run_runtime_tag_restore_cases() {
	using namespace egp::native_world_test::runtime_tag_restore_cases;
	const bool tagged = check_configured_capture();
	const bool refused = check_refused_handoff();
	const bool compatible = check_unconfigured_compatibility();
	return tagged && refused && compatible;
}
