#pragma once

#include "authoring_image_conflict_cases.h"
#include "core/egp_world/editor_session.h"

#include <cstddef>
#include <cstdint>
#include <iostream>
#include <memory>
#include <optional>
#include <utility>

namespace egp::native_world_test::authoring_session_discard_cases {

using namespace documents;
namespace seed = authoring_image_conflict_cases;
namespace fixture = authoring_snapshot_cases;
using ConflictView = std::shared_ptr<const Hierarchy>;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world session discard: " << description << '\n';
	}
	return condition;
}

inline std::optional<std::size_t> index_of(const ConflictView &view, const Target &target, ConflictReason reason) {
	if (view) {
		for (std::size_t i = 0; i < view->conflicts.size(); ++i) {
			const Conflict &row = view->conflicts[i];
			if (row.reason == reason && seed::same_target(row.target, target)) {
				return i;
			}
		}
	}
	return {};
}

inline bool both_conflicts(const ConflictView &view, std::uint64_t revision) {
	return view && view->revision == revision && view->conflicts.size() == 2 &&
			index_of(view, seed::missing, ConflictReason::MissingObject) &&
			index_of(view, seed::unsupported, ConflictReason::UnsupportedField);
}

inline bool partial_state(const EditorSession &editor, const ConflictView &view, std::uint64_t revision,
		std::size_t undo, std::size_t redo) {
	const History &history = editor.history();
	const Draft &draft = history.current();
	return view && view->revision == revision && view->conflicts.size() == 1 &&
			index_of(view, seed::unsupported, ConflictReason::UnsupportedField) == std::size_t{ 0 } &&
			history.revision() == revision && history.undo_count() == undo && history.redo_count() == redo &&
			draft.revision() == 5 && draft.high_water() == 100 && draft.id(fixture::selected) == StableId{ 7 } &&
			!draft.explicit_value(seed::missing) && draft.explicit_value(seed::unsupported) == seed::unsupported_value &&
			draft.explicit_value(fixture::translation(fixture::selected)) == fixture::migrated &&
			!draft.activation_snapshot();
}

inline ConflictView old_session_view(const AuthoringImage &image) {
	const auto restored = decode_authoring(image);
	if (!restored) {
		return {};
	}
	EditorSession original{ restored->current() };
	return original.conflict_view();
}

inline bool clean_start() {
	auto draft = fixture::make_draft();
	if (!draft) {
		return false;
	}
	EditorSession editor{ std::move(*draft) };
	return !editor.conflict_view() && !editor.discard_conflict({}, 0) &&
			editor.history().revision() == 1 && editor.history().undo_count() == 0 &&
			editor.history().redo_count() == 0 && editor.capture({});
}

