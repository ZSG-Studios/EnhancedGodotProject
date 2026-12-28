#pragma once

#include "cell_move_owner.h"

#include <optional>
#include <utility>

namespace egp {

// An owned observation of one staged move at a coordinator barrier. Image
// identity is local to the retained slot. Capture grants no publication rights.
class CellSaveProposal {
public:
	[[nodiscard]] static std::optional<CellSaveProposal> capture(const CellMoveSave &slot,
			CellMoveTicket ticket, const CellSaveIdentity &writer, const CellMoveRequest &request) {
		if (writer != slot.scope || !slot.current()) {
			return {};
		}
		CellMoveReceipt prospective{};
		auto staged = slot.live->staged_for_save(ticket, writer, request, prospective);
		if (!staged) {
			return {};
		}
		return CellSaveProposal(slot.selected, std::move(staged), request, prospective);
	}

	[[nodiscard]] bool still_staged(const CellMoveSave &slot, CellMoveTicket ticket, const CellSaveIdentity &writer) const {
		if (writer != slot.scope || !slot.current() || !slot.same_image(parent, slot.selected)) {
			return false;
		}
		CellMoveReceipt result{};
		const auto staged = slot.live->staged_for_save(ticket, writer, move, result);
		return slot.same_image(successor, staged) && result == outcome;
	}

	// After a cut the slot retains its selection even without a live publisher.
	[[nodiscard]] bool selected_by(const CellMoveSave &slot, const CellSaveIdentity &writer) const {
		return writer == slot.scope && slot.same_image(successor, slot.selected);
	}

private:
	CellMoveSave::Image parent;
	CellMoveSave::Image successor;
	CellMoveRequest move;
	CellMoveReceipt outcome;

	CellSaveProposal(CellMoveSave::Image before, CellMoveSave::Image after,
			const CellMoveRequest &request, CellMoveReceipt prospective) :
			parent(std::move(before)), successor(std::move(after)), move(request), outcome(prospective) {}
};

} // namespace egp
