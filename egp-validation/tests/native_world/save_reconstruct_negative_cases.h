#pragma once

#include "save_reconstruct_cases.h"

namespace egp::native_world_test::save_reconstruct_negative_cases {

using namespace cell_cases;
namespace replay = save_reconstruct_cases;
namespace prior = cell_move_successor_cases;
using prior::Stage;
using prior::writer;

inline bool dependencies(const replay::Cut &cut, const Draft &base) {
	const auto &value = cut.value;
	const auto &saved = value.checkpoint();
	const auto &policy = value.tag_policy();
	const auto moves = replay::expected(base, Stage::T);
	const auto &first = moves.front();
	const auto &second = moves.back();
	TypeRegistry types, missing;
	const auto clock = FixedStep::from_completed(10, 2, 7);
	const auto changed = FixedStep::from_completed(11, 2, 7);
	const auto earlier = FixedStep::from_completed(10, 2, 6);
	if (!clock || !changed || !earlier || !policy || value.types().size() != 3 ||
			types.register_type(value.types().back()) != RegistrationResult::Added ||
			!types.freeze() || !missing.freeze()) {
		return false;
	}

	// A valid independent Draft whose IDs cannot bind any saved row.
	const Draft displaced(fixture_scene(), 100);
	if (!displaced.activation_snapshot() || displaced.member(west_root) ||
			CellMoveSave::create(types, *clock, writer, 9, 23, displaced, saved, policy)) {
		return false;
	}
	auto slot = CellMoveSave::create(types, *clock, writer, 9, 23, base, saved, policy);
	if (!slot || !replay::apply(*slot, first, false) || !prior::attached(*slot, Stage::S)) {
		return false;
	}
	const auto s = slot->selected_image();
	const auto selected_s = CellMoveValue::selection(*slot, writer);
	const auto ticket = slot->prepare_successor(s, second.request, true);
	if (!selected_s || !ticket) {
		return false;
	}
	auto wrong = second.request;
	wrong.root.path = first.request.root.path;
	const auto abandoned = CellMoveValue::staged(*slot, *ticket, writer, second.request);
	if (!abandoned || CellMoveValue::staged(*slot, *ticket, writer, wrong) ||
			!slot->cancel(*ticket, writer) || slot->publish(*ticket, writer, true) ||
			slot->selected_image() != s || !prior::attached(*slot, Stage::S) ||
			!replay::apply(*slot, second, true) || !prior::attached(*slot, Stage::T)) {
		return false;
	}
	const auto t = slot->selected_image();
	const auto selected_t = CellMoveValue::selection(*slot, writer);
	const auto winner = CellMoveValue::selected(*slot, writer);
	auto stale = writer;
	--stale.term;
	if (!selected_t || !winner || !winner->matches(*selected_t) || winner->matches(*selected_s) ||
			abandoned->matches(*selected_t) || abandoned->outcomes() != winner->outcomes() ||
			abandoned->checkpoint() != winner->checkpoint() || winner->outcomes() != moves ||
			CellMoveValue::selection(*slot, stale) || CellMoveValue::selected(*slot, stale) ||
			slot->detach(stale) || !slot->detach(writer) || slot->recover_latest(writer, s) ||
			slot->recover_latest(stale, t) || !prior::owner::detached(*slot, t)) {
		return false;
	}

	// Vary one dependency at a time against the same actual published image.
	if (CellMovePublication::recover(types, *clock, writer, {}, policy) ||
			CellMovePublication::recover(missing, *clock, writer, t, policy) ||
			CellMovePublication::recover(types, *clock, writer, t) ||
			CellMovePublication::recover(types, *clock, stale, t, policy) ||
			CellMovePublication::recover(types, *earlier, writer, t, policy) ||
			!slot->recover_latest(writer, t) || !prior::attached(*slot, Stage::T)) {
		return false;
	}
	for (const auto &move : moves) {
		auto retry = move.request;
		retry.root.path = move.request.root.path == first.request.root.path ?
				second.request.root.path : first.request.root.path;
		if (slot->receipt(retry, writer) || slot->receipt(move.request, stale) ||
				slot->receipt(move.request, writer) != move.receipt) {
			return false;
		}
	}

	// Duration is supplied by the caller. The image binds the completed tick only.
	auto reader = CellMovePublication::recover(types, *changed, writer, t, policy);
	if (!reader || !prior::recovered(*reader, Stage::T, first.request, second.request) ||
			reader->receipt(wrong) || changed->duration() != 11 || changed->completed() != 7 ||
			changed->remainder() || !clock->advance(1) || clock->remainder() != 1 ||
			clock->completed() != 7 || clock->outstanding()) {
		return false;
	}
	// Recovery can reattach a resident image even though projection needs a clean clock.
	return !CellMoveValue::selected(*slot, writer) && slot->detach(writer) &&
			slot->recover_latest(writer, t) && !CellMoveValue::selected(*slot, writer) &&
			CellMoveValue::selection(*slot, writer) == selected_t && slot->selected_image() == t &&
			prior::attached(*slot, Stage::T) && slot->receipt(first.request, writer) == first.receipt &&
			slot->receipt(second.request, writer) == second.receipt && clock->remainder() == 1 &&
			clock->scheduled() == 7 && clock->begun() == 7 && clock->completed() == 7;
}

inline bool run() {
	const Draft base(fixture_scene(), west_root);
	const auto s = replay::capture(Stage::S);
	const auto t = replay::capture(Stage::T);
	return s && t && s->image.expired() && t->image.expired() &&
			!replay::reconstruct(*t, t->selected, nullptr, Stage::T) &&
			!replay::reconstruct(*t, s->selected, &base, Stage::T) &&
			!replay::reconstruct(*t, t->selected, &base, Stage::S) &&
			replay::reconstruct(*t, t->selected, &base, Stage::T) && dependencies(*t, base);
}

} // namespace egp::native_world_test::save_reconstruct_negative_cases

inline bool run_save_reconstruct_negative_cases() {
	return egp::native_world_test::save_reconstruct_negative_cases::run();
}
