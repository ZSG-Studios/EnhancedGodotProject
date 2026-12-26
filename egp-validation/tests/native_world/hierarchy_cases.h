#pragma once

#include "core/egp_world/hierarchy.h"

#include <cstddef>
#include <cstdint>
#include <iostream>
#include <optional>
#include <vector>

namespace egp::native_world_test::hierarchy_cases {

using namespace documents;

inline constexpr Pin scene_pin{ Doc{ 1 }, 1 };
inline constexpr Instance instance{ 1 };
inline constexpr Object a{ 1 };
inline constexpr Object b{ 2 };
inline constexpr Object c{ 3 };
inline constexpr Object d{ 4 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world hierarchy: " << description << '\n';
	}
	return condition;
}

inline bool cursor(const History &history, std::uint64_t version, std::size_t undo, std::size_t redo) {
	return history.revision() == version && history.undo_count() == undo && history.redo_count() == redo;
}

inline bool scene_pose(const History &history, StableId parent, double local_c, double local_d,
		double world_c, double world_d, std::optional<Vec3> override_c = {}, std::optional<Vec3> override_d = {}) {
	const Draft &draft = history.current();
	const Target c_target{ { instance, {}, c }, Component::transform, Field::local, {} };
	const Target d_target{ { instance, {}, d }, Component::transform, Field::local, {} };
	World projected;
	const Snapshot records{
		{ 1, 0, { 2, 0, 0 } }, { 2, 0, { 7, 0, 0 } },
		{ 3, parent, { local_c, 0, 0 } }, { 4, 3, { local_d, 0, 0 } },
	};
	return draft.id(c_target.key) == StableId{ 3 } && draft.id(d_target.key) == StableId{ 4 } &&
			draft.explicit_value(c_target) == override_c && draft.explicit_value(d_target) == override_d &&
			draft.conflicts().empty() && draft.spawn(projected) && projected.snapshot() == records &&
			projected.world_position(projected.find(3)) == Vec3{ world_c, 0, 0 } &&
			projected.world_position(projected.find(4)) == Vec3{ world_d, 0, 0 };
}

inline bool check_scene_gestures() {
	const Scene input{ scene_pin, instance, { { scene_pin, {
		{ a, {}, { 2, 0, 0 }, "A" }, { b, {}, { 7, 0, 0 }, "B" },
		{ c, a, { 3, 0, 0 }, "C" }, { d, c, { 1, 0, 0 }, "D" },
	}, {} } } };
	History history{ Draft(input) };
	HierarchyController hierarchy(history);
	const std::vector<StableId> cd{ 3, 4 };
	const Vec3 compensate{ -2, 0, 0 };
	const Vec3 batch_value{ 8, 0, 0 };

	if (!check(!hierarchy.selection() && hierarchy.select(1, 3), "select only the root node by default")) {
		return false;
	}
	const auto single = hierarchy.selection();
	if (!check(single && single->ids == std::vector<StableId>{ 3 } &&
					!hierarchy.reparent(single->token, 3, Preserve::Local) &&
					!hierarchy.reparent(single->token, 4, Preserve::Local) &&
					hierarchy.select(1, 3, SelectionScope::Subtree),
				"node scope rejects self and descendant drops, then switches to subtree scope") ||
			!check(!hierarchy.set_local(single->token, batch_value) && cursor(history, 1, 0, 0) &&
							scene_pose(history, 1, 3, 1, 5, 6),
					"rescoping the same row revokes its previous token without modifying content")) {
		return false;
	}
	const auto before = hierarchy.selection();
	if (!check(before && before->ids == cd && before->root.row.parent == 1 &&
					hierarchy.reparent(before->token, 2, Preserve::World) && cursor(history, 2, 1, 0) &&
					scene_pose(history, 2, -2, 1, 5, 6, compensate),
				"world-preserving reparent creates one local correction and preserves both world poses") ||
			!check(!hierarchy.reparent(before->token, 1, Preserve::Local) && hierarchy.undo(2) &&
							scene_pose(history, 1, 3, 1, 5, 6),
					"the old drag token is revoked and undo restores the parent and absent override")) {
		return false;
	}
	const auto restored = hierarchy.selection();
	if (!check(restored && restored->ids == cd && restored->root.row.parent == 1 &&
					!restored->root.explicit_value && !hierarchy.select(2, 2) &&
					!hierarchy.reparent(restored->token, 4, Preserve::World) &&
					!hierarchy.reparent(restored->token, 99, Preserve::Local) &&
					cursor(history, 3, 0, 1) && scene_pose(history, 1, 3, 1, 5, 6),
				"stale selection and invalid destinations preserve selection, content and the redo lane") ||
			!check(hierarchy.redo(3) && cursor(history, 4, 1, 0) &&
							scene_pose(history, 2, -2, 1, 5, 6, compensate) && hierarchy.undo(4),
					"reparent redo restores the compensating override and can be undone")) {
		return false;
	}
	const auto branch = hierarchy.selection();
	if (!check(branch && branch->ids == cd && hierarchy.reparent(branch->token, 2, Preserve::Local) &&
					cursor(history, 6, 1, 0) && scene_pose(history, 2, 3, 1, 10, 11),
				"local-preserving reparent keeps authored locals and drops the prior redo branch")) {
		return false;
	}
	const auto moved = hierarchy.selection();
	if (!check(moved && moved->ids == cd && moved->root.row.parent == 2 &&
					hierarchy.set_local(moved->token, batch_value) && cursor(history, 7, 2, 0) &&
					scene_pose(history, 2, 8, 8, 15, 23, batch_value, batch_value),
				"one subtree transaction sets explicit locals for the root and its descendant")) {
		return false;
	}
	const auto edited = hierarchy.selection();
	if (!check(edited && !hierarchy.set_local(edited->token, batch_value) &&
					cursor(history, 7, 2, 0) && scene_pose(history, 2, 8, 8, 15, 23, batch_value, batch_value) &&
					hierarchy.undo(7) && scene_pose(history, 2, 3, 1, 10, 11) &&
					!hierarchy.clear_local(edited->token) && hierarchy.redo(8) &&
					scene_pose(history, 2, 8, 8, 15, 23, batch_value, batch_value),
				"same-value gesture is a no-op and undo/redo restore both explicit values together")) {
		return false;
	}
	const auto reapplied = hierarchy.selection();
	if (!check(reapplied && hierarchy.clear_local(reapplied->token) && cursor(history, 10, 3, 0) &&
					scene_pose(history, 2, 3, 1, 10, 11) && hierarchy.select(10, 2, SelectionScope::Subtree),
				"clearing the subtree restores both inherited locals and permits selecting its parent")) {
		return false;
	}

	const auto parent_selection = hierarchy.selection();
	if (!check(parent_selection && parent_selection->ids == std::vector<StableId>{ 2, 3, 4 } &&
					history.commit(10, { Reparent{ parent_selection->root.row.pin, c, b, a, Preserve::Local } }),
				"another history writer reparents the selected ancestor's subtree out from underneath it")) {
		return false;
	}
	const auto reduced = hierarchy.selection();
	if (!check(reduced && reduced->ids == std::vector<StableId>{ 2 } && !hierarchy.clear_local(parent_selection->token) &&
					scene_pose(history, 1, 3, 1, 5, 6) && hierarchy.undo(11),
				"the subtree shrinks on refresh and an external edit invalidates the old gesture")) {
		return false;
	}
	const auto expanded = hierarchy.selection();
	if (!check(expanded && expanded->ids == parent_selection->ids && cursor(history, 12, 3, 1) &&
					scene_pose(history, 2, 3, 1, 10, 11),
				"undo restores the subtree membership seen by the same selected root")) {
		return false;
	}
	hierarchy.clear();
	return check(!hierarchy.selection() && !hierarchy.set_local(expanded->token, batch_value) &&
						cursor(history, 12, 3, 1) && scene_pose(history, 2, 3, 1, 10, 11),
			"clearing selection revokes the gesture without moving the cursor");
}

