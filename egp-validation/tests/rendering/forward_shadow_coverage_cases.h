#pragma once

#include "forward_shadow_coverage.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <initializer_list>
#include <limits>
#include <span>
#include <utility>

namespace egp::shadow::coverage_cases {

// CPU identity controls only. No label payload, transfer or frame result.
inline constexpr LabelOwner receiver{ 21, 31 };
inline constexpr LabelOwner caster{ 22, 32 };

struct Inputs {
	Request request{ 1, 2, 3, 4, 5, 6, 7, 384, 288 };
	Pass pass{ request, 8, 0 };
	OpaqueExtent extent{
		pass, 9, 10,
		{ 11, 12, Aspect::depth, 0, 0 },
		{ 13, 14, Aspect::color, 0, 0 },
		{ 15, 16, Aspect::color, 0, 0 },
		{ pass, { 4, 8, 0 }, 7, { 17, 18, Aspect::color, 0, 0 }, Operation::final_tonemap },
		{ 4, 3, 11 }, 2, 5, 2, true, true, true, true, true
	};
	std::array<OpaqueDraw, 2> draws{};
	std::array<LabelRow, 2> rows{};

	explicit Inputs(bool caster_first = false) {
		for (std::size_t i = 0; i < draws.size(); ++i) {
			const LabelOwner owner = (i == 0) == caster_first ? caster : receiver;
			const auto slot = static_cast<std::uint32_t>(5 + i);
			const Command command{ 4, 3, static_cast<std::int32_t>(11 + i) };
			const Writer depth{ pass, command, 10, extent.depth, Operation::depth_geometry };
			draws[i] = { { depth, 9, extent.label }, extent.scene_color, owner, slot, 1 };
			rows[1 - i] = { draws[i].scope, owner, slot };
		}
	}

