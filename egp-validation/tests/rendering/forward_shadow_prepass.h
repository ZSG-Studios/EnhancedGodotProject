#pragma once

#include "forward_shadow_coverage.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <span>

namespace egp::shadow {

// Missing observations must never look like a disabled renderer feature.
enum class PrepassFlag { unknown, off, on };
enum class OpaqueCompare { unknown, greater_or_equal, equal, other };

struct OpaquePipelineObservation {
	LabelScope scope{};
	Surface scene_color{};
	PrepassFlag effective_prepass{};
	OpaqueCompare compare{};
	bool private_label_variant{}, depth_test{}, depth_write{}, color_write{}, label_write{};
};

// Observed on one complete camera list. Use actual effective state after
// selection, including the bound pipelines, never requested project settings.
struct PrepassObservation {
	OpaqueExtent extent{};
	std::array<OpaquePipelineObservation, 2> pipelines{};
	std::uint32_t views{}, samples{}, internal_width{}, internal_height{};
	bool forward_clustered_camera{}, valid_depth_framebuffer{}, plain_depth_mode{};
	bool native_scale{}, scene_color_and_r32_uint_only{}, full_render_region{};
	PrepassFlag stencil{}, ssao{}, ssr{}, sscs{}, ssil{};
	// A single qualifying submission must satisfy all three light predicates.
	PrepassFlag contact_enabled{}, allowed_directional_pass_zero{};
	PrepassFlag gi{}, normal_roughness{}, pre_opaque_depth_consumer{}, vrs{};
	PrepassFlag motion{}, separate_specular{}, scheduled_prepass{}, executed_prepass{};
	bool scene_color_clear{}, label_clear_zero{}, depth_clear_zero{};
};

// Post-observation eligibility only. Never infer a store or a depth writer
// from pipeline intent. The caller retains responsibility for later copies.
[[nodiscard]] inline std::optional<OpaqueCoverage> check_shadow_prepass(
		const PrepassObservation &observed, LabelOwner receiver, LabelOwner caster,
		std::span<const OpaqueDraw> draws, std::span<const LabelRow> rows) {
	const auto &request = observed.extent.pass.request;
	if (observed.views != 1 || observed.samples != 1 || observed.internal_width != request.width ||
			observed.internal_height != request.height || !observed.forward_clustered_camera ||
			!observed.valid_depth_framebuffer || !observed.plain_depth_mode || !observed.native_scale ||
			!observed.scene_color_and_r32_uint_only || !observed.full_render_region ||
			!observed.scene_color_clear || !observed.label_clear_zero || !observed.depth_clear_zero) {
		return std::nullopt;
	}

	constexpr auto off = PrepassFlag::off;
	constexpr auto on = PrepassFlag::on;
	if ((observed.contact_enabled != off && observed.contact_enabled != on) ||
			(observed.allowed_directional_pass_zero != off && observed.allowed_directional_pass_zero != on) ||
			(observed.contact_enabled == on && observed.allowed_directional_pass_zero == on)) {
		return std::nullopt;
	}
	for (auto flag : std::array{ observed.stencil, observed.ssao, observed.ssr, observed.sscs, observed.ssil,
				 observed.gi, observed.normal_roughness, observed.pre_opaque_depth_consumer, observed.vrs,
				 observed.motion, observed.separate_specular, observed.scheduled_prepass, observed.executed_prepass }) {
		if (flag != off) {
			return std::nullopt;
		}
	}

	// Reuse the complete two-draw proof, including whole clear, opaque depth,
	// uninterrupted stores, distinct backings and the ordered owner/slot join.
	const auto coverage = check_opaque_coverage(observed.extent, receiver, caster, draws, rows);
	if (!coverage) {
		return std::nullopt;
	}
	for (std::size_t i = 0; i < observed.pipelines.size(); ++i) {
		const auto &pipeline = observed.pipelines[i];
		const auto &draw = coverage->draws[i];
		if (pipeline.scope != draw.scope || pipeline.scene_color != draw.scene_color ||
				!pipeline.private_label_variant || pipeline.effective_prepass != off ||
				pipeline.compare != OpaqueCompare::greater_or_equal || !pipeline.depth_test ||
				!pipeline.depth_write || !pipeline.color_write || !pipeline.label_write) {
			return std::nullopt;
		}
	}
	return coverage;
}

} // namespace egp::shadow
