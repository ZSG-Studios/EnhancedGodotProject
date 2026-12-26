#pragma once

#include "cell_move_owner_cases.h"
#include "core/egp_world/cell_save_proposal.h"

#include <memory>

namespace egp::native_world_test::cell_save_proposal_cases {

namespace owner = cell_move_owner_cases;
using namespace cell_cases;
using owner::committed;
using owner::writer;
using Proposal = CellSaveProposal;

inline bool exercise(TypeRegistry &registry, const FixedStep &clock, CellMoveSave &slot,
		CellMoveSave &peer, const CellMoveRequest &move) {
	const auto parent = slot.selected_image();
	const auto peer_parent = peer.selected_image();
	if (!parent || !peer_parent || parent == peer_parent || !owner::attached(slot, east) ||
			!owner::attached(peer, east)) {
		return false;
	}
	const Observation before(*slot.world());
	const auto untouched = [&] {
		return owner::selected(slot, parent) && owner::attached(slot, east) &&
				before.matches(*slot.world()) && !slot.receipt(move, writer);
	};
	auto lower = writer;
	auto higher = writer;
	--lower.term;
	++higher.term;
	auto altered = move;
	altered.root.object = documents::Object{ 2 };
	auto wrong_term = move;
	wrong_term.identity = lower;

	// Both slots start at the same counters but have independent World epochs.
	const auto foreign = peer.prepare(move, true);
	if (!foreign || Proposal::capture(slot, *foreign, writer, move) || !untouched()) {
		return false;
	}
	const auto a = slot.prepare(move, true);
	if (!a || a->epoch == foreign->epoch || a->serial != foreign->serial) {
		return false;
	}
	auto input = move;
	const auto first = Proposal::capture(slot, *a, writer, input);
	input.root.path.clear();
	const auto again = Proposal::capture(slot, *a, writer, move);
	const auto pending = [&] {
		return first && again && first->still_staged(slot, *a, writer) && again->still_staged(slot, *a, writer) &&
				!first->selected_by(slot, writer) && !again->selected_by(slot, writer) && untouched();
	};
	const auto refused = [&](CellMoveTicket ticket, const CellSaveIdentity &identity, const CellMoveRequest &request) {
		return !Proposal::capture(slot, ticket, identity, request) && pending();
	};
	if (!check(pending() && refused(*foreign, writer, move) && refused(*a, writer, altered) &&
						refused(*a, writer, wrong_term) && refused(*a, lower, move) && refused(*a, higher, move) &&
						!first->still_staged(slot, *foreign, writer) && !first->still_staged(slot, *a, lower) &&
						!first->still_staged(slot, *a, higher) && pending() && slot.prepare(move, true) == a,
				"proposal capture and rejected queries preserve the exact staged request")) {
		return false;
	}

	// Capture cannot waive the independent destination check at publication.
	const auto blocked = Proposal::capture(peer, *foreign, writer, move);
	if (!check(blocked && blocked->still_staged(peer, *foreign, writer) &&
						!peer.publish(*foreign, writer, false) && !peer.cancel(*foreign, writer) &&
						!blocked->still_staged(peer, *foreign, writer) && !blocked->selected_by(peer, writer) &&
						!Proposal::capture(peer, *foreign, writer, move) && !peer.receipt(move, writer) &&
						owner::selected(peer, peer_parent) && owner::attached(peer, east) && pending(),
				"failed readiness consumes only the peer candidate")) {
		return false;
	}

	if (!slot.cancel(*a, writer) || Proposal::capture(slot, *a, writer, move) ||
			first->still_staged(slot, *a, writer) || again->still_staged(slot, *a, writer) ||
			first->selected_by(slot, writer) || !untouched()) {
		return false;
	}
	const auto b = slot.prepare(move, true);
	if (!b || *b == *a || b->epoch != a->epoch) {
		return false;
	}
	const auto second = Proposal::capture(slot, *b, writer, move);
	if (!check(second && !Proposal::capture(slot, *a, writer, move) &&
						!first->still_staged(slot, *b, writer) && !again->still_staged(slot, *b, writer) &&
						!second->still_staged(slot, *a, writer) && !second->selected_by(slot, writer) &&
						!slot.publish(*a, writer, true) && second->still_staged(slot, *b, writer) && untouched(),
				"identical restage invalidates A even with B's current ticket")) {
		return false;
	}

	const auto interrupted = peer.prepare(move, true);
	if (!interrupted) {
		return false;
	}
	const auto abandoned = Proposal::capture(peer, *interrupted, writer, move);
	if (!abandoned || !abandoned->still_staged(peer, *interrupted, writer) || !peer.detach(writer) ||
			!owner::detached(peer, peer_parent) || Proposal::capture(peer, *interrupted, writer, move) ||
			abandoned->still_staged(peer, *interrupted, writer) || abandoned->selected_by(peer, writer) ||
			!peer.recover_latest(writer, peer_parent) || !owner::attached(peer, east) ||
			peer.world()->epoch() == interrupted->epoch || peer.receipt(move, writer)) {
		return false;
	}
	const auto other = peer.prepare(move, true);
	if (!other) {
		return false;
	}
	const auto parallel = Proposal::capture(peer, *other, writer, move);
	if (!parallel || abandoned->still_staged(peer, *other, writer) || peer.publish(*interrupted, writer, true) ||
			parallel->still_staged(slot, *b, writer) || second->still_staged(peer, *other, writer) ||
			!parallel->still_staged(peer, *other, writer) || peer.publish(*other, writer, true) != committed ||
			!parallel->selected_by(peer, writer) || blocked->selected_by(peer, writer) || abandoned->selected_by(peer, writer) ||
			second->selected_by(peer, writer) || !second->still_staged(slot, *b, writer)) {
		return false;
	}
	if (slot.publish(*b, writer, true) != committed || !owner::attached(slot, west) ||
			!before.matches(*slot.world()) || second->still_staged(slot, *b, writer)) {
		return false;
	}
	const auto latest = slot.selected_image();
	const auto only_b = [&] {
		return owner::selected(slot, latest) && second->selected_by(slot, writer) &&
				!second->selected_by(slot, lower) && !second->selected_by(slot, higher) &&
				!first->selected_by(slot, writer) && !again->selected_by(slot, writer) &&
				!parallel->selected_by(slot, writer) && !second->selected_by(peer, writer);
	};
	if (!latest || latest == parent || latest == peer.selected_image() || !only_b() ||
			!slot.detach(writer) || !owner::detached(slot, latest) || !only_b() ||
			slot.receipt(move, writer) || Proposal::capture(slot, *b, writer, move) ||
			second->still_staged(slot, *b, writer)) {
		return false;
	}

	// Also produce a real sibling from this very parent, with the same receipt.
	const auto sibling = owner::sibling(registry, clock, parent, move);
	if (!sibling || sibling == latest || slot.recover_latest(writer, sibling) ||
			!owner::detached(slot, latest) || !only_b() || !slot.recover_latest(writer, latest) ||
			!owner::attached(slot, west) || slot.world()->epoch() == before.epoch || !only_b()) {
		return false;
	}
	const Observation restored(*slot.world());
	return check(slot.receipt(move, writer) == committed && !slot.receipt(altered, writer) &&
					!slot.receipt(move, lower) && !slot.receipt(move, higher) &&
					!Proposal::capture(slot, *b, writer, move) && !second->still_staged(slot, *b, writer) &&
					!slot.prepare(move, true) && !slot.publish(*b, writer, true) && only_b() &&
					slot.receipt(move, writer) == committed && owner::attached(slot, west) && restored.matches(*slot.world()),
			"recovery returns the exact committed receipt without replay");
}

inline bool run() {
	TypeRegistry registry;
	const auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || !registry.freeze()) {
		return false;
	}
	const documents::Draft draft(fixture_scene(), west_root);
	const CellMoveRequest move{ writer, 80, 9, 23, draft.revision(), draft.scene().entry.revision,
		{ instance, { documents::Placement{ 2 } }, documents::Object{ 1 } }, east_root, east, west };
	const WorldCheckpoint image{ 7, owner::rows, {} };
	auto slot = CellMoveSave::create(registry, *clock, writer, move.parent, move.tail, draft, image);
	auto peer = CellMoveSave::create(registry, *clock, writer, move.parent, move.tail, draft, image);
	if (!slot || !peer) {
		return false;
	}
	const std::weak_ptr original{ slot->selected_image() };
	if (!exercise(registry, *clock, *slot, *peer, move) || original.expired()) {
		return false;
	}
	// All proposal references have now left scope.
	const std::weak_ptr latest{ slot->selected_image() };
	slot.reset();
	return original.expired() && latest.expired() && owner::attached(*peer, west) &&
			peer->receipt(move, writer) == committed;
}

} // namespace egp::native_world_test::cell_save_proposal_cases

inline bool run_cell_save_proposal_cases() {
	return egp::native_world_test::cell_save_proposal_cases::run();
}
