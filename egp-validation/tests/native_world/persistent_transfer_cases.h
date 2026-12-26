#pragma once

#include "core/egp_world/persistent_transfer.h"
#include "persistent_link_cases.h"
#include "transfer_abandon_cases.h"
#include "persistent_transfer_fixture.h"

#include <iostream>
#include <utility>

namespace egp::native_world_test::persistent_transfer_cases {

using namespace documents;
namespace f = persistent_transfer_fixture;

inline bool selected_root_replacement() {
	const auto check = [](bool ok, const char *detail) {
		if (!ok) {
			std::cerr << "native_world persistent transfer: " << detail << '\n';
		}
		return ok;
	};
	if (!check(::run_persistent_link_cases(), "required link boundary")) {
		return false;
	}
	if (!check(::run_transfer_abandon_cases(), "transfer abandonment")) {
		return false;
	}
	TypeRegistry types;
	FixedStep clock(10, 1);
	LevelTransition levels(types, clock);
	auto source = f::make_history(f::Layout::Donor);
	auto destination = f::make_history(f::Layout::Destination);
	auto wrong = f::make_history(f::Layout::WrongParent);
	if (!check(f::register_types(types) && source && destination && wrong, "build three authored histories")) {
		return false;
	}
	AuthoringPublisher publisher(*source, levels);
	const auto donor = f::publish_donor(publisher, *source, levels);
	const auto target = f::bindings(*destination);
	const auto mismatch = f::bindings(*wrong);
	if (!check(donor && target && mismatch && f::unchanged(*donor, publisher, *source, levels),
				"publish and edit the live donor before selecting its tree")) {
		return false;
	}
	const auto &from = donor->refs;
	const auto select_tree = [&](const f::Bindings &to) {
		return PersistentSelection{ { from.root, to.root },
			{ { from.left, to.left }, { from.right, to.right } }, { f::marker.id } };
	};
	const auto events = levels.world()->events();
	const auto unchanged = [&]() {
		return f::unchanged(*donor, publisher, *source, levels) && levels.world()->events() == events;
	};
	{
		PersistentTransfer invalid(publisher, *source, *wrong, levels);
		if (!check(!invalid.prepare(donor->ticket, select_tree(*mismatch), { f::cell }) && unchanged(),
					"the second child has the same ID but belongs to the excluded root")) {
			return false;
		}
	}
	{
		// Keep all three selected IDs. Placement 20 now belongs to child 70,
		// so its path is [10,20] and its immediate parent is no longer 40.
		Scene nested = destination->current().scene();
		auto &entry = nested.definitions.at(0);
		Definition branch = nested.definitions.at(1);
		branch.pin = Pin{ Doc{ 104 }, 1 };
		auto inner = entry.placements.at(1);
		inner.parent = Object{ 3 };
		branch.placements.push_back(inner);
		entry.placements.pop_back();
		entry.placements.front().source = branch.pin;
		nested.definitions.push_back(std::move(branch));

		const Key nested_right{ f::destination, { Placement{ 10 }, Placement{ 20 } }, Object{ 3 } };
		const Target local{ nested_right, Component::transform, Field::local, {} };
		auto draft = Draft::rehydrate(std::move(nested),
				{ { f::root(f::destination), 40 }, { f::left(f::destination), 70 },
						{ nested_right, 20 }, { f::excluded(f::destination), 90 } },
				{ { local, { 0, 0, 5 } } }, 100);
		auto rows = f::expected_rows(f::Layout::Destination);
		rows.front().parent = 70;
		if (!check(draft && draft->activation_snapshot() == rows, "only child 20 changes parent in the live rows")) {
			return false;
		}
		History nested_host(std::move(*draft));
		const auto &tree = nested_host.current();
		const auto root_ref = capture_authoring_reference(tree, f::root(f::destination));
		const auto left_ref = capture_authoring_reference(tree, f::left(f::destination));
		const auto right_ref = capture_authoring_reference(tree, nested_right);
		const auto excluded_ref = capture_authoring_reference(tree, f::excluded(f::destination));
		if (!check(root_ref && left_ref && right_ref && excluded_ref, "capture all four actual destination bindings")) {
			return false;
		}
		const f::Bindings refs{ *root_ref, *left_ref, *right_ref, *excluded_ref };
		LevelTransition probe(types, clock);
		AuthoringPublisher ordinary(nested_host, probe);
		const auto admission = ordinary.prepare({ f::cell });
		if (!check(admission && ordinary.publish(admission) && probe.world() && probe.cells() &&
							probe.world()->snapshot() == rows && probe.world()->parent(probe.world()->find(20)) == probe.world()->find(70),
					"ordinary activation accepts the nested destination in isolation")) {
			return false;
		}
		const auto receipt = ordinary.resolve(nested_host, probe, admission);
		const auto owns = [&](const AuthoringReference &ref, StableId id, StableId placed) {
			const auto member = probe.cells()->member(id);
			if (!receipt || !member || ref.id != id || member->placed_root != placed) {
				return false;
			}
			const auto view = observe_authoring_availability(*receipt, ref);
			return view && resolve_authoring_reference(nested_host, ref, *view) == ReferenceDecision::Resolved;
		};
		if (!check(owns(refs.root, 40, 40) && owns(refs.left, 70, 40) && owns(refs.right, 20, 40) &&
							owns(refs.excluded, 90, 90) && unchanged(), "both children still resolve under selected root 40")) {
			return false;
		}
		PersistentTransfer edge(publisher, *source, nested_host, levels);
		if (!check(!edge.prepare(donor->ticket, select_tree(refs), { f::cell }) && unchanged(),
					"reject a changed immediate parent despite complete one-to-one membership")) {
			return false;
		}
	}
	{
		PersistentTransfer transfer(publisher, *source, *destination, levels);
		const auto selection = select_tree(*target);
		auto partial = selection;
		partial.members.pop_back();
		if (!check(!transfer.prepare(donor->ticket, partial, { f::cell }) && unchanged(),
					"omitting the second child cannot authorize a partial transfer")) {
			return false;
		}
		const auto cancelled = transfer.prepare(donor->ticket, selection, { f::cell });
		if (!check(cancelled && !transfer.resolve(cancelled) && unchanged() && transfer.cancel(cancelled) &&
							!transfer.publish(cancelled) && !transfer.resolve(cancelled) && unchanged(),
					"cancel a valid hidden destination without touching the donor")) {
			return false;
		}

		// A same-tick component edit has no structural event. A stale candidate
		// must not overwrite that edit or retire the current publication.
		const auto stale = transfer.prepare(donor->ticket, selection, { f::cell });
		const auto left = levels.world()->find(f::left_id);
		if (!check(stale && levels.components()->set_enabled(left, f::marker.id, false) == SwitchResult::Changed,
					"edit the live marker while a destination is pending")) {
			return false;
		}
		const auto changed = levels.capture();
		if (!check(changed && *changed != donor->checkpoint && levels.world()->events() == events &&
							!transfer.publish(stale) && !transfer.resolve(stale) && levels.capture() == changed &&
							publisher.resolve(*source, levels, donor->ticket) && levels.world()->find(f::left_id) == left &&
							levels.components()->set_enabled(left, f::marker.id, true) == SwitchResult::Changed && unchanged(),
					"reject a stale transfer and preserve the live edit until explicitly reversed")) {
			return false;
		}
		const auto ticket = transfer.prepare(donor->ticket, selection, { f::cell });
		if (!check(ticket && ticket != cancelled && ticket != stale && unchanged() && transfer.publish(ticket) &&
							!transfer.publish(ticket) && !publisher.resolve(*source, levels, donor->ticket),
					"publish the complete tree once through the transfer owner")) {
			return false;
		}
		const auto live = transfer.resolve(ticket);
		if (!check(live && f::replaced(*donor, *live, *target, f::Payload::Carried),
					"retain live markers, disabled state and links but exclude the unrelated marker")) {
			return false;
		}
	}

	// Ordinary same-ID replacement has no selection and receives no seeds.
	{
		const auto ordinary = f::publish_donor(publisher, *source, levels);
		AuthoringPublisher plain(*destination, levels);
		const auto ticket = plain.prepare({ f::cell });
		if (!check(ordinary && ticket && plain.publish(ticket), "publish the unselected control")) {
			return false;
		}
		const auto live = plain.resolve(*destination, levels, ticket);
		if (!check(live && f::replaced(*ordinary, *live, *target, f::Payload::Defaults),
					"ordinary replacement cannot inherit same-ID components")) {
			return false;
		}
	}

	// Change every selected ID so copying the original link values cannot pass.
	const Target offset{ f::right(f::destination), Component::transform, Field::local, {} };
	auto mapped = Draft::rehydrate(destination->current().scene(),
			{ { f::root(f::destination), 140 }, { f::left(f::destination), 170 },
					{ f::right(f::destination), 120 }, { f::excluded(f::destination), 90 } },
			{ { offset, { 0, 0, 5 } } }, 170);
	if (!check(mapped.has_value(), "bind the destination tree to distinct IDs")) {
		return false;
	}
	History remapped(std::move(*mapped));
	const auto root = capture_authoring_reference(remapped.current(), f::root(f::destination));
	const auto left = capture_authoring_reference(remapped.current(), f::left(f::destination));
	const auto right = capture_authoring_reference(remapped.current(), f::right(f::destination));
	const auto fresh = f::publish_donor(publisher, *source, levels);
	if (!check(root && left && right && fresh, "capture both sides of the new mapping")) {
		return false;
	}
	const PersistentSelection mapping{ { fresh->refs.root, *root },
		{ { fresh->refs.left, *left }, { fresh->refs.right, *right } }, { f::marker.id } };
	PersistentTransfer transfer(publisher, *source, remapped, levels);

	// Undo restores the original destination pin and values, but the staged
	// publisher must still reject its older History revision.
	const auto revision = remapped.revision();
	const auto pin = remapped.current().scene().entry;
	const auto donor_events = levels.world()->events();
	const auto stale_target = transfer.prepare(fresh->ticket, mapping, { f::cell });
	const auto hidden = [&]() {
		return f::unchanged(*fresh, publisher, *source, levels) && levels.world()->events() == donor_events &&
				!transfer.resolve(stale_target) && levels.world()->find(120) == Handle{} &&
				levels.world()->find(140) == Handle{} && levels.world()->find(170) == Handle{};
	};
	if (!check(stale_target && hidden() &&
						remapped.commit(revision, { Rename{ pin, Object{ 1 }, "Travel probe" } }) &&
						remapped.current().scene().entry.revision == pin.revision + 1 &&
						remapped.current().scene().definitions.front().nodes.front().label == "Travel probe" && hidden(),
				"edit the pending destination without exposing its remapped tree")) {
		return false;
	}
	if (!check(remapped.undo(remapped.revision()) && remapped.revision() == revision + 2 &&
						remapped.current().scene().entry.doc == pin.doc && remapped.current().scene().entry.revision == pin.revision &&
						remapped.current().scene().definitions.front().nodes.front().label == "Traveller" && hidden() &&
						!transfer.publish(stale_target) && !transfer.cancel(stale_target) && hidden(),
				"refuse and release the stale destination even after its authored values are restored")) {
		return false;
	}

	const auto ticket = transfer.prepare(fresh->ticket, mapping, { f::cell });
	if (!check(ticket != stale_target && !transfer.resolve(ticket) &&
						ticket && f::unchanged(*fresh, publisher, *source, levels) && transfer.publish(ticket),
				"transfer the live tree using explicit changed-ID bindings")) {
		return false;
	}
	const auto live = transfer.resolve(ticket);
	const auto image = levels.capture();
	const Snapshot rows{ { 90, 0, { -6, 0, 0 } }, { 120, 140, { 0, 0, 5 } },
		{ 140, 0, { 12, 0, 0 } }, { 170, 140, { 0, 3, 0 } } };
	const ComponentSnapshot carried{
		{ f::marker, { { 120, StableId{ 303 }, ComponentSwitch{ false } }, { 140, StableId{ 101 } }, { 170, StableId{ 212 } } } },
		{ f::link, { { 120, StableId{ 170 } }, { 140, StableId{ 120 } } } },
	};
	if (!check(live && image && image->records == rows && image->components == carried &&
						levels.world() && levels.world()->epoch() == ticket && ticket != fresh->ticket &&
						live->revision == revision + 2 && !transfer.resolve(stale_target),
				"remap both link owners and targets while preserving opaque marker values")) {
		return false;
	}
	for (const auto old : fresh->handles) {
		if (!check(!levels.world()->alive(old), "retire each donor handle including the excluded root")) {
			return false;
		}
	}
	const auto resolves = [&](const AuthoringReference &ref) {
		const auto view = observe_authoring_availability(*live, ref);
		return view && resolve_authoring_reference(remapped, ref, *view) == ReferenceDecision::Resolved;
	};
	return check(resolves(*root) && resolves(*left) && resolves(*right),
			"resolve the remapped root and both nested paths through the new publication");
}

} // namespace egp::native_world_test::persistent_transfer_cases

inline bool run_persistent_transfer_cases() {
	return egp::native_world_test::persistent_transfer_cases::selected_root_replacement();
}
