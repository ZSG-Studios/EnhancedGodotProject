#pragma once

#include "authoring_selection_cases.h"

namespace egp::native_world_test::cell_link_authoring_cases {

inline bool deferred_selection() {
	using namespace documents;
	using authoring_selection_cases::select_read_only;
	namespace f = cell_cases;
	using Decision = ReferenceDecision;

	TypeRegistry types;
	const TypeDescriptor marker{ 10, "deferred.marker", 1, ValueKind::StableId };
	const TypeDescriptor reference_id{ 41, "deferred.target", 1, ValueKind::StableId };
	const TypeDescriptor opaque{ 42, "deferred.number", 1, ValueKind::StableId };
	if (types.register_type(marker) != RegistrationResult::Added ||
			types.register_type(reference_id) != RegistrationResult::Added ||
			types.register_type(opaque) != RegistrationResult::Added || !types.freeze()) {
		return false;
	}
	FixedStep clock(10, 1);
	History host{ Draft(f::fixture_scene(), f::west_root) };
	LevelTransition levels(types, clock);
	AuthoringPublisher publisher(host, levels);
	AuthoringSelection panel(host);
	const Key key{ f::instance, { Placement{ 2 } }, Object{ 2 } };
	const auto target = capture_authoring_reference(host.current(), key);
	if (!target || target->id != f::east_child || target->cell != f::east) {
		return false;
	}

	// The coordinator retains the full authored reference. Equal integers in
	// resident columns cannot establish that a placement is currently loaded.
	const ComponentSnapshot seeds{
		{ marker, { { f::east_child, StableId{ 92 }, ComponentSwitch{ false } } } },
		{ reference_id, { { f::west_child, target->id } } },
		{ opaque, { { f::west_child, target->id } } },
	};
	const auto issued = publisher.prepare({ f::west, f::east }, seeds);
	if (!issued || !publisher.publish(issued) || !levels.world() || !levels.cells() || !levels.components() ||
			!select_read_only(panel, publisher, host, levels, issued, *target, {}, Decision::Resolved)) {
		return false;
	}
	auto &world = *levels.world();
	auto &cells = *levels.cells();
	auto &store = *levels.components();
	const auto west = world.find(f::west_child);
	const auto original = world.find(target->id);
	const auto prior = panel.current();
	const auto resident = levels.capture();
	const auto survives = [&]() {
		return world.epoch() == issued && world.alive(west) && world.find(f::west_child) == west &&
				f::owns(cells, f::west_child, f::west_root, f::west) &&
				store.find(west, reference_id.id) == ComponentValue{ target->id } &&
				store.find(west, opaque.id) == ComponentValue{ target->id };
	};
	if (!prior || prior->row.id != target->id || !resident || resident->components != seeds ||
			!world.alive(original) || !survives() || !levels.deactivate_for_resume_with_scalar(f::east, marker)) {
		return false;
	}
	const auto dormant = levels.capture();
	const f::Observation unloaded(world);
	const auto deferred = [&]() {
		// Fresh evidence for this barrier only, following the actual unload.
		const ReferenceAvailabilityView absence{ host, host.revision(), *target, ReferenceAvailability::Unloaded };
		return dormant && unloaded.matches(world) && levels.capture() == dormant && survives() &&
				!cells.active(f::east) && !world.alive(original) && world.find(target->id) == Handle{} &&
				!cells.member(target->id) && panel.current() == prior &&
				select_read_only(panel, publisher, host, levels, issued, *target, prior, Decision::Unavailable) &&
				select_read_only(panel, publisher, host, levels, issued, *target, prior, Decision::Unloaded, &absence);
	};
	if (!deferred()) {
		return false;
	}
	const auto cancelled = cells.prepare(f::east);
	if (!cancelled || !deferred() || !cells.cancel(cancelled) || !deferred()) {
		return false;
	}
	const auto retry = cells.prepare(f::east);
	if (!retry || retry == cancelled ||
			levels.activate_for_resume_with_scalar(issued, f::east, cancelled, marker) || !deferred() ||
			levels.activate_for_resume_with_scalar(issued, f::east, retry, opaque) || !deferred() ||
			!levels.activate_for_resume_with_scalar(issued, f::east, retry, marker)) {
		return false;
	}

	const auto current = world.find(target->id);
	auto sibling_key = *target;
	sibling_key.key.path = { Placement{ 1 } };
	if (!survives() || levels.capture() != resident || world.alive(original) || !world.alive(current) ||
			current == original || !f::owns(cells, target->id, f::east_root, f::east) ||
			store.find(current, marker.id) != ComponentValue{ StableId{ 92 } } ||
			store.activation(current, marker.id) != ComponentSwitch{ false } ||
			!select_read_only(panel, publisher, host, levels, issued, sibling_key, prior, Decision::Unavailable) ||
			!select_read_only(panel, publisher, host, levels, issued, *target, prior, Decision::Resolved)) {
		return false;
	}
	const auto fresh = panel.current();
	return fresh && fresh != prior && fresh->row.id == target->id && fresh->row.membership.cell == f::east &&
			!(fresh->target.key < key) && !(key < fresh->target.key);
}

} // namespace egp::native_world_test::cell_link_authoring_cases

inline bool run_cell_link_authoring_cases() {
	return egp::native_world_test::cell_link_authoring_cases::deferred_selection();
}
