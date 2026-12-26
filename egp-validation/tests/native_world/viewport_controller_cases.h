#pragma once

#include "core/egp_world/viewport_controller.h"

#include <cstdint>
#include <iostream>
#include <memory>
#include <vector>

namespace egp::native_world_test::viewport_controller_cases {

using namespace documents;

inline constexpr Pin scene_pin{ Doc{ 1 }, 1 };
inline constexpr Pin prefab_pin{ Doc{ 2 }, 1 };
inline constexpr Instance instance{ 1 };
inline constexpr Object root{ 1 };
inline constexpr Object child{ 2 };
inline constexpr Placement far_placement{ 10 };
inline constexpr Placement near_placement{ 20 };
inline constexpr StableId far_id = 3;
inline constexpr StableId near_id = 5;
inline constexpr LocalBounds cube{ { -1, -1, -1 }, { 1, 1, 1 } };
inline constexpr ViewportRay forward{ {}, { 0, 0, -1 } };
inline constexpr ViewportRay miss{ { 5, 0, 0 }, { 0, 0, -1 } };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world viewport controller: " << description << '\n';
	}
	return condition;
}

inline Scene scene() {
	return { scene_pin, instance, {
		{ scene_pin, {
			{ root, {}, { 0, 0, -8 }, "Far anchor" },
			{ child, {}, { 0, 0, -3 }, "Near anchor" },
		}, { { far_placement, prefab_pin, root, Cell{ 1 } }, { near_placement, prefab_pin, child, Cell{ 1 } } } },
		{ prefab_pin, { { root, {}, {}, "Target" }, { child, root, { 0, 2, 0 }, "Child" } }, {} },
	} };
}

struct Fixture {
	History history{ Draft(scene()) };
	World world;
	HierarchyController hierarchy{ history };
	ViewportController controller{ world, history, hierarchy };

	std::shared_ptr<const PresentationFrame> display() const {
		const Snapshot records = world.snapshot();
		const std::vector<LocalBasis> identity;
		return extract_presentation({ records, identity, world.epoch(), 7 });
	}

	ViewportBounds bounds() const {
		return { world.epoch(), history.revision(), { { far_id, cube }, { near_id, cube } } };
	}

	bool selected(StableId id, Placement placement, const std::vector<StableId> &ids) {
		const auto selection = hierarchy.selection();
		if (!selection) {
			return false;
		}
		const auto &row = selection->root.row;
		return row.id == id && row.key.scene == instance && row.key.object == root &&
				row.key.path == std::vector<Placement>{ placement } && history.current().id(row.key) == id &&
				selection->ids == ids;
	}
};

struct WorldState {
	Snapshot records;
	std::vector<Event> journal;
	std::uint64_t epoch;
	std::uint64_t hash;

	explicit WorldState(const World &world) :
			records(world.snapshot()), journal(world.events()), epoch(world.epoch()), hash(world.state_hash()) {}

	bool matches(const World &world) const {
		return world.epoch() == epoch && world.state_hash() == hash &&
				world.snapshot() == records && world.events() == journal;
	}
};

inline bool check_hits_and_clear() {
	Fixture fixture;
	if (!check(fixture.history.current().spawn(fixture.world), "stage the paired authored World")) {
		return false;
	}
	const auto frame = fixture.display();
	const auto bounds = fixture.bounds();
	const auto draft = fixture.history.current().revision();
	const WorldState before(fixture.world);
	if (!check(frame && fixture.controller.click(*frame, bounds, draft, forward) == ViewportAction::Selected &&
					fixture.selected(near_id, near_placement, { near_id }),
				"nearest immutable-frame hit selects the higher stable ID and its full prefab path") ||
			!check(fixture.controller.click(*frame, bounds, draft, forward, 1) == ViewportAction::Selected &&
							fixture.selected(far_id, far_placement, { far_id }),
					"overlap index one selects the farther occurrence of the same prefab object") ||
			!check(fixture.hierarchy.select(1, near_id, SelectionScope::Subtree),
					"preselect the near occurrence as a subtree")) {
		return false;
	}
	if (!check(fixture.controller.click(*frame, bounds, draft, forward) == ViewportAction::Unchanged &&
					fixture.controller.click(*frame, bounds, draft, forward, 2) == ViewportAction::InvalidPick &&
					fixture.controller.click(*frame, bounds, draft, ViewportRay{}) == ViewportAction::InvalidPick &&
					fixture.controller.click(*frame, bounds, draft, miss, 1) == ViewportAction::InvalidPick &&
					fixture.selected(near_id, near_placement, { near_id, 6 }),
				"repeated and invalid clicks keep the existing subtree selection")) {
		return false;
	}
	const auto before_clear = fixture.hierarchy.selection();
	return check(before_clear && fixture.controller.click(*frame, bounds, draft, miss) == ViewportAction::Cleared &&
						!fixture.hierarchy.selection() && !fixture.hierarchy.set_local(before_clear->token, { 0, 1, 0 }) &&
						fixture.controller.click(*frame, bounds, draft, miss) == ViewportAction::Unchanged &&
						!fixture.hierarchy.selection() && before.matches(fixture.world) && fixture.history.revision() == 1 &&
						fixture.history.current().revision() == draft &&
						fixture.history.undo_count() == 0 && fixture.history.redo_count() == 0,
			"a valid miss clears once, revokes the selection token and leaves World and History unchanged");
}

