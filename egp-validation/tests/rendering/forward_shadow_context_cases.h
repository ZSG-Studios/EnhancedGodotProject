#pragma once

#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)

#include "servers/rendering/renderer_rd/forward_clustered/egp_shadow_validation.h"

#include <initializer_list>
#include <type_traits>
#include <utility>

namespace egp::shadow::context_cases {

using namespace RendererSceneRenderImplementation::ShadowValidation;

static_assert(!std::is_copy_constructible_v<ArmedPass>);
static_assert(!std::is_copy_constructible_v<PassContext>);

inline Scope make_scope(Phase phase) {
	return {
		{ 7, 41, 120, 3, 981, RID::from_uint64(11), RID::from_uint64(12), RID::from_uint64(13),
				ObjectID(uint64_t{ 201 }), ObjectID(uint64_t{ 202 }), phase, 0 },
		{ RID::from_uint64(21), ObjectID(uint64_t{ 301 }), RID::from_uint64(22), RID::from_uint64(23) },
		{ RID::from_uint64(31), ObjectID(uint64_t{ 302 }), RID::from_uint64(32), RID::from_uint64(33) },
	};
}

inline Preflight ready(const Scope &scope) {
	Preflight p;
	p.camera = scope.camera;
	p.target_size = p.internal_size = Size2i(384, 288);
	p.region = Rect2i(0, 0, 384, 288);
	p.views = p.samples = 1;
	p.opaque_count = 2;
	p.surfaces[0].owner = scope.receiver;
	p.surfaces[1].owner = scope.caster;
	p.surfaces[0].slot = 0;
	p.surfaces[1].slot = 1;
	for (auto &surface : p.surfaces) {
		surface.instances = 1;
		surface.pipeline = RID::from_uint64(51);
		surface.live_opaque_and_depth = true;
		surface.no_alpha_stencil_fade_or_exclusion = true;
		surface.no_lightmap_override_or_extra_pass = true;
		surface.ordinary_direct_mesh = true;
		surface.shader_depth_test_and_draw_opaque = true;
		surface.no_discard_or_depth_override = true;
		surface.specialized_label_pipeline_ready = true;
		surface.greater_equal_test_and_depth_write = true;
		surface.color_and_label_writes = true;
	}
	p.ordinary_depth_framebuffer = RID::from_uint64(61);
	p.label_framebuffer = RID::from_uint64(62);
	p.light_shadows = p.camera.phase == Phase::ON ? Observed::ENABLED : Observed::DISABLED;
	p.contact_enabled = Observed::DISABLED;
	p.allowed_directional_pass_zero = Observed::ENABLED;
	p.forward_plus_camera_no_xr_or_reflection = true;
	p.native_scale_no_vrs_or_resolve = true;
	p.plain_depth_valid_buffers = true;
	p.no_stencil = true;
	p.no_ssao = true;
	p.no_ssr = true;
	p.no_sscs = true;
	p.no_ssil = true;
	p.no_gi_or_normal_request = true;
	p.no_motion_or_separate_specular = true;
	p.no_pre_opaque_effect_or_dependency = true;
	p.no_streaming_feedback = true;
	p.zero_color_flags = true;
	p.no_temporal_reconstruction_or_overlays = true;
	p.private_scene_color_r32_uint_depth_ready = true;
	p.full_color_clear_zero_label_and_depth = true;
	return p;
}

// Local stock scheduling witness only. The admission API has no renderer cache.
inline bool stock_prepass(const Preflight &p, bool cached) {
	const bool forced = !p.no_stencil || !p.no_ssao || !p.no_ssr || !p.no_sscs || !p.no_ssil;
	return (forced || cached) && p.ordinary_depth_framebuffer.is_valid();
}

inline bool exercise(Phase phase, bool cached) {
	const Scope scope = make_scope(phase);
	const Preflight good = ready(scope);
	if (stock_prepass(good, cached) != cached) {
		return false;
	}
	for (bool reversed : { false, true }) {
		Scope expected = scope;
		ArmedPass arm(expected);
		++expected.camera.serial;
		Preflight live = good;
		if (reversed) {
			std::swap(live.surfaces[0].owner, live.surfaces[1].owner);
		}
		const PassContext *context = arm.consume(live);
		live.camera.frame++;
		live.surfaces[0].owner = Producer{};
		if (!context || arm.consume(good) || !scope.camera.matches(context->scope.camera) ||
				!context->facts.eligible(scope) ||
				!(reversed ? scope.caster : scope.receiver).matches(context->facts.surfaces[0].owner)) {
			return false;
		}
	}
	ArmedPass cancelled(scope);
	cancelled.cancel();
	if (cancelled.consume(good)) {
		return false;
	}
	// A failed candidate spends the arm even if followed by a perfect match.
	const auto rejects = [&](auto change) {
		Preflight bad = good;
		change(bad);
		ArmedPass arm(scope);
		return !arm.consume(bad) && !arm.consume(good);
	};
	for (auto field : { &Preflight::no_stencil, &Preflight::no_ssao, &Preflight::no_ssr,
				 &Preflight::no_sscs, &Preflight::no_ssil }) {
		Preflight forced = good;
		forced.*field = false;
		ArmedPass arm(scope);
		if (!stock_prepass(forced, cached) || arm.consume(forced) || arm.consume(good)) {
			return false;
		}
	}
	for (auto field : { &Preflight::forward_plus_camera_no_xr_or_reflection, &Preflight::native_scale_no_vrs_or_resolve,
				 &Preflight::plain_depth_valid_buffers, &Preflight::no_gi_or_normal_request,
				 &Preflight::no_motion_or_separate_specular, &Preflight::no_pre_opaque_effect_or_dependency,
				 &Preflight::no_streaming_feedback, &Preflight::zero_color_flags,
				 &Preflight::no_temporal_reconstruction_or_overlays, &Preflight::private_scene_color_r32_uint_depth_ready,
				 &Preflight::full_color_clear_zero_label_and_depth }) {
		if (!rejects([&](Preflight &p) { p.*field = false; })) {
			return false;
		}
	}
	for (auto field : { &SurfaceFacts::live_opaque_and_depth, &SurfaceFacts::no_alpha_stencil_fade_or_exclusion,
				 &SurfaceFacts::no_lightmap_override_or_extra_pass, &SurfaceFacts::ordinary_direct_mesh,
				 &SurfaceFacts::shader_depth_test_and_draw_opaque, &SurfaceFacts::no_discard_or_depth_override,
				 &SurfaceFacts::specialized_label_pipeline_ready, &SurfaceFacts::greater_equal_test_and_depth_write,
				 &SurfaceFacts::color_and_label_writes }) {
		for (int i : { 0, 1 }) {
			if (!rejects([&](Preflight &p) { p.surfaces[i].*field = false; })) {
				return false;
			}
		}
	}
	return rejects([](Preflight &p) { ++p.camera.session; }) &&
			rejects([](Preflight &p) { ++p.camera.serial; }) &&
			rejects([](Preflight &p) { ++p.camera.frame; }) &&
			rejects([](Preflight &p) { ++p.camera.viewport_pass; }) &&
			rejects([](Preflight &p) { ++p.camera.draw_token; }) &&
			rejects([](Preflight &p) { p.camera.viewport = RID::from_uint64(101); }) &&
			rejects([](Preflight &p) { p.camera.target = RID::from_uint64(102); }) &&
			rejects([](Preflight &p) { p.camera.camera = RID::from_uint64(103); }) &&
			rejects([](Preflight &p) { std::swap(p.camera.viewport_object, p.camera.camera_object); }) &&
			rejects([](Preflight &p) { p.camera.view = 1; }) &&
			rejects([](Preflight &p) { p.camera.phase = p.camera.phase == Phase::OFF ? Phase::RESTORED : Phase::OFF; }) &&
			rejects([](Preflight &p) { p.light_shadows = p.light_shadows == Observed::ENABLED ? Observed::DISABLED : Observed::ENABLED; }) &&
			rejects([](Preflight &p) { p.contact_enabled = Observed::UNKNOWN; }) &&
			rejects([](Preflight &p) { p.allowed_directional_pass_zero = Observed::UNKNOWN; }) &&
			rejects([](Preflight &p) { p.contact_enabled = Observed::ENABLED; }) &&
			rejects([](Preflight &p) { p.region = Rect2i(1, 0, 384, 288); }) &&
			rejects([](Preflight &p) { p.region = Rect2i(0, 0, 383, 288); }) &&
			rejects([](Preflight &p) { p.internal_size = Size2i(192, 144); }) &&
			rejects([](Preflight &p) { p.target_size = Size2i(768, 576); }) &&
			rejects([](Preflight &p) { p.views = 2; }) &&
			rejects([](Preflight &p) { p.samples = 4; }) &&
			rejects([](Preflight &p) { p.opaque_count = 3; }) &&
			rejects([](Preflight &p) { p.surfaces[0].instances = 0; }) &&
			rejects([](Preflight &p) { p.surfaces[1].instances = 2; }) &&
			rejects([](Preflight &p) { p.surfaces[0].owner = p.surfaces[1].owner; }) &&
			rejects([](Preflight &p) { std::swap(p.surfaces[0].owner.object, p.surfaces[1].owner.object); }) &&
			rejects([](Preflight &p) { p.surfaces[1].owner.instance = RID::from_uint64(91); }) &&
			rejects([](Preflight &p) { p.surfaces[0].owner.mesh = RID::from_uint64(92); }) &&
			rejects([](Preflight &p) { p.surfaces[1].owner.material = RID::from_uint64(93); }) &&
			rejects([](Preflight &p) { p.surfaces[1].slot = 2; }) &&
			rejects([](Preflight &p) { p.surfaces[0].slot = UINT32_MAX; p.surfaces[1].slot = 0; }) &&
			rejects([](Preflight &p) { p.surfaces[1].pipeline = RID{}; }) &&
			rejects([](Preflight &p) { p.label_framebuffer = p.ordinary_depth_framebuffer; }) &&
			rejects([](Preflight &p) { p.label_framebuffer = RID{}; }) &&
			rejects([](Preflight &p) { p.ordinary_depth_framebuffer = RID{}; });
}

} // namespace egp::shadow::context_cases

inline bool run_forward_shadow_context_cases() {
	using namespace RendererSceneRenderImplementation::ShadowValidation;
	for (Phase phase : { Phase::OFF, Phase::ON, Phase::RESTORED }) {
		for (bool cached : { false, true }) {
			if (!egp::shadow::context_cases::exercise(phase, cached)) {
				return false;
			}
		}
	}
	return true;
}

#endif // TESTS_ENABLED && EGP_VALIDATE_FORWARD_SHADOW_LABELS
