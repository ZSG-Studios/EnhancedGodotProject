#pragma once

#include "core/egp_world/document_history.h"

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <iostream>
#include <limits>
#include <optional>
#include <string_view>
#include <vector>

namespace egp::native_world_test::history_cases {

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
inline constexpr Vec3 lamp_local{ 0, 3, 0 };
inline constexpr Vec3 left_edit{ 0, 5, 0 };
inline constexpr Vec3 right_edit{ 0, 7, 0 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world history: " << description << '\n';
	}
	return condition;
}

inline Target translation(const Key &key) {
	return { key, Component::transform, Field::local, {} };
}

struct PrefabFixture {
	const Key left_frame{ instance, { left }, root };
	const Target left_lamp = translation({ instance, { left, lamp }, root });
	const Target right_lamp = translation({ instance, { right, lamp }, root });

	Scene scene() const {
		return {
			scene_pin,
			instance,
			{
				{ scene_pin, {}, { { left, frame_pin, {}, west }, { right, frame_pin, {}, west } } },
				{ frame_pin, { { root, {}, { 2, 0, 0 }, "frame" } }, { { lamp, lamp_pin, root, west } } },
				{ lamp_pin, { { root, {}, lamp_local, "lamp" } }, {} },
			},
		};
	}
};

struct ExpectedPrefab {
	std::uint64_t draft_revision;
	std::uint64_t entry_revision;
	std::uint64_t prefab_revision;
	std::string_view lamp_label;
	Cell left_cell;
	std::optional<Vec3> left_override;
	std::optional<Vec3> right_override;
};

inline bool check_prefab(const History &history, const PrefabFixture &fixture, const ExpectedPrefab &expected) {
	const Draft &draft = history.current();
	const Scene &scene = draft.scene();
	if (!check(draft.revision() == expected.draft_revision && draft.conflicts().empty() &&
					scene.instance == instance && scene.entry.doc == scene_pin.doc &&
					scene.entry.revision == expected.entry_revision && scene.definitions.size() == 3,
				"current draft keeps the expected revision and authoring definition set")) {
		return false;
	}
	const Definition &entry = scene.definitions[0];
	const Definition &frame = scene.definitions[1];
	const Definition &light = scene.definitions[2];
	if (!check(entry.pin.doc == scene_pin.doc && entry.pin.revision == expected.entry_revision &&
					frame.pin.doc == frame_pin.doc && frame.pin.revision == expected.prefab_revision &&
					light.pin.doc == lamp_pin.doc && light.pin.revision == expected.prefab_revision &&
					entry.placements.size() == 2 && frame.placements.size() == 1 && light.nodes.size() == 1,
				"definition pins and placement counts match the selected history state") ||
			!check(entry.placements[0].id == left && entry.placements[0].cell == expected.left_cell &&
							entry.placements[1].id == right && entry.placements[1].cell == west &&
							entry.placements[0].source.doc == frame_pin.doc && entry.placements[1].source.doc == frame_pin.doc &&
							entry.placements[0].source.revision == expected.prefab_revision &&
							entry.placements[1].source.revision == expected.prefab_revision &&
							frame.placements[0].source.doc == lamp_pin.doc &&
							frame.placements[0].source.revision == expected.prefab_revision &&
							std::string_view(light.nodes[0].label) == expected.lamp_label && light.nodes[0].local == lamp_local,
					"labels, reference pins, cells and inherited defaults match the selected state")) {
		return false;
	}

	const auto left_member = draft.member(2);
	const auto right_member = draft.member(4);
	World world;
	const Snapshot records{
		{ 1, 0, { 2, 0, 0 } },
		{ 2, 1, expected.left_override.value_or(lamp_local) },
		{ 3, 0, { 2, 0, 0 } },
		{ 4, 3, expected.right_override.value_or(lamp_local) },
	};
	return check(draft.id(fixture.left_frame) == StableId{ 1 } && draft.id(fixture.left_lamp.key) == StableId{ 2 } &&
						draft.id({ instance, { right }, root }) == StableId{ 3 } &&
						draft.id(fixture.right_lamp.key) == StableId{ 4 } &&
						draft.explicit_value(fixture.left_lamp) == expected.left_override &&
						draft.explicit_value(fixture.right_lamp) == expected.right_override,
				   "stable keys and explicit override presence follow the selected state") &&
			check(left_member && left_member->owner == instance && left_member->placed_root == 1 &&
							left_member->cell == expected.left_cell && right_member && right_member->owner == instance &&
							right_member->placed_root == 3 && right_member->cell == west,
					"nested membership follows each root's cell") &&
			check(draft.publish(world) && world.snapshot() == records,
					"selected draft publishes the expected parent IDs and effective local transforms");
}

