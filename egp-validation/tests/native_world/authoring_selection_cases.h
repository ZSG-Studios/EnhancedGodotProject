#pragma once

#include "core/egp_world/authoring_selection.h"
#include "core/egp_world/scene_operations.h"
#include "cell_cases.h"

#include <iostream>
#include <memory>

namespace egp::native_world_test::authoring_selection_cases {

using namespace documents;
namespace fixture = cell_cases;
using Decision = ReferenceDecision;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world authoring selection: " << description << '\n';
	}
	return condition;
}

inline bool select_read_only(AuthoringSelection &selection, const AuthoringPublisher &publisher,
		const History &history, LevelTransition &levels, AuthoringPublisher::Ticket ticket,
		const AuthoringReference &reference, const std::shared_ptr<const InspectorView> &expected_prior,
		AuthoringSelectionResult expected, const ReferenceAvailabilityView *absence = nullptr) {
	const auto *world = levels.world();
	const auto *cells = levels.cells();
	if (!world || !cells) {
		return false;
	}
	const auto prior = selection.current();
	const fixture::Observation before(*world);
	const auto checkpoint = levels.capture();
	const auto retired = world->retired_ids();
	const bool west_active = cells->active(fixture::west);
	const bool east_active = cells->active(fixture::east);
	const auto records = history.current().activation_snapshot();
	const auto draft_revision = history.current().revision();
	const auto revision = history.revision();
	const auto undo = history.undo_count();
	const auto redo = history.redo_count();

	const auto result = selection.select_loaded(publisher, levels, ticket, reference, expected_prior, absence);
	const auto current = selection.current();
	const bool resolved = expected == AuthoringSelectionResult{ Decision::Resolved };
	return result == expected && (resolved ? current && current != prior : current == prior) &&
			levels.world() == world && levels.cells() == cells && before.matches(*world) &&
			checkpoint && levels.capture() == checkpoint && world->retired_ids() == retired &&
			cells->active(fixture::west) == west_active && cells->active(fixture::east) == east_active &&
			history.current().activation_snapshot() == records && history.current().revision() == draft_revision &&
			history.revision() == revision && history.undo_count() == undo && history.redo_count() == redo;
}

inline bool loaded_selection() {
	TypeRegistry types;
	FixedStep clock(10, 1);
	LevelTransition levels(types, clock);
	History host{ Draft(fixture::fixture_scene(), 10) };
	AuthoringSelection selection(host);
	AuthoringPublisher publisher(host, levels);
	const Key key{ fixture::instance, { Placement{ 1 } }, Object{ 2 } };
	const auto reference = capture_authoring_reference(host.current(), key);
	const auto initial_revision = host.revision();
	if (!check(types.freeze() && reference && reference->id == fixture::west_child &&
						host.commit(initial_revision, { Rename{ Pin{ Doc{ 2 }, 1 }, Object{ 2 }, "Selected child" } }),
				"preserve the target identity across a pin and History revision change")) {
		return false;
	}

	const auto loaded_revision = host.revision();
	const auto ticket = publisher.prepare({ fixture::west });
	if (!check(ticket && publisher.publish(ticket) &&
						select_read_only(selection, publisher, host, levels, ticket, *reference, {}, Decision::Resolved),
				"select the fresh typed reference through the published level and prefab inspector")) {
		return false;
	}
	const auto selected = selection.current();
	if (!check(selected && selected->row.id == reference->id &&
						!(selected->target.key < key) && !(key < selected->target.key) &&
						selected->row.pin.doc == Doc{ 2 } && selected->row.pin.revision == 2 &&
						selected->row.label == "Selected child" && selected->row.membership.cell == reference->cell,
				"the resolved selection contains the current exact row and renamed definition")) {
		return false;
	}

	const ReferenceAvailabilityView unloaded{ host, loaded_revision, *reference, ReferenceAvailability::Unloaded };
	if (!check(select_read_only(selection, publisher, host, levels, 0, *reference, selected, Decision::Unavailable) &&
						select_read_only(selection, publisher, host, levels, ticket, *reference, {}, PrefabSelectionError::BindingMismatch) &&
						select_read_only(selection, publisher, host, levels, ticket, *reference, selected, Decision::Unavailable, &unloaded),
				"absent ticket, stale prior and contradictory unload preserve the accepted selection") ||
			!check(levels.cells()->deactivate(fixture::west) && !levels.cells()->member(reference->id) &&
							host.current().id(key) == reference->id &&
							select_read_only(selection, publisher, host, levels, ticket, *reference, selected, Decision::Unavailable) &&
							select_read_only(selection, publisher, host, levels, ticket, *reference, selected, Decision::Unloaded, &unloaded),
					"absence without evidence and corroborated unload preserve the prior view without reloading")) {
		return false;
	}

	const auto cell_ticket = levels.cells()->prepare(fixture::west);
	if (!check(cell_ticket && levels.cells()->activate(cell_ticket) &&
						select_read_only(selection, publisher, host, levels, ticket, *reference, selected, Decision::Resolved),
				"explicit reactivation selects a distinct fresh view for the same ID")) {
		return false;
	}
	const auto reselected = selection.current();
	const auto removal = stage_scene(host, loaded_revision, fixture::west_root, DeleteSubtree{});
	if (!check(removal && host.commit_bound_scene(loaded_revision, *removal) && !host.current().id(key) &&
						select_read_only(selection, publisher, host, levels, ticket, *reference, reselected, Decision::Unavailable),
				"accepted authored removal invalidates the prior publication without clearing the view")) {
		return false;
	}

	const auto retired_revision = host.revision();
	const auto retired_ticket = publisher.prepare({ fixture::east });
	const ReferenceAvailabilityView deletion{ host, retired_revision, *reference, ReferenceAvailability::Deleted };
	const ReferenceAvailabilityView stale_deletion{ host, loaded_revision, *reference, ReferenceAvailability::Deleted };
	if (!check(retired_ticket && publisher.publish(retired_ticket) &&
						select_read_only(selection, publisher, host, levels, ticket, *reference, reselected, Decision::Unavailable) &&
						select_read_only(selection, publisher, host, levels, retired_ticket, *reference, reselected, Decision::Unavailable) &&
						select_read_only(selection, publisher, host, levels, retired_ticket, *reference, reselected, Decision::Unavailable, &stale_deletion) &&
						select_read_only(selection, publisher, host, levels, retired_ticket, *reference, reselected, Decision::Deleted, &deletion),
				"old tickets and stale absence preserve the view; only current deletion evidence classifies retirement")) {
		return false;
	}
	selection.clear();
	return check(!selection.current(), "explicit clear removes the preserved presentation");
}

} // namespace egp::native_world_test::authoring_selection_cases

inline bool run_authoring_selection_cases() {
	return egp::native_world_test::authoring_selection_cases::loaded_selection();
}
