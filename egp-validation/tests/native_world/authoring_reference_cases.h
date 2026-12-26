#pragma once

#include "core/egp_world/authoring_reference.h"
#include "core/egp_world/inspector.h"
#include "core/egp_world/scene_operations.h"
#include "cell_cases.h"

#include <iostream>

namespace egp::native_world_test::authoring_reference_cases {

using namespace documents;
namespace fixture = cell_cases;
using Availability = ReferenceAvailability;
using Decision = ReferenceDecision;

inline const Key west_key{ fixture::instance, { Placement{ 1 } }, Object{ 2 } };
inline const Key east_key{ fixture::instance, { Placement{ 2 } }, Object{ 2 } };
inline const Key west_root_key{ fixture::instance, { Placement{ 1 } }, Object{ 1 } };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world authoring reference: " << description << '\n';
	}
	return condition;
}

inline bool decide(const History &host, const AuthoringReference &reference,
		const ReferenceAvailabilityView &view, Decision expected) {
	const auto records = host.current().activation_snapshot();
	const auto revision = host.revision();
	const auto undo = host.undo_count();
	const auto redo = host.redo_count();
	return resolve_authoring_reference(host, reference, view) == expected &&
			host.current().activation_snapshot() == records && host.revision() == revision &&
			host.undo_count() == undo && host.redo_count() == redo;
}

inline bool loaded_identity_and_generation() {
	History host{ Draft(fixture::fixture_scene(), 10) };
	History foreign{ Draft(fixture::fixture_scene(), 10) };
	const auto west = capture_authoring_reference(host.current(), west_key);
	const auto east = capture_authoring_reference(host.current(), east_key);
	Inspector inspector(host);
	if (!check(west && east && west->level == Doc{ 1 } && west->id == fixture::west_child &&
						west->cell == fixture::west && east->id == fixture::east_child && east->cell == fixture::east &&
						inspector.select(1, west->id),
				"capture distinct exact authoring bindings and derived cells")) {
		return false;
	}
	const auto west_row = inspector.inspect();
	if (!check(west_row && inspector.select(1, east->id), "obtain both loaded Draft rows by stable ID")) {
		return false;
	}
	const auto east_row = inspector.inspect();
	auto bad_level = *west;
	bad_level.level = Doc{ 2 };
	auto bad_instance = *west;
	bad_instance.key.scene = Instance{ 8 };
	auto bad_cell = *west;
	bad_cell.cell = fixture::east;
	auto bad_path = *west;
	bad_path.key.path = east->key.path;
	auto bad_id = *west;
	bad_id.id = east->id;
	if (!check(east_row && east_row->row.label == west_row->row.label &&
						decide(host, *west, { host, 1, bad_level, Availability::Loaded }, Decision::WrongLevel) &&
						decide(host, *west, { host, 1, bad_instance, Availability::Loaded }, Decision::WrongLevel) &&
						decide(host, *west, { host, 1, bad_cell, Availability::Loaded }, Decision::WrongCell) &&
						decide(host, *west, { host, 1, bad_path, Availability::Loaded }, Decision::BindingMismatch) &&
						decide(host, *west, { host, 1, bad_id, Availability::Loaded }, Decision::BindingMismatch) &&
						decide(host, *west, { foreign, 1, *west, Availability::Loaded }, Decision::WrongHost),
				"equal display names and matching numeric IDs across hosts do not authorize rebinding")) {
		return false;
	}

	World world;
	CellLifecycle cells(world, host.current());
	const fixture::Observation dormant(world);
	if (!check(cells.valid() && !cells.member(west->id) &&
						decide(host, *west, { host, 1, *west, Availability::Unknown }, Decision::Unavailable) &&
						dormant.matches(world),
				"unknown residency does not activate or delete an authored reference")) {
		return false;
	}
	const auto ticket = cells.prepare(fixture::west);
	if (!check(ticket && cells.activate(ticket) && fixture::owns(cells, west->id, fixture::west_root, fixture::west),
				"publish west and corroborate the loaded member's owner, placed root and cell")) {
		return false;
	}
	const Handle before = world.find(west->id);
	const fixture::Observation loaded(world);
	if (!check(world.alive(before) &&
						decide(host, *west, { host, 1, *west, Availability::Loaded }, Decision::Resolved) &&
						loaded.matches(world) && cells.deactivate(fixture::west) &&
						!world.alive(before) && !cells.member(west->id),
				"loaded reference resolves read-only and deactivation retires the old World handle")) {
		return false;
	}
	const fixture::Observation unloaded(world);
	if (!check(decide(host, *west, { host, 1, *west, Availability::Unloaded }, Decision::Unloaded) &&
						decide(host, *west, { host, 1, *west, Availability::Deleted }, Decision::BindingMismatch) &&
						unloaded.matches(world), "nonresident authorship is distinct from authored deletion")) {
		return false;
	}

	const auto reload = cells.prepare(fixture::west);
	if (!check(reload && cells.activate(reload) && fixture::owns(cells, west->id, fixture::west_root, fixture::west),
				"reactivate the exact retained authoring binding")) {
		return false;
	}
	const Handle after = world.find(west->id);
	const fixture::Observation reloaded(world);
	return check(after.epoch == before.epoch && after.slot == before.slot &&
					after.generation != before.generation && world.id(before) == 0 && world.id(after) == west->id &&
					decide(host, *west, { host, host.revision(), *west, Availability::Loaded }, Decision::Resolved) &&
					reloaded.matches(world),
				"slot reuse rejects the stale generation; a fresh observation resolves the stable authoring reference");
}

