#pragma once

#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)

#include "core/math/rect2i.h"
#include "core/object/object_id.h"
#include "core/templates/rid.h"

#include <array>
#include <cstdint>
#include <optional>

namespace RendererSceneRenderImplementation::ShadowValidation {

enum class Phase { UNKNOWN, OFF, ON, RESTORED };
enum class Observed { UNKNOWN, DISABLED, ENABLED };

struct CameraScope {
	uint64_t session = 0;
	uint64_t serial = 0;
	uint64_t frame = 0;
	uint64_t viewport_pass = 0;
	uint64_t draw_token = 0;
	RID viewport;
	RID target;
	RID camera;
	ObjectID viewport_object;
	ObjectID camera_object;
	Phase phase = Phase::UNKNOWN;
	int view = -1;

	bool matches(const CameraScope &p_live) const {
		return session && serial && frame && viewport_pass && draw_token &&
				viewport.is_valid() && target.is_valid() && camera.is_valid() &&
				viewport_object.is_valid() && camera_object.is_valid() && viewport_object != camera_object &&
				view == 0 && (phase == Phase::OFF || phase == Phase::ON || phase == Phase::RESTORED) &&
				session == p_live.session && serial == p_live.serial && frame == p_live.frame &&
				viewport_pass == p_live.viewport_pass && draw_token == p_live.draw_token &&
				viewport == p_live.viewport && target == p_live.target && camera == p_live.camera &&
				viewport_object == p_live.viewport_object && camera_object == p_live.camera_object &&
				phase == p_live.phase && view == p_live.view;
	}
};

// Scene instance RID joined to the live ObjectID at cull time. Never a
// geometry pointer, sort key or index into a transient render list.
struct Producer {
	RID instance;
	ObjectID object;
	RID mesh;
	RID material;

	bool matches(const Producer &p_live) const {
		return instance.is_valid() && object.is_valid() && mesh.is_valid() && material.is_valid() &&
				instance == p_live.instance && object == p_live.object &&
				mesh == p_live.mesh && material == p_live.material;
	}
};

struct Scope {
	CameraScope camera;
	Producer receiver;
	Producer caster;
};

struct SurfaceFacts {
	Producer owner;
	uint32_t slot = UINT32_MAX;
	uint32_t instances = 0;
	RID pipeline;
	bool live_opaque_and_depth = false;
	bool no_alpha_stencil_fade_or_exclusion = false;
	bool no_lightmap_override_or_extra_pass = false;
	bool ordinary_direct_mesh = false;
	bool shader_depth_test_and_draw_opaque = false;
	bool no_discard_or_depth_override = false;
	bool specialized_label_pipeline_ready = false;
	bool greater_equal_test_and_depth_write = false;
	bool color_and_label_writes = false;

	bool eligible() const {
		return slot != UINT32_MAX && instances == 1 && pipeline.is_valid() &&
				live_opaque_and_depth && no_alpha_stencil_fade_or_exclusion &&
				no_lightmap_override_or_extra_pass && ordinary_direct_mesh &&
				shader_depth_test_and_draw_opaque && no_discard_or_depth_override &&
				specialized_label_pipeline_ready && greater_equal_test_and_depth_write && color_and_label_writes;
	}
};

// Positive evidence only. Inspect the filled, sorted list and unmasked
// feature requests before the stock camera prepass scheduling decision.
struct Preflight {
	CameraScope camera;
	Size2i target_size;
	Size2i internal_size;
	Rect2i region;
	uint32_t views = 0;
	uint32_t samples = 0;
	uint32_t opaque_count = 0;
	std::array<SurfaceFacts, 2> surfaces{};
	RID ordinary_depth_framebuffer;
	RID label_framebuffer;
	Observed light_shadows = Observed::UNKNOWN;
	Observed contact_enabled = Observed::UNKNOWN;
	Observed allowed_directional_pass_zero = Observed::UNKNOWN;
	bool forward_plus_camera_no_xr_or_reflection = false;
	bool native_scale_no_vrs_or_resolve = false;
	bool plain_depth_valid_buffers = false;
	bool no_stencil = false;
	bool no_ssao = false;
	bool no_ssr = false;
	bool no_sscs = false;
	bool no_ssil = false;
	bool no_gi_or_normal_request = false;
	bool no_motion_or_separate_specular = false;
	bool no_pre_opaque_effect_or_dependency = false;
	bool no_streaming_feedback = false;
	bool zero_color_flags = false;
	bool no_temporal_reconstruction_or_overlays = false;
	bool private_scene_color_r32_uint_depth_ready = false;
	bool full_color_clear_zero_label_and_depth = false;

