#pragma once

#include "core/egp_world/manipulation.h"

#include <cstddef>
#include <cstdint>
#include <iostream>
#include <limits>
#include <optional>
#include <vector>

namespace egp::native_world_test::manipulation_cases {

using namespace documents;

inline constexpr Pin scene_pin{ Doc{ 1 }, 1 };
inline constexpr Pin frame_pin{ Doc{ 2 }, 1 };
inline constexpr Pin lamp_pin{ Doc{ 3 }, 1 };
inline constexpr Instance instance{ 1 };
inline constexpr Object anchor{ 1 };
inline constexpr Object sibling{ 2 };
inline constexpr Object root{ 1 };
inline constexpr Placement frame{ 10 };
inline constexpr Placement lamp{ 20 };
inline constexpr Cell cell{ 1 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world manipulation: " << description << '\n';
	}
	return condition;
}

inline Target translation(const Key &key) {
	return { key, Component::transform, Field::local, {} };
}

inline Scene drag_scene() {
	return { scene_pin, instance, {
		{ scene_pin, {
			{ anchor, {}, { 2, 0, 0 }, "Anchor" }, { sibling, {}, { -5, 0, 0 }, "Other root" },
		}, { { frame, frame_pin, anchor, cell } } },
		{ frame_pin, { { root, {}, { 3, 0, 0 }, "Frame" } }, { { lamp, lamp_pin, root, cell } } },
		{ lamp_pin, { { root, {}, { 1, 0, 0 }, "Lamp" } }, {} },
	} };
}

inline bool draft_matches(const History &history, std::uint64_t revision, std::size_t undo, std::size_t redo,
		std::optional<Vec3> frame_value) {
	const Draft &draft = history.current();
	const Target anchor_target = translation({ instance, {}, anchor });
	const Target frame_target = translation({ instance, { frame }, root });
	const Target lamp_target = translation({ instance, { frame, lamp }, root });
	const Vec3 local = frame_value.value_or(Vec3{ 3, 0, 0 });
	const Snapshot expected{
		{ 1, 0, { 4, 0, 0 } }, { 2, 0, { -5, 0, 0 } },
		{ 3, 1, local }, { 4, 3, { 1, 0, 0 } },
	};
	World world;
	return history.revision() == revision && history.undo_count() == undo && history.redo_count() == redo &&
			draft.conflicts().empty() && draft.id(frame_target.key) == StableId{ 3 } &&
			draft.id(lamp_target.key) == StableId{ 4 } && draft.explicit_value(anchor_target) == Vec3{ 4, 0, 0 } &&
			draft.explicit_value(frame_target) == frame_value && !draft.explicit_value(lamp_target) &&
			draft.spawn(world) && world.snapshot() == expected &&
			world.world_position(world.find(3)) == Vec3{ 4 + local.x, local.y, local.z } &&
			world.world_position(world.find(4)) == Vec3{ 5 + local.x, local.y, local.z };
}

inline bool preview_matches(const Manipulation &tool, const DragId &drag, Vec3 local, Vec3 world) {
	const auto preview = tool.preview(drag);
	return preview && preview->root == 3 && preview->selected == std::vector<StableId>{ 3, 4 } &&
			preview->local == local && preview->world == world;
}

