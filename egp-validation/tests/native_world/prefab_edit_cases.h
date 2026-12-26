#pragma once

#include "core/egp_world/prefab_edits.h"

#include <cstddef>
#include <cstdint>
#include <iostream>
#include <limits>
#include <optional>
#include <vector>

namespace egp::native_world_test::prefab_edit_cases {

using namespace documents;

inline constexpr Pin scene_pin{ Doc{ 1 }, 1 };
inline constexpr Pin frame_pin{ Doc{ 2 }, 1 };
inline constexpr Pin lamp_pin{ Doc{ 3 }, 1 };
inline constexpr Instance instance{ 1 };
inline constexpr Object root{ 1 };
inline constexpr Object trim{ 2 };
inline constexpr Placement left{ 10 };
inline constexpr Placement right{ 20 };
inline constexpr Placement lamp{ 30 };
inline constexpr Cell west{ 1 };
inline constexpr Cell east{ 2 };
inline constexpr Vec3 trim_local{ 0, 0, 1 };
inline constexpr Vec3 lamp_local{ 0, 3, 0 };
inline constexpr Vec3 left_override{ 0, 5, 0 };
inline constexpr Vec3 right_override{ 0, 7, 0 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world prefab edits: " << description << '\n';
	}
	return condition;
}

inline Target translation(const Key &key) {
	return { key, Component::transform, Field::local, {} };
}

inline Scene fixture_scene() {
	return { scene_pin, instance, {
		{ scene_pin, { { root, {}, { 10, 0, 0 }, "Anchor" } },
			{ { left, frame_pin, root, west }, { right, frame_pin, root, east } } },
		{ frame_pin, { { root, {}, { 2, 0, 0 }, "Frame" }, { trim, root, trim_local, "Trim" } },
			{ { lamp, lamp_pin, root, west } } },
		{ lamp_pin, { { root, {}, lamp_local, "Lamp" } }, {} },
	} };
}

inline bool same_pin(Pin actual, Pin expected) {
	return actual.doc == expected.doc && actual.revision == expected.revision;
}

inline bool same_placement(const Place &value, Placement id, Pin source, Cell cell) {
	return value.id == id && same_pin(value.source, source) && value.parent == root && value.cell == cell;
}

inline bool check_state(const History &history, std::uint64_t revision, std::size_t undo, std::size_t redo,
		bool applied) {
	const Draft &draft = history.current();
	const Scene &scene = draft.scene();
	const Target left_trim = translation({ instance, { left }, trim });
	const Target left_lamp = translation({ instance, { left, lamp }, root });
	const Target right_lamp = translation({ instance, { right, lamp }, root });
	const Snapshot expected{
		{ 1, 0, { 10, 0, 0 } }, { 2, 1, { 2, 0, 0 } }, { 3, 2, trim_local },
		{ 4, 2, applied ? lamp_local : left_override }, { 5, 1, { 2, 0, 0 } },
		{ 6, 5, trim_local }, { 7, 5, right_override },
	};

	if (history.revision() != revision || history.undo_count() != undo || history.redo_count() != redo ||
			draft.revision() != (applied ? 5u : 3u) || !draft.conflicts().empty() ||
			scene.instance != instance || !same_pin(scene.entry, scene_pin) || scene.definitions.size() != 3 ||
			draft.id({ instance, {}, root }) != StableId{ 1 } ||
			draft.id({ instance, { left }, root }) != StableId{ 2 } ||
			draft.id(left_trim.key) != StableId{ 3 } || draft.id(left_lamp.key) != StableId{ 4 } ||
			draft.id({ instance, { right }, root }) != StableId{ 5 } ||
			draft.id({ instance, { right }, trim }) != StableId{ 6 } ||
			draft.id(right_lamp.key) != StableId{ 7 } || draft.explicit_value(right_lamp) != right_override ||
			draft.explicit_value(left_trim) != (applied ? std::optional<Vec3>{ trim_local } : std::nullopt) ||
			draft.explicit_value(left_lamp) != (applied ? std::nullopt : std::optional<Vec3>{ left_override }) ||
			draft.explicit_value(translation({ instance, { left }, root })) ||
			draft.explicit_value(translation({ instance, { right }, root })) ||
			draft.explicit_value(translation({ instance, { right }, trim })) ||
			draft.activation_snapshot() != expected) {
		return false;
	}

	const Definition &entry = scene.definitions[0];
	const Definition &frame = scene.definitions[1];
	const Definition &nested = scene.definitions[2];
	return same_pin(entry.pin, scene_pin) && same_pin(frame.pin, frame_pin) && same_pin(nested.pin, lamp_pin) &&
			entry.nodes.size() == 1 && entry.nodes[0].id == root && !entry.nodes[0].parent &&
			entry.nodes[0].label == "Anchor" &&
			entry.placements.size() == 2 && same_placement(entry.placements[0], left, frame_pin, west) &&
			same_placement(entry.placements[1], right, frame_pin, east) &&
			frame.placements.size() == 1 && same_placement(frame.placements[0], lamp, lamp_pin, west) &&
			frame.nodes.size() == 2 && frame.nodes[0].label == "Frame" && frame.nodes[1].label == "Trim" &&
			frame.nodes[1].local == trim_local && nested.nodes.size() == 1 &&
			nested.nodes[0].label == "Lamp" && nested.nodes[0].local == lamp_local;
}

