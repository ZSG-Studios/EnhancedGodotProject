#pragma once

#include "forward_shadow_labels.h"

#include <array>
#include <cstdint>
#include <iostream>
#include <limits>

namespace egp::shadow::label_cases {

inline constexpr LabelOwner receiver{ 21, 31 };
inline constexpr LabelOwner caster{ 22, 32 };
inline constexpr std::uint32_t receiver_index = 5;
inline constexpr std::uint32_t caster_index = 17;
inline constexpr std::uint32_t receiver_token = 6;
inline constexpr std::uint32_t caster_token = 18;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "shadow labels: " << description << '\n';
	}
	return condition;
}

// Identity tokens only. The fixture creates no label or color image.
struct Draw {
	Request request{ 1, 2, 3, 4, 5, 6, 7, 384, 288 };
	Pass pass{ request, 8, 0 };
	Writer depth{ pass, { 9, 0, 1 }, 10, { 11, 12, Aspect::depth, 0, 0 }, Operation::depth_geometry };
	LabelScope scope{ depth, 13, { 14, 15, Aspect::color, 0, 0 } };
	// Put the caster first to verify mapping by owner, rather than row order.
	std::array<LabelRow, 2> rows{ {
		{ scope, caster, caster_index },
		{ scope, receiver, receiver_index },
	} };
};

inline bool scope_and_tokens(const Draw &draw) {
	const auto table = LabelTable::create(draw.scope, receiver, caster, draw.rows);
	if (!check(table && table->lookup(draw.scope, 0) == LabelRole::background &&
						table->lookup(draw.scope, receiver_token) == LabelRole::receiver &&
						table->lookup(draw.scope, caster_token) == LabelRole::caster &&
						!table->lookup(draw.scope, receiver_index) &&
						!table->lookup(draw.scope, caster_index),
				"reverse-order rows must resolve by owner with exactly one added to each index")) {
		return false;
	}

	LabelScope stale = draw.scope;
	--stale.depth.pass.viewport_pass;
	auto stale_rows = draw.rows;
	stale_rows[0].scope = stale;
	LabelScope other_view = draw.scope;
	other_view.depth.pass.view = 1;
	other_view.depth.output.layer = 1;
	other_view.attachment.layer = 1;
	auto other_view_rows = draw.rows;
	for (LabelRow &row : other_view_rows) {
		row.scope = other_view;
	}
	LabelScope foreign_viewport = draw.scope;
	++foreign_viewport.depth.pass.request.viewport;
	auto foreign_rows = draw.rows;
	foreign_rows[0].scope = foreign_viewport;
	LabelScope other_draw = draw.scope;
	++other_draw.draw_token;
	LabelScope other_attachment = draw.scope;
	++other_attachment.attachment.backing;
	return check(!LabelTable::create(draw.scope, receiver, caster, stale_rows) &&
						!table->lookup(stale, receiver_token),
				   "a stale pass cannot supply either a row or a token") &&
			check(!LabelTable::create(other_view, receiver, caster, other_view_rows) &&
						  !table->lookup(other_view, caster_token),
					"an internally matched alternate view is outside the view-zero contract") &&
			check(!LabelTable::create(draw.scope, receiver, caster, foreign_rows) &&
						  !table->lookup(foreign_viewport, receiver_token),
					"a foreign viewport cannot supply either a row or a token") &&
			check(!table->lookup(other_draw, receiver_token) &&
						  !table->lookup(other_attachment, receiver_token) &&
						  table->lookup(draw.scope, receiver_token) == LabelRole::receiver,
					"an altered draw or backing rejects the token and leaves the original mapping valid");
}

inline bool unambiguous_owners(const Draw &draw) {
	auto rows = draw.rows;
	rows[0].owner = { caster.geometry, 33 };
	if (!check(!LabelTable::create(draw.scope, receiver, caster, rows),
				"the registered caster geometry cannot stand in for a different object")) {
		return false;
	}
	rows[0].owner = { caster.geometry, receiver.object };
	if (!check(!LabelTable::create(draw.scope, receiver, caster, rows),
				"a geometry and object from different owners cannot form a row")) {
		return false;
	}
	rows[0].owner = receiver;
	if (!check(!LabelTable::create(draw.scope, receiver, caster, rows),
				"two receiver rows cannot stand in for distinct receiver and caster rows")) {
		return false;
	}
	rows = draw.rows;
	rows[0].instance_index = receiver_index;
	if (!check(!LabelTable::create(draw.scope, receiver, caster, rows),
				"distinct owners cannot share an instance token")) {
		return false;
	}
	rows[0].instance_index = (std::numeric_limits<std::uint32_t>::max)();
	if (!check(!LabelTable::create(draw.scope, receiver, caster, rows),
				"the reserved index cannot overflow into the background token")) {
		return false;
	}
	rows = draw.rows;
	const LabelOwner shared_geometry{ receiver.geometry, caster.object };
	rows[0].owner = shared_geometry;
	if (!check(!LabelTable::create(draw.scope, receiver, shared_geometry, rows),
				"even matching rows must not share the same expected geometry")) {
		return false;
	}
	const LabelOwner shared_object{ caster.geometry, receiver.object };
	rows[0].owner = shared_object;
	return check(!LabelTable::create(draw.scope, receiver, shared_object, rows),
			"even matching rows must not share the same expected object");
}

inline bool incomplete_readback(const Draw &draw) {
	const auto table = LabelTable::create(draw.scope, receiver, caster, draw.rows);
	// This standalone metadata control supplies no probe samples.
	LabelReadback readback{ draw.scope, 16, false, { 0, 0, caster_token }, {}, {} };
	if (!check(table && !table->accept(readback), "an incomplete label download must fail")) {
		return false;
	}
	readback.complete = true;
	return check(!table->accept(readback), "the completion flag cannot substitute for either probe");
}

} // namespace egp::shadow::label_cases

inline bool run_forward_shadow_labels_cases() {
	using namespace egp::shadow::label_cases;
	const Draw draw;
	const bool tokens = scope_and_tokens(draw);
	const bool owners = unambiguous_owners(draw);
	const bool incomplete = incomplete_readback(draw);
	return tokens && owners && incomplete;
}
