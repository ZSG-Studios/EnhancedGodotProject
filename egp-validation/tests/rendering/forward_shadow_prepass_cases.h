#pragma once

#include "forward_shadow_coverage_cases.h"
#include "forward_shadow_prepass.h"

#include <cstddef>
#include <initializer_list>

namespace egp::shadow::prepass_cases {

inline constexpr auto off = PrepassFlag::off;
inline constexpr auto on = PrepassFlag::on;
inline constexpr auto unknown = PrepassFlag::unknown;

// Known-good, inert observations for the two authored owner slots.
struct Inputs {
	coverage_cases::Inputs coverage{};
	PrepassObservation observed{
		.extent = coverage.extent,
		.views = 1, .samples = 1, .internal_width = 384, .internal_height = 288,
		.forward_clustered_camera = true, .valid_depth_framebuffer = true, .plain_depth_mode = true,
		.native_scale = true, .scene_color_and_r32_uint_only = true, .full_render_region = true,
		.stencil = off, .ssao = off, .ssr = off, .sscs = off, .ssil = off,
		.contact_enabled = off, .allowed_directional_pass_zero = off,
		.gi = off, .normal_roughness = off, .pre_opaque_depth_consumer = off, .vrs = off,
		.motion = off, .separate_specular = off, .scheduled_prepass = off, .executed_prepass = off,
		.scene_color_clear = true, .label_clear_zero = true, .depth_clear_zero = true,
	};

	Inputs() {
		for (std::size_t i = 0; i < observed.pipelines.size(); ++i) {
			const auto &draw = coverage.draws[i];
			observed.pipelines[i] = {
				draw.scope, draw.scene_color, off, OpaqueCompare::greater_or_equal,
				true, true, true, true, true
			};
		}
	}

	auto check() const {
		return check_shadow_prepass(observed, coverage_cases::receiver, coverage_cases::caster,
				coverage.draws, coverage.rows);
	}
};

template <typename Change>
bool refuses(Change change) {
	Inputs input;
	change(input.observed);
	return !input.check();
}

inline bool accepts_contact_without_reliance(PrepassFlag contact, PrepassFlag light) {
	Inputs input;
	input.observed.contact_enabled = contact;
	input.observed.allowed_directional_pass_zero = light;
	const auto result = input.check();
	return result && result->extent.first == input.coverage.extent.first &&
			result->draws[0].scope == input.coverage.draws[0].scope &&
			result->draws[1].scope == input.coverage.draws[1].scope;
}

inline bool refuses_ineligible_list() {
	for (auto field : { &PrepassObservation::views, &PrepassObservation::samples }) {
		if (!refuses([&](auto &o) { o.*field = 2; })) return false;
	}
	for (auto field : { &PrepassObservation::internal_width, &PrepassObservation::internal_height }) {
		if (!refuses([&](auto &o) { --(o.*field); })) return false;
	}
	for (auto field : { &PrepassObservation::forward_clustered_camera, &PrepassObservation::valid_depth_framebuffer,
				 &PrepassObservation::plain_depth_mode, &PrepassObservation::native_scale,
				 &PrepassObservation::scene_color_and_r32_uint_only, &PrepassObservation::full_render_region,
				 &PrepassObservation::scene_color_clear, &PrepassObservation::label_clear_zero,
				 &PrepassObservation::depth_clear_zero }) {
		if (!refuses([&](auto &o) { o.*field = false; })) return false;
	}
	for (auto field : { &OpaqueExtent::sealed, &OpaqueExtent::whole_clear, &OpaqueExtent::opaque_depth,
				 &OpaqueExtent::stored, &OpaqueExtent::uninterrupted }) {
		if (!refuses([&](auto &o) { o.extent.*field = false; })) return false;
	}
	return true;
}

inline bool refuses_prepass_or_contact_reliance() {
	for (auto field : { &PrepassObservation::stencil, &PrepassObservation::ssao, &PrepassObservation::ssr,
				 &PrepassObservation::sscs, &PrepassObservation::ssil, &PrepassObservation::gi,
				 &PrepassObservation::normal_roughness, &PrepassObservation::pre_opaque_depth_consumer,
				 &PrepassObservation::vrs, &PrepassObservation::motion, &PrepassObservation::separate_specular,
				 &PrepassObservation::scheduled_prepass, &PrepassObservation::executed_prepass }) {
		for (auto value : { unknown, on }) {
			if (!refuses([&](auto &o) { o.*field = value; })) return false;
		}
	}
	return refuses([](auto &o) { o.contact_enabled = unknown; }) &&
			refuses([](auto &o) { o.allowed_directional_pass_zero = unknown; }) &&
			refuses([](auto &o) {
				o.contact_enabled = on;
				o.allowed_directional_pass_zero = on;
			});
}

inline bool refuses_bound_pipeline_mismatches() {
	for (std::size_t i = 0; i < 2; ++i) {
		for (auto value : { unknown, on }) {
			if (!refuses([&](auto &o) { o.pipelines[i].effective_prepass = value; })) return false;
		}
		for (auto compare : { OpaqueCompare::unknown, OpaqueCompare::equal, OpaqueCompare::other }) {
			if (!refuses([&](auto &o) { o.pipelines[i].compare = compare; })) return false;
		}
		for (auto field : { &OpaquePipelineObservation::private_label_variant, &OpaquePipelineObservation::depth_test,
					 &OpaquePipelineObservation::depth_write, &OpaquePipelineObservation::color_write,
					 &OpaquePipelineObservation::label_write }) {
			if (!refuses([&](auto &o) { o.pipelines[i].*field = false; })) return false;
		}
		if (!refuses([&](auto &o) { o.pipelines[i].scope = o.pipelines[1 - i].scope; }) ||
				!refuses([&](auto &o) { ++o.pipelines[i].scene_color.backing; })) {
			return false;
		}
	}
	return true;
}

} // namespace egp::shadow::prepass_cases

inline bool run_forward_shadow_prepass_cases() {
	using namespace egp::shadow::prepass_cases;
	const bool eligible = accepts_contact_without_reliance(off, off) &&
			accepts_contact_without_reliance(off, on) && accepts_contact_without_reliance(on, off);
	const bool list = refuses_ineligible_list();
	const bool prepass = refuses_prepass_or_contact_reliance();
	const bool pipelines = refuses_bound_pipeline_mismatches();
	return eligible && list && prepass && pipelines;
}
