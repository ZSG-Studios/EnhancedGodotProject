#pragma once

#include "cell_move_owner_cases.h"
#include "core/egp_world/cell_save_proposal.h"

#include <memory>
#include <optional>

namespace egp::native_world_test::proposal_lifetime_cases {

namespace owner = cell_move_owner_cases;
using namespace cell_cases;
using owner::committed;
using owner::writer;
using Proposal = CellSaveProposal;

inline bool detached_proposal_lifetime() {
	using WeakImage = std::weak_ptr<CellMoveSave::Image::element_type>;
	WeakImage parent, successor;
	std::optional<Proposal> retained;
	const auto request = [](const documents::Draft &draft) {
		return CellMoveRequest{ writer, 80, 9, 23, draft.revision(), draft.scene().entry.revision,
			{ instance, { documents::Placement{ 2 } }, documents::Object{ 1 } }, east_root, east, west };
	};

	{
		TypeRegistry types;
		const auto clock = FixedStep::from_completed(10, 2, 7);
		if (!clock || !types.freeze()) {
			return false;
		}
		const documents::Draft draft(fixture_scene(), west_root);
		const auto move = request(draft);
		auto slot = CellMoveSave::create(types, *clock, writer, move.parent, move.tail, draft,
				WorldCheckpoint{ 7, owner::rows, {} });
		if (!slot || !owner::attached(*slot, east)) {
			return false;
		}
		parent = slot->selected_image();
		const auto ticket = slot->prepare(move, true);
		if (!ticket) {
			return false;
		}
		retained = Proposal::capture(*slot, *ticket, writer, move);
		if (!retained || !retained->still_staged(*slot, *ticket, writer) ||
				slot->publish(*ticket, writer, true) != committed || !owner::attached(*slot, west)) {
			return false;
		}
		successor = slot->selected_image();
		if (parent.lock() == successor.lock() || !retained->selected_by(*slot, writer) ||
				!slot->detach(writer) || !owner::detached(*slot, successor.lock()) ||
				!retained->selected_by(*slot, writer) || retained->still_staged(*slot, *ticket, writer)) {
			return false;
		}
	} // Slot, publisher, source request, draft, clock and registry are gone.
	if (!check(!parent.expired() && !successor.expired(),
				"proposal keeps both images alive after the source slot and providers are destroyed")) {
		return false;
	}

	TypeRegistry types;
	const auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || !types.freeze()) {
		return false;
	}
	const documents::Draft draft(fixture_scene(), west_root);
	const auto move = request(draft);
	auto peer = CellMoveSave::create(types, *clock, writer, move.parent, move.tail, draft,
			WorldCheckpoint{ 7, owner::rows, {} });
	if (!peer || peer->selected_image() == parent.lock() || retained->selected_by(*peer, writer)) {
		return false;
	}
	const auto ticket = peer->prepare(move, true);
	if (!ticket) {
		return false;
	}
	const auto local = Proposal::capture(*peer, *ticket, writer, move);
	if (!local || !local->still_staged(*peer, *ticket, writer) ||
			retained->still_staged(*peer, *ticket, writer) ||
			peer->publish(*ticket, writer, true) != committed ||
			peer->selected_image() == successor.lock() || !local->selected_by(*peer, writer) ||
			retained->selected_by(*peer, writer) || peer->receipt(move, writer) != committed ||
			parent.expired() || successor.expired()) {
		return false;
	}
	retained.reset();
	return check(parent.expired() && successor.expired() && owner::attached(*peer, west) &&
			local->selected_by(*peer, writer) && peer->receipt(move, writer) == committed,
			"releasing the proposal frees both source images and preserves the equal-receipt peer");
}

} // namespace egp::native_world_test::proposal_lifetime_cases

inline bool run_proposal_lifetime_cases() {
	return egp::native_world_test::proposal_lifetime_cases::detached_proposal_lifetime();
}
