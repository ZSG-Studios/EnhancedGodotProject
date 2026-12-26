#pragma once

#include "core/egp_world/inspector.h"
#include "core/egp_world/scene_operations.h"

#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <limits>
#include <map>
#include <set>
#include <utility>

namespace egp::native_world_test::scene_operation_cases {

using namespace documents;

inline constexpr Pin scene_pin{ Doc{ 1 }, 1 };
inline constexpr Pin frame_pin{ Doc{ 2 }, 1 };
inline constexpr Pin lamp_pin{ Doc{ 3 }, 1 };
inline constexpr Instance owner{ 1 };
inline constexpr Object a{ 1 };
inline constexpr Object b{ 2 };
inline constexpr Object c{ 3 };
inline constexpr Placement left{ 10 };
inline constexpr Placement duplicate_left{ 11 };
inline constexpr Placement bulb{ 30 };
inline constexpr Cell cell{ 1 };
inline constexpr Vec3 lamp_override{ 0, 5, 0 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world scene operations: " << description << '\n';
	}
	return condition;
}

inline Scene source_scene() {
	return { scene_pin, owner, {
		{ scene_pin, {
			{ a, {}, { 2, 0, 0 }, "A" }, { b, {}, {}, "B" }, { c, a, { 3, 0, 0 }, "C" },
		}, { { left, frame_pin, c, cell } } },
		{ frame_pin, { { a, {}, { 1, 0, 0 }, "Frame" } }, { { bulb, lamp_pin, a, cell } } },
		{ lamp_pin, { { a, {}, { 0, 1, 0 }, "Lamp" } }, {} },
	} };
}

inline Target lamp_target(Placement placement) {
	return { { owner, { placement, bulb }, a }, Component::transform, Field::local, {} };
}

inline Snapshot original_records() {
	return { { 1, 0, { 2, 0, 0 } }, { 2, 0, {} }, { 3, 1, { 3, 0, 0 } },
		{ 4, 3, { 1, 0, 0 } }, { 5, 4, lamp_override } };
}

inline bool has_id(const SceneCandidate &candidate, const Key &key, StableId id) {
	const auto found = candidate.ids.find(key);
	return found != candidate.ids.end() && found->second == id;
}

inline bool has_lamp_override(const SceneCandidate &candidate, Placement placement) {
	const auto found = candidate.overrides.find(lamp_target(placement));
	return found != candidate.overrides.end() && found->second == lamp_override;
}

inline bool has_original_ids(const SceneCandidate &candidate) {
	return has_id(candidate, { owner, {}, a }, 1) && has_id(candidate, { owner, {}, b }, 2) &&
			has_id(candidate, { owner, {}, c }, 3) && has_id(candidate, { owner, { left }, a }, 4) &&
			has_id(candidate, lamp_target(left).key, 5);
}

inline bool unchanged(const History &history) {
	const Draft &draft = history.current();
	const Scene &scene = draft.scene();
	return history.revision() == 4 && history.undo_count() == 1 && history.redo_count() == 1 &&
			draft.revision() == 2 && draft.conflicts().empty() && scene.entry.revision == 1 &&
			scene.definitions.size() == 3 && scene.definitions[0].nodes.size() == 3 &&
			scene.definitions[0].placements.size() == 1 && scene.definitions[2].nodes.size() == 1 &&
			scene.definitions[2].nodes[0].label == "Lamp" && draft.id(lamp_target(left).key) == StableId{ 5 } &&
			draft.explicit_value(lamp_target(left)) == lamp_override && draft.activation_snapshot() == original_records();
}

inline bool check_duplicate(const SceneCandidate &copy) {
	Snapshot expected = original_records();
	expected.insert(expected.end(), { { 6, 0, { 2, 0, 0 } }, { 7, 6, { 3, 0, 0 } },
		{ 8, 7, { 1, 0, 0 } }, { 9, 8, lamp_override } });
	return copy.revision == 4 && copy.selection_before == 1 && copy.selection_after == 6 &&
			copy.high_water == 9 && copy.records == expected && copy.ids.size() == 9 &&
			has_original_ids(copy) && has_id(copy, { owner, {}, Object{ 4 } }, 6) &&
			has_id(copy, { owner, {}, Object{ 5 } }, 7) && has_id(copy, { owner, { duplicate_left }, a }, 8) &&
			has_id(copy, lamp_target(duplicate_left).key, 9) &&
			copy.overrides.size() == 2 && has_lamp_override(copy, left) && has_lamp_override(copy, duplicate_left) &&
			copy.scene.entry.revision == 2 && copy.scene.definitions.size() == 3 &&
			copy.scene.definitions[0].nodes.size() == 5 && copy.scene.definitions[0].placements.size() == 2 &&
			copy.scene.definitions[0].placements[1].parent == Object{ 5 } &&
			copy.scene.definitions[0].placements[1].source.revision == frame_pin.revision;
}