inline bool check_staged_drag() {
	History history{ Draft(drag_scene()) };
	Manipulation tool(history);
	const Target anchor_target = translation({ instance, {}, anchor });
	const Vec3 committed{ 6, 2, -3 };
	if (!check(!tool.begin(1, Preserve::Local) &&
					history.commit(1, { Property{ anchor_target, {}, Vec3{ 4, 0, 0 } } }) &&
					tool.select(2, 3, SelectionScope::Subtree) && !tool.begin(1, Preserve::World),
				"begin requires current history and an inspector hierarchy selection")) {
		return false;
	}
	const auto selection = tool.selection();
	const auto local = tool.begin(2, Preserve::Local);
	if (!check(selection && selection->root.row.parent == 1 && selection->root.row.key.path == std::vector<Placement>{ frame } &&
					local && preview_matches(tool, *local, { 3, 0, 0 }, { 7, 0, 0 }) &&
					!tool.begin(2, Preserve::World) && tool.update(*local, { 9, 2, -3 }) &&
					preview_matches(tool, *local, { 9, 2, -3 }, { 13, 2, -3 }) &&
					!tool.select(2, 99) && preview_matches(tool, *local, { 9, 2, -3 }, { 13, 2, -3 }) &&
					draft_matches(history, 2, 1, 0, {}),
				"local input uses the overridden parent; preview and failed selection leave the draft untouched") ||
			!check(tool.cancel(*local) && !tool.preview(*local) && !tool.commit(*local) &&
							!tool.cancel(*local) && draft_matches(history, 2, 1, 0, {}),
					"cancellation discards staged data without spending a history entry")) {
		return false;
	}

	const auto world = tool.begin(2, Preserve::World);
	const double infinity = std::numeric_limits<double>::infinity();
	if (!check(world && !tool.update(*local, { 1, 1, 1 }) && tool.update(*world, { 9, 1, 0 }) &&
					preview_matches(tool, *world, { 5, 1, 0 }, { 9, 1, 0 }) &&
					tool.update(*world, { 10, 2, -3 }) && !tool.update(*world, { infinity, 0, 0 }) &&
					preview_matches(tool, *world, committed, { 10, 2, -3 }) &&
					draft_matches(history, 2, 1, 0, {}),
				"absolute world updates replace the preview, and nonfinite input preserves the last valid staging") ||
			!check(tool.commit(*world) && !tool.commit(*world) && !tool.preview(*world) &&
							draft_matches(history, 3, 2, 0, committed),
					"commit consumes one gesture, stores only a root override and moves its child exactly once") ||
			!check(history.undo(3) && draft_matches(history, 4, 1, 1, {}),
					"one undo restores both projected poses and removes the override")) {
		return false;
	}

	const auto abandoned = tool.begin(4, Preserve::Local);
	if (!check(abandoned && tool.update(*abandoned, { 12, 0, 0 }) && tool.cancel(*abandoned) &&
					draft_matches(history, 4, 1, 1, {}) && history.redo(4) &&
					draft_matches(history, 5, 2, 0, committed),
				"cancelling a preview after undo preserves the original redo transaction")) {
		return false;
	}

	const auto stale = tool.begin(5, Preserve::World);
	if (!check(stale && tool.update(*stale, { 15, 0, 0 }) && history.undo(5) &&
					!tool.preview(*stale) && !tool.update(*stale, { 16, 0, 0 }) &&
					!tool.commit(*stale) && !tool.cancel(*stale) && draft_matches(history, 6, 1, 1, {}),
				"an external history change invalidates every access to the staged gesture")) {
		return false;
	}
	const auto reselection = tool.begin(6, Preserve::Local);
	if (!check(reselection && tool.update(*reselection, { 12, 0, 0 }) &&
					tool.select(6, 3, SelectionScope::Subtree) && !tool.commit(*reselection),
				"reselecting the same row cancels the pending gesture at the same history revision")) {
		return false;
	}
	const auto unchanged = tool.begin(6, Preserve::World);
	if (!check(unchanged && tool.update(*unchanged, { 7, 0, 0 }) &&
					!tool.commit(*unchanged) && !tool.preview(*unchanged) && draft_matches(history, 6, 1, 1, {}),
				"committing an unchanged position consumes the gesture without adding an override")) {
		return false;
	}
	const auto cleared = tool.begin(6, Preserve::Local);
	if (!check(cleared && tool.update(*cleared, { 12, 0, 0 }), "stage one more local preview")) {
		return false;
	}
	tool.clear();
	return check(!tool.selection() && !tool.preview(*cleared) && !tool.commit(*cleared) &&
						draft_matches(history, 6, 1, 1, {}),
			"deselection cancels staging and leaves the original redo available");
}

inline bool check_descendant_overflow() {
	const double largest = std::numeric_limits<double>::max();
	const Scene input{ scene_pin, instance, { { scene_pin, {
		{ anchor, {}, {}, "Root" }, { sibling, anchor, { largest / 2, 0, 0 }, "Child" },
	}, {} } } };
	History history{ Draft(input) };
	Manipulation tool(history);
	if (!check(tool.select(1, 1, SelectionScope::Subtree), "select a subtree with a large finite child offset")) {
		return false;
	}
	const auto drag = tool.begin(1, Preserve::Local);
	if (!check(drag && tool.update(*drag, { 1, 0, 0 }) &&
					!tool.update(*drag, { largest, 0, 0 }),
				"reject a finite root target that would overflow a descendant")) {
		return false;
	}
	const auto held = tool.preview(*drag);
	World world;
	return check(held && held->local == Vec3{ 1, 0, 0 } && held->world == Vec3{ 1, 0, 0 } &&
						tool.cancel(*drag) && history.revision() == 1 && history.undo_count() == 0 &&
						history.current().spawn(world) && world.world_position(world.find(1)) == Vec3{} &&
						world.world_position(world.find(2)) == Vec3{ largest / 2, 0, 0 },
			"overflow preserves the previous valid preview and leaves the authored hierarchy unchanged");
}

} // namespace egp::native_world_test::manipulation_cases

inline bool run_manipulation_cases() {
	using namespace egp::native_world_test::manipulation_cases;
	return check_staged_drag() && check_descendant_overflow();
}
