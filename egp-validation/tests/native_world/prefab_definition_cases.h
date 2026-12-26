#pragma once

#include "core/egp_world/prefab_edits.h"

#include <cstddef>
#include <cstdint>
#include <iostream>
#include <optional>

namespace egp::native_world_test::prefab_definition_cases {

using namespace documents;

inline constexpr Pin scene_pin{ Doc{ 1 }, 1 };
inline constexpr Pin frame_pin{ Doc{ 2 }, 1 };
inline constexpr Pin lamp_pin{ Doc{ 3 }, 1 };
inline constexpr Instance instance{ 1 };
inline constexpr Object root{ 1 };
inline constexpr Object trim{ 2 };
inline constexpr Object third_anchor{ 3 };
inline constexpr Placement left{ 10 };
inline constexpr Placement middle{ 20 };
inline constexpr Placement right{ 30 };
inline constexpr Placement nested{ 40 };
inline constexpr Vec3 old_local{ 0, 0, 1 };
inline constexpr Vec3 promoted_local{ 0, 0, 9 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world prefab definition: " << description << '\n';
	}
	return condition;
}

inline Target translation(Placement placement) {
	return { { instance, { placement, nested }, trim }, Component::transform, Field::local, {} };
}

inline Scene fixture_scene() {
	return { scene_pin, instance, {
		{ scene_pin, {
			{ third_anchor, {}, { 30, 0, 0 }, "Right anchor" },
			{ root, {}, { 10, 0, 0 }, "Left anchor" },
			{ trim, {}, { 20, 0, 0 }, "Middle anchor" },
		}, {
			{ right, frame_pin, third_anchor, Cell{ 3 } },
			{ left, frame_pin, root, Cell{ 1 } },
			{ middle, frame_pin, trim, Cell{ 2 } },
		} },
		{ frame_pin, { { root, {}, { 2, 0, 0 }, "Frame" } },
			{ { nested, lamp_pin, root, Cell{ 1 } } } },
		{ lamp_pin, { { root, {}, { 0, 2, 0 }, "Lamp" }, { trim, root, old_local, "Trim" } }, {} },
	} };
}

inline bool same_pin(Pin actual, Doc doc, std::uint64_t revision) {
	return actual.doc == doc && actual.revision == revision;
}

inline bool same_target(const Target &actual, const Target &expected) {
	return !(actual < expected) && !(expected < actual);
}

inline bool check_placement(const Place &place, Placement id, Object parent, Cell cell, Doc source,
		std::uint64_t pin_revision) {
	return place.id == id && place.parent == parent && place.cell == cell &&
			same_pin(place.source, source, pin_revision);
}

inline bool committed_state(const History &history, std::uint64_t revision, std::size_t undo,
		std::size_t redo, bool applied) {
	const Draft &draft = history.current();
	const Scene &scene = draft.scene();
	const auto pin_revision = applied ? 2u : 1u;
	const Snapshot expected{
		{ 1, 0, { 10, 0, 0 } }, { 2, 0, { 20, 0, 0 } }, { 3, 0, { 30, 0, 0 } },
		{ 4, 1, { 2, 0, 0 } }, { 5, 4, { 0, 2, 0 } }, { 6, 5, promoted_local },
		{ 7, 2, { 2, 0, 0 } }, { 8, 7, { 0, 2, 0 } }, { 9, 8, applied ? promoted_local : old_local },
		{ 10, 3, { 2, 0, 0 } }, { 11, 10, { 0, 2, 0 } }, { 12, 11, old_local },
	};
	if (history.revision() != revision || history.undo_count() != undo || history.redo_count() != redo ||
			draft.revision() != (applied ? 4u : 3u) || !draft.conflicts().empty() ||
			draft.id(translation(left).key) != StableId{ 6 } || draft.id(translation(middle).key) != StableId{ 9 } ||
			draft.id(translation(right).key) != StableId{ 12 } ||
			draft.explicit_value(translation(left)) != promoted_local ||
			draft.explicit_value(translation(middle)) || draft.explicit_value(translation(right)) != old_local ||
			draft.activation_snapshot() != expected || scene.instance != instance ||
			!same_pin(scene.entry, scene_pin.doc, pin_revision) || scene.definitions.size() != 3) {
		return false;
	}
	const Definition &entry = scene.definitions[0];
	const Definition &outer = scene.definitions[1];
	const Definition &inner = scene.definitions[2];
	return same_pin(entry.pin, scene_pin.doc, pin_revision) && entry.nodes.size() == 3 &&
			entry.nodes[0].label == "Right anchor" && entry.nodes[1].label == "Left anchor" &&
			entry.nodes[2].label == "Middle anchor" && entry.placements.size() == 3 &&
			check_placement(entry.placements[0], right, third_anchor, Cell{ 3 }, frame_pin.doc, pin_revision) &&
			check_placement(entry.placements[1], left, root, Cell{ 1 }, frame_pin.doc, pin_revision) &&
			check_placement(entry.placements[2], middle, trim, Cell{ 2 }, frame_pin.doc, pin_revision) &&
			same_pin(outer.pin, frame_pin.doc, pin_revision) && outer.nodes.size() == 1 &&
			outer.nodes[0].label == "Frame" && outer.placements.size() == 1 &&
			check_placement(outer.placements[0], nested, root, Cell{ 1 }, lamp_pin.doc, pin_revision) &&
			same_pin(inner.pin, lamp_pin.doc, pin_revision) && inner.nodes.size() == 2 &&
			inner.nodes[0].label == "Lamp" && inner.nodes[1].label == "Trim" &&
			inner.nodes[1].parent == root && inner.nodes[1].local == (applied ? promoted_local : old_local);
}