inline bool check_staging() {
	History history{ Draft(source_scene()) };
	if (!check(history.commit(1, { Property{ lamp_target(left), {}, lamp_override } }) &&
					history.commit(2, { Rename{ lamp_pin, a, "Redo marker" } }) &&
					history.undo(3) && unchanged(history), "stage fixture with a nested override and a retained redo entry")) {
		return false;
	}

	const auto duplicated = stage_scene(history, 4, 1, DuplicateSubtree{});
	if (!check(duplicated && check_duplicate(*duplicated) && unchanged(history),
				"branch staging preserves survivor IDs and remaps copied parents, nested placement and override")) {
		return false;
	}
	const auto placement = stage_scene(history, 4, 4, DuplicateSubtree{});
	Snapshot duplicated_placement = original_records();
	duplicated_placement.insert(duplicated_placement.end(), { { 6, 3, { 1, 0, 0 } }, { 7, 6, lamp_override } });
	if (!check(placement && placement->selection_before == 4 && placement->selection_after == 6 &&
					placement->records == duplicated_placement && placement->high_water == 7 &&
					placement->ids.size() == 7 && has_original_ids(*placement) &&
					has_id(*placement, { owner, { duplicate_left }, a }, 6) &&
					has_id(*placement, lamp_target(duplicate_left).key, 7) && has_lamp_override(*placement, duplicate_left) &&
					unchanged(history), "duplicating an entire scene-owned placement retains its attachment")) {
		return false;
	}

	const auto removed = stage_scene(history, 4, 3, DeleteSubtree{});
	if (!check(removed && removed->selection_before == 3 && removed->selection_after == 1 &&
					removed->high_water == 5 && removed->records == Snapshot{ { 1, 0, { 2, 0, 0 } }, { 2, 0, {} } } &&
					removed->ids.size() == 2 && has_id(*removed, { owner, {}, a }, 1) &&
					has_id(*removed, { owner, {}, b }, 2) && removed->overrides.empty() &&
					removed->scene.definitions.size() == 1 && removed->scene.definitions[0].placements.empty() && unchanged(history),
				"deleting the last placement with its scene parent prunes unused definitions and keeps the allocation floor")) {
		return false;
	}

	const auto inserted = stage_scene(history, 4, 2, InsertNode{ { 4, 0, 0 }, "New child" }, 40);
	Snapshot with_child = original_records();
	with_child.push_back({ 41, 2, { 4, 0, 0 } });
	if (!check(inserted && inserted->selection_before == 2 && inserted->selection_after == 41 &&
					inserted->high_water == 41 && inserted->records == with_child && inserted->ids.size() == 6 &&
					has_original_ids(*inserted) && has_id(*inserted, { owner, {}, Object{ 4 } }, 41) &&
					has_lamp_override(*inserted, left) && unchanged(history),
				"insertion ahead of prefab keys preserves existing IDs and allocates above the caller reservation")) {
		return false;
	}

	const double infinity = std::numeric_limits<double>::infinity();
	const auto max_id = std::numeric_limits<StableId>::max();
	if (!check(!stage_scene(history, 3, 1, DuplicateSubtree{}) &&
					!stage_scene(history, 4, 99, DeleteSubtree{}) &&
					!stage_scene(history, 4, 5, DeleteSubtree{}) &&
					!stage_scene(history, 4, 4, InsertNode{ {}, "Inside shared prefab" }) &&
					!stage_scene(history, 4, 0, InsertNode{ { infinity, 0, 0 }, "Invalid" }) &&
					!stage_scene(history, 4, 1, DuplicateSubtree{}, max_id - 2) && unchanged(history),
				"stale, conflicting, invalid and partly exhausted candidates are rejected without changing active state")) {
		return false;
	}
	const auto retried = stage_scene(history, 4, 1, DuplicateSubtree{});
	return check(retried && check_duplicate(*retried) && unchanged(history),
				   "staging after rejection repeats the exact allocation and hierarchy without consuming IDs") &&
			check(history.redo(4) && history.revision() == 5 && history.undo_count() == 2 && history.redo_count() == 0 &&
							history.current().scene().definitions[2].nodes[0].label == "Redo marker" &&
							history.current().activation_snapshot() == original_records(),
					"the pre-existing nonstructural redo remains available after staging and rejection");
}

