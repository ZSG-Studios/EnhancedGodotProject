#pragma once

#include "core/egp_world/persistent_transfer.h"
#include "persistent_transfer_fixture.h"

#include <iostream>
#include <vector>

namespace egp::native_world_test::transfer_abandon_cases {

using namespace documents;
namespace f = persistent_transfer_fixture;

inline bool abandon_pending_transfer() {
	const auto check = [](bool ok, const char *detail) {
		if (!ok) {
			std::cerr << "persistent transfer lifetime: " << detail << '\n';
		}
		return ok;
	};

	TypeRegistry types;
	FixedStep clock(10, 1);
	LevelTransition levels(types, clock);
	auto source = f::make_history(f::Layout::Donor);
	auto destination = f::make_history(f::Layout::Destination);
	if (!f::register_types(types) || !source || !destination) {
		return false;
	}
	AuthoringPublisher publisher(*source, levels);
	const auto donor = f::publish_donor(publisher, *source, levels);
	const auto target = f::bindings(*destination);
	if (!donor || !target) {
		return false;
	}
	const auto &from = donor->refs;
	const PersistentSelection selection{ { from.root, target->root },
		{ { from.left, target->left }, { from.right, target->right } }, { f::marker.id } };
	const auto original = publisher.resolve(*source, levels, donor->ticket);
	if (!original || !levels.world()) {
		return false;
	}
	const auto events = levels.world()->events();
	const auto unchanged = [&]() {
		return f::unchanged(*donor, publisher, *source, levels) &&
				levels.world()->events() == events && observe_authoring_availability(*original, from.root) &&
				!observe_authoring_availability(*original, target->root);
	};

	PersistentTransfer::Ticket abandoned = 0;
	{
		PersistentTransfer first(publisher, *source, *destination, levels);
		abandoned = first.prepare(donor->ticket, selection, { f::cell });
		if (!check(abandoned && abandoned != donor->ticket && !first.resolve(abandoned) &&
							!first.prepare(donor->ticket, selection, { f::cell }) && unchanged(),
					"pending destination stays hidden and excludes a second preparation")) {
			return false;
		}
		// Only destruction can release this pending destination.
	}
	if (!check(unchanged() && !levels.publish(abandoned) && !levels.cancel(abandoned) && unchanged(),
				"scope exit must release the ticket without disturbing the donor")) {
		return false;
	}

	PersistentTransfer::Ticket committed = 0;
	WorldCheckpoint carried;
	std::vector<Event> published_events;
	Handle published_root;
	{
		PersistentTransfer next(publisher, *source, *destination, levels);
		committed = next.prepare(donor->ticket, selection, { f::cell });
		if (!check(committed && committed != abandoned && committed != donor->ticket &&
							!next.resolve(committed) && !next.resolve(abandoned) &&
							!next.cancel(abandoned) && !next.publish(abandoned) && unchanged() &&
							next.publish(committed) && !next.resolve(abandoned),
					"old ticket cannot consume or resolve the replacement")) {
			return false;
		}
		const auto live = next.resolve(committed);
		const auto image = levels.capture();
		if (!check(live && image && f::replaced(*donor, *live, *target, f::Payload::Carried),
					"fresh owner publishes the selected tree and retires donor handles")) {
			return false;
		}
		carried = *image;
		published_events = levels.world()->events();
		published_root = levels.world()->find(target->root.id);
	}

	// Reacquire the active World. Never retain a World pointer or availability view across publication.
	if (levels.publish(abandoned) || levels.cancel(abandoned)) {
		return false;
	}
	const auto *world = levels.world();
	return check(world && world->epoch() == committed && levels.instance() == f::destination &&
						world->alive(published_root) && world->find(target->root.id) == published_root &&
						world->events() == published_events && levels.capture() == carried &&
						!publisher.resolve(*source, levels, donor->ticket) &&
						!observe_authoring_availability(*original, from.root) &&
						!observe_authoring_availability(*original, target->root),
			"committed state outlives its wrapper without reviving the same-ID donor receipt");
}

} // namespace egp::native_world_test::transfer_abandon_cases

inline bool run_transfer_abandon_cases() {
	return egp::native_world_test::transfer_abandon_cases::abandon_pending_transfer();
}