inline bool check_stale_frames() {
	Fixture fixture;
	if (!check(fixture.history.current().spawn(fixture.world) &&
					fixture.hierarchy.select(1, near_id, SelectionScope::Subtree),
				"stage a selected hierarchy for stale-frame checks")) {
		return false;
	}
	const auto frame = fixture.display();
	const auto bounds = fixture.bounds();
	const auto draft = fixture.history.current().revision();
	const WorldState before(fixture.world);
	if (!check(frame && fixture.controller.click(*frame, bounds, draft + 1, forward) == ViewportAction::StaleDraft &&
					fixture.selected(near_id, near_placement, { near_id, 6 }) && before.matches(fixture.world) &&
					fixture.history.revision() == 1 && fixture.history.current().revision() == draft &&
					fixture.history.undo_count() == 0 && fixture.history.redo_count() == 0,
				"an incorrect draft pin alone cannot change selection or authored state") ||
			!check(fixture.history.commit(1, { Rename{ prefab_pin, root, "Renamed target" } }),
				"change the authored draft after publishing its frame")) {
		return false;
	}
	const auto renamed = fixture.hierarchy.selection();
	if (!check(renamed && renamed->root.row.label == "Renamed target" &&
					fixture.controller.click(*frame, bounds, draft, miss) == ViewportAction::StaleDraft &&
					fixture.selected(near_id, near_placement, { near_id, 6 }) && before.matches(fixture.world) &&
					fixture.history.revision() == 2 && fixture.history.current().revision() != draft &&
					fixture.history.undo_count() == 1 && fixture.history.redo_count() == 0,
				"a stale draft miss preserves the selection, authored transaction and World")) {
		return false;
	}
	if (!check(fixture.history.undo(2) && fixture.history.current().revision() == draft &&
					fixture.controller.click(*frame, bounds, draft, miss) == ViewportAction::StaleHistory &&
					fixture.selected(near_id, near_placement, { near_id, 6 }) && before.matches(fixture.world) &&
					fixture.history.revision() == 3 && fixture.history.undo_count() == 0 && fixture.history.redo_count() == 1,
				"undo can restore the displayed draft, but the old history revision cannot clear the selection") ||
			!check(fixture.world.restore(before.records) && fixture.world.epoch() != frame->epoch,
					"restore the same records under a different editor World epoch")) {
		return false;
	}

	const WorldState restored(fixture.world);
	const auto selected = fixture.hierarchy.selection();
	const auto fresh = fixture.display();
	const auto fresh_bounds = fixture.bounds();
	if (!check(selected && fresh &&
					fixture.controller.click(*frame, bounds, draft, forward) == ViewportAction::StaleEpoch &&
					fixture.controller.click(*frame, bounds, draft, miss) == ViewportAction::StaleEpoch &&
					fixture.controller.click(*frame, fresh_bounds, draft, forward) == ViewportAction::StaleEpoch &&
					fixture.controller.click(*fresh, bounds, draft, miss) == ViewportAction::StaleEpoch &&
					fixture.selected(near_id, near_placement, { near_id, 6 }) && restored.matches(fixture.world) &&
					fixture.history.revision() == 3 && fixture.history.current().revision() == draft &&
					fixture.history.undo_count() == 0 && fixture.history.redo_count() == 1,
				"old-epoch frames cannot clear the selection or mutate restored state")) {
		return false;
	}
	return check(fixture.controller.click(*fresh, fresh_bounds, draft, forward) == ViewportAction::Unchanged &&
						fixture.selected(near_id, near_placement, { near_id, 6 }) &&
						fixture.hierarchy.set_local(selected->token, { 0, 1, 0 }) && restored.matches(fixture.world),
			"the fresh repeated hit preserves the existing subtree gesture token");
}

