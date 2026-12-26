#pragma once

#include "cell_cases.h"
#include "core/egp_world/cell_move.h"

#include <memory>

namespace egp::native_world_test::cell_move_cases {

using namespace cell_cases;

inline constexpr TypeId link = 41;
inline constexpr TagId tagged{ 42 };

inline bool resident(CellMovePublication &owner, const WorldCheckpoint &saved, const CellMoveRequest &move, bool committed) {
	auto &world = owner.world();
	auto &cells = owner.cells();
	const auto &draft = owner.draft();
	if (world.snapshot() != saved.records || !world.retired_ids().empty() ||
			world.events() != std::vector<Event>{ { EventKind::Restored, 0, 0 } } ||
			!cells.active(west) || !cells.active(east) || draft.revision() != move.draft_revision + committed ||
			draft.scene().entry.revision != move.entry_revision + committed) {
		return false;
	}
	for (const auto &record : saved.records) {
		const bool moving = record.id == east_root || record.id == east_child;
		const auto root = moving ? east_root : west_root;
		const auto cell = moving && !committed ? east : west;
		const documents::Key key{ instance, { moving ? Placement{ 2 } : Placement{ 1 } },
			record.parent ? Object{ 2 } : Object{ 1 } };
		const auto member = draft.member(record.id);
		if (!world.alive(world.find(record.id)) || draft.id(key) != record.id || !member ||
				member->owner != instance || member->placed_root != root || member->cell != cell ||
				!owns(cells, record.id, root, cell)) {
			return false;
		}
	}
	return owner.components().snapshot(link) == std::vector<ComponentRow>{
			   { west_child, world.find(west_child), east_child },
			   { east_child, world.find(east_child), west_root, ComponentSwitch(false) },
		   } &&
			owner.tags() && owner.tags()->members(tagged) == std::vector<StableId>{ east_root } &&
			owner.tags()->contains(world.find(east_root), tagged);
}

inline bool exercise() {
	TypeRegistry registry;
	const TypeDescriptor type{ link, "cell.link", 1, ValueKind::StableId };
	const TagPolicy policy{ { tagged }, 4 };
	const auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || registry.register_type(type) != RegistrationResult::Added || !registry.freeze()) {
		return false;
	}
	const documents::Draft draft(fixture_scene(), west_root);
	const CellSaveIdentity scope{ 1, 2, 3, 4, 5, 6, 7 };
	const CellMoveRequest move{ scope, 80, 9, 23, draft.revision(), draft.scene().entry.revision,
		{ instance, { Placement{ 2 } }, Object{ 1 } }, east_root, east, west };
	const CellMoveReceipt expected{ 80, 10, 24, 7 };
	// The live east root has moved away from its authored local position.
	const WorldCheckpoint saved{
		7,
		{ { 10, 0, { 2, 0, 0 } }, { 11, 10, { 0, 3, 0 } }, { 12, 0, { 9, 4, 1 } }, { 13, 12, { 0, 3, 0 } } },
		{ { type, { { west_child, east_child }, { east_child, west_root, ComponentSwitch(false) } } } },
		{},
		TagSnapshot{ { tagged, { east_root } } },
	};
	auto altered = move;
	altered.destination = east;
	auto stale = move;
	--stale.identity.term;
	auto foreign = move;
	foreign.owner = west_root;
	auto split = move;
	split.root.object = Object{ 2 };
	split.owner = east_child;

	using Publication = CellMovePublication;
	auto partial = saved;
	partial.records.pop_back();
	partial.components.clear();
	if (!check(!Publication::create(registry, *clock, scope, 9, 23, draft, partial, policy),
				"an otherwise valid checkpoint missing the east child cannot bind a partial placement")) {
		return false;
	}
	auto owner = Publication::create(registry, *clock, scope, 9, 23, draft, saved, policy);
	if (!check(owner && resident(*owner, saved, move, false), "complete resident predecessor")) {
		return false;
	}
	auto prior = owner->published();
	const std::weak_ptr original_image{ prior };
	const Observation initial(owner->world());
	const auto interrupted = owner->prepare(move, true);
	if (!check(prior && interrupted && owner->prepare(move, true) == interrupted && !owner->prepare(altered, true) &&
						owner->published() == prior && !owner->receipt(move) && initial.matches(owner->world()) &&
						resident(*owner, saved, move, false), "pending move stays private and exact prepare coalesces")) {
		return false;
	}