inline bool check_impact(const DefinitionImpact &impact, StableId id, Placement placement,
		std::optional<Vec3> explicit_value, Vec3 before, Vec3 after) {
	return impact.id == id && same_target(impact.target, translation(placement)) &&
			impact.explicit_value == explicit_value && impact.before == before && impact.after == after;
}

inline bool check_definition_edit() {
	History history{ Draft(fixture_scene()) };
	PrefabEdits edits(history);
	if (!check(history.commit(1, { Property{ translation(left), {}, promoted_local },
							Property{ translation(right), {}, old_local } }) &&
					committed_state(history, 2, 1, 0, false),
				"seed a source override and an equal-to-default mask in different placements")) {
		return false;
	}

	const auto initial = edits.preview_definition(2, 6);
	PrefabEdits peer(history);
	if (!check(initial && initial->revision == 2 && initial->edit.source == 6 &&
					same_target(initial->edit.target, translation(left)) &&
					same_pin(initial->edit.pin, lamp_pin.doc, 1) && initial->edit.before == old_local &&
					initial->edit.after == promoted_local && initial->instances.size() == 3 &&
					check_impact(initial->instances[0], 12, right, old_local, old_local, old_local) &&
					check_impact(initial->instances[1], 6, left, promoted_local, promoted_local, promoted_local) &&
					check_impact(initial->instances[2], 9, middle, {}, old_local, promoted_local) &&
					!peer.commit_definition(initial) && committed_state(history, 2, 1, 0, false),
				"preview lists masked and inherited occurrences in authored order without mutating the loaded closure")) {
		return false;
	}

	auto wrong_source = initial->edit;
	wrong_source.source = 9;
	if (!check(!history.commit(2, { wrong_source }) && committed_state(history, 2, 1, 0, false),
				"a nonmatching source identity cannot publish the definition operation") ||
			!check(!edits.preview_definition(2, 9) && !edits.commit_definition(initial) &&
							!edits.preview_definition(2, 12) && committed_state(history, 2, 1, 0, false),
					"inherited or equal-to-default sources cannot promote and a rejected replacement revokes the preview")) {
		return false;
	}

	const auto cancelled = edits.preview_definition(2, 6);
	if (!check(cancelled && edits.cancel_definition(cancelled) && !edits.commit_definition(cancelled) &&
					committed_state(history, 2, 1, 0, false), "cancel leaves definitions and placement data intact")) {
		return false;
	}
	const auto accepted = edits.preview_definition(2, 6);
	if (!check(accepted && edits.commit_definition(accepted) && !edits.commit_definition(accepted) &&
					committed_state(history, 3, 2, 0, true),
				"one commit updates only the shared default and its pin closure, preserving masks, names and placement")) {
		return false;
	}

	// After promotion, the right occurrence's old explicit local differs from
	// the new default. Its preview cannot survive Undo or become valid on Redo.
	const auto stale = edits.preview_definition(3, 12);
	return check(stale && history.undo(3) && !edits.commit_definition(stale) &&
						committed_state(history, 4, 1, 1, false),
				   "one undo restores the previous default, pins and inherited occurrence") &&
			check(history.redo(4) && !edits.commit_definition(stale) && committed_state(history, 5, 2, 0, true),
					"redo restores the promotion without revalidating the stale preview");
}

} // namespace egp::native_world_test::prefab_definition_cases

inline bool run_prefab_definition_cases() {
	return egp::native_world_test::prefab_definition_cases::check_definition_edit();
}
