#pragma once

#include "core/egp_world/editor_session.h"
#include "authoring_session_discard_cases.h"

#include <iostream>
#include <vector>

namespace egp::native_world_test::editor_session_cases {

using namespace documents;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world editor_session: " << description << '\n';
	}
	return condition;
}

inline bool exercise_session() {
	const Pin pin{ Doc{ 1 }, 1 };
	const Instance instance{ 1 };
	const Scene scene{ pin, instance, { { pin, {
		{ Object{ 1 }, {}, { 2, 0, 0 }, "same" },
		{ Object{ 2 }, Object{ 1 }, { 3, 0, 0 }, "same" },
	}, {} } } };
	EditorSession editor{ Draft(scene) };
	const LocalBounds box{ { -0.5, -0.5, -0.5 }, { 0.5, 0.5, 0.5 } };
	const ViewportRay base_pick{ { 5, 0, 2 }, { 0, 0, -1 } };
	const ViewportRay edited_pick{ { 9, 0, 2 }, { 0, 0, -1 } };

	if (!check(editor.select(1, 1, SelectionScope::Subtree), "select the authored root and subtree by typed ID")) {
		return false;
	}
	const auto subtree = editor.selection();
	if (!check(subtree && subtree->ids == std::vector<StableId>{ 1, 2 } &&
						subtree->root.row.key.scene == instance && subtree->root.row.key.object == Object{ 1 },
				"subtree selection exposes the typed root key and both stable IDs")) {
		return false;
	}

	const auto old_frame = editor.capture({ { 2, box } });
	const auto frame = editor.capture({ { 2, box } });
	if (!check(old_frame && frame && editor.click(old_frame, base_pick) == ViewportAction::StaleEpoch &&
						editor.click(frame, base_pick) == ViewportAction::Selected,
				"a replaced frame is stale and its replacement selects the child")) {
		return false;
	}
	const auto selected = editor.selection();
	if (!check(selected && selected->ids == std::vector<StableId>{ 2 } &&
						selected->root.target.key.scene == instance && selected->root.target.key.object == Object{ 2 } &&
						selected->root.target.component == Component::transform && selected->root.target.field == Field::local,
				"the pick distinguishes same-label objects and resolves the typed transform target") ||
			!check(editor.set_local(selected->token, { 7, 0, 0 }) &&
							editor.click(frame, base_pick) == ViewportAction::StaleEpoch,
					"committed edit invalidates the pre-edit pick frame")) {
		return false;
	}
	const auto edited = editor.selection();
	const auto edited_frame = editor.capture({ { 2, box } });
	if (!check(edited && edited->root.effective == Vec3{ 7, 0, 0 } && edited_frame &&
						editor.click(edited_frame, edited_pick) == ViewportAction::Unchanged &&
						editor.history().revision() == 2 && editor.undo(2) &&
						editor.click(edited_frame, edited_pick) == ViewportAction::StaleEpoch,
				"the edited pose can be picked and Undo invalidates that displayed frame")) {
		return false;
	}

	const auto restored = editor.selection();
	const auto pre_play_frame = editor.capture({ { 2, box } });
	const auto drag = editor.begin_drag(3, Preserve::World);
	if (!check(restored && restored->ids == std::vector<StableId>{ 2 } && !restored->root.explicit_value &&
						restored->root.effective == Vec3{ 3, 0, 0 } && pre_play_frame && drag &&
						editor.update_drag(*drag, { 20, 0, 0 }),
				"Undo restores the inherited pose while a new world-space drag remains provisional")) {
		return false;
	}
	const auto preview = editor.preview(*drag);
	if (!check(preview && preview->root == 2 && preview->local == Vec3{ 18, 0, 0 } && preview->world == Vec3{ 20, 0, 0 } &&
						editor.history().revision() == 3 && editor.history().redo_count() == 1 &&
						editor.click(pre_play_frame, base_pick, 1) == ViewportAction::InvalidPick && editor.preview(*drag),
				"an invalid hit index preserves the active preview and history") ||
			!check(editor.start_play() && editor.playing() && !editor.start_play() && !editor.preview(*drag) &&
							!editor.commit_drag(*drag) && !editor.undo(3) && !editor.redo(3) &&
							!editor.capture({ { 2, box } }) &&
							editor.click(pre_play_frame, base_pick) == ViewportAction::StaleEpoch,
					"Play cancels the preview, rejects authoring mutations, and invalidates picks")) {
		return false;
	}

	auto &runtime = editor.runtime();
	const auto epoch = runtime.epoch();
	const Snapshot initial{ { 1, 0, { 2, 0, 0 } }, { 2, 1, { 3, 0, 0 } } };
	const Handle live_child = runtime.find(2);
	if (!check(epoch && runtime.snapshot() == initial && runtime.destroy(live_child) &&
						runtime.find(2) == Handle{} && !editor.stop_play(0) && editor.playing(),
				"Play starts from committed authoring state and a wrong epoch cannot stop runtime edits") ||
			!check(editor.stop_play(epoch) && !editor.playing() && runtime.epoch() == 0 && !runtime.alive(live_child) &&
							!editor.stop_play(epoch) && editor.history().revision() == 3 && editor.history().redo_count() == 1 &&
							editor.click(pre_play_frame, base_pick) == ViewportAction::StaleEpoch &&
							!editor.set_local(restored->token, { 99, 0, 0 }),
					"Stop drops runtime changes and invalidates the old authoring frame and token")) {
		return false;
	}

	const auto after_stop = editor.selection();
	const auto fresh = editor.capture({ { 2, box } });
	if (!check(after_stop && after_stop->ids == std::vector<StableId>{ 2 } &&
						after_stop->root.effective == Vec3{ 3, 0, 0 } && !after_stop->root.explicit_value &&
						fresh && editor.click(fresh, base_pick) == ViewportAction::Unchanged && editor.redo(3),
				"fresh capture finds the preserved authored child and its edit can be redone")) {
		return false;
	}
	const auto redone = editor.selection();
	const auto next_drag = editor.begin_drag(4, Preserve::World);
	if (!check(redone && redone->root.effective == Vec3{ 7, 0, 0 } && next_drag &&
						!editor.commit_drag(*drag) && editor.update_drag(*next_drag, { 12, 0, 0 }) &&
						editor.commit_drag(*next_drag),
				"redo restores the edit and a delayed release cannot disturb the new gesture")) {
		return false;
	}
	const auto result = editor.selection();
	return check(result && result->ids == std::vector<StableId>{ 2 } &&
						result->root.explicit_value == Vec3{ 10, 0, 0 } && editor.history().revision() == 5,
				"the new world-space drag commits exactly one authored local override");
}

} // namespace egp::native_world_test::editor_session_cases

inline bool run_editor_session_cases() {
	const bool session_passed = egp::native_world_test::editor_session_cases::exercise_session();
	const bool discard_passed = ::run_authoring_session_discard_cases();
	return session_passed && discard_passed;
}