inline bool check_prefab_placement_boundary() {
	const Pin prefab{ Doc{ 2 }, 1 };
	const Placement left{ 10 };
	const Placement right{ 20 };
	const Cell cell{ 1 };
	const Scene input{ scene_pin, instance, {
		{ scene_pin, {}, { { left, prefab, {}, cell }, { right, prefab, {}, cell } } },
		{ prefab, {
			{ a, {}, {}, "Root" }, { b, a, { 2, 0, 0 }, "A" },
			{ c, a, { 7, 0, 0 }, "B" }, { d, b, { 3, 0, 0 }, "Child" },
		}, {} },
	} };
	History history{ Draft(input) };
	HierarchyController hierarchy(history);
	const Target left_child{ { instance, { left }, d }, Component::transform, Field::local, {} };
	const Target right_child{ { instance, { right }, d }, Component::transform, Field::local, {} };
	const Target right_destination{ { instance, { right }, c }, Component::transform, Field::local, {} };
	if (!check(history.commit(1, { Property{ right_destination, {}, Vec3{ 8, 0, 0 } } }) &&
					hierarchy.select(2, 4), "select the left child with a destination override in the right instance")) {
		return false;
	}
	const auto selection = hierarchy.selection();
	World before;
	World rejected;
	if (!check(selection && history.current().spawn(before) &&
					!hierarchy.reparent(selection->token, 8, Preserve::Local) &&
					!hierarchy.reparent(selection->token, 7, Preserve::World) &&
					history.current().spawn(rejected) && rejected.snapshot() == before.snapshot() &&
					cursor(history, 2, 1, 0), "cross-placement targets are rejected, including the same definition object")) {
		return false;
	}
	World moved;
	if (!check(hierarchy.reparent(selection->token, 3, Preserve::World), "a same-placement gesture edits the shared definition")) {
		return false;
	}
	const Draft &reparented = history.current();
	return check(reparented.spawn(moved) && reparented.id(left_child.key) == StableId{ 4 } &&
						reparented.id(right_child.key) == StableId{ 8 } &&
						reparented.explicit_value(left_child) == Vec3{ -2, 0, 0 } &&
						reparented.explicit_value(right_child) == Vec3{ -3, 0, 0 } &&
						reparented.explicit_value(right_destination) == Vec3{ 8, 0, 0 } &&
						moved.parent(moved.find(4)) == moved.find(3) && moved.parent(moved.find(8)) == moved.find(7) &&
						moved.world_position(moved.find(4)) == Vec3{ 5, 0, 0 } && moved.world_position(moved.find(8)) == Vec3{ 5, 0, 0 } &&
						cursor(history, 3, 2, 0),
			"shared reparent preserves both world poses with separate placement-local compensation");
}

} // namespace egp::native_world_test::hierarchy_cases

inline bool run_hierarchy_cases() {
	using namespace egp::native_world_test::hierarchy_cases;
	return check_scene_gestures() && check_prefab_placement_boundary();
}