inline bool run() {
	if (!check(clean_start(), "clean session has no conflict command to run and can capture a frame")) {
		return false;
	}
	const auto image = seed::capture_conflicted_image();
	const auto foreign = image ? old_session_view(*image) : nullptr;
	const auto restored = image ? decode_authoring(*image) : nullptr;
	if (!check(restored && both_conflicts(foreign, 1), "keep only an owned list from the destroyed session")) {
		return false;
	}

	EditorSession editor{ restored->current() };
	const auto original = editor.conflict_view();
	if (!check(both_conflicts(original, 1) && editor.history().revision() == 1 &&
						seed::conflict_state(editor.history().current()),
				"reopen a separate session with both exact conflicts and an empty edit history")) {
		return false;
	}
	const auto missing = index_of(original, seed::missing, ConflictReason::MissingObject);
	const auto foreign_missing = index_of(foreign, seed::missing, ConflictReason::MissingObject);
	const auto copied = std::make_shared<const Hierarchy>(*original);
	if (!check(!editor.discard_conflict(foreign, *foreign_missing) &&
						!editor.discard_conflict(copied, *missing) && editor.conflict_view() == original &&
						editor.history().revision() == 1 && editor.history().undo_count() == 0 &&
						editor.history().redo_count() == 0 && seed::conflict_state(editor.history().current()) &&
						!editor.capture({}),
				"same-revision lists from a replaced owner or a copy cannot edit either conflict")) {
		return false;
	}

	const auto unsupported = index_of(original, seed::unsupported, ConflictReason::UnsupportedField);
	if (!check(editor.discard_conflict(original, *missing) && !editor.discard_conflict(original, *unsupported),
				"discard the orphan through its live list and reject reuse before refresh")) {
		return false;
	}
	const auto partial = editor.conflict_view();
	if (!check(partial != original && partial_state(editor, partial, 2, 1, 0) && both_conflicts(original, 1),
				"refresh leaves only the unsupported override and the owned old list stays intact") ||
			!check(editor.undo(2) && !editor.discard_conflict(partial, 0),
					"Undo invalidates the partial list before refresh")) {
		return false;
	}
	const auto undone = editor.conflict_view();
	if (!check(undone != original && both_conflicts(undone, 3) && editor.history().revision() == 3 &&
						editor.history().undo_count() == 0 && editor.history().redo_count() == 1 &&
						seed::conflict_state(editor.history().current()),
				"Undo restores both exact conflicts and the redo cursor")) {
		return false;
	}
	const auto undone_unsupported = index_of(undone, seed::unsupported, ConflictReason::UnsupportedField);
	if (!check(editor.redo(3) && !editor.discard_conflict(undone, *undone_unsupported),
				"Redo invalidates the two-conflict list even for the surviving row")) {
		return false;
	}

	const auto redone = editor.conflict_view();
	if (!check(redone != partial && partial_state(editor, redone, 4, 1, 0) &&
						editor.discard_conflict(redone, 0) && !editor.conflict_view() &&
						fixture::retained_state(editor.history(), 5, 6, 2, 0, fixture::migrated) &&
						editor.history().current().high_water() == 100,
				"discard the last conflict and recover the exact migrated scene")) {
		return false;
	}

	const LocalBounds box{ { -0.5, -0.5, -0.5 }, { 0.5, 0.5, 0.5 } };
	const ViewportRay ray{ { 2, 5, 2 }, { 0, 0, -1 } };
	const auto frame = editor.capture({ { 7, box } });
	if (!check(frame && editor.click(frame, ray) == ViewportAction::Selected && editor.undo(5) &&
						editor.click(frame, ray) == ViewportAction::StaleEpoch && !editor.capture({}),
				"Undo into conflict invalidates a previously usable viewport frame")) {
		return false;
	}
	const auto reopened_conflict = editor.conflict_view();
	if (!check(partial_state(editor, reopened_conflict, 6, 1, 1) &&
						!editor.start_play() && !editor.playing() && editor.runtime().epoch() == 0 &&
						editor.conflict_view() == reopened_conflict &&
						partial_state(editor, reopened_conflict, 6, 1, 1),
				"Play refuses the unresolved draft without changing its issued view or redo")) {
		return false;
	}
	if (!check(reopened_conflict != redone &&
						!editor.discard_conflict(redone, 0) && editor.conflict_view() == reopened_conflict &&
						editor.redo(6) && !editor.conflict_view() && !editor.discard_conflict(reopened_conflict, 0) &&
						fixture::retained_state(editor.history(), 7, 6, 2, 0, fixture::migrated),
				"old list refusal preserves redo and Redo restores the repaired scene and edit cursor")) {
		return false;
	}
	const auto fresh = editor.capture({ { 7, box } });
	if (!check(fresh && fresh->bounds.epoch != frame->bounds.epoch && fresh->bounds.revision == 7 &&
						editor.click(frame, ray) == ViewportAction::StaleEpoch,
				"the new projection has a fresh epoch and the old frame stays stale")) {
		return false;
	}
	const auto action = editor.click(fresh, ray);
	const auto selection = editor.selection();
	if (!check((action == ViewportAction::Selected || action == ViewportAction::Unchanged) &&
						selection && selection->root.row.id == StableId{ 7 },
				"the fresh frame picks the migrated node by its stable identity")) {
		return false;
	}

	const auto expected = editor.history().current().activation_snapshot();
	if (!check(expected && editor.start_play() && editor.playing() &&
						editor.runtime().snapshot() == *expected && !editor.conflict_view() &&
						!editor.discard_conflict(reopened_conflict, 0),
				"Play starts from the repaired draft and refuses the retained conflict list")) {
		return false;
	}
	const auto first_epoch = editor.runtime().epoch();
	if (!check(first_epoch && editor.stop_play(first_epoch) && !editor.playing() &&
						editor.runtime().epoch() == 0 && !editor.conflict_view() &&
						!editor.discard_conflict(reopened_conflict, 0) &&
						fixture::retained_state(editor.history(), 7, 6, 2, 0, fixture::migrated),
				"Stop preserves the repaired history and the old conflict list stays invalid") ||
			!check(editor.start_play() && editor.playing(), "the repaired draft can start Play again")) {
		return false;
	}
	const auto second_epoch = editor.runtime().epoch();
	if (!check(second_epoch && second_epoch != first_epoch && editor.runtime().snapshot() == *expected &&
						!editor.conflict_view() && !editor.discard_conflict(reopened_conflict, 0) &&
						!editor.stop_play(first_epoch) && editor.playing(),
				"restart uses a new epoch and refuses the previous epoch and conflict list")) {
		return false;
	}

	// The same undo is eligible immediately after Stop, with no intervening History change.
	if (!check(!editor.undo(7) && editor.playing() && editor.runtime().epoch() == second_epoch &&
						editor.runtime().snapshot() == *expected &&
						fixture::retained_state(editor.history(), 7, 6, 2, 0, fixture::migrated),
				"Play blocks an eligible undo without changing the simulation or repaired History") ||
			!check(editor.stop_play(second_epoch) && !editor.playing() &&
							editor.runtime().epoch() == 0 && !editor.conflict_view() &&
							!editor.discard_conflict(reopened_conflict, 0) &&
							fixture::retained_state(editor.history(), 7, 6, 2, 0, fixture::migrated) && editor.undo(7),
					"Stop preserves revision 7 and permits the identical undo")) {
		return false;
	}

	const auto after_stop = editor.conflict_view();
	if (!check(after_stop != reopened_conflict && partial_state(editor, after_stop, 8, 1, 1) &&
						!editor.start_play() && !editor.playing() && editor.runtime().epoch() == 0 &&
						editor.conflict_view() == after_stop && partial_state(editor, after_stop, 8, 1, 1),
				"failed Play at revision 8 preserves the fresh unsupported-field view and pending redo")) {
		return false;
	}
	return check(editor.redo(8) && !editor.conflict_view() &&
					fixture::retained_state(editor.history(), 9, 6, 2, 0, fixture::migrated),
			"redo after failed Play restores the repaired scene at revision 9");
}

} // namespace egp::native_world_test::authoring_session_discard_cases

inline bool run_authoring_session_discard_cases() {
	return egp::native_world_test::authoring_session_discard_cases::run();
}