inline bool check_change(const PrefabChange &change, StableId id, Pin pin, const Target &target,
		std::optional<Vec3> before, std::optional<Vec3> after, Vec3 inherited) {
	const auto &property = change.property;
	return change.id == id && same_pin(change.pin, pin) && !(property.target < target) &&
			!(target < property.target) && property.before == before && property.after == after &&
			change.inherited == inherited;
}

inline bool check_selective_edit() {
	const Target left_trim = translation({ instance, { left }, trim });
	const Target left_lamp = translation({ instance, { left, lamp }, root });
	const Target right_lamp = translation({ instance, { right, lamp }, root });
	History history{ Draft(fixture_scene()) };
	PrefabEdits edits(history);
	if (!check(history.commit(1, { Property{ left_lamp, {}, left_override }, Property{ right_lamp, {}, right_override } }) &&
					check_state(history, 2, 1, 0, false), "seed independent nested overrides in both prefab placements")) {
		return false;
	}

	// Submit in reverse order. Preview should report authored preorder.
	const std::vector<PrefabLocalEdit> selection{ { 4, {} }, { 3, trim_local } };
	const auto preview = edits.preview_local(2, 2, selection);
	{
		PrefabEdits peer(history);
		if (!check(preview && preview->revision == 2 && preview->anchor == 2 && preview->changes.size() == 2 &&
						check_change(preview->changes[0], 3, frame_pin, left_trim, {}, trim_local, trim_local) &&
						check_change(preview->changes[1], 4, lamp_pin, left_lamp, left_override, {}, lamp_local) &&
						!peer.commit(preview) && check_state(history, 2, 1, 0, false),
					"preview owns the exact preorder changes, pins, paths and inherited values without editing History")) {
			return false;
		}
	}

	const Vec3 nonfinite{ (std::numeric_limits<double>::infinity)(), 0, 0 };
	// The valid left trim change can stage before the sibling is found outside
	// scope. Rejection must leave the original History and previous preview inert.
	if (!check(!edits.preview_local(2, 2, { { 3, trim_local }, { 7, {} } }) &&
					!edits.commit(preview) && !edits.cancel(preview) && check_state(history, 2, 1, 0, false),
				"out-of-scope replacement is rejected atomically and invalidates the earlier preview") ||
			!check(!edits.preview_local(2, 4, { { 2, Vec3{ 4, 0, 0 } } }) &&
							!edits.preview_local(2, 2, { { 1, Vec3{ 4, 0, 0 } } }) &&
							!edits.preview_local(2, 1, selection) && !edits.preview_local(1, 2, selection) &&
							!edits.preview_local(2, 2, { { 3, trim_local }, { 3, Vec3{ 4, 0, 0 } } }) &&
							!edits.preview_local(2, 2, { { 4, left_override } }) &&
							check_state(history, 2, 1, 0, false),
					"reject ancestor or scene-owned targets, stale requests, duplicates and no-op edits") ||
			!check(!edits.preview_local(2, 2, { { 3, trim_local }, { 4, nonfinite } }) &&
							check_state(history, 2, 1, 0, false),
					"invalid second edit cannot publish a valid first edit")) {
		return false;
	}

	const auto discarded = edits.preview_local(2, 2, selection);
	if (!check(discarded && edits.cancel(discarded) && !edits.commit(discarded) &&
					check_state(history, 2, 1, 0, false), "cancelling a preview leaves the project unchanged")) {
		return false;
	}
	const auto accepted = edits.preview_local(2, 2, selection);
	if (!check(accepted && edits.commit(accepted) && !edits.commit(accepted) &&
					check_state(history, 3, 2, 0, true),
				"one commit makes equal-valued inheritance explicit on trim and reverts only the named nested override")) {
		return false;
	}

	const auto before_undo = edits.preview_local(3, 5, { { 7, Vec3{ 0, 9, 0 } } });
	if (!check(before_undo && before_undo->changes.size() == 1 &&
					check_change(before_undo->changes[0], 7, lamp_pin, right_lamp, right_override, Vec3{ 0, 9, 0 }, lamp_local) &&
					check_state(history, 3, 2, 0, true) && history.undo(3) &&
					!edits.commit(before_undo) && check_state(history, 4, 1, 1, false),
				"undo invalidates the pending preview even when its selected sibling value was unchanged")) {
		return false;
	}
	const auto before_redo = edits.preview_local(4, 2, selection);
	return check(before_redo && history.redo(4) && !edits.commit(before_redo) && check_state(history, 5, 2, 0, true),
			"one redo restores the scoped batch and invalidates a preview from the old History revision");
}

} // namespace egp::native_world_test::prefab_edit_cases

inline bool run_prefab_edit_cases() {
	return egp::native_world_test::prefab_edit_cases::check_selective_edit();
}
