#pragma once

#include "core/egp_world/editor_session.h"

#include <iostream>
#include <memory>

namespace egp::native_world_test::frame_delivery_cases {

using namespace documents;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world frame_delivery: " << description << '\n';
	}
	return condition;
}

inline bool exercise_delivery() {
	const Pin pin{ Doc{ 7 }, 1 };
	const Instance instance{ 3 };
	const Scene scene{ pin, instance, { { pin, {
		{ Object{ 10 }, {}, { 0, 0, 0 }, "parent" },
		{ Object{ 20 }, Object{ 10 }, { 4, 0, 0 }, "child" },
	}, {} } } };
	EditorSession editor{ Draft(scene, 101) };
	const auto &history = editor.history();
	const Key parent_key{ instance, {}, Object{ 10 } };
	const auto parent = history.current().id(parent_key);
	const auto child = history.current().id({ instance, {}, Object{ 20 } });
	const auto revision = history.revision();
	if (!check(parent && child && *parent != *child && editor.select(revision, *parent), "resolve authored IDs")) {
		return false;
	}
	const LocalBounds box{ { -0.5, -0.5, -0.5 }, { 0.5, 0.5, 0.5 } };
	const ViewportRay at_parent{ { 0, 0, 3 }, { 0, 0, -1 } };
	const ViewportRay at_child{ { 4, 0, 3 }, { 0, 0, -1 } };
	const ViewportRay at_moved_parent{ { 2, 0, 3 }, { 0, 0, -1 } };
	const auto old = editor.capture({ { *child, box } });
	const auto pending = editor.begin_drag(revision, Preserve::Local);
	if (!check(old && old->presentation && pending && editor.update_drag(*pending, { 9, 0, 0 }),
				"start provisional parent motion before changing pickable bounds")) {
		return false;
	}

	// The same two rays exchange hit and miss without a numerical pin changing.
	const auto current = editor.capture({ { *parent, box } });
	if (!check(current && current->presentation && old != current &&
						old->presentation->epoch == current->presentation->epoch &&
						old->presentation->tick == current->presentation->tick && current->presentation->tick == revision &&
						old->bounds.revision == current->bounds.revision && current->bounds.revision == revision &&
						old->draft_revision == current->draft_revision,
				"bounds-only recapture keeps epoch, tick and both revisions")) {
		return false;
	}
	const auto copy = std::make_shared<const EditorFrame>(*current);
	if (!check(editor.click(old, at_child) == ViewportAction::StaleEpoch &&
						editor.click(old, at_parent) == ViewportAction::StaleEpoch &&
						editor.click(copy, at_child) == ViewportAction::StaleEpoch &&
						editor.click(current, at_parent) == ViewportAction::Unchanged,
				"reject stale hit, stale miss and copied envelope sharing the current presentation")) {
		return false;
	}
	const auto preview = editor.preview(*pending);
	if (!check(preview && preview->root == *parent && preview->world == Vec3{ 9, 0, 0 } &&
						editor.click(current, at_child) == ViewportAction::Cleared && !editor.selection() &&
						!editor.preview(*pending) && !editor.commit_drag(*pending) &&
						history.revision() == revision && history.undo_count() == 0,
				"only the delivered miss cancels the drag, without committing its preview")) {
		return false;
	}

	if (!check(editor.click(current, at_parent) == ViewportAction::Selected, "reselect the committed parent")) {
		return false;
	}
	const auto move = editor.begin_drag(revision, Preserve::Local);
	if (!check(move && editor.update_drag(*move, { 2, 0, 0 }) && !editor.cancel_drag(*pending) &&
						editor.commit_drag(*move) && history.revision() == revision + 1 && history.undo_count() == 1,
				"late cancellation cannot discard the replacement drag")) {
		return false;
	}
	const auto fresh = editor.capture({ { *parent, box } });
	if (!check(fresh && fresh->presentation && fresh->presentation->epoch != current->presentation->epoch &&
						fresh->presentation->tick == history.revision() && history.current().id(parent_key) == parent &&
						editor.select(history.revision(), *child), "rebuild the projection with the same parent ID")) {
		return false;
	}
	const auto child_drag = editor.begin_drag(history.revision(), Preserve::Local);
	if (!check(child_drag && editor.update_drag(*child_drag, { 5, 0, 0 }) &&
						editor.click(current, at_parent) == ViewportAction::StaleEpoch &&
						editor.click(current, at_moved_parent) == ViewportAction::StaleEpoch && editor.preview(*child_drag) &&
						editor.click(fresh, at_moved_parent) == ViewportAction::Selected &&
						!editor.preview(*child_drag) && !editor.commit_drag(*child_drag),
				"old epoch cannot interrupt a child drag, fresh parent hit cancels it")) {
		return false;
	}
	const auto selected = editor.selection();
	return check(selected && selected->root.row.id == *parent && selected->root.effective == Vec3{ 2, 0, 0 } &&
					history.revision() == revision + 1 && history.undo_count() == 1,
			"fresh selection resolves the same authored parent with exactly one committed motion");
}

} // namespace egp::native_world_test::frame_delivery_cases

inline bool run_frame_delivery_cases() {
	return egp::native_world_test::frame_delivery_cases::exercise_delivery();
}
