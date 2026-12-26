#pragma once

#include "core/egp_world/authoring_availability.h"
#include "core/egp_world/scene_operations.h"
#include "cell_cases.h"

#include <iostream>
#include <optional>
#include <vector>

namespace egp::native_world_test::authoring_availability_cases {

using namespace documents;
namespace fixture = cell_cases;

inline const Key west_child_key{ fixture::instance, { Placement{ 1 } }, Object{ 2 } };
inline const Key east_child_key{ fixture::instance, { Placement{ 2 } }, Object{ 2 } };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world authoring availability: " << description << '\n';
	}
	return condition;
}

inline bool read_only_observation(const AuthoringPublication &publication, const AuthoringReference &reference,
		std::optional<ReferenceDecision> expected, const ReferenceAvailabilityView *absence = nullptr) {
	auto &levels = publication.levels;
	const World *world = levels.world();
	const CellLifecycle *cells = levels.cells();
	if (!world || !cells) {
		return false;
	}
	const fixture::Observation before(*world);
	const auto saved = levels.capture();
	if (!saved) {
		return false;
	}
	const auto retired = world->retired_ids();
	const bool west_active = cells->active(fixture::west);
	const bool east_active = cells->active(fixture::east);
	const auto &host = publication.host;
	const auto records = host.current().activation_snapshot();
	const auto draft_revision = host.current().revision();
	const auto revision = host.revision();
	const auto undo = host.undo_count();
	const auto redo = host.redo_count();
	const auto view = observe_authoring_availability(publication, reference, absence);
	return (expected ? view && resolve_authoring_reference(host, reference, *view) == *expected : !view) &&
			levels.world() == world && levels.cells() == cells && before.matches(*world) &&
			world->retired_ids() == retired && levels.capture() == saved &&
			cells->active(fixture::west) == west_active && cells->active(fixture::east) == east_active &&
			host.current().activation_snapshot() == records && host.current().revision() == draft_revision &&
			host.revision() == revision && host.undo_count() == undo && host.redo_count() == redo;
}

inline bool check_loaded_and_unloaded() {
	TypeRegistry types;
	FixedStep clock(10, 1);
	LevelTransition levels(types, clock);
	History host{ Draft(fixture::fixture_scene(), 10) };
	const auto west = capture_authoring_reference(host.current(), west_child_key);
	const auto east = capture_authoring_reference(host.current(), east_child_key);
	if (!check(types.freeze() && west && east && west->id == fixture::west_child && east->id == fixture::east_child,
				"freeze the types and capture both authored child bindings")) {
		return false;
	}

	const auto ticket = levels.prepare(host.current(), { fixture::west });
	const AuthoringPublication publication{ host, 1, levels, ticket };
	if (!check(ticket && !observe_authoring_availability(publication, *west) && !levels.world() && !levels.cells() &&
					!levels.capture() && levels.publish(ticket),
				"a prepared level is unavailable until explicitly published") ||
			!check(read_only_observation(publication, *west, ReferenceDecision::Resolved) &&
							read_only_observation(publication, *east, {}),
					"published west resolves while never-activated east remains unavailable")) {
		return false;
	}

	const ReferenceAvailabilityView east_absence{ host, 1, *east, ReferenceAvailability::Unloaded };
	const ReferenceAvailabilityView west_absence{ host, 1, *west, ReferenceAvailability::Unloaded };
	const ReferenceAvailabilityView stale_absence{ host, 0, *west, ReferenceAvailability::Unloaded };
	const AuthoringPublication stale_revision{ host, 0, levels, ticket };
	const AuthoringPublication absent_ticket{ host, 1, levels, 0 };
	if (!check(read_only_observation(publication, *east, {}, &east_absence) &&
					read_only_observation(publication, *west, {}, &west_absence) &&
					read_only_observation(stale_revision, *west, {}) && read_only_observation(absent_ticket, *west, {}),
				"absence claims cannot replace live evidence or make a never-active cell an unload")) {
		return false;
	}

	World &world = *levels.world();
	CellLifecycle &cells = *levels.cells();
	const Handle parent = world.find(fixture::west_root);
	const Handle child = world.find(west->id);
	auto wrong_key = *west;
	wrong_key.key = east->key;
	if (!check(read_only_observation(publication, wrong_key, {}) &&
					world.reparent(child, {}, Preserve::Local) &&
					read_only_observation(publication, *west, {}) &&
					world.reparent(child, parent, Preserve::Local) &&
					read_only_observation(publication, *west, ReferenceDecision::Resolved),
				"wrong authored identity or inconsistent live ancestry cannot resolve through numeric ID alone") ||
			!check(cells.deactivate(fixture::west) && !world.alive(child) &&
							world.retired_ids() == std::vector<StableId>{ fixture::west_root, fixture::west_child } &&
							read_only_observation(publication, *west, {}) &&
							read_only_observation(publication, *west, {}, &stale_absence) &&
							read_only_observation(publication, *west, ReferenceDecision::Unloaded, &west_absence),
					"known unload requires current exact absence evidence and both retired IDs")) {
		return false;
	}

	const auto cell_ticket = cells.prepare(fixture::west);
	if (!check(cell_ticket && cells.activate(cell_ticket) &&
					read_only_observation(publication, *west, {}, &west_absence) &&
					read_only_observation(publication, *west, ReferenceDecision::Resolved),
				"explicit reactivation makes the previous unload claim inapplicable")) {
		return false;
	}

	const auto replacement = levels.prepare(host.current(), { fixture::west });
	const AuthoringPublication next{ host, 1, levels, replacement };
	return check(replacement && replacement != ticket && read_only_observation(next, *west, {}) &&
						levels.publish(replacement) && read_only_observation(publication, *west, {}) &&
						read_only_observation(next, *west, ReferenceDecision::Resolved),
			"replacing the World invalidates the old publication even at the same History revision and authored identity");
}