	bool eligible(const Scope &p_scope) const {
		const Size2i size(384, 288);
		if (!p_scope.camera.matches(camera) || views != 1 || samples != 1 ||
				target_size != size || internal_size != size || region != Rect2i(0, 0, 384, 288) ||
				light_shadows != (camera.phase == Phase::ON ? Observed::ENABLED : Observed::DISABLED)) {
			return false;
		}
		const auto known = [](Observed p_value) {
			return p_value == Observed::DISABLED || p_value == Observed::ENABLED;
		};
		if (!known(contact_enabled) || !known(allowed_directional_pass_zero) ||
				(contact_enabled == Observed::ENABLED && allowed_directional_pass_zero == Observed::ENABLED)) {
			return false;
		}

		const Producer &receiver = p_scope.receiver;
		const Producer &caster = p_scope.caster;
		const SurfaceFacts &a = surfaces[0];
		const SurfaceFacts &b = surfaces[1];
		if (opaque_count != 2 || !a.eligible() || !b.eligible() || b.slot <= a.slot || b.slot - a.slot != 1 ||
				receiver.instance == caster.instance || receiver.object == caster.object ||
				receiver.mesh == caster.mesh || receiver.material == caster.material ||
				!((receiver.matches(a.owner) && caster.matches(b.owner)) ||
						(caster.matches(a.owner) && receiver.matches(b.owner)))) {
			return false;
		}
		return ordinary_depth_framebuffer.is_valid() && label_framebuffer.is_valid() &&
				ordinary_depth_framebuffer != label_framebuffer && forward_plus_camera_no_xr_or_reflection &&
				native_scale_no_vrs_or_resolve && plain_depth_valid_buffers &&
				no_stencil && no_ssao && no_ssr && no_sscs && no_ssil && no_gi_or_normal_request &&
				no_motion_or_separate_specular && no_pre_opaque_effect_or_dependency &&
				no_streaming_feedback && zero_color_flags && no_temporal_reconstruction_or_overlays &&
				private_scene_color_r32_uint_depth_ready &&
				full_color_clear_zero_label_and_depth;
	}
};

class ArmedPass;

class PassContext {
	friend class ArmedPass;
	class Admission {
		friend class ArmedPass;
		Admission() {}
	};

public:
	const Scope scope;
	const Preflight facts;

	PassContext(const PassContext &) = delete;
	PassContext &operator=(const PassContext &) = delete;
	PassContext(Admission, const Scope &p_scope, const Preflight &p_facts) :
			scope(p_scope), facts(p_facts) {}
};

// One render-thread owner per attempt. A mismatch spends the arm too.
// The borrowed context lives only through synchronous opaque submission.
class ArmedPass {
	const Scope expected;
	bool armed = true;
	std::optional<PassContext> context;

public:
	explicit ArmedPass(const Scope &p_scope) :
			expected(p_scope) {}
	ArmedPass(const ArmedPass &) = delete;
	ArmedPass &operator=(const ArmedPass &) = delete;

	void cancel() { armed = false; }

	[[nodiscard]] const PassContext *consume(const Preflight &p_facts) {
		if (!armed) {
			return nullptr;
		}
		armed = false;
		if (!p_facts.eligible(expected)) {
			return nullptr;
		}
		return &context.emplace(PassContext::Admission{}, expected, p_facts);
	}
};

} // namespace RendererSceneRenderImplementation::ShadowValidation

#endif // TESTS_ENABLED && EGP_VALIDATE_FORWARD_SHADOW_LABELS