	auto check() const {
		return check_opaque_coverage(extent, receiver, caster, draws, rows);
	}
};

inline bool preserves_order(bool caster_first) {
	Inputs in(caster_first);
	const auto result = in.check();
	if (!result || result->extent.first != in.extent.first || result->extent.draw_count != 2 ||
			result->extent.first_instance != 5 || result->extent.instance_count != 2 ||
			result->extent.final_color != in.extent.final_color) return false;
	for (std::size_t i = 0; i < in.draws.size(); ++i) {
		const auto &actual = result->draws[i];
		const auto &submitted = in.draws[i];
		if (actual.scope != submitted.scope || actual.scene_color != submitted.scene_color ||
				actual.owner != submitted.owner || actual.first_instance != submitted.first_instance ||
				actual.instance_count != 1) return false;
	}
	// Only the lookup rows may be reordered. Neither draw's scalar scope
	// alone can certify the two distinct submissions.
	if (LabelTable::create(in.draws[0].scope, receiver, caster, in.rows) ||
			LabelTable::create(in.draws[1].scope, receiver, caster, in.rows)) return false;
	std::swap(in.rows[0], in.rows[1]);
	if (!in.check()) return false;
	std::swap(in.draws[0], in.draws[1]);
	return !in.check();
}

inline bool rejects_aliases() {
	// Six unordered pairs, independently for the two identity domains.
	for (auto field : { &Surface::attachment, &Surface::backing }) {
		for (std::size_t a = 0; a < 4; ++a) {
			for (std::size_t b = a + 1; b < 4; ++b) {
				Inputs in;
				auto &e = in.extent;
				const std::array<Surface *, 4> surfaces{ &e.depth, &e.label, &e.scene_color, &e.final_color.output };
				surfaces[b]->*field = surfaces[a]->*field;
				// Keep every duplicate observation coherent with the aliased extent.
				for (std::size_t i = 0; i < in.draws.size(); ++i) {
					auto &draw = in.draws[i];
					draw.scope.depth.output = e.depth;
					draw.scope.attachment = e.label;
					draw.scene_color = e.scene_color;
					in.rows[1 - i].scope = draw.scope;
				}
				if (in.check()) return false;
			}
		}
	}
	return true;
}

inline bool rejects_invalid_identities() {
	// Each expected-owner defect is repeated in both submitted records, so
	// equality with the supplied rows alone cannot make it valid.
	for (LabelOwner other : { LabelOwner{ receiver.geometry, caster.object },
				 LabelOwner{ caster.geometry, receiver.object }, LabelOwner{ 0, caster.object },
				 LabelOwner{ caster.geometry, 0 } }) {
		Inputs in;
		in.draws[1].owner = other;
		in.rows[0].owner = other;
		if (check_opaque_coverage(in.extent, receiver, other, in.draws, in.rows)) return false;
	}
	for (auto field : { &Surface::attachment, &Surface::backing }) {
		Inputs in;
		in.extent.label.*field = in.extent.pass.request.color_texture;
		for (auto &draw : in.draws) draw.scope.attachment = in.extent.label;
		for (auto &row : in.rows) row.scope.attachment = in.extent.label;
		if (in.check()) return false;
	}
	Inputs missing;
	missing.extent.draw_token = 0;
	for (auto &draw : missing.draws) draw.scope.draw_token = 0;
	for (auto &row : missing.rows) row.scope.draw_token = 0;
	return !missing.check();
}

inline bool rejects_extent_changes() {
	Inputs in;
	const auto &e = in.extent;
	const auto one_draw = std::span<const OpaqueDraw>(in.draws).first(1);
	const auto one_row = std::span<const LabelRow>(in.rows).first(1);
	const std::array extra_draws{ in.draws[0], in.draws[1], in.draws[0] };
	const std::array extra_rows{ in.rows[0], in.rows[1], in.rows[0] };
	if (check_opaque_coverage(e, receiver, caster, one_draw, in.rows) ||
			check_opaque_coverage(e, receiver, caster, in.draws, one_row) ||
			check_opaque_coverage(e, receiver, caster, extra_draws, in.rows) ||
			check_opaque_coverage(e, receiver, caster, in.draws, extra_rows)) return false;

	for (auto flag : { &OpaqueExtent::sealed, &OpaqueExtent::whole_clear, &OpaqueExtent::opaque_depth,
				 &OpaqueExtent::stored, &OpaqueExtent::uninterrupted }) {
		Inputs missing;
		missing.extent.*flag = false;
		if (missing.check()) return false;
	}
	const auto rejects = [](auto change) {
		Inputs candidate;
		change(candidate.extent);
		return !candidate.check();
	};
	return rejects([](auto &x) { x.draw_count = 3; }) &&
			rejects([](auto &x) { x.instance_count = 1; }) &&
			rejects([](auto &x) { ++x.first_instance; }) &&
			rejects([](auto &x) { ++x.first.ordinal; }) &&
			rejects([](auto &x) { ++x.final_color.pass.viewport_pass; }) &&
			rejects([](auto &x) { ++x.final_color.framebuffer; }) &&
			rejects([](auto &x) { x.final_color.operation = Operation::depth_geometry; }) &&
			rejects([](auto &x) { x.final_color.command = x.first; });
}

inline bool rejects_draw_changes() {
	// Keep the second label observation in agreement with the changed draw.
	const auto rejects = [](auto change) {
		Inputs in;
		auto &draw = in.draws[1];
		change(draw);
		in.rows[0] = { draw.scope, draw.owner, draw.first_instance };
		return !in.check();
	};
	return rejects([](auto &d) { --d.scope.depth.command.ordinal; }) &&
			rejects([](auto &d) { ++d.scope.depth.command.ordinal; }) &&
			rejects([](auto &d) { ++d.scope.depth.command.epoch; }) &&
			rejects([](auto &d) { ++d.scope.depth.command.index; }) &&
			rejects([](auto &d) { ++d.scope.depth.pass.viewport_pass; }) &&
			rejects([](auto &d) { ++d.scope.depth.pass.request.viewport; }) &&
			rejects([](auto &d) { ++d.scope.depth.framebuffer; }) &&
			rejects([](auto &d) { d.scope.depth.operation = Operation::final_tonemap; }) &&
			rejects([](auto &d) { ++d.scope.draw_token; }) &&
			rejects([](auto &d) { d.scope.depth.output.backing = 99; }) &&
			rejects([](auto &d) { d.scope.attachment.attachment = 99; }) &&
			rejects([](auto &d) { d.scene_color.backing = 99; }) &&
			rejects([](auto &d) { d.instance_count = 2; }) &&
			rejects([](auto &d) { --d.first_instance; }) &&
			rejects([](auto &d) { ++d.first_instance; }) &&
			rejects([](auto &d) { d.owner = receiver; }) &&
			rejects([](auto &d) { d.owner.object = receiver.object; });
}

inline bool rejects_row_changes() {
	const auto rejects = [](auto change) {
		Inputs in;
		change(in.rows[0], in.rows[1]);
		return !in.check();
	};
	return rejects([](auto &a, auto &b) { std::swap(a.owner, b.owner); }) &&
			rejects([](auto &a, auto &b) { std::swap(a.instance_index, b.instance_index); }) &&
			rejects([](auto &a, auto &b) { std::swap(a.scope, b.scope); }) &&
			rejects([](auto &a, auto &b) { a.instance_index = b.instance_index; }) &&
			rejects([](auto &a, auto &) { ++a.scope.draw_token; }) &&
			rejects([](auto &a, auto &) { ++a.owner.geometry; }) &&
			rejects([](auto &, auto &b) { ++b.owner.object; });
}

inline bool boundary_controls() {
	constexpr auto max_slot = (std::numeric_limits<std::uint32_t>::max)();
	constexpr auto max_ordinal = (std::numeric_limits<std::int32_t>::max)();
	const auto accepts = [](std::int32_t first, std::int32_t second,
								 std::uint32_t first_slot, std::uint32_t second_slot) {
		Inputs in;
		in.extent.first.ordinal = first;
		in.extent.first_instance = first_slot;
		in.draws[0].scope.depth.command.ordinal = first;
		in.draws[1].scope.depth.command.ordinal = second;
		in.draws[0].first_instance = first_slot;
		in.draws[1].first_instance = second_slot;
		for (std::size_t i = 0; i < in.draws.size(); ++i) {
			const auto &draw = in.draws[i];
			in.rows[1 - i] = { draw.scope, draw.owner, draw.first_instance };
		}
		return in.check().has_value();
	};
	// Pass explicit endpoints so the fixture never evaluates signed overflow.
	return accepts(0, 1, 0, 1) && accepts(max_ordinal - 1, max_ordinal, max_slot - 2, max_slot - 1) &&
			!accepts(max_ordinal, (std::numeric_limits<std::int32_t>::min)(), 5, 6) &&
			!accepts(-1, 0, 5, 6) && !accepts(11, 12, max_slot - 1, max_slot) &&
			!accepts(11, 12, max_slot, 0);
}

} // namespace egp::shadow::coverage_cases

inline bool run_forward_shadow_coverage_cases() {
	using namespace egp::shadow::coverage_cases;
	return preserves_order(false) && preserves_order(true) && rejects_aliases() &&
			rejects_invalid_identities() && rejects_extent_changes() && rejects_draw_changes() && rejects_row_changes() && boundary_controls();
}
