#pragma once

#include "core/egp_world/authoring_selection.h"
#include "cell_cases.h"
#include "authoring_epoch_cases.h"

#include <iostream>

namespace egp::native_world_test::authoring_publication_cases {

using namespace documents;
namespace fixture = cell_cases;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world authoring publication: " << description << '\n';
	}
	return condition;
}

inline bool resolves(const AuthoringPublisher &publisher, const History &host, LevelTransition &levels,
		LevelTransition::Ticket ticket, const AuthoringReference &reference) {
	const auto receipt = publisher.resolve(host, levels, ticket);
	if (!receipt || &receipt->host != &host || receipt->revision != host.revision() ||
			&receipt->levels != &levels || receipt->ticket != ticket) {
		return false;
	}
	const auto observation = observe_authoring_availability(*receipt, reference);
	return observation && resolve_authoring_reference(host, reference, *observation) == ReferenceDecision::Resolved;
}

inline bool publication_provenance() {
	TypeRegistry types;
	FixedStep clock(10, 1);
	LevelTransition levels(types, clock);
	LevelTransition foreign_levels(types, clock);
	History first{ Draft(fixture::fixture_scene(), 10) };
	History second{ Draft(fixture::fixture_scene(), 10) };
	AuthoringPublisher first_publisher(first, levels);
	AuthoringPublisher second_publisher(second, levels);
	const Key key{ fixture::instance, { Placement{ 1 } }, Object{ 2 } };
	const auto first_ref = capture_authoring_reference(first.current(), key);
	const auto second_ref = capture_authoring_reference(second.current(), key);
	if (!check(types.freeze() && first_ref && second_ref && first_ref->id == fixture::west_child &&
						first_ref->id == second_ref->id && first_ref->level == second_ref->level &&
						first_ref->cell == second_ref->cell && !(first_ref->key < second_ref->key) &&
						!(second_ref->key < first_ref->key) && first.revision() == second.revision(),
				"distinct Histories have indistinguishable local reference fields")) {
		return false;
	}

	AuthoringSelection first_selection(first);
	AuthoringSelection second_selection(second);
	const auto initial_second_ticket = second_publisher.prepare({ fixture::west });
	if (!check(initial_second_ticket && !levels.world() &&
						!second_publisher.resolve(second, levels, initial_second_ticket) &&
						second_publisher.publish(initial_second_ticket) &&
						second_selection.select_loaded(second_publisher, levels, initial_second_ticket, *second_ref, {}) ==
								AuthoringSelectionResult{ ReferenceDecision::Resolved },
				"seed the second panel with its own successful issued publication")) {
		return false;
	}
	const auto second_view = second_selection.current();
	if (!check(static_cast<bool>(second_view), "retain the second owner's accepted view")) {
		return false;
	}
	const HierarchyRow second_row = second_view->row;

	const auto first_ticket = first_publisher.prepare({ fixture::west });
	if (!check(first_ticket && levels.world() && levels.world()->epoch() == initial_second_ticket &&
						!first_publisher.resolve(first, levels, first_ticket) &&
						first_publisher.publish(first_ticket) && levels.world() &&
						levels.world()->epoch() == first_ticket &&
						resolves(first_publisher, first, levels, first_ticket, *first_ref),
				"only the successfully published ticket resolves its producing History") ||
			!check(!first_publisher.resolve(second, levels, first_ticket) &&
							!second_publisher.resolve(second, levels, first_ticket) &&
							!first_publisher.resolve(first, foreign_levels, first_ticket) &&
							!first_publisher.publish(first_ticket),
					"matching local IDs, a foreign LevelTransition and a repeated publish cannot confer provenance")) {
		return false;
	}

	const fixture::Observation issued_world(*levels.world());
	if (!check(first_selection.select_loaded(first_publisher, levels, first_ticket, *first_ref, {}) ==
						AuthoringSelectionResult{ ReferenceDecision::Resolved },
				"the first panel accepts its own current issued publication")) {
		return false;
	}
	const auto first_view = first_selection.current();
	if (!check(first_view && first_view->row.id == second_row.id &&
						!(first_view->row.key < second_row.key) && !(second_row.key < first_view->row.key) &&
						first_view->row.label == second_row.label && first_view->row.pin.doc == second_row.pin.doc &&
						first_view->row.pin.revision == second_row.pin.revision &&
						first_view->row.parent == second_row.parent &&
						first_view->row.membership.cell == second_row.membership.cell,
				"both panels have indistinguishable local rows before the cross-History request") ||
			!check(second_selection.select_loaded(first_publisher, levels, first_ticket, *second_ref, second_view) ==
							AuthoringSelectionResult{ ReferenceDecision::Unavailable } &&
							second_selection.current() == second_view && second_selection.current()->row.id == second_row.id &&
							!(second_selection.current()->row.key < second_row.key) &&
							!(second_row.key < second_selection.current()->row.key) &&
							second_selection.current()->row.label == second_row.label &&
							first_selection.current() == first_view && issued_world.matches(*levels.world()),
					"the first owner's still-live ticket cannot replace the second panel's prior pointer or row")) {
		return false;
	}

	const fixture::Observation before_failure(*levels.world());
	const auto blocked = second_publisher.prepare({ fixture::west });
	if (!check(blocked && blocked != first_ticket && clock.advance(10) && clock.begin_tick() == 1 &&
						!second_publisher.publish(blocked) && levels.world() && before_failure.matches(*levels.world()),
				"an open simulation tick blocks real publication and preserves the World") ||
			!check(clock.complete_tick(1) && !second_publisher.publish(blocked) &&
							!second_publisher.resolve(second, levels, blocked) &&
							resolves(first_publisher, first, levels, first_ticket, *first_ref),
					"at the next barrier the failed ticket is unusable and the preceding owner still resolves")) {
		return false;
	}

	const auto stale = second_publisher.prepare({ fixture::west });
	if (!check(stale && stale != blocked &&
						second.commit(1, { Rename{ Pin{ Doc{ 2 }, 1 }, Object{ 2 }, "Renamed child" } }) &&
						!second_publisher.publish(stale) && !second_publisher.resolve(second, levels, stale) &&
						levels.world() && before_failure.matches(*levels.world()) &&
						resolves(first_publisher, first, levels, first_ticket, *first_ref),
				"an intervening History edit prevents publishing the old candidate and leaves the active owner intact")) {
		return false;
	}

	const auto second_ticket = second_publisher.prepare({ fixture::west });
	if (!check(second_ticket && second_ticket != stale && second_publisher.publish(second_ticket) &&
						levels.world() && levels.world()->epoch() == second_ticket &&
						resolves(second_publisher, second, levels, second_ticket, *second_ref) &&
						second_selection.select_loaded(second_publisher, levels, second_ticket, *second_ref, second_view) ==
								AuthoringSelectionResult{ ReferenceDecision::Resolved } &&
						second_selection.current() && second_selection.current() != second_view &&
						second_selection.current()->row.id == second_ref->id &&
						second_selection.current()->row.label == "Renamed child" &&
						!first_publisher.resolve(first, levels, first_ticket) &&
						!first_publisher.resolve(first, levels, second_ticket),
				"successful replacement of the same local IDs invalidates the first publication")) {
		return false;
	}

	const auto again = first_publisher.prepare({ fixture::west });
	return check(again && again != first_ticket && first_publisher.publish(again) &&
						resolves(first_publisher, first, levels, again, *first_ref) &&
						!first_publisher.resolve(first, levels, first_ticket) &&
						!second_publisher.resolve(second, levels, second_ticket),
			"republishing the first owner uses a fresh ticket and cannot revive either old receipt");
}

} // namespace egp::native_world_test::authoring_publication_cases

inline bool run_authoring_publication_cases() {
	const bool publication_passed = egp::native_world_test::authoring_publication_cases::publication_provenance();
	const bool epoch_passed = ::run_authoring_epoch_cases();
	return publication_passed && epoch_passed;
}