inline bool check_cursor(const History &history, std::uint64_t revision, std::size_t undo, std::size_t redo) {
	return check(history.revision() == revision && history.undo_count() == undo && history.redo_count() == redo,
			"transaction revision and undo/redo depths match the expected cursor");
}

inline bool check_grouped_history() {
	const PrefabFixture fixture;
	const ExpectedPrefab initial{ 1, 1, 1, "lamp", west, {}, {} };
	const ExpectedPrefab edited{ 4, 3, 2, "reading lamp", east, left_edit, {} };
	const ExpectedPrefab branch{ 2, 1, 1, "lamp", west, {}, right_edit };
	const std::vector<Operation> batch{
		Property{ fixture.left_lamp, {}, left_edit },
		Rename{ lamp_pin, root, "reading lamp" },
		MoveRoot{ fixture.left_frame, west, east },
	};
	History history{ Draft(fixture.scene()) };
	if (!check(!history.undo(1) && !history.redo(1), "empty history rejects undo and redo") ||
			!check_cursor(history, 1, 0, 0) || !check_prefab(history, fixture, initial) ||
			!check(history.commit(1, batch), "one transaction applies override, rename and cell move") ||
			!check_cursor(history, 2, 1, 0) || !check_prefab(history, fixture, edited) ||
			!check(history.undo(2), "one undo restores all three operations") ||
			!check_cursor(history, 3, 0, 1) || !check_prefab(history, fixture, initial)) {
		return false;
	}

	const auto unchanged = [&] {
		return check_cursor(history, 3, 0, 1) && check_prefab(history, fixture, initial);
	};
	const Target unsupported{ fixture.right_lamp.key, Component::transform, Field{ 99 }, {} };
	if (!check(!history.commit(1, batch) && !history.redo(2), "stale revisions reject edits and redo after undo") ||
			!unchanged() ||
			!check(!history.commit(3, {}), "empty batch is rejected without consuming redo") ||
			!unchanged() ||
			!check(!history.commit(3, { Property{ fixture.right_lamp, {}, right_edit }, Rename{ Pin{ lamp_pin.doc, 99 }, root, "stale" } }),
					"a valid first operation rolls back when the second uses a stale pin") ||
			!unchanged() ||
			!check(!history.commit(3, { Property{ fixture.left_lamp, left_edit, right_edit } }),
					"a mismatched previous explicit value is rejected") ||
			!unchanged() ||
			!check(!history.commit(3, { Property{ unsupported, {}, right_edit } }), "unsupported field conflicts reject a transaction") ||
			!unchanged() ||
			!check(history.redo(3), "failed edits leave the original redo state reachable") ||
			!check_cursor(history, 4, 1, 0) || !check_prefab(history, fixture, edited) ||
			!check(history.undo(4), "undo exposes the original branch point again") ||
			!check_cursor(history, 5, 0, 1) || !check_prefab(history, fixture, initial)) {
		return false;
	}

	return check(history.commit(5, { Property{ fixture.right_lamp, {}, right_edit } }),
					"a new transaction can branch after undo") &&
			check_cursor(history, 6, 1, 0) && check_prefab(history, fixture, branch) &&
			check(!history.redo(6), "the previous rename, move and override are no longer redoable") &&
			check_cursor(history, 6, 1, 0) && check_prefab(history, fixture, branch) &&
			check(history.undo(6), "undo returns to the branch point") &&
			check_cursor(history, 7, 0, 1) && check_prefab(history, fixture, initial) &&
			check(history.redo(7), "redo now selects only the new branch") &&
			check_cursor(history, 8, 1, 0) && check_prefab(history, fixture, branch);
}

struct ReparentFixture {
	static constexpr Object source{ 1 };
	static constexpr Object destination{ 2 };
	static constexpr Object child{ 3 };

	Vec3 destination_local;
	Vec3 child_default;
	const Target child_translation = translation({ instance, {}, child });