inline bool check_replacement_and_missing_pose() {
	Fixture original;
	Fixture replacement;
	if (!check(original.history.current().spawn(original.world) && replacement.history.current().spawn(replacement.world) &&
					replacement.hierarchy.select(1, far_id, SelectionScope::Subtree),
				"create an independent editor World and controller with equal authored records and revisions")) {
		return false;
	}
	const auto old_frame = original.display();
	const auto old_bounds = original.bounds();
	const auto current = replacement.display();
	const auto bounds = replacement.bounds();
	const auto draft = replacement.history.current().revision();
	const auto prior = replacement.hierarchy.selection();
	const WorldState before(replacement.world);
	if (!check(old_frame && current && prior && old_frame->epoch != current->epoch &&
					old_frame->tick == current->tick && old_bounds.revision == bounds.revision &&
					original.history.current().revision() == draft && original.world.snapshot() == before.records &&
					replacement.controller.click(*old_frame, old_bounds, draft, forward) == ViewportAction::StaleEpoch &&
					replacement.controller.click(*old_frame, old_bounds, draft, miss) == ViewportAction::StaleEpoch &&
					replacement.selected(far_id, far_placement, { far_id, 4 }) && before.matches(replacement.world),
				"the replacement controller rejects old hits and misses despite equal numeric revisions and IDs")) {
		return false;
	}

	// The smaller bounded ID has a valid pose, so it can produce a partial hit
	// before the missing pose is encountered in ID order.
	PresentationFrame missing_pose = *current;
	if (!check(missing_pose.transforms.erase(near_id) == 1 &&
					replacement.controller.click(missing_pose, bounds, draft, forward) == ViewportAction::InvalidPick &&
					replacement.controller.click(missing_pose, bounds, draft, miss) == ViewportAction::InvalidPick &&
					replacement.selected(far_id, far_placement, { far_id, 4 }) && before.matches(replacement.world) &&
					replacement.history.revision() == 1 && replacement.history.current().revision() == draft &&
					replacement.history.undo_count() == 0 && replacement.history.redo_count() == 0,
				"a missing bounded pose rejects the entire hit or miss without selection or authoring mutation") ||
			!check(replacement.controller.click(*current, bounds, draft, forward, 1) == ViewportAction::Unchanged &&
							prior->root.row.id == far_id &&
							replacement.hierarchy.set_local(prior->token, { 0, 1, 0 }) && before.matches(replacement.world),
					"rejected requests and a repeated current hit preserve the original selection token")) {
		return false;
	}

	if (!check(replacement.history.current().publish(replacement.world), "publish the draft after the token probe")) {
		return false;
	}
	const auto recaptured = replacement.display();
	const auto current_bounds = replacement.bounds();
	const WorldState republished(replacement.world);
	return check(recaptured && replacement.controller.click(*recaptured, current_bounds,
						replacement.history.current().revision(), forward) == ViewportAction::Selected &&
						replacement.selected(near_id, near_placement, { near_id }) && republished.matches(replacement.world),
			"fresh input selects the nearest authored row after rejected old and incomplete frames");
}

inline bool check_unmapped_hit() {
	Fixture fixture;
	if (!check(fixture.history.current().spawn(fixture.world) &&
					fixture.world.alive(fixture.world.create(9, { 0, 0, -1 })) &&
					fixture.hierarchy.select(1, far_id),
				"stage a front World entity outside the authored draft")) {
		return false;
	}
	const auto frame = fixture.display();
	auto bounds = fixture.bounds();
	bounds.boxes.emplace(9, cube);
	const WorldState before(fixture.world);
	if (!check(frame && fixture.controller.click(*frame, bounds, 1, forward) == ViewportAction::Unmapped &&
					fixture.selected(far_id, far_placement, { far_id }) && before.matches(fixture.world),
				"an unmapped nearest hit does not fall through to the next authored hit") ||
			!check(fixture.world.destroy(fixture.world.find(9)), "remove the unmapped entity after displaying its frame")) {
		return false;
	}
	const WorldState after(fixture.world);
	return check(fixture.controller.click(*frame, bounds, 1, forward) == ViewportAction::Unmapped &&
						fixture.selected(far_id, far_placement, { far_id }) && after.matches(fixture.world) &&
						fixture.history.revision() == 1 && fixture.history.current().revision() == 1 &&
						fixture.history.undo_count() == 0 && fixture.history.redo_count() == 0,
			"the immutable frame still contains the deleted hit, which cannot change selection or edit state");
}

} // namespace egp::native_world_test::viewport_controller_cases

inline bool run_viewport_controller_cases() {
	using namespace egp::native_world_test::viewport_controller_cases;
	return check_hits_and_clear() && check_stale_frames() && check_replacement_and_missing_pose() && check_unmapped_hit();
}