	owner.reset();
	{
		// Interleave a real destination unload and reload request at the barrier.
		// Keep this changed World separate from the later successful retry.
		const auto crossing = Publication::recover(registry, *clock, scope, prior, policy);
		if (!check(crossing && resident(*crossing, saved, move, false), "recover resident cells for the crossing")) {
			return false;
		}
		const auto pending = crossing->prepare(move, true);
		auto &cells = crossing->cells();
		if (!check(pending && cells.deactivate(west), "destination unloads after move preparation")) {
			return false;
		}
		const auto reload = cells.prepare(west);
		const Observation unloaded(crossing->world());
		if (!check(reload && !crossing->publish(*pending, scope, true) && !crossing->cancel(*pending) &&
							crossing->published() == prior && !crossing->receipt(move) &&
							!cells.active(west) && owns(cells, east_root, east_root, east) && owns(cells, east_child, east_root, east) &&
							cells.cancel(reload) && !cells.cancel(reload) && unloaded.matches(crossing->world()) &&
							crossing->world().retired_ids() == std::vector<StableId>{ west_root, west_child },
					"move refusal preserves the independent reload ticket, surviving owners and destination reservations")) {
			return false;
		}
	}
	owner = Publication::recover(registry, *clock, scope, prior, policy);
	if (!check(owner && owner->published() == prior && owner->world().epoch() != initial.epoch &&
						!owner->receipt(move) && resident(*owner, saved, move, false), "interruption recovers only the predecessor")) {
		return false;
	}
	const Observation live(owner->world());
	const auto intact = [&] {
		return owner->published() == prior && !owner->receipt(move) && live.matches(owner->world()) &&
				resident(*owner, saved, move, false);
	};
	if (!check(!owner->prepare(stale, true) && !owner->prepare(foreign, true) && !owner->prepare(split, true) &&
						!owner->prepare(move, false) && intact(), "reject stale term, wrong owner, split and unavailable destination")) {
		return false;
	}
	const auto blocked = owner->prepare(move, true);
	if (!check(blocked && !owner->publish(*interrupted, scope, true) && owner->prepare(move, true) == blocked &&
						!owner->publish(*blocked, scope, false) && !owner->publish(*blocked, scope, true) && intact(),
				"foreign epoch cannot consume pending work and failed readiness discards it")) {
		return false;
	}
	const auto fenced = owner->prepare(move, true);
	if (!check(fenced && !owner->publish(*fenced, stale.identity, true) && !owner->publish(*fenced, scope, true) && intact(),
				"stale writer cannot publish or resume a rejected ticket")) {
		return false;
	}
	const auto ticket = owner->prepare(move, true);
	if (!check(ticket && !owner->prepare(stale, true) && !owner->prepare(altered, true) &&
						!owner->prepare(move, false) && owner->prepare(move, true) == ticket && intact(),
				"rejected competing prepares preserve the original pending ticket through publication")) {
		return false;
	}
	if (!check(ticket && owner->publish(*ticket, scope, true) == expected && live.matches(owner->world()) &&
						resident(*owner, saved, move, true), "one ownership change preserves live handles, references and journal")) {
		return false;
	}
	auto successor = owner->published();
	const std::weak_ptr committed_image{ successor };
	const auto retry = [&] {
		return owner->receipt(move) == expected && !owner->receipt(altered) && !owner->receipt(stale) &&
				!owner->prepare(move, true) && !owner->prepare(altered, true) && !owner->publish(*ticket, scope, true) &&
				owner->receipt(move) == expected && owner->published() == successor && resident(*owner, saved, move, true);
	};
	if (!check(successor && successor != prior && retry() && live.matches(owner->world()),
				"duplicate delivery returns only the exact committed receipt")) {
		return false;
	}

	prior.reset();
	// Lose the transient owner twice, retaining only the same published successor.
	for (int cut = 0; cut < 2; ++cut) {
		const Observation previous(owner->world());
		owner.reset();
		if (cut == 0) {
			// Only the successor can still own the original image. Select that
			// historical parent explicitly, then release it before successor recovery.
			const auto parent = original_image.lock();
			if (!check(parent && parent != successor, "successor retains the original predecessor")) {
				return false;
			}
			const auto historical = Publication::recover(registry, *clock, scope, parent, policy);
			if (!check(historical && historical->published() == parent && !historical->receipt(move) &&
								resident(*historical, saved, move, false), "retained parent still owns east without a move receipt")) {
				return false;
			}
		}
		if (!check(!Publication::recover(registry, *clock, scope, {}, policy) &&
							!Publication::recover(registry, *clock, stale.identity, successor, policy),
					"missing or foreign successor cannot fall back to a predecessor")) {
			return false;
		}
		owner = Publication::recover(registry, *clock, scope, successor, policy);
		if (!check(owner && owner->world().epoch() != previous.epoch, "successor reconstructs a fresh World")) {
			return false;
		}
		for (const auto handle : previous.handles) {
			if (!check(!owner->world().alive(handle), "recovery invalidates every previous handle")) {
				return false;
			}
		}
		const Observation restored(owner->world());
		if (!check(retry() && restored.matches(owner->world()), "recovery never replays or duplicates the move")) {
			return false;
		}
	}
	const Observation settled(owner->world());
	if (!check(owner->cells().deactivate(east) && settled.matches(owner->world()) && owner->world().retired_ids().empty(),
				"retiring the now-empty east cell cannot remove either placement")) {
		return false;
	}
	owner.reset();
	if (!check(!original_image.expired(), "the retained successor still owns its parent after reconstruction")) {
		return false;
	}
	successor.reset();
	return check(committed_image.expired() && original_image.expired(), "releasing the final successor releases both generations");
}

} // namespace egp::native_world_test::cell_move_cases

inline bool run_cell_move_cases() {
	return egp::native_world_test::cell_move_cases::exercise();
}
