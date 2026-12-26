#pragma once

#include "cell_move_successor_cases.h"

#include <memory>
#include <optional>

namespace egp::native_world_test::successor_proposal_cases {

using namespace cell_cases;
namespace moves = cell_move_successor_cases;
namespace owner = cell_move_owner_cases;
using owner::writer;
using Proposal = CellSaveProposal;

inline bool run() {
	TypeRegistry registry;
	const auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || !registry.freeze()) {
		return false;
	}
	const documents::Draft draft(fixture_scene(), west_root);
	const CellMoveRequest first{ writer, 80, 9, 23, draft.revision(), draft.scene().entry.revision,
		{ instance, { documents::Placement{ 2 } }, documents::Object{ 1 } }, east_root, east, west };
	auto slot = CellMoveSave::create(registry, *clock, writer, first.parent, first.tail, draft,
			WorldCheckpoint{ 7, owner::rows, {} });
	if (!slot || !moves::attached(*slot, moves::Stage::P)) {
		return false;
	}
	std::weak_ptr<CellMoveSave::Image::element_type> middle;
	std::optional<Proposal> winner;
	CellMoveRequest second;
	{
		const auto initial = slot->prepare(first, true);
		if (!initial) {
			return false;
		}
		const auto q80 = Proposal::capture(*slot, *initial, writer, first);
		if (!q80 || !q80->still_staged(*slot, *initial, writer) || q80->selected_by(*slot, writer) ||
				slot->publish(*initial, writer, true) != moves::first_result) {
			return false;
		}
		const auto s = slot->selected_image();
		middle = s;
		const auto selected_s = [&] {
			return owner::selected(*slot, s) && q80->selected_by(*slot, writer) &&
					!q80->still_staged(*slot, *initial, writer);
		};
		auto reader = CellMovePublication::recover(registry, *clock, writer, s);
		if (!reader || !selected_s() || !moves::attached(*slot, moves::Stage::S)) {
			return false;
		}
		second = { writer, 81, moves::first_result.generation, moves::first_result.tail,
			reader->draft().revision(), reader->draft().scene().entry.revision,
			{ instance, { documents::Placement{ 1 } }, documents::Object{ 1 } }, west_root, west, east };
		const auto lost = slot->prepare_successor(s, second, true);
		if (!lost) {
			return false;
		}
		const auto abandoned = Proposal::capture(*slot, *lost, writer, second);
		if (!abandoned || !abandoned->still_staged(*slot, *lost, writer) || abandoned->selected_by(*slot, writer) ||
				!selected_s() || !slot->detach(writer) || !owner::detached(*slot, s) || !selected_s() ||
				abandoned->still_staged(*slot, *lost, writer) || abandoned->selected_by(*slot, writer) ||
				!slot->recover_latest(writer, s) || !selected_s() || !moves::attached(*slot, moves::Stage::S) ||
				abandoned->still_staged(*slot, *lost, writer) || abandoned->selected_by(*slot, writer)) {
			return false;
		}

		// Same S and request. Even the current ticket must not revive the abandoned candidate.
		const auto fresh = slot->prepare_successor(s, second, true);
		if (!fresh || fresh->epoch == lost->epoch) {
			return false;
		}
		winner = Proposal::capture(*slot, *fresh, writer, second);
		const auto abandoned_inert = [&] {
			return !abandoned->selected_by(*slot, writer) && !abandoned->still_staged(*slot, *lost, writer) &&
					!abandoned->still_staged(*slot, *fresh, writer);
		};
		if (!winner || !selected_s() || !abandoned_inert() || winner->selected_by(*slot, writer) ||
				winner->still_staged(*slot, *lost, writer) || slot->publish(*lost, writer, true) ||
				!winner->still_staged(*slot, *fresh, writer) || slot->receipt(first, writer) != moves::first_result ||
				slot->receipt(second, writer) || slot->publish(*fresh, writer, true) != moves::second_result) {
			return false;
		}
		const auto t = slot->selected_image();
		const auto only_winner = [&] {
			return owner::selected(*slot, t) && !q80->selected_by(*slot, writer) &&
					!q80->still_staged(*slot, *initial, writer) && !q80->still_staged(*slot, *fresh, writer) &&
					abandoned_inert() && winner->selected_by(*slot, writer) && !winner->still_staged(*slot, *fresh, writer);
		};
		if (!only_winner() || !moves::attached(*slot, moves::Stage::T) ||
				slot->receipt(first, writer) != moves::first_result || slot->receipt(second, writer) != moves::second_result ||
				!slot->detach(writer) || !owner::detached(*slot, t) || !only_winner() ||
				slot->receipt(first, writer) || slot->receipt(second, writer) ||
				!slot->recover_latest(writer, t) || !only_winner() || !moves::attached(*slot, moves::Stage::T)) {
			return false;
		}
	}
	// Q80, the abandoned Q81, the reader and the direct S reference have all gone out of scope.
	if (middle.expired() || !winner->selected_by(*slot, writer)) {
		return false;
	}
	winner.reset();
	return middle.expired() && slot->receipt(first, writer) == moves::first_result &&
			slot->receipt(second, writer) == moves::second_result && moves::attached(*slot, moves::Stage::T);
}

} // namespace egp::native_world_test::successor_proposal_cases

inline bool run_successor_proposal_cases() {
	return egp::native_world_test::successor_proposal_cases::run();
}
