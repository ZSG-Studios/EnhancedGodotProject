#pragma once

#include "prefab_inspector_cases.h"

namespace egp::native_world_test::prefab_reselection_cases {

inline bool check_branch() {
	using namespace documents;
	namespace panel_cases = prefab_inspector_cases;
	namespace fixture = prefab_definition_cases;
	using panel_cases::check;

	History history{ Draft(fixture::fixture_scene()) };
	Inspector hierarchy(history);
	PrefabInspector panel(history);
	PrefabInspector peer(history);
	if (!check(panel_cases::seed(history) && hierarchy.select(2, 6), "select the loaded left instance")) {
		return false;
	}
	const auto original = hierarchy.inspect();
	if (!check(original.has_value(), "read the original hierarchy row")) {
		return false;
	}
	const auto selected = panel_cases::select_loaded_row(panel, history, original->row);
	const auto pending = panel.preview(selected, PrefabFieldAction::ApplyDefinition);

	// Leave the first request unconsumed. Give redo a distinct operation so
	// replaying it cannot satisfy the expected definition promotion.
	const auto masked = peer.select(2, 12);
	const auto revert = peer.preview(masked, PrefabFieldAction::RevertInstance);
	if (!check(selected && pending && pending->selection == selected && masked && revert &&
						peer.commit(revert) && !history.current().explicit_value(fixture::translation(fixture::right)) &&
						history.undo(3) && fixture::committed_state(history, 4, 1, 1, false),
				"undo the peer's mask removal while the original promotion is pending")) {
		return false;
	}
	if (!check(!panel.commit(pending) && !panel.preview(selected, PrefabFieldAction::ApplyDefinition) &&
						fixture::committed_state(history, 4, 1, 1, false) && hierarchy.select(4, 6),
				"reject the unconsumed request after undo without disturbing redo")) {
		return false;
	}

	const auto restored = hierarchy.inspect();
	if (!check(restored && restored->row.id == original->row.id &&
						fixture::same_target(restored->target, original->target) &&
						fixture::same_pin(restored->row.pin, original->row.pin.doc, original->row.pin.revision),
				"reacquire the original placement and definition pin at the new revision")) {
		return false;
	}
	const auto fresh = panel_cases::select_loaded_row(panel, history, restored->row);
	const auto replacement = panel.preview(fresh, PrefabFieldAction::ApplyDefinition);
	return check(fresh && fresh != selected && replacement && replacement != pending &&
							replacement->selection == fresh && !panel.commit(pending) && panel.commit(replacement) &&
							!panel.commit(replacement) && fixture::committed_state(history, 5, 2, 0, true) &&
							!history.redo(5) && fixture::committed_state(history, 5, 2, 0, true),
			"apply the fresh promotion once, preserve placements and invalidate the old redo branch");
}

} // namespace egp::native_world_test::prefab_reselection_cases

inline bool run_prefab_reselection_cases() {
	return egp::native_world_test::prefab_reselection_cases::check_branch();
}
