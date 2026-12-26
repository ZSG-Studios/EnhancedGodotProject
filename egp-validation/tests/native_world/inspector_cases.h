#pragma once

#include "core/egp_world/inspector.h"
#include "core/egp_world/play_session.h"

#include <iostream>
#include <limits>
#include <optional>
#include <vector>

namespace egp::native_world_test::inspector_cases {

using namespace documents;

inline constexpr Pin scene_pin{ Doc{ 1 }, 1 };
inline constexpr Pin frame_pin{ Doc{ 2 }, 1 };
inline constexpr Pin lamp_pin{ Doc{ 3 }, 1 };
inline constexpr Instance instance{ 1 };
inline constexpr Object root{ 1 };
inline constexpr Placement left{ 10 };
inline constexpr Placement right{ 20 };
inline constexpr Placement lamp{ 30 };
inline constexpr Cell west{ 1 };
inline constexpr Cell east{ 2 };
inline constexpr Vec3 inherited{ 0, 3, 0 };
inline constexpr Vec3 edited{ 0, 5, 0 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world inspector: " << description << '\n';
	}
	return condition;
}

inline Scene fixture_scene() {
	return { scene_pin, instance, {
		{ scene_pin, {}, { { right, frame_pin, {}, east }, { left, frame_pin, {}, west } } },
		{ frame_pin, { { root, {}, { 2, 0, 0 }, "Frame" } }, { { lamp, lamp_pin, root, west } } },
		{ lamp_pin, { { root, {}, inherited, "Lamp" } }, {} },
	} };
}

inline bool check_row(const HierarchyRow &row, StableId id, StableId parent, std::size_t depth,
		const std::vector<Placement> &path, Pin pin, const char *label, Cell cell, std::size_t order) {
	return row.id == id && row.parent == parent && row.depth == depth &&
			row.key.scene == instance && row.key.path == path && row.key.object == root &&
			row.pin.doc == pin.doc && row.pin.revision == pin.revision && row.label == label &&
			row.membership.owner == instance && row.membership.placed_root == (parent ? parent : id) &&
			row.membership.cell == cell && row.membership.order == order;
}

inline bool check_view(const InspectorView &view, Placement branch, std::optional<Vec3> explicit_value) {
	return view.row.id == (branch == left ? 2 : 4) && view.target.key.scene == instance &&
			view.target.key.path == std::vector<Placement>{ branch, lamp } && view.target.key.object == root &&
			view.target.component == Component::transform && view.target.field == Field::local &&
			!view.target.element && view.row.inherited == inherited && view.inherited == inherited &&
			view.explicit_value == explicit_value && view.effective == explicit_value.value_or(inherited);
}

inline bool check_draft(const History &history, std::optional<Vec3> left_override) {
	const Target left_target{ { instance, { left, lamp }, root }, Component::transform, Field::local, {} };
	const Target right_target{ { instance, { right, lamp }, root }, Component::transform, Field::local, {} };
	const Snapshot expected{
		{ 1, 0, { 2, 0, 0 } }, { 2, 1, left_override.value_or(inherited) },
		{ 3, 0, { 2, 0, 0 } }, { 4, 3, inherited },
	};
	World copy;
	const Draft &draft = history.current();
	return draft.conflicts().empty() && draft.id(left_target.key) == StableId{ 2 } &&
			draft.id(right_target.key) == StableId{ 4 } && draft.explicit_value(left_target) == left_override &&
			!draft.explicit_value(right_target) && draft.spawn(copy) && copy.snapshot() == expected;
}

