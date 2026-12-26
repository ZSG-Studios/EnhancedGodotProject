#pragma once

#include "core/egp_world/prefab_inspector.h"
#include "prefab_definition_cases.h"

#include <iostream>

namespace egp::native_world_test::prefab_inspector_cases {

using namespace documents;
namespace fixture = prefab_definition_cases;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world prefab inspector: " << description << '\n';
	}
	return condition;
}

inline bool seed(History &history) {
	return history.commit(1, { Property{ fixture::translation(fixture::left), {}, fixture::promoted_local },
									Property{ fixture::translation(fixture::right), {}, fixture::old_local } }) &&
			fixture::committed_state(history, 2, 1, 0, false);
}

inline bool selection_and_apply() {
	History history{ Draft(fixture::fixture_scene()) };
	PrefabInspector panel(history);
	PrefabInspector peer(history);
	if (!check(seed(history), "seed the source override and right-hand explicit mask")) {
		return false;
	}

	const auto first = panel.select(2, 6);
	if (!check(first && first->row.id == 6 && first->row.parent == 5 && first->row.label == "Trim" &&
						fixture::same_pin(first->row.pin, fixture::lamp_pin.doc, 1) &&
						fixture::same_target(first->target, fixture::translation(fixture::left)) &&
						first->inherited == fixture::old_local && first->explicit_value == fixture::promoted_local &&
						first->effective == fixture::promoted_local,
				"bind the selected stable ID, nested definition and typed local field")) {
		return false;
	}

	const auto stale = panel.preview(first, PrefabFieldAction::ApplyDefinition);
	const auto selected = panel.select(2, 6);
	if (!check(stale && selected && selected != first &&
						!panel.preview(first, PrefabFieldAction::ApplyDefinition) && !panel.commit(stale) &&
						fixture::committed_state(history, 2, 1, 0, false),
				"same-revision reselection invalidates the old selection and request")) {
		return false;
	}

	const auto request = panel.preview(selected, PrefabFieldAction::ApplyDefinition);
	const auto peer_selection = peer.select(2, 6);
	if (!check(request && peer_selection && request->selection == selected &&
						request->affected_instances == 3 && request->effective_changes == 1 &&
						!peer.preview(selected, PrefabFieldAction::ApplyDefinition) && !peer.commit(request) &&
						fixture::committed_state(history, 2, 1, 0, false),
				"refuse the other Inspector host and leave the authored state unchanged")) {
		return false;
	}
	const auto *detail = std::get_if<std::shared_ptr<const DefinitionPreview>>(&request->detail);
	if (!check(detail && *detail && (*detail)->instances.size() == 3 &&
						fixture::check_impact((*detail)->instances[0], 12, fixture::right,
								fixture::old_local, fixture::old_local, fixture::old_local) &&
						fixture::check_impact((*detail)->instances[1], 6, fixture::left,
								fixture::promoted_local, fixture::promoted_local, fixture::promoted_local) &&
						fixture::check_impact((*detail)->instances[2], 9, fixture::middle,
								{}, fixture::old_local, fixture::promoted_local),
				"report all affected occurrences in authored order with exactly one effective change")) {
		return false;
	}

	return check(panel.commit(request) && !panel.commit(request) &&
					fixture::committed_state(history, 3, 2, 0, true),
			   "apply one transaction with unchanged placement, parents, names and override masks") &&
			check(history.undo(3) && !panel.preview(selected, PrefabFieldAction::ApplyDefinition) &&
						!panel.commit(request) && fixture::committed_state(history, 4, 1, 1, false),
					"undo restores exact placements and retires the old selection") &&
			check(history.redo(4) && !panel.commit(request) && fixture::committed_state(history, 5, 2, 0, true),
					"redo restores the promotion without revalidating a consumed request");
}

inline bool revert_and_cancel() {
	History history{ Draft(fixture::fixture_scene()) };
	PrefabInspector panel(history);
	if (!check(seed(history), "seed independent Inspector revert case")) {
		return false;
	}
	const auto original_records = history.current().activation_snapshot();
	const auto masked = panel.select(2, 12);
	const auto revert = panel.preview(masked, PrefabFieldAction::RevertInstance);
	if (!check(masked && revert && revert->selection == masked && revert->affected_instances == 1 &&
						revert->effective_changes == 0,
				"preview an equal-valued override removal independently of effective motion")) {
		return false;
	}
	const auto *detail = std::get_if<std::shared_ptr<const PrefabPreview>>(&revert->detail);
	if (!check(detail && *detail && (*detail)->anchor == 12 && (*detail)->changes.size() == 1 &&
						fixture::same_target((*detail)->changes[0].property.target, fixture::translation(fixture::right)) &&
						(*detail)->changes[0].property.before == fixture::old_local &&
						!(*detail)->changes[0].property.after && panel.commit(revert) &&
						history.revision() == 3 && history.undo_count() == 2 && history.redo_count() == 0 &&
						!history.current().explicit_value(fixture::translation(fixture::right)) &&
						history.current().explicit_value(fixture::translation(fixture::left)) == fixture::promoted_local &&
						history.current().activation_snapshot() == original_records &&
						fixture::same_pin(history.current().scene().entry, fixture::scene_pin.doc, 1),
				"revert only the selected explicit presence without changing pose, bindings or entry pin") ||
			!check(history.undo(3) && fixture::committed_state(history, 4, 1, 1, false),
					"undo restores the equal-valued mask and leaves a redo entry")) {
		return false;
	}

	const auto source = panel.select(4, 6);
	const auto cancelled = panel.preview(source, PrefabFieldAction::RevertInstance);
	return check(source && cancelled && cancelled->affected_instances == 1 && cancelled->effective_changes == 1 &&
						panel.cancel(cancelled) && !panel.cancel(cancelled) && !panel.commit(cancelled) &&
						fixture::committed_state(history, 4, 1, 1, false),
				"cancel a value-changing revert without consuming redo or modifying the placement");
}

