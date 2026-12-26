#pragma once

#include "scene_role_membership_cases.h"
#include "core/egp_world/scene_operations.h"

#include <map>
#include <utility>

// Separate entry for the authoring target that links History and scene operations.
inline bool run_scene_role_deletion_cases() {
	using namespace egp;
	using namespace egp::documents;
	using namespace egp::native_world_test::scene_role_membership_cases;
	const std::map<Key, StableId> ids{ { root, 71 }, { left, 19 }, { right, 83 } };
	auto scene = authored();
	auto bound = Draft::rehydrate(scene, ids, {}, 100);
	if (!bound || !exact(*bound)) return false;
	History history(std::move(*bound));
	const Draft *cursor = &history.current();
	if (stage_scene(history, 1, 83, DeleteSubtree{}) || history.revision() != 1 ||
			history.undo_count() || history.redo_count() || &history.current() != cursor ||
			history.current().revision() != 1 || !exact(history.current())) {
		return false;
	}
	// Remove only the binding. The other placement still uses the shared tree.
	scene.roles->nodes.erase(scene.roles->nodes.begin());
	auto unbound = Draft::rehydrate(std::move(scene), ids, {}, 100);
	if (!unbound) return false;
	History control(std::move(*unbound));
	const auto deletion = stage_scene(control, 1, 83, DeleteSubtree{});
	const Snapshot survivors{ { 19, 71, { 0, 3, 0 } }, { 71, 0, { 2, 0, 0 } } };
	return deletion && deletion->records == survivors && control.commit_scene(1, *deletion) &&
			control.revision() == 2 && control.undo_count() == 1 && !control.current().id(right) &&
			control.current().id(left) == 19 && control.current().high_water() == 100 &&
			control.current().activation_snapshot() == survivors;
}