inline bool check_explicit_retirement() {
	TypeRegistry types;
	FixedStep clock(10, 1);
	LevelTransition levels(types, clock);
	History host{ Draft(fixture::fixture_scene(), 10) };
	const auto retired = capture_authoring_reference(host.current(), west_child_key);
	const auto survivor = capture_authoring_reference(host.current(), east_child_key);
	if (!check(types.freeze() && retired && survivor, "prepare the authored retirement fixture")) {
		return false;
	}
	const auto original_ticket = levels.prepare(host.current(), { fixture::west, fixture::east });
	const AuthoringPublication original{ host, 1, levels, original_ticket };
	if (!check(original_ticket && levels.publish(original_ticket) &&
					read_only_observation(original, *retired, ReferenceDecision::Resolved),
				"retirement starts with a genuinely published live child")) {
		return false;
	}
	const auto removal = stage_scene(host, 1, fixture::west_root, DeleteSubtree{});
	if (!check(removal && host.commit_bound_scene(1, *removal) && !host.current().id(west_child_key) &&
					read_only_observation(original, *retired, {}),
				"authored deletion invalidates the original publication before republishing")) {
		return false;
	}

	const auto moved_ticket = levels.prepare(host.current(), { fixture::east });
	const AuthoringPublication moved{ host, 2, levels, moved_ticket };
	const ReferenceAvailabilityView deletion{ host, 2, *retired, ReferenceAvailability::Deleted };
	const ReferenceAvailabilityView stale_deletion{ host, 1, *retired, ReferenceAvailability::Deleted };
	const ReferenceAvailabilityView wrong_deletion{ host, 2, *survivor, ReferenceAvailability::Deleted };
	if (!check(moved_ticket && levels.publish(moved_ticket) &&
					read_only_observation(moved, *retired, {}) &&
					read_only_observation(moved, *retired, {}, &stale_deletion) &&
					read_only_observation(moved, *retired, {}, &wrong_deletion) &&
					read_only_observation(moved, *retired, ReferenceDecision::Deleted, &deletion) &&
					read_only_observation(moved, *survivor, ReferenceDecision::Resolved),
				"only a fresh exact deletion observation identifies authored retirement in the published level")) {
		return false;
	}
	return check(host.undo(2) && read_only_observation(moved, *retired, {}, &deletion),
			"undo invalidates the deletion receipt without implicitly reloading the restored authored branch");
}

} // namespace egp::native_world_test::authoring_availability_cases

inline bool run_authoring_availability_cases() {
	using namespace egp::native_world_test::authoring_availability_cases;
	const bool residency = check_loaded_and_unloaded();
	const bool retirement = check_explicit_retirement();
	return residency && retirement;
}
