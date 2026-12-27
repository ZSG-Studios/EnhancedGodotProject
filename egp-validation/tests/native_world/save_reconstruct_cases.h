#pragma once

#include "cell_move_successor_cases.h"
#include "core/egp_world/cell_move_value.h"

#include <algorithm>
#include <memory>
#include <optional>
#include <vector>

namespace egp::native_world_test::save_reconstruct_cases {

using namespace cell_cases;
namespace prior = cell_move_successor_cases;
namespace owner = cell_move_owner_cases;
namespace raw = cell_move_cases;
using prior::Stage;
using owner::writer;

struct Cut {
	CellMoveValue value;
	CellMoveSelection selected;
	std::vector<Handle> old_handles;
	std::weak_ptr<owner::Image::element_type> image;
};

inline std::vector<CellMoveOutcome> expected(const Draft &base, Stage stage) {
	const auto revision = base.revision();
	const auto entry = base.scene().entry.revision;
	std::vector<CellMoveOutcome> moves{
		{ { writer, 80, 9, 23, revision, entry, { instance, { Placement{ 2 } }, Object{ 1 } },
			east_root, east, west }, prior::first_result }
	};
	if (stage == Stage::T) {
		moves.push_back({ { writer, 81, 10, 24, revision + 1, entry + 1,
			{ instance, { Placement{ 1 } }, Object{ 1 } }, west_root, west, east }, prior::second_result });
	}
	return moves;
}

inline bool apply(CellMoveSave &slot, const CellMoveOutcome &move, bool successor) {
	const auto ticket = successor ? slot.prepare_successor(slot.selected_image(), move.request, true) :
									slot.prepare(move.request, true);
	return ticket && slot.publish(*ticket, writer, true) == move.receipt;
}

// No live owner or strong image reference leaves this function.
inline std::optional<Cut> capture_from(Stage stage, const Scene &scene, FixedStep::Count duration = 10) {
	TypeRegistry registry;
	const TypeDescriptor type{ raw::link, "cell.link", 1, ValueKind::StableId };
	const auto clock = FixedStep::from_completed(duration, 2, 7);
	if (!clock || registry.register_type(type) != RegistrationResult::Added || !registry.freeze()) {
		return {};
	}
	const Draft base(scene, west_root);
	const WorldCheckpoint saved{ 7, owner::rows,
		{ { type, { { west_child, east_child }, { east_child, west_root, ComponentSwitch{ false } } } } },
		{}, TagSnapshot{ { raw::tagged, { east_root } } } };
	auto slot = CellMoveSave::create(registry, *clock, writer, 9, 23, base, saved, TagPolicy{ { raw::tagged }, 4 });
	if (!slot) {
		return {};
	}
	for (const auto &move : expected(base, stage)) {
		const auto ticket = move.request.operation == 81 ?
				slot->prepare_successor(slot->selected_image(), move.request, true) :
				slot->prepare(move.request, true);
		if (!ticket) {
			return {};
		}
		const auto staged = CellMoveValue::staged(*slot, *ticket, writer, move.request);
		if (!staged || staged->duration() != duration || slot->publish(*ticket, writer, true) != move.receipt) {
			return {};
		}
	}
	const auto value = CellMoveValue::selected(*slot, writer);
	const auto selected = CellMoveValue::selection(*slot, writer);
	if (!value || value->duration() != duration || !selected || !prior::attached(*slot, stage)) {
		return {};
	}
	return Cut{ *value, *selected, Observation(*slot->world()).handles, slot->selected_image() };
}

inline std::optional<Cut> capture(Stage stage) {
	return capture_from(stage, fixture_scene());
}

// This fixture has a role-free entry and two placements. Only the entry
// revision and its placement cells can change during the ordered moves.
inline bool same_authored_dependencies(const Draft &candidate, const Draft &selected, bool replayed) {
	const auto &a = candidate.scene();
	const auto &b = selected.scene();
	if (a.instance != b.instance || a.entry.doc != b.entry.doc || a.roles || b.roles ||
			a.definitions.size() != b.definitions.size() || candidate.high_water() != selected.high_water() ||
			(replayed && (candidate.revision() != selected.revision() || a.entry.revision != b.entry.revision))) {
		return false;
	}
	for (const auto &definition : b.definitions) {
		const auto found = std::ranges::find_if(a.definitions, [&](const Definition &item) {
			return item.pin.doc == definition.pin.doc;
		});
		const bool entry = definition.pin.doc == b.entry.doc;
		if (found == a.definitions.end() || ((!entry || replayed) && found->pin.revision != definition.pin.revision) ||
				found->nodes.size() != definition.nodes.size() || found->placements.size() != definition.placements.size()) {
			return false;
		}
		for (std::size_t i = 0; i < definition.nodes.size(); ++i) {
			const auto &left = found->nodes[i];
			const auto &right = definition.nodes[i];
			if (left.id != right.id || left.parent != right.parent || left.local != right.local || left.label != right.label) {
				return false;
			}
		}
		for (std::size_t i = 0; i < definition.placements.size(); ++i) {
			const auto &left = found->placements[i];
			const auto &right = definition.placements[i];
			if (left.id != right.id || left.parent != right.parent || left.source.doc != right.source.doc ||
					left.source.revision != right.source.revision || ((!entry || replayed) && left.cell != right.cell)) {
				return false;
			}
		}
	}
	return true;
}

inline bool keys(const Draft &draft, Stage stage) {
	for (const auto &row : owner::rows) {
		const auto root = row.parent ? row.parent : row.id;
		const auto placement = root == west_root ? Placement{ 1 } : Placement{ 2 };
		const auto cell = root == west_root && stage == Stage::T ? east : west;
		const Key key{ instance, { placement }, row.parent ? Object{ 2 } : Object{ 1 } };
		const auto member = draft.member(row.id);
		if (draft.id(key) != row.id || !member || member->owner != instance ||
				member->placed_root != root || member->cell != cell || member->order != (row.id == east_root ? 1u : 0u)) {
			return false;
		}
	}
	return true;
}

inline bool at_cut(const FixedStep &clock, FixedStep::Count duration, FixedStep::Count tick) {
	return clock.valid() && !clock.paused() && clock.duration() == duration &&
			clock.scheduled() == tick && clock.begun() == tick && clock.completed() == tick &&
			!clock.outstanding() && !clock.remainder();
}

inline bool reconstruct_with(const Cut &cut, const CellMoveSelection &selection, const Draft *base,
		Stage stage, FixedStep::Count required, const FixedStep &clock) {
	const auto &value = cut.value;
	if (!required || value.duration() != required || !at_cut(clock, required, value.checkpoint().tick) ||
			!cut.image.expired() || !base || (stage != Stage::S && stage != Stage::T) ||
			!value.matches(selection) || value.identity() != writer ||
			!same_authored_dependencies(*base, value.draft(), false)) {
		return false;
	}
	const auto moves = expected(*base, stage);
	const auto &saved = value.checkpoint();
	const auto policy = value.tag_policy();
	if (value.outcomes() != moves || value.generation() != moves.back().receipt.generation ||
			value.tail() != moves.back().receipt.tail || saved.tick != 7 || saved.records != owner::rows ||
			value.active_cells() != std::vector<Cell>{ west, east } || !keys(value.draft(), stage) ||
			value.draft().revision() != base->revision() + moves.size() ||
			value.draft().scene().entry.revision != base->scene().entry.revision + moves.size() ||
			!policy || policy->capacity != 4 || policy->declarations != std::vector<TagId>{ raw::tagged }) {
		return false;
	}

	TypeRegistry registry;
	const auto &types = value.types();
	if (types.size() != 3 || types.back() != TypeDescriptor{ raw::link, "cell.link", 1, ValueKind::StableId } ||
			registry.register_type(types.back()) != RegistrationResult::Added || !registry.freeze() ||
			!std::ranges::equal(registry.view(), types)) {
		return false;
	}
	// Seed P, never the already moved Draft. S still needs its empty active east cell.
	auto slot = CellMoveSave::create(registry, clock, writer, 9, 23, *base, saved, policy);
	if (!slot || !prior::attached(*slot, Stage::P)) {
		return false;
	}
	for (std::size_t i = 0; i < value.outcomes().size(); ++i) {
		if (!apply(*slot, value.outcomes()[i], i != 0) || !prior::attached(*slot, i ? Stage::T : Stage::S)) {
			return false;
		}
	}

	const auto rebuilt = CellMoveValue::selected(*slot, writer);
	if (!rebuilt || rebuilt->duration() != required || !same_authored_dependencies(rebuilt->draft(), value.draft(), true) ||
			rebuilt->matches(selection) || rebuilt->outcomes() != moves ||
			rebuilt->active_cells() != value.active_cells() || rebuilt->checkpoint() != saved) {
		return false;
	}
	const auto current = CellMoveValue::selection(*slot, writer);
	if (!current || !rebuilt->matches(*current) || value.matches(*current)) {
		return false;
	}
	// Same cut and authored pins, independently published by another slot.
	const auto peer = capture_from(stage, base->scene(), required);
	if (!peer || !peer->image.expired() || peer->value.duration() != required ||
			peer->value.outcomes() != moves ||
			peer->value.checkpoint() != saved || peer->value.active_cells() != value.active_cells() ||
			!same_authored_dependencies(peer->value.draft(), rebuilt->draft(), true) ||
			!peer->value.matches(peer->selected) || peer->value.matches(selection) ||
			value.matches(peer->selected) || rebuilt->matches(peer->selected) || peer->value.matches(*current)) {
		return false;
	}
	auto reader = CellMovePublication::recover(registry, clock, writer, slot->selected_image(), policy);
	const auto both = expected(*base, Stage::T);
	if (!reader || !keys(reader->draft(), stage) ||
			!prior::recovered(*reader, stage, both[0].request, both[1].request) ||
			cut.old_handles.size() != owner::rows.size()) {
		return false;
	}
	for (std::size_t i = 0; i < owner::rows.size(); ++i) {
		const auto id = owner::rows[i].id;
		if (!cut.old_handles[i].epoch || cut.old_handles[i].epoch == reader->world().epoch() ||
				slot->world()->alive(cut.old_handles[i]) || reader->world().alive(cut.old_handles[i]) ||
				reader->world().alive(slot->world()->find(id)) || slot->world()->alive(reader->world().find(id))) {
			return false;
		}
	}
	for (const auto &move : moves) {
		auto changed = move.request;
		changed.owner = west_child;
		if (slot->receipt(move.request, writer) != move.receipt || slot->receipt(changed, writer) ||
				slot->prepare(move.request, true) || slot->prepare_successor(slot->selected_image(), move.request, true)) {
			return false;
		}
	}
	return at_cut(clock, required, saved.tick);
}

inline bool reconstruct(const Cut &cut, const CellMoveSelection &selection, const Draft *base, Stage stage) {
	const auto clock = FixedStep::from_completed(10, 2, cut.value.checkpoint().tick);
	return clock && reconstruct_with(cut, selection, base, stage, 10, *clock);
}

// Both catalogs must work with their own donors. Cross only the base,
// keeping each donor paired with its own genuine selection.
inline bool pinned_base_case(Stage stage) {
	auto alternate = fixture_scene();
	auto &placements = alternate.definitions.at(0).placements;
	auto &prefab = alternate.definitions.at(1).pin;
	if (placements.size() != 2) {
		return false;
	}
	++prefab.revision;
	for (auto &placement : placements) {
		placement.source = prefab;
	}
	const Draft base(fixture_scene(), west_root);
	const Draft other(alternate, west_root);
	const auto rows = base.activation_snapshot();
	if (!rows || other.activation_snapshot() != rows || other.revision() != base.revision() ||
			other.scene().entry.revision != base.scene().entry.revision || other.high_water() != base.high_water()) {
		return false;
	}
	for (const auto &place : placements) {
		for (const auto object : { Object{ 1 }, Object{ 2 } }) {
			const Key key{ instance, { place.id }, object };
			if (!base.id(key) || base.id(key) != other.id(key)) {
				return false;
			}
		}
	}
	const auto original = capture(stage);
	const auto revised = capture_from(stage, alternate);
	if (!original || !revised || original->value.outcomes() != revised->value.outcomes() ||
			original->value.checkpoint() != revised->value.checkpoint() ||
			original->value.active_cells() != revised->value.active_cells()) {
		return false;
	}
	const bool original_ok = reconstruct(*original, original->selected, &base, stage);
	const bool revised_ok = reconstruct(*revised, revised->selected, &other, stage);
	const bool wrong_revision = reconstruct(*original, original->selected, &other, stage);
	const bool old_revision = reconstruct(*revised, revised->selected, &base, stage);
	return original_ok && revised_ok && !wrong_revision && !old_revision;
}

inline bool run() {
	const auto s = capture(Stage::S);
	const auto t = capture(Stage::T);
	const auto sibling = capture(Stage::T);
	const Draft base(fixture_scene(), west_root);
	return s && t && sibling && sibling->image.expired() && t->value.outcomes() == sibling->value.outcomes() &&
			!reconstruct(*t, sibling->selected, &base, Stage::T) && !reconstruct(*s, s->selected, nullptr, Stage::S) &&
			!reconstruct(*s, t->selected, &base, Stage::S) && reconstruct(*s, s->selected, &base, Stage::S) &&
			reconstruct(*t, t->selected, &base, Stage::T);
}

} // namespace egp::native_world_test::save_reconstruct_cases

inline bool run_save_reconstruct_cases() {
	namespace replay = egp::native_world_test::save_reconstruct_cases;
	const bool original = replay::run();
	const bool s = replay::pinned_base_case(replay::Stage::S);
	const bool t = replay::pinned_base_case(replay::Stage::T);
	return original && s && t;
}