inline bool check_committed_records(const History &history, const SceneCandidate &candidate) {
	const Draft &draft = history.current();
	if (draft.activation_snapshot() != candidate.records || draft.scene().entry.revision != candidate.scene.entry.revision ||
			draft.explicit_value(lamp_target(left)) != lamp_override ||
			draft.explicit_value(lamp_target(duplicate_left)) != lamp_override) {
		return false;
	}
	for (const auto &[key, id] : candidate.ids) {
		if (draft.id(key) != id) {
			return false;
		}
	}
	World world;
	if (!draft.spawn(world) || world.snapshot() != candidate.records || world.events().size() != candidate.records.size()) {
		return false;
	}
	std::set<StableId> emitted;
	for (const Event &event : world.events()) {
		const auto record = std::find_if(candidate.records.begin(), candidate.records.end(),
				[&](const Record &value) { return value.id == event.id; });
		if (event.kind != EventKind::Created || record == candidate.records.end() || event.parent != record->parent ||
				(event.parent && !emitted.contains(event.parent)) || !emitted.insert(event.id).second) {
			return false;
		}
	}
	return true;
}

inline bool check_structural_commit() {
	History history{ Draft(source_scene()) };
	History foreign{ Draft(source_scene()) };
	const Property override_lamp{ lamp_target(left), {}, lamp_override };
	if (!check(history.commit(1, { override_lamp }) && foreign.commit(1, { override_lamp }),
				"stage matching local and foreign histories")) {
		return false;
	}
	const auto candidate = stage_scene(history, 2, 1, DuplicateSubtree{});
	const auto foreign_candidate = stage_scene(foreign, 2, 1, DuplicateSubtree{});
	if (!check(candidate && foreign_candidate && !history.commit_bound_scene(2, *foreign_candidate) &&
					history.revision() == 2 && history.undo_count() == 1 && history.redo_count() == 0 &&
					history.current().activation_snapshot() == original_records(),
				"reject an otherwise matching candidate from a different History owner") ||
			!check(history.commit_bound_scene(2, *candidate) && history.revision() == 3 &&
							history.undo_count() == 2 && history.redo_count() == 0 &&
							check_committed_records(history, *candidate),
					"commit the whole subtree once with exact candidate IDs and parent-before-child creation events")) {
		return false;
	}

	World published;
	World refuses_nonempty(0);
	const auto blocked_epoch = refuses_nonempty.epoch();
	const auto blocked_hash = refuses_nonempty.state_hash();
	if (!check(history.current().publish(published) && published.snapshot() == candidate->records &&
					published.parent(published.find(7)) == published.find(6) &&
					published.parent(published.find(8)) == published.find(7) &&
					published.parent(published.find(9)) == published.find(8),
				"World publication preserves the committed subtree links") ||
			!check(!history.current().publish(refuses_nonempty) && refuses_nonempty.epoch() == blocked_epoch &&
							refuses_nonempty.state_hash() == blocked_hash && refuses_nonempty.snapshot().empty() &&
							refuses_nonempty.events().empty() && history.revision() == 3 && history.undo_count() == 2 &&
							history.redo_count() == 0 && check_committed_records(history, *candidate),
					"failed World publication changes neither its destination nor the committed authoring state") ||
			!check(history.undo(3) && history.revision() == 4 && history.undo_count() == 1 &&
							history.redo_count() == 1 && history.current().activation_snapshot() == original_records() &&
							!history.current().id(lamp_target(duplicate_left).key) &&
							!history.current().explicit_value(lamp_target(duplicate_left)),
					"one undo removes the entire copy and its override")) {
		return false;
	}

	const auto branch = stage_scene(history, 4, 2, InsertNode{ {}, "Branch child" });
	if (!check(!history.commit_bound_scene(2, *candidate) && !history.commit_bound_scene(4, *candidate) &&
					branch && branch->selection_after == 10 && branch->high_water == 10 &&
					has_original_ids(*branch) && branch->records.back() == Record{ 10, 2, {} } &&
					history.revision() == 4 && history.undo_count() == 1 && history.redo_count() == 1 &&
					history.current().activation_snapshot() == original_records(),
				"undo keeps the allocation floor and stale candidates preserve redo")) {
		return false;
	}
	return check(history.redo(4) && history.revision() == 5 && history.undo_count() == 2 &&
						history.redo_count() == 0 && check_committed_records(history, *candidate),
			"one redo restores all of the original copy's IDs, parent edges and override");
}