inline bool check_inspector_history() {
	History history{ Draft(fixture_scene()) };
	Inspector inspector(history);
	const auto tree = inspector.hierarchy();
	if (!check(tree && tree->revision == 1 && tree->conflicts.empty() && tree->rows.size() == 4 &&
					!inspector.inspect(), "the initial hierarchy has four rows and no selection")) {
		return false;
	}
	const auto &rows = tree->rows;
	if (!check(check_row(rows[0], 3, 0, 0, { right }, frame_pin, "Frame", east, 0) &&
					check_row(rows[1], 4, 3, 1, { right, lamp }, lamp_pin, "Lamp", east, 0) &&
					check_row(rows[2], 1, 0, 0, { left }, frame_pin, "Frame", west, 1) &&
					check_row(rows[3], 2, 1, 1, { left, lamp }, lamp_pin, "Lamp", west, 0),
				"preorder follows authored placement order, typed keys, pins and inherited membership") ||
			!check(inspector.select(1, 2), "select the left nested lamp")) {
		return false;
	}

	PlaySession play;
	auto &runtime = play.runtime();
	if (!check(play.start(history), "start isolated Play from the original draft")) {
		return false;
	}
	const auto epoch = runtime.epoch();
	const auto runtime_only = runtime.create(epoch, 9, {}, runtime.find(2));
	const Snapshot runtime_expected{
		{ 1, 0, { 2, 0, 0 } }, { 2, 1, inherited }, { 3, 0, { 2, 0, 0 } }, { 4, 3, inherited }, { 9, 2, {} },
	};
	if (!check(runtime.alive(runtime_only) && runtime.snapshot() == runtime_expected &&
					history.revision() == 1 && history.undo_count() == 0 && history.redo_count() == 0 &&
					check_draft(history, {}), "running Play changes do not enter the authoring draft or history")) {
		return false;
	}

	const auto first = inspector.inspect();
	if (!check(first && check_view(*first, left, {}), "the selected lamp inherits a typed translation") ||
			!check(inspector.select(1, 4) && inspector.select(1, 2), "switch away and reselect at the same revision") ||
			!check(!inspector.set_local(first->token, edited), "a token from the earlier selection is stale")) {
		return false;
	}
	const auto selected = inspector.inspect();
	Inspector peer(history);
	if (!check(selected && peer.select(1, 2) && !peer.set_local(selected->token, edited) &&
					history.revision() == 1 && history.undo_count() == 0 && history.redo_count() == 0 &&
					check_draft(history, {}), "a token cannot edit through another inspector or disturb the original draft") ||
			!check(inspector.set_local(selected->token, edited), "set the selected instance override")) {
		return false;
	}

	const auto value = inspector.inspect();
	const Vec3 invalid{ 0, std::numeric_limits<double>::infinity(), 0 };
	if (!check(value && check_view(*value, left, edited) && !inspector.select(1, 4) &&
					!inspector.select(2, 99) && !inspector.clear_local(selected->token) &&
					!inspector.set_local(value->token, invalid) && !inspector.set_local(value->token, edited) &&
					history.revision() == 2 && history.undo_count() == 1 && history.redo_count() == 0 &&
					check_draft(history, edited),
				"stale or missing selections, stale tokens and invalid or no-op edits preserve the draft and cursor")) {
		return false;
	}
	const auto retained = inspector.inspect();
	if (!check(retained && check_view(*retained, left, edited) && inspector.select(2, 4),
				"failed selections retain the edited row, then a fresh selection can inspect its sibling")) {
		return false;
	}
	const auto sibling = inspector.inspect();
	if (!check(sibling && check_view(*sibling, right, {}) && inspector.select(2, 2),
				"the other prefab placement still inherits its default")) {
		return false;
	}
	const auto before_rename = inspector.inspect();
	if (!check(before_rename && history.commit(2, { Rename{ lamp_pin, root, "Reading lamp" } }) &&
					!inspector.clear_local(before_rename->token),
				"another history edit invalidates a previously current inspector token")) {
		return false;
	}
	const auto renamed = inspector.inspect();
	const auto refreshed = inspector.hierarchy();
	if (!check(renamed && refreshed && refreshed->revision == 3 && refreshed->rows.size() == 4 &&
					refreshed->rows[1].label == "Reading lamp" && refreshed->rows[3].label == "Reading lamp" &&
					rows[1].label == "Lamp" && rows[3].label == "Lamp" && check_view(*renamed, left, edited) &&
					check_draft(history, edited),
				"both labels refresh, the old tree remains owned, and the nested override survives") ||
			!check(inspector.clear_local(renamed->token), "clear the selected nested override")) {
		return false;
	}

	const auto cleared = inspector.inspect();
	if (!check(cleared && check_view(*cleared, left, {}) && check_draft(history, {}) && inspector.undo(4),
				"clear restores inheritance and undo restores the override")) {
		return false;
	}
	const auto undone = inspector.inspect();
	if (!check(undone && check_view(*undone, left, edited) && check_draft(history, edited) &&
					history.revision() == 5 && history.undo_count() == 2 && history.redo_count() == 1 &&
					!inspector.set_local(cleared->token, edited) && inspector.redo(5),
				"undo keeps the selected stable key and rejects the superseded token before redo")) {
		return false;
	}
	const auto redone = inspector.inspect();
	if (!check(redone && check_view(*redone, left, {}) && check_draft(history, {}) &&
					history.revision() == 6 && history.undo_count() == 3 && history.redo_count() == 0,
				"redo returns to inherited content and the expected history cursor")) {
		return false;
	}
	inspector.clear();
	return check(!inspector.inspect() && !inspector.set_local(redone->token, edited) &&
						history.revision() == 6 && history.undo_count() == 3 && history.redo_count() == 0 &&
						check_draft(history, {}),
				   "explicit deselection revokes the last token without editing") &&
			check(runtime.epoch() == epoch && play.source_revision() == 1 && runtime.snapshot() == runtime_expected &&
							runtime.alive(runtime_only) && play.cancel(epoch) && check_draft(history, {}),
					"inspector transactions and cancellation never write through the running Play snapshot");
}

} // namespace egp::native_world_test::inspector_cases

inline bool run_inspector_cases() {
	return egp::native_world_test::inspector_cases::check_inspector_history();
}