	Scene scene() const {
		return {
			scene_pin,
			instance,
			{ { scene_pin, {
				{ source, {}, {}, "source" },
				{ destination, {}, destination_local, "destination" },
				{ child, source, child_default, "child" },
			}, {} } },
		};
	}

	std::array<StableId, 3> ids(const Draft &draft) const {
		return {
			draft.id({ instance, {}, source }).value_or(0),
			draft.id({ instance, {}, destination }).value_or(0),
			draft.id(child_translation.key).value_or(0),
		};
	}
};

struct ExpectedReparent {
	Object parent;
	std::uint64_t pin_revision;
	std::string_view label;
	std::optional<Vec3> explicit_local;
	Vec3 world_position;
};

inline bool check_reparent_state(const History &history, const ReparentFixture &fixture,
		const std::array<StableId, 3> &ids, const ExpectedReparent &expected) {
	const Draft &draft = history.current();
	const Scene &scene = draft.scene();
	if (!check(scene.entry.doc == scene_pin.doc && scene.entry.revision == expected.pin_revision &&
					scene.instance == instance && scene.definitions.size() == 1 && draft.conflicts().empty(),
			"reparent state has the expected scene pin and no conflicts")) {
		return false;
	}
	const Definition &definition = scene.definitions.front();
	if (!check(definition.pin.doc == scene_pin.doc && definition.pin.revision == expected.pin_revision &&
					definition.nodes.size() == 3 && definition.placements.empty(),
			"reparent state has the expected definition pin and nodes")) {
		return false;
	}
	const Node &child_node = definition.nodes[2];
	if (!check(child_node.id == fixture.child && child_node.parent == expected.parent &&
					child_node.local == fixture.child_default && child_node.label == expected.label &&
					draft.explicit_value(fixture.child_translation) == expected.explicit_local,
			"authored parent, inherited translation and explicit override match the selected history entry")) {
		return false;
	}
	if (!check(ids[0] != 0 && ids[1] != 0 && ids[2] != 0 &&
					ids[0] != ids[1] && ids[1] != ids[2] && ids[0] != ids[2] && fixture.ids(draft) == ids,
			"reparent, rejection and history movement preserve all stable bindings")) {
		return false;
	}

	const StableId parent = expected.parent == fixture.source ? ids[0] : ids[1];
	Snapshot records{
		{ ids[0], 0, {} },
		{ ids[1], 0, fixture.destination_local },
		{ ids[2], parent, expected.explicit_local.value_or(fixture.child_default) },
	};
	std::sort(records.begin(), records.end(), [](const Record &a, const Record &b) { return a.id < b.id; });
	World world;
	return check(draft.publish(world) && world.snapshot() == records &&
					world.world_position(world.find(ids[2])) == expected.world_position,
			"reparent state publishes exact records and the expected final world translation");
}

inline bool check_reparent_overflow() {
	// Each source number is finite. Only adding the two unoverridden values overflows.
	const Vec3 large{ std::numeric_limits<double>::max(), 0, 0 };
	const ReparentFixture fixture{ large, large };
	History history{ Draft(fixture.scene(), 100) };
	const auto ids = fixture.ids(history.current());
	const ExpectedReparent initial{ fixture.source, 1, "child", {}, large };
	const ExpectedReparent overridden{ fixture.source, 1, "child", Vec3{}, {} };
	const ExpectedReparent moved{ fixture.destination, 2, "child", Vec3{}, large };
	const ExpectedReparent moved_in_place{ fixture.destination, 2, "child", Vec3{ -large.x, 0, 0 }, {} };
	const documents::Reparent move{ scene_pin, fixture.child, fixture.source, fixture.destination, Preserve::Local };

	if (!check_reparent_state(history, fixture, ids, initial) ||
			!check(history.commit(1, { Property{ fixture.child_translation, {}, Vec3{} } }),
					"set a finite explicit local translation before reparenting") ||
			!check_cursor(history, 2, 1, 0) || !check_reparent_state(history, fixture, ids, overridden) ||
			!check(history.commit(2, { move }), "accept representable final hierarchy despite overflowing inherited defaults") ||
			!check_cursor(history, 3, 2, 0) || !check_reparent_state(history, fixture, ids, moved) ||
			!check(history.undo(3), "undo the representable reparent") ||
			!check_cursor(history, 4, 1, 1) || !check_reparent_state(history, fixture, ids, overridden) ||
			!check(history.undo(4), "undo the override to recover the same move with genuinely overflowing final pose") ||
			!check_cursor(history, 5, 0, 2) || !check_reparent_state(history, fixture, ids, initial)) {
		return false;
	}

	const auto draft_revision = history.current().revision();
	return check(!history.commit(5, { move }), "reject the same reparent when its final pose actually overflows") &&
			check_cursor(history, 5, 0, 2) &&
			check(history.current().revision() == draft_revision, "overflow rejection preserves the draft revision") &&
			check_reparent_state(history, fixture, ids, initial) &&
			check(history.redo(5), "a rejected reparent preserves the override redo entry") &&
			check_cursor(history, 6, 1, 1) && check_reparent_state(history, fixture, ids, overridden) &&
			check(history.redo(6), "a rejected reparent preserves the representable reparent redo entry") &&
			check_cursor(history, 7, 2, 0) && check_reparent_state(history, fixture, ids, moved) &&
			check(history.undo(7), "return to the original parent with the explicit zero override") &&
			check_cursor(history, 8, 1, 1) && check_reparent_state(history, fixture, ids, overridden) &&
			check(history.commit(8, {
				documents::Reparent{ scene_pin, fixture.child, fixture.source, fixture.destination, Preserve::World },
			}), "accept the same hierarchy while exactly preserving world translation") &&
			check_cursor(history, 9, 2, 0) && check_reparent_state(history, fixture, ids, moved_in_place);
}