inline bool named_sibling_bindings(History &history) {
	const auto tree = Inspector(history).hierarchy();
	if (!tree || tree->revision != history.revision()) {
		return false;
	}
	const std::array<std::pair<StableId, Object>, 3> expected{
		std::pair{ StableId{ 90 }, a }, std::pair{ StableId{ 7 }, b }, std::pair{ StableId{ 101 }, Object{ 4 } },
	};
	std::size_t index = 0;
	for (const HierarchyRow &row : tree->rows) {
		if (row.parent) {
			continue;
		}
		if (index == expected.size()) {
			return false;
		}
		const auto [id, object] = expected[index];
		if (row.label != "Repeated sibling" || row.depth != 0 || row.id != id ||
				row.key.scene != owner || !row.key.path.empty() || row.key.object != object ||
				row.membership.order != index || history.current().id(row.key) != id) {
			return false;
		}
		++index;
	}
	return index == expected.size();
}

inline bool check_exact_structural_bindings() {
	const std::map<Key, StableId> bindings{
		{ { owner, {}, a }, 90 }, { { owner, {}, b }, 7 }, { { owner, {}, c }, 42 },
		{ { owner, { left }, a }, 17 }, { lamp_target(left).key, 63 },
	};
	Scene imported = source_scene();
	imported.definitions[0].nodes[0].label = "Repeated sibling";
	imported.definitions[0].nodes[1].label = "Repeated sibling";
	const auto draft = Draft::rehydrate(std::move(imported), bindings, {}, 100);
	if (!check(draft && draft->high_water() == 100 && draft->id({ owner, {}, a }) == StableId{ 90 } &&
					draft->id({ owner, {}, b }) == StableId{ 7 } && draft->id(lamp_target(left).key) == StableId{ 63 },
				"rehydrate arbitrary bindings with an allocation floor above the largest live ID")) {
		return false;
	}
	History history{ *draft };
	const Vec3 variant_value{ 0, 7, 0 };
	const Operation override_edit = Property{ lamp_target(left), {}, variant_value };
	const Snapshot initial{
		{ 7, 0, {} }, { 17, 42, { 1, 0, 0 } }, { 42, 90, { 3, 0, 0 } },
		{ 63, 17, variant_value }, { 90, 0, { 2, 0, 0 } },
	};
	if (!check(history.commit(1, { override_edit }) && history.current().activation_snapshot() == initial,
				"a Property operation variant sets the nested override without renumbering arbitrary bindings")) {
		return false;
	}

	const auto copy = stage_scene(history, 2, 90, DuplicateSubtree{});
	Snapshot copied_records = initial;
	copied_records.insert(copied_records.end(), { { 101, 0, { 2, 0, 0 } }, { 102, 101, { 3, 0, 0 } },
		{ 103, 102, { 1, 0, 0 } }, { 104, 103, variant_value } });
	const Target copied_lamp = lamp_target(duplicate_left);
	if (!check(copy && copy->selection_before == 90 && copy->selection_after == 101 && copy->high_water == 104 &&
					copy->records == copied_records && history.commit_bound_scene(2, *copy) &&
					history.revision() == 3 && history.undo_count() == 2 && history.current().high_water() == 104 &&
					history.current().activation_snapshot() == copied_records &&
					history.current().id(copied_lamp.key) == StableId{ 104 } &&
					history.current().explicit_value(copied_lamp) == variant_value && named_sibling_bindings(history),
				"exact subtree commit preserves sparse parents and copies the variant-applied override")) {
		return false;
	}

	const auto removed = stage_scene(history, 3, 42, DeleteSubtree{});
	const Snapshot surviving{
		{ 7, 0, {} }, { 90, 0, { 2, 0, 0 } }, { 101, 0, { 2, 0, 0 } },
		{ 102, 101, { 3, 0, 0 } }, { 103, 102, { 1, 0, 0 } }, { 104, 103, variant_value },
	};
	if (!check(removed && removed->selection_before == 42 && removed->selection_after == 90 &&
					removed->records == surviving && removed->high_water == 104 &&
					history.commit_bound_scene(3, *removed) && history.revision() == 4 && history.undo_count() == 3 &&
					history.current().activation_snapshot() == surviving &&
					!history.current().id(lamp_target(left).key) && !history.current().explicit_value(lamp_target(left)) &&
					history.current().explicit_value(copied_lamp) == variant_value,
				"deletion commits with nonconsecutive survivors and removes only the deleted branch override") ||
			!check(history.undo(4) && history.revision() == 5 && history.undo_count() == 2 &&
							history.redo_count() == 1 && history.current().activation_snapshot() == copied_records &&
							history.current().high_water() == 104 &&
							history.current().id(lamp_target(left).key) == StableId{ 63 } &&
							history.current().explicit_value(lamp_target(left)) == variant_value &&
							history.current().explicit_value(copied_lamp) == variant_value,
					"one undo restores the exact deleted IDs, parent edges and both instance overrides")) {
		return false;
	}

	if (!check(named_sibling_bindings(history) &&
					history.redo(5) && history.revision() == 6 && history.undo_count() == 3 && history.redo_count() == 0 &&
					history.current().activation_snapshot() == surviving && named_sibling_bindings(history) &&
					history.undo(6) && history.revision() == 7 && history.undo_count() == 2 && history.redo_count() == 1 &&
					history.current().activation_snapshot() == copied_records && named_sibling_bindings(history) &&
					history.redo(7) && history.revision() == 8 && history.undo_count() == 3 && history.redo_count() == 0 &&
					history.current().activation_snapshot() == surviving && named_sibling_bindings(history),
				"two delete undo/redo passes preserve authored order and distinct bindings for identical sibling names") ||
			!check(history.undo(8) && history.revision() == 9 && history.undo_count() == 2 && history.redo_count() == 1 &&
						history.current().activation_snapshot() == copied_records && named_sibling_bindings(history),
					"return to the restored branch point with the deletion still redoable")) {
		return false;
	}

	const auto branch = stage_scene(history, 9, 7, InsertNode{ { 1, 2, 3 }, "First branch" });
	Snapshot first_branch = copied_records;
	first_branch.push_back({ 105, 7, { 1, 2, 3 } });
	if (!check(branch && branch->selection_after == 105 && branch->records == first_branch &&
					history.commit_bound_scene(9, *branch) && history.current().activation_snapshot() == branch->records &&
					history.current().high_water() == 105 && history.redo_count() == 0 &&
					!history.redo(10) && history.revision() == 10 && named_sibling_bindings(history) && history.undo(10) &&
					history.current().activation_snapshot() == copied_records && history.current().high_water() == 104 &&
					named_sibling_bindings(history),
				"an insertion uses 105; undo restores the saved draft without releasing the timeline ID floor")) {
		return false;
	}
	const auto next = stage_scene(history, 11, 7, InsertNode{ { 3, 2, 1 }, "Second branch" });
	Snapshot second_branch = copied_records;
	second_branch.push_back({ 106, 7, { 3, 2, 1 } });
	return check(next && next->selection_after == 106 && next->high_water == 106 && next->records == second_branch &&
						history.commit_bound_scene(11, *next) && history.revision() == 12 && history.undo_count() == 3 &&
						history.current().activation_snapshot() == next->records && history.redo_count() == 0 &&
						!history.redo(12) && history.revision() == 12 && named_sibling_bindings(history) &&
						history.current().explicit_value(lamp_target(left)) == variant_value &&
						history.current().explicit_value(copied_lamp) == variant_value,
			"the next branch allocates 106 deterministically and preserves restored sparse bindings and overrides");
}

