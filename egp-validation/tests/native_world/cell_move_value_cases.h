#pragma once

#include "cell_move_successor_cases.h"
#include "core/egp_world/cell_move_value.h"

#include <cstdint>
#include <memory>
#include <optional>
#include <vector>

namespace egp::native_world_test::cell_move_value_cases {

using namespace cell_cases;
namespace moves = cell_move_successor_cases;
namespace raw = cell_move_cases;
using moves::Stage;
using moves::writer;
using Value = CellMoveValue;
using Weak = std::weak_ptr<CellMoveSave::Image::element_type>;

inline TypeDescriptor link_type() {
	return { raw::link, "cell.link", 1, ValueKind::StableId };
}

inline WorldCheckpoint payload() {
	return { 7, cell_move_owner_cases::rows,
		{ { link_type(), { { west_child, east_child }, { east_child, west_root, ComponentSwitch{ false } } } } },
		{}, TagSnapshot{ { raw::tagged, { east_root } } } };
}

inline CellMoveRequest first_move(const documents::Draft &draft) {
	return { writer, 80, 9, 23, draft.revision(), draft.scene().entry.revision,
		{ instance, { Placement{ 2 } }, Object{ 1 } }, east_root, east, west };
}

inline CellMoveRequest second_move(const documents::Draft &draft) {
	return { writer, 81, 10, 24, draft.revision(), draft.scene().entry.revision,
		{ instance, { Placement{ 1 } }, Object{ 1 } }, west_root, west, east };
}

inline std::unique_ptr<CellMoveSave> open_slot(TypeRegistry &registry, const FixedStep &clock, const documents::Draft &draft) {
	if (registry.register_type(link_type()) != RegistrationResult::Added || !registry.freeze()) {
		return {};
	}
	return CellMoveSave::create(registry, clock, writer, 9, 23, draft, payload(), TagPolicy{ { raw::tagged }, 4 });
}

// No holder here can keep a source generation alive.
struct Trace {
	Value p, staged_s, s, cancelled, refused, staged_t, repeated, t;
	CellMoveSelection kp, ks, kt;
	Weak original, middle, latest;
};

inline std::optional<Trace> capture() {
	TypeRegistry registry;
	const auto clock = FixedStep::from_completed(10, 2, 7);
	const documents::Draft draft(fixture_scene(), west_root);
	if (!clock) {
		return {};
	}
	auto slot = open_slot(registry, *clock, draft);
	if (!slot || !moves::attached(*slot, Stage::P)) {
		return {};
	}
	const Weak original = slot->selected_image();
	const auto p = Value::selected(*slot, writer);
	const auto kp = Value::selection(*slot, writer);
	const auto first = first_move(draft);
	auto wrong = writer;
	++wrong.term;
	if (!p || !kp || !p->matches(*kp) || Value::selection(*slot, wrong) || Value::selected(*slot, wrong) ||
			slot->prepare(first, false)) {
		return {};
	}
	const auto start = slot->prepare(first, true);
	if (!start) {
		return {};
	}
	const auto staged_s = Value::staged(*slot, *start, writer, first);
	if (!staged_s || staged_s->matches(*kp) || Value::selection(*slot, writer) != kp ||
			slot->publish(*start, writer, true) != moves::first_result || !moves::attached(*slot, Stage::S)) {
		return {};
	}
	const auto image = slot->selected_image();
	const auto s = Value::selected(*slot, writer);
	const auto ks = Value::selection(*slot, writer);
	if (!s || !ks || !staged_s->matches(*ks) || !s->matches(*ks) || Value::staged(*slot, *start, writer, first)) {
		return {};
	}
	const auto second = second_move(s->draft());
	const Observation before(*slot->world());
	const auto unchanged = [&] {
		const auto current = Value::selected(*slot, writer);
		return current && current->matches(*ks) && Value::selection(*slot, writer) == ks &&
				before.matches(*slot->world()) && moves::attached(*slot, Stage::S) &&
				slot->receipt(first, writer) == moves::first_result && !slot->receipt(second, writer);
	};
	if (slot->prepare_successor(image, second, false) || !unchanged()) {
		return {};
	}
	const auto a = slot->prepare_successor(image, second, true);
	if (!a) {
		return {};
	}
	const auto cancelled = Value::staged(*slot, *a, writer, second);
	if (!cancelled || cancelled->matches(*ks) || !unchanged() || !slot->cancel(*a, writer) ||
			Value::staged(*slot, *a, writer, second) || !unchanged()) {
		return {};
	}
	const auto b = slot->prepare_successor(image, second, true);
	if (!b || *b == *a) {
		return {};
	}
	const auto refused = Value::staged(*slot, *b, writer, second);
	if (!refused || refused->matches(*ks) || slot->publish(*b, writer, false) ||
			Value::staged(*slot, *b, writer, second) || slot->publish(*b, writer, true) || !unchanged()) {
		return {};
	}
	const auto c = slot->prepare_successor(image, second, true);
	if (!c || *c == *a || *c == *b || slot->prepare_successor(image, second, true) != c) {
		return {};
	}
	auto changed = second;
	++changed.operation;
	const auto staged_t = Value::staged(*slot, *c, writer, second);
	if (!staged_t || staged_t->matches(*ks) || Value::staged(*slot, *c, wrong, second) ||
			Value::staged(*slot, *c, writer, changed) || Value::staged(*slot, *a, writer, second) ||
			slot->cancel(*a, writer) || slot->publish(*b, writer, true) || !unchanged()) {
		return {};
	}
	const auto repeated = Value::staged(*slot, *c, writer, second);
	if (!repeated || slot->publish(*c, writer, true) != moves::second_result ||
			slot->publish(*c, writer, true) || Value::staged(*slot, *c, writer, second) ||
			!moves::attached(*slot, Stage::T) || slot->receipt(first, writer) != moves::first_result ||
			slot->receipt(second, writer) != moves::second_result) {
		return {};
	}
	const auto kt = Value::selection(*slot, writer);
	const Weak latest = slot->selected_image();
	if (!kt || !slot->detach(writer) || Value::selection(*slot, writer) != kt ||
			Value::staged(*slot, *c, writer, second)) {
		return {};
	}
	const auto t = Value::selected(*slot, writer);
	if (!t || !t->matches(*kt)) {
		return {};
	}
	return Trace{ *p, *staged_s, *s, *cancelled, *refused, *staged_t, *repeated, *t,
		*kp, *ks, *kt, original, Weak{ image }, latest };
}

inline bool retained(const Trace &trace, const Trace &sibling) {
	if (!trace.original.expired() || !trace.middle.expired() || !trace.latest.expired()) {
		return false;
	}
	const documents::Draft base(fixture_scene(), west_root);
	const auto first = first_move(base);
	const CellMoveRequest second{ writer, 81, 10, 24, first.draft_revision + 1, first.entry_revision + 1,
		{ instance, { Placement{ 1 } }, Object{ 1 } }, west_root, west, east };
	const std::vector<TypeDescriptor> types{
		{ parent_type_id, "egp.parent", 1, ValueKind::StableId },
		{ local_position_type_id, "egp.local_position", 1, ValueKind::Vec3 },
		link_type(),
	};
	const auto verify = [&](const Value &value, Stage stage, bool winner) {
		const auto &draft = value.draft();
		std::vector<CellMoveOutcome> outcomes;
		if (stage != Stage::P) {
			outcomes.push_back({ first, moves::first_result });
		}
		if (stage == Stage::T) {
			outcomes.push_back({ second, moves::second_result });
		}
		const auto count = outcomes.size();
		if (value.identity() != writer || value.generation() != 9 + count || value.tail() != 23 + count ||
				value.outcomes() != outcomes || value.checkpoint() != payload() || value.types() != types ||
				value.active_cells() != std::vector<Cell>{ west, east } || !value.tag_policy() ||
				value.tag_policy()->capacity != 4 || value.tag_policy()->declarations != std::vector<TagId>{ raw::tagged } ||
				draft.revision() != first.draft_revision + count || draft.scene().entry.revision != first.entry_revision + count ||
				draft.high_water() != base.high_water() || draft.id(first.root) != east_root || draft.id(second.root) != west_root ||
				draft.id({ instance, { Placement{ 1 } }, Object{ 2 } }) != west_child ||
				draft.id({ instance, { Placement{ 2 } }, Object{ 2 } }) != east_child ||
				value.matches(trace.kp) != (stage == Stage::P) || value.matches(trace.ks) != (stage == Stage::S) ||
				value.matches(trace.kt) != winner || value.matches(sibling.kp) || value.matches(sibling.ks) || value.matches(sibling.kt)) {
			return false;
		}
		for (const auto &row : cell_move_owner_cases::rows) {
			const auto root = row.parent ? row.parent : row.id;
			const auto cell = root == east_root ? (stage == Stage::P ? east : west) : (stage == Stage::T ? east : west);
			const auto member = draft.member(row.id);
			if (!member || member->owner != instance || member->placed_root != root || member->cell != cell ||
					member->order != (row.id == east_root ? 1u : 0u)) {
				return false;
			}
		}
		return true;
	};
	return verify(trace.p, Stage::P, false) && verify(trace.staged_s, Stage::S, false) &&
			verify(trace.s, Stage::S, false) && verify(trace.cancelled, Stage::T, false) &&
			verify(trace.refused, Stage::T, false) && verify(trace.staged_t, Stage::T, true) &&
			verify(trace.repeated, Stage::T, true) && verify(trace.t, Stage::T, true);
}

inline bool clock_refusals() {
	TypeRegistry registry;
	const auto clock = FixedStep::from_completed(10, 2, 7);
	const documents::Draft draft(fixture_scene(), west_root);
	if (!clock) {
		return false;
	}
	auto slot = open_slot(registry, *clock, draft);
	if (!slot || !moves::attached(*slot, Stage::P)) {
		return false;
	}
	const auto request = first_move(draft);
	const auto ticket = slot->prepare(request, true);
	const auto key = Value::selection(*slot, writer);
	if (!ticket || !key) {
		return false;
	}
	const auto pending = CellSaveProposal::capture(*slot, *ticket, writer, request);
	const Observation before(*slot->world());
	const auto probe = [&](bool clean, bool paused, std::uint64_t debt, std::uint64_t fraction) {
		const auto selected = Value::selected(*slot, writer);
		const auto staged = Value::staged(*slot, *ticket, writer, request);
		return selected.has_value() == clean && staged.has_value() == clean &&
				(!clean || (selected->matches(*key) && !staged->matches(*key))) &&
				Value::selection(*slot, writer) == key && pending && pending->still_staged(*slot, *ticket, writer) &&
				!slot->receipt(request, writer) && before.matches(*slot->world()) && moves::attached(*slot, Stage::P) &&
				clock->paused() == paused && clock->duration() == 10 && clock->completed() == 7 && clock->begun() == 7 &&
				clock->scheduled() == 7 + debt && clock->outstanding() == debt && clock->remainder() == fraction;
	};
	if (!probe(true, false, 0, 0)) {
		return false;
	}
	clock->pause();
	if (!probe(false, true, 0, 0)) {
		return false;
	}
	clock->resume();
	return probe(true, false, 0, 0) && clock->advance(1) && probe(false, false, 0, 1) &&
			clock->advance(9) && probe(false, false, 1, 0) && slot->cancel(*ticket, writer);
}

inline bool run() {
	const auto first = capture();
	const auto sibling = capture();
	const bool clocks = clock_refusals();
	return first && sibling && retained(*first, *sibling) && retained(*sibling, *first) && clocks;
}

} // namespace egp::native_world_test::cell_move_value_cases

inline bool run_cell_move_value_cases() {
	return egp::native_world_test::cell_move_value_cases::run();
}
