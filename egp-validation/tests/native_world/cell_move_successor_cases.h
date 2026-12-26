#pragma once

#include "cell_move_cases.h"
#include "cell_move_owner_cases.h"
#include "core/egp_world/cell_save_proposal.h"

#include <memory>
#include <optional>
#include <vector>

namespace egp::native_world_test::cell_move_successor_cases {

using namespace cell_cases;
namespace raw = cell_move_cases;
namespace owner = cell_move_owner_cases;
using owner::writer;
using Image = CellMoveSave::Image;
inline constexpr CellMoveReceipt first_result{ 80, 10, 24, 7 };
inline constexpr CellMoveReceipt second_result{ 81, 11, 25, 7 };

enum class Stage { P, S, T };

inline bool placement(const World &world, const CellLifecycle &cells, Stage stage) {
	if (!cells.active(west) || !cells.active(east) || world.snapshot() != owner::rows ||
			!world.retired_ids().empty() || world.events() != std::vector<Event>{ { EventKind::Restored, 0, 0 } }) {
		return false;
	}
	for (const auto &row : owner::rows) {
		const auto root = row.parent ? row.parent : row.id;
		const auto cell = root == east_root ? (stage == Stage::P ? east : west) : (stage == Stage::T ? east : west);
		const auto member = cells.member(row.id);
		const auto handle = world.find(row.id);
		if (!member || !owns(cells, row.id, root, cell) || member->order != (row.id == east_root ? 1u : 0u) ||
				!world.alive(handle) || world.parent(handle) != (row.parent ? world.find(row.parent) : Handle{})) {
			return false;
		}
	}
	return true;
}

inline bool attached(const CellMoveSave &slot, Stage stage) {
	return slot.world() && slot.cells() && placement(*slot.world(), *slot.cells(), stage);
}

inline bool recovered(CellMovePublication &reader, Stage stage, const CellMoveRequest &first, const CellMoveRequest &second) {
	auto &world = reader.world();
	const auto count = stage == Stage::P ? 0u : (stage == Stage::S ? 1u : 2u);
	const auto a = reader.receipt(first);
	const auto b = reader.receipt(second);
	return placement(world, reader.cells(), stage) && reader.draft().revision() == first.draft_revision + count &&
			reader.draft().scene().entry.revision == first.entry_revision + count &&
			reader.draft().id(first.root) == east_root && reader.draft().id(second.root) == west_root &&
			(stage == Stage::P ? !a : a == first_result) && (stage == Stage::T ? b == second_result : !b) &&
			reader.components().snapshot(raw::link) == std::vector<ComponentRow>{
				{ west_child, world.find(west_child), east_child },
				{ east_child, world.find(east_child), west_root, ComponentSwitch{ false } },
			} && reader.tags() && reader.tags()->members(raw::tagged) == std::vector<StableId>{ east_root } &&
			reader.tags()->contains(world.find(east_root), raw::tagged);
}

inline bool refusals(CellMoveSave &slot, const Image &p, const Image &s, const Image &sibling,
		const CellMoveRequest &first, const CellMoveRequest &second) {
	const Observation before(*slot.world());
	const auto unchanged = [&] {
		return owner::selected(slot, s) && attached(slot, Stage::S) && before.matches(*slot.world()) &&
				slot.receipt(first, writer) == first_result && !slot.receipt(second, writer);
	};
	auto reused = second;
	reused.operation = first.operation;
	auto stale = second;
	--stale.identity.term;
	if (!unchanged() || slot.receipt(reused, writer) || slot.prepare_successor(s, reused, true) ||
			slot.prepare(second, true) || slot.prepare_successor(p, second, true) ||
			slot.prepare_successor(sibling, second, true) || slot.prepare_successor(Image{ sibling, s.get() }, second, true) ||
			slot.prepare_successor(Image{ s, sibling.get() }, second, true) || slot.prepare_successor(s, stale, true) ||
			slot.prepare_successor(s, second, false) || !unchanged()) {
		return false;
	}
	const auto cancelled = slot.prepare_successor(s, second, true);
	if (!cancelled || !slot.cancel(*cancelled, writer) || !unchanged()) {
		return false;
	}
	const auto fenced = slot.prepare_successor(s, second, true);
	if (!fenced || slot.publish(*cancelled, writer, true) || slot.prepare_successor(s, second, true) != fenced ||
			slot.publish(*fenced, stale.identity, true) || slot.cancel(*fenced, writer) || !unchanged()) {
		return false;
	}
	const auto blocked = slot.prepare_successor(s, second, true);
	if (!blocked || slot.publish(*blocked, writer, false) || slot.cancel(*blocked, writer) || !unchanged()) {
		return false;
	}
	const auto lost = slot.prepare_successor(s, second, true);
	return lost && slot.detach(writer) && owner::detached(slot, s) && slot.recover_latest(writer, s) &&
			attached(slot, Stage::S) && slot.world()->epoch() != before.epoch && !slot.publish(*lost, writer, true) &&
			owner::selected(slot, s) && slot.receipt(first, writer) == first_result && !slot.receipt(second, writer);
}

inline bool retries(CellMoveSave &slot, const Image &t, const CellMoveRequest &first, const CellMoveRequest &second) {
	if (!attached(slot, Stage::T)) {
		return false;
	}
	const Observation before(*slot.world());
	auto changed_first = first;
	changed_first.root.object = Object{ 2 };
	auto changed_second = second;
	changed_second.owner = west_child;
	auto stale = writer;
	--stale.term;
	// A third otherwise valid move would send placement 2 back east.
	auto third = first;
	third.operation = 82;
	third.parent = second_result.generation;
	third.tail = second_result.tail;
	third.draft_revision = second.draft_revision + 1;
	third.entry_revision = second.entry_revision + 1;
	third.source = west;
	third.destination = east;
	return slot.receipt(first, writer) == first_result && slot.receipt(second, writer) == second_result &&
			!slot.receipt(changed_first, writer) && !slot.receipt(changed_second, writer) &&
			!slot.receipt(first, stale) && !slot.receipt(second, stale) &&
			!slot.prepare(first, true) && !slot.prepare(second, true) &&
			!slot.prepare_successor(t, first, true) && !slot.prepare_successor(t, second, true) &&
			!slot.prepare_successor(t, changed_first, true) && !slot.prepare_successor(t, changed_second, true) &&
			!slot.prepare(third, true) && !slot.prepare_successor(t, third, true) &&
			slot.receipt(first, writer) == first_result && slot.receipt(second, writer) == second_result &&
			owner::selected(slot, t) && attached(slot, Stage::T) && before.matches(*slot.world());
}

inline bool run() {
	TypeRegistry registry;
	const TypeDescriptor type{ raw::link, "cell.link", 1, ValueKind::StableId };
	const TagPolicy policy{ { raw::tagged }, 4 };
	const auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || registry.register_type(type) != RegistrationResult::Added || !registry.freeze()) {
		return false;
	}
	const documents::Draft draft(fixture_scene(), west_root);
	const WorldCheckpoint saved{ 7, owner::rows,
		{ { type, { { west_child, east_child }, { east_child, west_root, ComponentSwitch{ false } } } } },
		{}, TagSnapshot{ { raw::tagged, { east_root } } } };
	const CellMoveRequest first{ writer, 80, 9, 23, draft.revision(), draft.scene().entry.revision,
		{ instance, { Placement{ 2 } }, Object{ 1 } }, east_root, east, west };
	auto slot = CellMoveSave::create(registry, *clock, writer, first.parent, first.tail, draft, saved, policy);
	if (!slot || !attached(*slot, Stage::P) || slot->receipt(first, writer)) {
		return false;
	}
	const std::weak_ptr original{ slot->selected_image() };
	std::weak_ptr<Image::element_type> middle;
	std::optional<CellSaveProposal> retained;
	CellMoveRequest second;
	{
		const auto p = slot->selected_image();
		if (!p || slot->prepare_successor(p, first, true)) {
			return false;
		}
		const auto initial = slot->prepare(first, true);
		if (!initial || slot->publish(*initial, writer, true) != first_result || !attached(*slot, Stage::S)) {
			return false;
		}
		const auto s = slot->selected_image();
		middle = s;
		auto reader = CellMovePublication::recover(registry, *clock, writer, s, policy);
		const auto receipt = slot->receipt(first, writer);
		if (!reader || !s || s == p || receipt != first_result) {
			return false;
		}
		second = { writer, 81, receipt->generation, receipt->tail, reader->draft().revision(),
			reader->draft().scene().entry.revision, { instance, { Placement{ 1 } }, Object{ 1 } }, west_root, west, east };

		auto ancestor = CellMovePublication::recover(registry, *clock, writer, p, policy);
		auto branch = CellMovePublication::recover(registry, *clock, writer, p, policy);
		if (!ancestor || !branch || !recovered(*ancestor, Stage::P, first, second) ||
				!recovered(*reader, Stage::S, first, second)) {
			return false;
		}
		const auto fork = branch->prepare(first, true);
		if (!fork || branch->publish(*fork, writer, true) != first_result || branch->published() == s ||
				!recovered(*branch, Stage::S, first, second) ||
				!refusals(*slot, p, s, branch->published(), first, second)) {
			return false;
		}

		const auto ticket = slot->prepare_successor(s, second, true);
		if (!ticket || slot->prepare_successor(s, second, true) != ticket) {
			return false;
		}
		retained = CellSaveProposal::capture(*slot, *ticket, writer, second);
		const Observation live(*slot->world());
		// Both roots are in west. This alternate body is valid on its own, but cannot share operation 81's ticket.
		auto alternate = second;
		alternate.root = first.root;
		alternate.owner = first.owner;
		auto stale = writer;
		--stale.term;
		if (!retained || slot->receipt(first, writer) != first_result || slot->receipt(second, writer) ||
				slot->receipt(first, stale) || slot->cancel(*ticket, stale) ||
				slot->prepare_successor(s, alternate, true) || slot->prepare_successor(s, second, true) != ticket ||
				!owner::selected(*slot, s) || !attached(*slot, Stage::S) || !live.matches(*slot->world())) {
			return false;
		}
		if (!retained->still_staged(*slot, *ticket, writer) || retained->selected_by(*slot, writer) ||
				slot->publish(*ticket, writer, true) != second_result || !attached(*slot, Stage::T) ||
				slot->receipt(first, writer) != first_result || slot->receipt(second, writer) != second_result ||
				!slot->detach(writer) || !retained->selected_by(*slot, writer)) {
			return false;
		}
		const auto t = slot->selected_image();
		if (!t || t == s || slot->recover_latest(writer, p) || slot->recover_latest(writer, s) ||
				slot->recover_latest(writer, branch->published()) || !owner::detached(*slot, t) ||
				!slot->recover_latest(writer, t) || !retries(*slot, t, first, second) ||
				slot->world()->epoch() == live.epoch || slot->publish(*ticket, writer, true)) {
			return false;
		}
		for (const auto handle : live.handles) {
			if (slot->world()->alive(handle)) {
				return false;
			}
		}
		if (!recovered(*ancestor, Stage::P, first, second) || !recovered(*reader, Stage::S, first, second) ||
				ancestor->world().epoch() == reader->world().epoch()) {
			return false;
		}
	}
	// Only the held S-to-T proposal should still pin S.
	if (middle.expired() || !retained->selected_by(*slot, writer)) {
		return false;
	}
	retained.reset();
	auto latest = slot->selected_image();
	if (!middle.expired() || original.expired() || !retries(*slot, latest, first, second) ||
			!slot->detach(writer) || !owner::historical(slot->inspect_parent(writer, first)) ||
			!owner::detached(*slot, latest) || !slot->recover_latest(writer, latest) ||
			!retries(*slot, latest, first, second)) {
		return false;
	}
	auto final_reader = CellMovePublication::recover(registry, *clock, writer, latest, policy);
	if (!final_reader || final_reader->world().epoch() == slot->world()->epoch() ||
			!recovered(*final_reader, Stage::T, first, second) || clock->completed() != 7) {
		return false;
	}
	const std::weak_ptr last{ latest };
	final_reader.reset();
	latest.reset();
	slot.reset();
	return original.expired() && last.expired();
}

} // namespace egp::native_world_test::cell_move_successor_cases

inline bool run_cell_move_successor_cases() {
	return egp::native_world_test::cell_move_successor_cases::run();
}
