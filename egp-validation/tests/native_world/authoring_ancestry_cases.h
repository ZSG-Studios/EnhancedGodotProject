#pragma once

#include "core/egp_world/authoring_publication.h"
#include "core/egp_world/authoring_selection.h"
#include "cell_cases.h"

#include <iostream>

namespace egp::native_world_test::authoring_ancestry_cases {

using namespace documents;
namespace fixture = cell_cases;
using Decision = ReferenceDecision;

inline constexpr Placement outer{ 1 };
inline constexpr Placement left{ 10 };
inline constexpr Placement right{ 20 };
inline constexpr Object root{ 1 };
inline constexpr Object child{ 2 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world authoring ancestry: " << description << '\n';
	}
	return condition;
}

inline Scene fixture_scene() {
	const Pin entry{ Doc{ 1 }, 1 };
	const Pin assembly{ Doc{ 2 }, 1 };
	const Pin branch{ Doc{ 3 }, 1 };
	return { entry, fixture::instance, {
		{ entry, {}, { { outer, assembly, {}, fixture::west } } },
		{ assembly, { { root, {}, { 2, 0, 0 }, "Assembly" } },
				{ { left, branch, root, fixture::west }, { right, branch, root, fixture::west } } },
		{ branch, { { root, {}, { 0, 3, 0 }, "Branch" }, { child, root, { 0, 0, 4 }, "Leaf" } }, {} },
	} };
}

inline bool exact_sibling_ancestry() {
	TypeRegistry types;
	FixedStep clock(10, 1);
	LevelTransition levels(types, clock);
	History host{ Draft(fixture_scene(), 10) };
	AuthoringSelection selection(host);
	const Key outer_key{ fixture::instance, { outer }, root };
	const Key left_key{ fixture::instance, { outer, left }, root };
	const Key right_key{ fixture::instance, { outer, right }, root };
	const Key leaf_key{ fixture::instance, { outer, left }, child };
	const auto placed = capture_authoring_reference(host.current(), outer_key);
	const auto a = capture_authoring_reference(host.current(), left_key);
	const auto b = capture_authoring_reference(host.current(), right_key);
	const auto leaf = capture_authoring_reference(host.current(), leaf_key);
	if (!check(types.freeze() && placed && a && b && leaf && a->id != b->id && leaf->cell == fixture::west,
				"capture distinct nested siblings and leaf in one authored cell")) {
		return false;
	}
	const auto revision = host.revision();
	AuthoringPublisher publisher(host, levels);
	const auto ticket = publisher.prepare({ fixture::west });
	if (!check(ticket && !publisher.resolve(host, levels, ticket) && publisher.publish(ticket),
				"only successful publication of the nested assembly issues a resolvable ticket")) {
		return false;
	}
	const auto issuance = [&] { return publisher.resolve(host, levels, ticket); };
	if (!check(issuance() && levels.world() && levels.cells(),
				"resolve the issued ticket against the actual History and live World")) {
		return false;
	}

	World &world = *levels.world();
	CellLifecycle &cells = *levels.cells();
	const Handle r = world.find(placed->id);
	const Handle left_parent = world.find(a->id);
	const Handle right_parent = world.find(b->id);
	const Handle live_leaf = world.find(leaf->id);
	const auto common_membership = [&] {
		return cells.valid() && cells.active(fixture::west) &&
				fixture::owns(cells, placed->id, placed->id, fixture::west) &&
				fixture::owns(cells, a->id, placed->id, fixture::west) &&
				fixture::owns(cells, b->id, placed->id, fixture::west) &&
				fixture::owns(cells, leaf->id, placed->id, fixture::west);
	};
	const auto loaded = [&](const AuthoringReference &reference) {
		const auto issued = issuance();
		if (!issued) {
			return false;
		}
		const auto view = observe_authoring_availability(*issued, reference);
		return view && view->state == ReferenceAvailability::Loaded &&
				resolve_authoring_reference(host, reference, *view) == Decision::Resolved;
	};
	const auto select_issued = [&](const std::shared_ptr<const InspectorView> &expected_prior) {
		return selection.select_loaded(publisher, levels, ticket, *leaf, expected_prior);
	};
	const auto exact_row = [&](const std::shared_ptr<const InspectorView> &view) {
		return view && view->row.id == leaf->id && view->row.parent == a->id &&
				!(view->target.key < leaf_key) && !(leaf_key < view->target.key) &&
				view->row.membership.placed_root == placed->id && view->row.membership.cell == fixture::west;
	};
	if (!check(common_membership() && world.alive(r) && world.parent(r) == Handle{} &&
						world.parent(left_parent) == r && world.parent(right_parent) == r &&
						world.parent(live_leaf) == left_parent && loaded(*placed) && loaded(*leaf) &&
						select_issued({}) == AuthoringSelectionResult{ Decision::Resolved } &&
						exact_row(selection.current()),
				"the exact authored leaf-to-A-to-root path initially loads and selects")) {
		return false;
	}

	const auto prior = selection.current();
	const auto authored_records = host.current().activation_snapshot();
	const auto draft_revision = host.current().revision();
	const auto undo = host.undo_count();
	const auto redo = host.redo_count();
	const auto authored_unchanged = [&] {
		return host.revision() == revision && host.current().revision() == draft_revision &&
				host.current().activation_snapshot() == authored_records && host.undo_count() == undo &&
				host.redo_count() == redo;
	};
	const auto retains_prior = [&] {
		const fixture::Observation before(world);
		const auto issued = issuance();
		return issued && !observe_authoring_availability(*issued, *leaf) &&
				select_issued(prior) == AuthoringSelectionResult{ Decision::Unavailable } &&
				selection.current() == prior && exact_row(prior) && before.matches(world) && authored_unchanged();
	};
	if (!check(world.reparent(live_leaf, right_parent, Preserve::Local) && common_membership() &&
						world.parent(live_leaf) == right_parent && world.parent(right_parent) == r && retains_prior(),
				"reject leaf-to-B under the same cell and root without replacing the prior view") ||
			!check(world.reparent(live_leaf, left_parent, Preserve::Local) && loaded(*leaf),
					"restore the exact immediate parent before the deeper-chain control") ||
			!check(world.reparent(left_parent, right_parent, Preserve::Local) && common_membership() &&
							world.parent(live_leaf) == left_parent && world.parent(left_parent) == right_parent &&
							world.parent(right_parent) == r && loaded(*placed) && retains_prior(),
					"reject the changed ancestor although the leaf's immediate parent is still A")) {
		return false;
	}

	if (!check(world.reparent(left_parent, r, Preserve::Local) && common_membership() &&
						world.parent(live_leaf) == left_parent && world.parent(left_parent) == r &&
						world.snapshot() == authored_records && authored_unchanged(),
				"restore the live hierarchy to the exact authored records")) {
		return false;
	}
	const fixture::Observation restored(world);
	return check(loaded(*leaf) &&
					select_issued(prior) == AuthoringSelectionResult{ Decision::Resolved } &&
					selection.current() != prior && exact_row(selection.current()) &&
					restored.matches(world) && authored_unchanged(),
				"a fresh selection succeeds only after exact parentage is restored");
}

} // namespace egp::native_world_test::authoring_ancestry_cases

inline bool run_authoring_ancestry_cases() {
	return egp::native_world_test::authoring_ancestry_cases::exact_sibling_ancestry();
}
