#pragma once

#include "core/egp_world/level_transition.h"

#include <iostream>

namespace egp::native_world_test::level_cases {

using namespace documents;

inline constexpr Instance source_instance{ 1 };
inline constexpr Instance target_instance{ 2 };
inline constexpr Cell root_cell{ 1 };
inline constexpr Cell extra_cell{ 2 };
inline constexpr Placement extra_placement{ 1 };
inline constexpr Object root_object{ 1 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world level: " << description << '\n';
	}
	return condition;
}

inline Draft make_draft(Instance instance, Vec3 root_position) {
	const Pin entry{ Doc{ 1 }, 1 };
	const Pin prefab{ Doc{ 2 }, 1 };
	return Draft(Scene{ entry, instance, {
		{ entry, { { root_object, {}, root_position, "root" } }, { { extra_placement, prefab, {}, extra_cell } } },
		{ prefab, { { root_object, {}, { 0, 4, 0 }, "extra" } }, {} },
	} });
}

inline bool owns(const LevelTransition &levels, CellLifecycle &cells, StableId id, Cell cell) {
	const auto member = cells.member(id);
	return member && member->owner == levels.instance() && member->placed_root == id && member->cell == cell;
}

inline bool exercise_levels() {
	TypeRegistry registry;
	const TypeDescriptor tag{ 10, "level.tag", 1, ValueKind::StableId };
	if (!check(registry.register_type(tag) == RegistrationResult::Added && registry.freeze(),
				"freeze the shared component schema")) {
		return false;
	}
	FixedStep clock(10, 2);
	LevelTransition levels(registry, clock);
	const Draft source = make_draft(source_instance, { 2, 0, 0 });
	const Draft target = make_draft(target_instance, { 7, 0, 0 });
	const auto root = source.id({ source_instance, {}, root_object });
	const auto extra = source.id({ source_instance, { extra_placement }, root_object });
	if (!check(root && extra && *root < *extra &&
						target.id({ target_instance, {}, root_object }) == root &&
						target.id({ target_instance, { extra_placement }, root_object }) == extra,
				"author two distinct instances with overlapping stable IDs")) {
		return false;
	}

	const ComponentSnapshot source_rows{ { tag, { { *root, StableId{ 9 } }, { *extra, StableId{ 11 } } } } };
	const ComponentSnapshot target_rows{ { tag, { { *root, StableId{ 29 } } } } };
	const Snapshot source_records{ { *root, 0, { 2, 0, 0 } }, { *extra, 0, { 0, 4, 0 } } };
	const auto first = levels.prepare(source, { extra_cell, root_cell }, source_rows);
	if (!check(first && !levels.world() && !levels.components() && !levels.cells() && !levels.capture(),
				"preparation keeps the staged initial level private") ||
			!check(levels.publish(first) && levels.world() && levels.components() && levels.cells() &&
							levels.world()->epoch() == first && levels.instance() == source_instance,
					"publish the initial level at its prepared epoch")) {
		return false;
	}
	const Handle old_root = levels.world()->find(*root);
	const Handle old_extra = levels.world()->find(*extra);
	const auto before = levels.capture();
	const auto events = levels.world()->events();
	const auto unchanged = [&] {
		return levels.instance() == source_instance && levels.world()->epoch() == first &&
				levels.world()->find(*root) == old_root && levels.world()->find(*extra) == old_extra &&
				levels.world()->events() == events && levels.capture() == before &&
				owns(levels, *levels.cells(), *root, root_cell) && owns(levels, *levels.cells(), *extra, extra_cell);
	};
	if (!check(before && *before == WorldCheckpoint{ 0, source_records, source_rows } && unchanged() &&
						levels.world()->alive(old_root) && levels.world()->alive(old_extra),
				"capture both activated cells and their source-owned component rows")) {
		return false;
	}

	auto wrong_schema = target_rows;
	++wrong_schema.front().type.version;
	const ComponentSnapshot dormant_rows{ { tag, { { *extra, StableId{ 99 } } } } };
	if (!check(!levels.prepare(target, { root_cell, Cell{ 99 } }) && unchanged() &&
						!levels.prepare(target, { root_cell, root_cell }) && unchanged(),
				"reject unknown or duplicate cells without exposing partial activation") ||
			!check(!levels.prepare(target, { root_cell }, wrong_schema) && unchanged() &&
							!levels.prepare(target, { root_cell }, dormant_rows) && unchanged(),
					"reject an incompatible descriptor or a row for an inactive destination cell")) {
		return false;
	}

	const auto cancelled = levels.prepare(target, { root_cell }, target_rows);
	if (!check(cancelled && cancelled != first && unchanged() &&
						!levels.prepare(target, { extra_cell }) && !levels.publish(first) &&
						!levels.cancel(first) && unchanged(),
				"preserve active ownership and the pending request on duplicate prepare or wrong ticket") ||
			!check(levels.cancel(cancelled) && !levels.cancel(cancelled) && !levels.publish(cancelled) && unchanged(),
					"cancellation discards only the staged destination, including its seeded rows")) {
		return false;
	}

	const auto stale = levels.prepare(target, { root_cell }, target_rows);
	if (!check(stale && stale != cancelled && clock.advance(25) && clock.begin_tick() == 1 &&
						!levels.publish(stale) && !levels.capture() && levels.world()->find(*root) == old_root,
				"publication and checkpoint capture refuse an in-flight tick") ||
			!check(clock.complete_tick(1) && !levels.publish(stale) && levels.instance() == source_instance &&
							levels.world()->epoch() == first && levels.capture() == WorldCheckpoint{ 1, source_records, source_rows } &&
							levels.cancel(stale),
					"an elapsed tick makes the request stale while retaining the source checkpoint")) {
		return false;
	}

	clock.pause();
	const auto next = levels.prepare(target, { root_cell }, target_rows);
	if (!check(next && next != stale && levels.publish(next) && !levels.publish(next) &&
						levels.instance() == target_instance && levels.world() && levels.components() && levels.cells(),
				"publish the new instance at a completed tick and consume its ticket")) {
		return false;
	}
	const Handle current = levels.world()->find(*root);
	const Snapshot target_records{ { *root, 0, { 7, 0, 0 } } };
	if (!check(levels.world()->epoch() == next && levels.world()->id(current) == *root &&
						!levels.world()->alive(old_root) && !levels.world()->alive(old_extra) &&
						!levels.components()->find(old_root, tag.id) && levels.world()->find(*extra) == Handle{},
				"same stable ID gets a fresh epoch and source-only handles and entities cannot be used") ||
			!check(owns(levels, *levels.cells(), *root, root_cell) && !levels.cells()->active(extra_cell) &&
							!levels.cells()->member(*extra) && levels.capture() == WorldCheckpoint{ 1, target_records, target_rows },
					"only destination ownership and explicitly seeded rows survive publication") ||
			!check(clock.paused() && clock.completed() == 1 && clock.begun() == 1 &&
							clock.scheduled() == 2 && clock.outstanding() == 1 && clock.remainder() == 5,
					"level replacement preserves pause, tick debt and remainder")) {
		return false;
	}
	clock.resume();
	if (!check(clock.begin_tick() == 2 && clock.complete_tick(2), "the authoritative clock can resume its retained tick")) {
		return false;
	}

	const auto stale_epoch = levels.prepare(source, { root_cell });
	return check(stale_epoch && levels.world()->restore(target_records) && levels.world()->epoch() != next &&
						!levels.cells()->valid() && !levels.capture() && !levels.publish(stale_epoch) &&
						levels.instance() == target_instance && levels.cancel(stale_epoch),
				"external World restore invalidates controller and pending source-epoch admission");
}

} // namespace egp::native_world_test::level_cases

inline bool run_level_cases() {
	return egp::native_world_test::level_cases::exercise_levels();
}