inline bool check_authoring_conflict() {
	Draft draft(source_scene());
	const Target absent{ { owner, {}, Object{ 99 } }, Component::transform, Field::local, {} };
	if (!check(draft.apply({ 1, absent, {}, lamp_override }).has_value() && draft.conflicts().size() == 1,
				"the rejection fixture has an unresolved authoring override")) {
		return false;
	}
	History history{ draft };
	return check(!stage_scene(history, 1, 1, DuplicateSubtree{}) && !stage_scene(history, 1, 1, DeleteSubtree{}) &&
						!stage_scene(history, 1, 0, InsertNode{ {}, "Root" }) && history.revision() == 1 &&
						history.undo_count() == 0 && history.redo_count() == 0 && history.current().revision() == draft.revision() &&
						history.current().scene().entry.revision == scene_pin.revision &&
						history.current().id({ owner, {}, a }) == StableId{ 1 } &&
						history.current().explicit_value(absent) == lamp_override &&
						history.current().conflicts().size() == 1 &&
						history.current().conflicts()[0].reason == ConflictReason::MissingObject,
			"an unresolved conflict rejects all structural commands and retains the conflict and draft state");
}

} // namespace egp::native_world_test::scene_operation_cases

inline bool run_scene_operation_cases() {
	using namespace egp::native_world_test::scene_operation_cases;
	return check_staging() && check_authoring_conflict() && check_structural_commit() && check_exact_structural_bindings();
}
