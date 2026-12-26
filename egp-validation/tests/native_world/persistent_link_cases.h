#pragma once

#include "core/egp_world/persistent_transfer.h"
#include "persistent_transfer_fixture.h"

#include <iostream>

namespace egp::native_world_test::persistent_link_cases {

using namespace documents;
namespace f = persistent_transfer_fixture;

inline bool required_link_boundary() {
	const auto check = [](bool ok, const char *detail) {
		if (!ok) {
			std::cerr << "persistent links: " << detail << '\n';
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
	if (!donor || !target || !f::unchanged(*donor, publisher, *source, levels)) {
		return false;
	}
	const auto &from = donor->refs;
	const PersistentSelection selection{ { from.root, target->root },
		{ { from.left, target->left }, { from.right, target->right } }, { f::marker.id } };
	PersistentTransfer transfer(publisher, *source, *destination, levels);
	const auto events = levels.world()->events();
	const auto unchanged = [&]() {
		return f::unchanged(*donor, publisher, *source, levels) && levels.world()->events() == events;
	};

	// The other root is live in the same cell, but outside the explicit tree.
	const auto root = levels.world()->find(from.root.id);
	const auto set_link = [&](StableId id) {
		auto &store = *levels.components();
		return store.remove(root, f::link.id) && store.insert(root, f::link.id, id) &&
				store.find(root, f::link.id) == ComponentValue{ id };
	};
	if (!levels.world()->alive(levels.world()->find(from.excluded.id)) || !set_link(from.excluded.id)) {
		return false;
	}
	const auto edited = levels.capture();
	if (!check(edited && *edited != donor->checkpoint &&
						!transfer.prepare(donor->ticket, selection, { f::cell }) &&
						publisher.resolve(*source, levels, donor->ticket) && levels.capture() == edited &&
						levels.world()->events() == events,
				"excluded target must refuse preparation and preserve the edited donor")) {
		return false;
	}
	for (const auto handle : donor->handles) {
		if (!levels.world()->alive(handle)) {
			return false;
		}
	}

	// Repair only the link. Reuse the same owner to expose a leaked pending slot.
	if (!set_link(from.right.id) || !unchanged()) {
		return false;
	}
	const auto repaired = transfer.prepare(donor->ticket, selection, { f::cell });
	if (!repaired || !transfer.cancel(repaired) || transfer.resolve(repaired) || !unchanged()) {
		return false;
	}

	// With valid links, omitting type 41 alone turns the markers into required links.
	auto unclassified = selection;
	unclassified.scalar_types.clear();
	if (!check(!transfer.prepare(donor->ticket, unclassified, { f::cell }) && unchanged(),
				"missing scalar declaration must refuse preparation")) {
		return false;
	}
	const auto ticket = transfer.prepare(donor->ticket, selection, { f::cell });
	if (!ticket || ticket == repaired || !unchanged() || !transfer.publish(ticket)) {
		return false;
	}
	const auto live = transfer.resolve(ticket);
	return live && f::replaced(*donor, *live, *target, f::Payload::Carried);
}

} // namespace egp::native_world_test::persistent_link_cases

inline bool run_persistent_link_cases() {
	return egp::native_world_test::persistent_link_cases::required_link_boundary();
}