inline bool check_reparent_revisions() {
	const ReparentFixture fixture{ { 4, 0, 0 }, { 1, 0, 0 } };
	History history{ Draft(fixture.scene()) };
	const auto ids = fixture.ids(history.current());
	const ExpectedReparent renamed{ fixture.source, 2, "renamed", {}, { 1, 0, 0 } };
	const ExpectedReparent moved{ fixture.destination, 3, "renamed", {}, { 5, 0, 0 } };
	const Pin rename_pin{ scene_pin.doc, 2 };

	if (!check(history.commit(1, { Rename{ scene_pin, fixture.child, "renamed" } }),
					"rename before reparent to advance the draft revision") ||
			!check_cursor(history, 2, 1, 0) || !check_reparent_state(history, fixture, ids, renamed)) {
		return false;
	}
	const auto renamed_draft_revision = history.current().revision();
	if (!check(renamed_draft_revision == 2, "rename advances the original draft revision") ||
			!check(history.commit(2, { documents::Reparent{ rename_pin, fixture.child, fixture.source, fixture.destination, Preserve::Local } }),
					"use the current history and definition revisions for reparent") ||
			!check_cursor(history, 3, 2, 0) || !check_reparent_state(history, fixture, ids, moved)) {
		return false;
	}
	const auto moved_draft_revision = history.current().revision();
	const Pin moved_pin{ scene_pin.doc, 3 };
	return check(moved_draft_revision == 1,
				   "rebuilding a draft without overrides resets its local revision without rewinding history") &&
			check(!history.commit(moved_draft_revision, { Rename{ moved_pin, fixture.child, "stale" } }) &&
						  !history.undo(moved_draft_revision) && !history.undo(2),
					"the current Draft revision cannot authorize a History edit or undo") &&
			check_cursor(history, 3, 2, 0) && check_reparent_state(history, fixture, ids, moved) &&
			check(history.undo(3), "the real transaction revision authorizes undo") &&
			check_cursor(history, 4, 1, 1) &&
			check(history.current().revision() == renamed_draft_revision, "undo selects the previous draft revision") &&
			check_reparent_state(history, fixture, ids, renamed) &&
			check(!history.redo(3) && !history.redo(renamed_draft_revision), "old history and draft revisions cannot authorize redo") &&
			check_cursor(history, 4, 1, 1) && check_reparent_state(history, fixture, ids, renamed) &&
			check(history.redo(4), "the real transaction revision authorizes redo") &&
			check_cursor(history, 5, 2, 0) &&
			check(history.current().revision() == moved_draft_revision, "redo restores the rebuilt draft revision") &&
			check_reparent_state(history, fixture, ids, moved);
}

} // namespace egp::native_world_test::history_cases

inline bool run_history_cases() {
	using namespace egp::native_world_test::history_cases;
	return check_grouped_history() && check_reparent_overflow() && check_reparent_revisions();
}