inline bool retired_and_reconciled() {
	History host{ Draft(fixture::fixture_scene(), 10) };
	const auto reference = capture_authoring_reference(host.current(), west_key);
	const auto removal = stage_scene(host, 1, fixture::west_root, DeleteSubtree{});
	if (!check(reference && removal && host.commit_bound_scene(1, *removal) &&
						!host.current().id(west_key) && !host.current().member(reference->id),
				"commit removal of the authored west placement")) {
		return false;
	}
	if (!check(decide(host, *reference, { host, 1, *reference, Availability::Loaded }, Decision::StaleRevision) &&
						decide(host, *reference, { host, 2, *reference, Availability::Unknown }, Decision::Unavailable) &&
						decide(host, *reference, { host, 2, *reference, Availability::Unloaded }, Decision::Unavailable) &&
						decide(host, *reference, { host, 2, *reference, Availability::Deleted }, Decision::Deleted),
				"retirement needs explicit current authored deletion evidence")) {
		return false;
	}

	if (!check(host.undo(2) &&
						decide(host, *reference, { host, 3, *reference, Availability::Deleted }, Decision::BindingMismatch) &&
						decide(host, *reference, { host, 3, *reference, Availability::Loaded }, Decision::Resolved) &&
						host.commit(3, { Rename{ Pin{ Doc{ 2 }, 1 }, Object{ 2 }, "Renamed child" } }) &&
						decide(host, *reference, { host, 4, *reference, Availability::Loaded }, Decision::Resolved),
				"undo invalidates deletion and a fresh revision tolerates a name change")) {
		return false;
	}

	if (!check(host.commit(4, { MoveRoot{ west_root_key, fixture::west, Cell{ 3 } } }),
				"commit a move to a different authoring cell")) {
		return false;
	}
	const auto moved = capture_authoring_reference(host.current(), west_key);
	return check(moved && moved->id == reference->id && moved->cell == Cell{ 3 } &&
					decide(host, *reference, { host, 5, *moved, Availability::Loaded }, Decision::WrongCell) &&
					decide(host, *moved, { host, 5, *moved, Availability::Loaded }, Decision::Resolved),
				"preserve stable ID across move while requiring explicit cell reconciliation");
}

inline bool reused_authoring_key() {
	constexpr Pin pin{ Doc{ 1 }, 1 };
	const Key key{ fixture::instance, {}, Object{ 2 } };
	const Scene scene{ pin, fixture::instance, { { pin, {
		{ Object{ 1 }, {}, {}, "Matching name" }, { Object{ 2 }, {}, {}, "Matching name" },
	}, {} } } };
	History host{ Draft(scene, 20) };
	const auto old = capture_authoring_reference(host.current(), key);
	const auto removal = old ? stage_scene(host, 1, old->id, DeleteSubtree{}) : std::nullopt;
	if (!check(old && old->id == 21 && removal && host.commit_bound_scene(1, *removal) &&
						decide(host, *old, { host, 2, *old, Availability::Deleted }, Decision::Deleted),
				"retire the highest authored object while keeping another equally named row")) {
		return false;
	}
	const auto insertion = stage_scene(host, 2, 0, InsertNode{ {}, "Matching name" });
	if (!check(insertion && host.commit_bound_scene(2, *insertion), "insert a same-named replacement")) {
		return false;
	}
	const auto replacement = capture_authoring_reference(host.current(), key);
	return check(replacement && replacement->id == 22 && replacement->cell == old->cell &&
					decide(host, *old, { host, 3, *old, Availability::Loaded }, Decision::BindingMismatch) &&
					decide(host, *old, { host, 3, *replacement, Availability::Loaded }, Decision::BindingMismatch) &&
					decide(host, *replacement, { host, 3, *replacement, Availability::Loaded }, Decision::Resolved),
				"the same key and label cannot bypass the old-to-new stable ID boundary");
}

} // namespace egp::native_world_test::authoring_reference_cases

inline bool run_authoring_reference_cases() {
	using namespace egp::native_world_test::authoring_reference_cases;
	const bool loaded = loaded_identity_and_generation();
	const bool retired = retired_and_reconciled();
	const bool reused = reused_authoring_key();
	return loaded && retired && reused;
}
