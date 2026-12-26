#pragma once

#include "core/egp_world/persistent_transfer.h"
#include "persistent_transfer_fixture.h"

#include <iostream>

namespace egp::native_world_test::transition_owner_cases {

using namespace documents;
namespace f = persistent_transfer_fixture;

inline bool exclusive_completion() {
	const auto check = [](bool ok, const char *detail) {
		if (!ok) {
			std::cerr << "transition owner: " << detail << '\n';
		}
		return ok;
	};
	TypeRegistry types;
	FixedStep clock(10, 1);
	LevelTransition levels(types, clock);
	auto source = f::make_history(f::Layout::Donor);
	auto destination = f::make_history(f::Layout::Destination);
	if (!source || !destination || !f::register_types(types)) {
		return false;
	}
	AuthoringPublisher publisher(*source, levels);
	AuthoringPublisher peer(*source, levels);

	// An ordinary candidate still belongs to the direct route.
	const auto cancelled = levels.prepare(source->current(), { f::cell });
	if (!check(cancelled && !publisher.cancel(cancelled) && !publisher.publish(cancelled) &&
						levels.cancel(cancelled) && !levels.publish(cancelled) && !levels.world(),
				"direct cancellation must release the candidate")) {
		return false;
	}
	const auto direct = levels.prepare(source->current(), { f::cell });
	if (!check(direct && direct != cancelled && !peer.publish(direct) && !peer.cancel(direct) &&
						levels.publish(direct) && !levels.publish(direct) && levels.world() &&
						levels.world()->epoch() == direct && levels.world()->snapshot() == f::expected_rows(f::Layout::Donor),
				"ordinary retry must publish once")) {
		return false;
	}
	const auto previous = levels.capture();
	const auto old_root = levels.world()->find(f::root_id);
	const auto direct_visible = [&] {
		return previous && levels.world() && levels.world()->epoch() == direct &&
				levels.world()->alive(old_root) && levels.capture() == previous;
	};

	// The epoch value outlives the short-lived publisher, not its reservation.
	LevelTransition::Ticket abandoned = 0;
	{
		AuthoringPublisher temporary(*source, levels);
		abandoned = temporary.prepare({ f::cell });
		if (!check(abandoned && !levels.cancel(abandoned) && !levels.publish(abandoned) &&
							!publisher.prepare({ f::cell }) && direct_visible(),
					"direct completion cannot consume a live publisher ticket")) {
			return false;
		}
	}
	if (!check(!levels.publish(abandoned) && !levels.cancel(abandoned) && direct_visible(),
				"publisher destruction must leave the direct level intact")) {
		return false;
	}
	const auto issued = publisher.prepare({ f::cell });
	if (!check(issued && issued != abandoned && !publisher.cancel(abandoned) && !publisher.publish(abandoned) &&
						!levels.publish(issued) && !levels.cancel(issued) && !peer.publish(issued) && !peer.cancel(issued) &&
						!levels.prepare(destination->current(), { f::cell }) && !publisher.resolve(*source, levels, issued) &&
						direct_visible() && publisher.publish(issued) && !publisher.publish(issued) &&
						publisher.resolve(*source, levels, issued) && !peer.resolve(*source, levels, issued) &&
						!levels.world()->alive(old_root),
				"only the originating publisher can install the fresh level")) {
		return false;
	}

	const auto donor = f::publish_donor(publisher, *source, levels);
	const auto target = f::bindings(*destination);
	if (!donor || !target) {
		return false;
	}
	const auto &from = donor->refs;
	const PersistentSelection selection{ { from.root, target->root },
		{ { from.left, target->left }, { from.right, target->right } }, { f::marker.id } };
	PersistentTransfer transfer(publisher, *source, *destination, levels);
	AuthoringPublisher competing(*destination, levels);
	const auto events = levels.world()->events();
	const auto intact = [&] {
		return f::unchanged(*donor, publisher, *source, levels) && levels.world()->events() == events;
	};
	const auto protected_ticket = [&](LevelTransition::Ticket ticket) {
		return ticket && !levels.publish(ticket) && !levels.cancel(ticket) &&
				!competing.publish(ticket) && !competing.cancel(ticket) && !competing.prepare({ f::cell }) &&
				!levels.prepare(destination->current(), { f::cell }) && !transfer.resolve(ticket);
	};

	// Same tick and epoch. Only the wrapper checks this component change.
	const auto drift = transfer.prepare(donor->ticket, selection, { f::cell });
	const auto left = levels.world()->find(f::left_id);
	if (!drift || levels.components()->set_enabled(left, f::marker.id, false) != SwitchResult::Changed) {
		return false;
	}
	const auto edited = levels.capture();
	if (!check(edited && *edited != donor->checkpoint && protected_ticket(drift) &&
						!transfer.publish(drift) && !transfer.cancel(drift) && levels.capture() == edited &&
						levels.world()->alive(left) &&
						levels.components()->set_enabled(left, f::marker.id, true) == SwitchResult::Changed && intact(),
				"direct publication cannot bypass the donor check")) {
		return false;
	}

	const auto stale = transfer.prepare(donor->ticket, selection, { f::cell });
	const auto revision = destination->revision();
	const auto pin = destination->current().scene().entry;
	if (!check(stale && stale != drift && destination->commit(revision, { Rename{ pin, Object{ 1 }, "Pending" } }) &&
						destination->undo(destination->revision()) && destination->revision() == revision + 2 &&
						destination->current().scene().entry.revision == pin.revision && protected_ticket(stale) &&
						!transfer.publish(stale) && !transfer.resolve(stale) && intact(),
				"direct publication cannot bypass the destination cursor after undo")) {
		return false;
	}

	const auto fresh = transfer.prepare(donor->ticket, selection, { f::cell });
	if (!check(fresh != stale && protected_ticket(fresh) && intact() &&
						transfer.publish(fresh) && !transfer.publish(fresh) && !transfer.cancel(fresh) &&
						!publisher.resolve(*source, levels, donor->ticket),
				"wrong routes must leave the original transfer publishable exactly once")) {
		return false;
	}
	const auto live = transfer.resolve(fresh);
	return check(live && live->ticket == fresh && f::replaced(*donor, *live, *target, f::Payload::Carried) &&
						clock.begun() == 0 && clock.completed() == 0,
			"fresh transfer must carry the live payload without advancing time");
}

} // namespace egp::native_world_test::transition_owner_cases

inline bool run_transition_owner_cases() {
	return egp::native_world_test::transition_owner_cases::exclusive_completion();
}