inline std::shared_ptr<const InspectorView> select_loaded_row(
		PrefabInspector &panel, const History &history, const HierarchyRow &row) {
	const auto result = panel.select_row(history, history.revision(), row);
	const auto *selection = std::get_if<std::shared_ptr<const InspectorView>>(&result);
	return selection ? *selection : nullptr;
}

inline bool row_policy() {
	History history{ Draft(fixture::fixture_scene()) };
	History foreign{ Draft(fixture::fixture_scene()) };
	PrefabInspector panel(history);
	Inspector local_inspector(history);
	Inspector foreign_inspector(foreign);
	if (!check(seed(history) && seed(foreign) && local_inspector.select(2, 6) &&
						foreign_inspector.select(2, 6), "acquire real rows from two identically seeded live owners")) {
		return false;
	}
	const auto local_view = local_inspector.inspect();
	const auto foreign_view = foreign_inspector.inspect();
	if (!check(local_view && foreign_view && local_view->row.id == 6 && foreign_view->row.id == 6 &&
						fixture::same_target(local_view->target, fixture::translation(fixture::left)) &&
						fixture::same_target(local_view->target, foreign_view->target),
				"foreign and local rows collide on numeric ID, revision and typed target")) {
		return false;
	}

	const auto refuse = [&](const HierarchyRow &current, const History &origin, std::uint64_t revision,
						const HierarchyRow &row, PrefabSelectionError expected) {
		const auto live = select_loaded_row(panel, history, current);
		const auto pending = panel.preview(live, PrefabFieldAction::ApplyDefinition);
		if (!live || !pending || pending->selection != live) {
			return false;
		}
		const auto result = panel.select_row(origin, revision, row);
		const auto *error = std::get_if<PrefabSelectionError>(&result);
		return error && *error == expected && !panel.commit(pending) &&
				!panel.preview(live, PrefabFieldAction::ApplyDefinition);
	};
	HierarchyRow unavailable = local_view->row;
	unavailable.key.path.back() = Placement{ 99 };
	HierarchyRow wrong_id = local_view->row;
	wrong_id.id = 9;
	HierarchyRow wrong_pin = local_view->row;
	++wrong_pin.pin.revision;

	if (!check(refuse(local_view->row, foreign, 2, foreign_view->row, PrefabSelectionError::WrongOwner),
				"reject a real foreign owner despite matching IDs and revision") ||
			!check(!history.current().id(unavailable.key) &&
						refuse(local_view->row, history, 2, unavailable, PrefabSelectionError::Unavailable),
					"reject an unavailable key even though the supplied numeric ID is live") ||
			!check(refuse(local_view->row, history, 2, wrong_id, PrefabSelectionError::BindingMismatch),
					"reject a real key paired with another live stable ID") ||
			!check(refuse(local_view->row, history, 2, wrong_pin, PrefabSelectionError::BindingMismatch),
					"reject a correct key and ID paired with a mismatched definition pin") ||
			!check(fixture::committed_state(history, 2, 1, 0, false) &&
						fixture::committed_state(foreign, 2, 1, 0, false),
					"refusals invalidate gestures while preserving both authored scenes and History cursors")) {
		return false;
	}

	const auto loaded = select_loaded_row(panel, history, local_view->row);
	const auto apply = panel.preview(loaded, PrefabFieldAction::ApplyDefinition);
	if (!check(loaded && apply && panel.commit(apply) &&
						fixture::committed_state(history, 3, 2, 0, true) && history.undo(3) &&
						fixture::committed_state(history, 4, 1, 1, false) && local_inspector.select(4, 6),
				"valid loaded row applies and exact undo restores the original ID and pin")) {
		return false;
	}
	const auto restored = local_inspector.inspect();
	if (!check(restored && restored->row.id == local_view->row.id &&
						fixture::same_target(restored->target, local_view->target) &&
						refuse(restored->row, history, 2, local_view->row, PrefabSelectionError::StaleRevision) &&
						fixture::committed_state(history, 4, 1, 1, false),
				"old row revision is stale after undo even when its key, ID and pin are restored")) {
		return false;
	}
	const auto refreshed = select_loaded_row(panel, history, restored->row);
	const auto preview = panel.preview(refreshed, PrefabFieldAction::ApplyDefinition);
	return check(refreshed && preview && panel.cancel(preview) && !panel.commit(preview) &&
						fixture::committed_state(history, 4, 1, 1, false) && history.redo(4) &&
						fixture::committed_state(history, 5, 2, 0, true),
				"a fresh loaded row restores preview and cancellation leaves exact redo intact");
}

} // namespace egp::native_world_test::prefab_inspector_cases

inline bool run_prefab_inspector_cases() {
	using namespace egp::native_world_test::prefab_inspector_cases;
	const bool apply = selection_and_apply();
	const bool revert = revert_and_cancel();
	const bool rows = row_policy();
	return apply && revert && rows;
}
