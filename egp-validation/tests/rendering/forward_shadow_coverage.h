#pragma once

#include "forward_shadow_labels.h"

#include <array>
#include <cstdint>
#include <limits>
#include <optional>
#include <span>

namespace egp::shadow {

// Independently observed bounds of one complete camera opaque list.
// opaque_depth requires actual depth writes here, with no loaded prepass.
struct OpaqueExtent {
	Pass pass{};
	std::uint64_t draw_token{}, framebuffer{};
	Surface depth{}, label{}, scene_color{};
	Writer final_color{};
	Command first{};
	std::uint32_t draw_count{}, first_instance{}, instance_count{};
	bool sealed{}, whole_clear{}, opaque_depth{}, stored{}, uninterrupted{};
};

struct OpaqueDraw {
	LabelScope scope{};
	Surface scene_color{};
	LabelOwner owner{};
	std::uint32_t first_instance{}, instance_count{};
};

// Preserve both ordinals. This result cannot stand in for a FrameBacking,
// a transfer receipt or any of the required per-pixel observations.
struct OpaqueCoverage {
	OpaqueExtent extent{};
	std::array<OpaqueDraw, 2> draws{};
};

[[nodiscard]] inline std::optional<OpaqueCoverage> check_opaque_coverage(
		const OpaqueExtent &extent, LabelOwner receiver, LabelOwner caster,
		std::span<const OpaqueDraw> draws, std::span<const LabelRow> rows) {
	if (!extent.sealed || !extent.whole_clear || !extent.opaque_depth || !extent.stored || !extent.uninterrupted ||
			!extent.draw_token || !extent.framebuffer || extent.draw_count != 2 || extent.instance_count != 2 ||
			draws.size() != 2 || rows.size() != 2) {
		return std::nullopt;
	}
	if (!receiver.geometry || !receiver.object || !caster.geometry || !caster.object ||
			receiver.geometry == caster.geometry || receiver.object == caster.object ||
			!((draws[0].owner == receiver && draws[1].owner == caster) ||
					(draws[0].owner == caster && draws[1].owner == receiver))) {
		return std::nullopt;
	}

	// Validate the arm and view without representing two draws as a single writer.
	const Request &request = extent.pass.request;
	WriteRecord check;
	if (!check.arm(request) || !check.begin(extent.pass)) {
		return std::nullopt;
	}
	const Command &first = extent.first;
	const Writer &final = extent.final_color;
	const Command &last = final.command;
	// The second slot must still have a representable nonzero label (slot + 1).
	if (!first.epoch || first.index < 0 || first.ordinal < 0 ||
			first.ordinal == (std::numeric_limits<std::int32_t>::max)() ||
			extent.first_instance >= (std::numeric_limits<std::uint32_t>::max)() - 1 ||
			final.pass != extent.pass || final.framebuffer != request.final_framebuffer ||
			final.operation != Operation::final_tonemap || last.index < 0 || last.ordinal < 0 ||
			last.epoch < first.epoch || (last.epoch == first.epoch && last.index <= first.index)) {
		return std::nullopt;
	}

	// Compare views and canonical backings within their respective domains.
	const std::array surfaces{ extent.depth, extent.label, extent.scene_color, final.output };
	for (std::size_t i = 0; i < surfaces.size(); ++i) {
		const Surface &surface = surfaces[i];
		if (!surface.attachment || !surface.backing || surface.mip != 0 || surface.layer != 0 ||
				surface.aspect != (i == 0 ? Aspect::depth : Aspect::color)) {
			return std::nullopt;
		}
		for (std::size_t j = 0; j < i; ++j) {
			if (surface.attachment == surfaces[j].attachment || surface.backing == surfaces[j].backing) {
				return std::nullopt;
			}
		}
	}
	// Keep the existing LabelTable refusal in addition to the four-way check.
	if (extent.label.attachment == request.color_texture || extent.label.backing == request.color_texture) {
		return std::nullopt;
	}

	for (std::size_t i = 0; i < draws.size(); ++i) {
		const OpaqueDraw &draw = draws[i];
		const Writer &writer = draw.scope.depth;
		const Command expected{ first.epoch, first.index, first.ordinal + static_cast<std::int32_t>(i) };
		if (writer.pass != extent.pass || writer.command != expected || writer.framebuffer != extent.framebuffer ||
				writer.operation != Operation::depth_geometry || writer.output != extent.depth ||
				draw.scope.draw_token != extent.draw_token || draw.scope.attachment != extent.label ||
				draw.scene_color != extent.scene_color || draw.instance_count != 1 ||
				draw.first_instance != extent.first_instance + i) {
			return std::nullopt;
		}

		// Row order is independent of submission order. Each distinct slot
		// must join to its own observed owner and exact per-draw writer.
		const LabelRow &row = rows[0].instance_index == draw.first_instance ? rows[0] : rows[1];
		if (row.instance_index != draw.first_instance || row.owner != draw.owner || row.scope != draw.scope) {
			return std::nullopt;
		}
	}
	return OpaqueCoverage{ extent, { draws[0], draws[1] } };
}

} // namespace egp::shadow
