#pragma once

#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)

#include "egp_shadow_validation.h"
#include "scene_shader_forward_clustered.h"

namespace RendererSceneRenderImplementation::ShadowValidation {

// Observations from the current submitted light set, then from the actual
// opaque specialization. The authored scene and previous clusters are insufficient.
struct LightingFacts {
	RID directional_light;
	uint32_t submitted_lights = 0;
	bool zero_angular_size = false;
	Observed directional_soft = Observed::UNKNOWN;
	Observed area_light = Observed::UNKNOWN;

	bool eligible() const {
		return directional_light.is_valid() && submitted_lights == 1 && zero_angular_size &&
				directional_soft == Observed::DISABLED && area_light == Observed::DISABLED;
	}
};

using LabelPipelineKey = SceneShaderForwardClustered::ShaderData::PipelineKey;

enum class PipelineResult { MISSING, PENDING, FALLBACK, FAILED, SPECIALIZED };

struct PipelineObservation {
	Producer owner;
	uint32_t slot = UINT32_MAX;
	uint32_t surface_index = UINT32_MAX;
	RID shader;
	RID pipeline;
	uint64_t input_mask = 0;
	RD::VertexFormatID vertex_format = -1;
	LabelPipelineKey requested{};
	// Independent creation evidence for this exact pipeline, including cache hits.
	LabelPipelineKey created{};
	RID creation_shader;
	RID creation_pipeline;
	RD::PipelineDepthStencilState depth{};
	PipelineResult result = PipelineResult::MISSING;
	uint16_t shader_version = UINT16_MAX;
	uint32_t output_mask = 0;
	bool unblended_color_and_label = false;
};

struct PipelinePair {
	CameraScope camera;
	RID framebuffer;
	RD::FramebufferFormatID format = -1;
	LightingFacts lighting;
	uint32_t count = 0;
	std::array<PipelineObservation, 2> entries{};
};

// Observed graph list identity and both actual draw ordinals. A second
// surface in a list is insufficient if the renderer skipped its draw.
struct OpaqueSubmission {
	Preflight facts;
	PipelinePair bindings;
	uint64_t epoch = 0;
	int32_t command = -1;
	std::array<int32_t, 2> ordinals{ -1, -1 };
	bool sealed = false;
};

class ShadowReadiness {
	using Shader = SceneShaderForwardClustered;
	ArmedPass arm;
	const PassContext *context = nullptr;
	PipelinePair prepared{};
	bool spent = false;

	static bool same_key(const LabelPipelineKey &p_a, const LabelPipelineKey &p_b) {
		const auto &a = p_a.shader_specialization;
		const auto &b = p_b.shader_specialization;
		return p_a.vertex_format_id == p_b.vertex_format_id && p_a.framebuffer_format_id == p_b.framebuffer_format_id &&
				p_a.cull_mode == p_b.cull_mode && p_a.primitive_type == p_b.primitive_type &&
				p_a.version == p_b.version && p_a.color_pass_flags == p_b.color_pass_flags &&
				p_a.wireframe == p_b.wireframe && p_a.ubershader == p_b.ubershader &&
				a.packed_0 == b.packed_0 && a.packed_1 == b.packed_1 && a.packed_2 == b.packed_2;
	}

	static bool ready(const PipelineObservation &p_entry, const SurfaceFacts &p_surface, RD::FramebufferFormatID p_format) {
		const auto &key = p_entry.requested;
		const auto &spec = key.shader_specialization;
		const auto &depth = p_entry.depth;
		return p_entry.result == PipelineResult::SPECIALIZED && p_surface.eligible() &&
				p_surface.owner.matches(p_entry.owner) && p_surface.slot == p_entry.slot && p_entry.surface_index == 0 &&
				p_entry.shader.is_valid() && p_entry.shader == p_entry.creation_shader &&
				p_entry.pipeline == p_surface.pipeline && p_entry.pipeline == p_entry.creation_pipeline &&
				p_entry.shader_version == Shader::ShaderData::RECEIVER_LABEL_VERSION &&
				p_entry.input_mask != 0 && p_entry.vertex_format >= 0 && key.vertex_format_id == p_entry.vertex_format &&
				key.framebuffer_format_id == p_format && key.version == Shader::PIPELINE_VERSION_COLOR_PASS &&
				key.color_pass_flags == Shader::PIPELINE_COLOR_PASS_FLAG_RECEIVER_LABEL &&
				key.primitive_type == RSE::PRIMITIVE_TRIANGLES && static_cast<uint32_t>(key.cull_mode) < RD::POLYGON_CULL_MAX &&
				!key.wireframe && !key.ubershader && !spec.bits_0.use_forward_gi &&
				!spec.bits_0.use_directional_soft_shadows && !spec.bits_1.cluster_has_area_light &&
				!spec.bits_1.multimesh && !spec.bits_1.multimesh_format_2d && !spec.bits_1.multimesh_has_color &&
				!spec.bits_1.multimesh_has_custom_data && !spec.bits_1.use_lightmap_specular && !spec.bits_1.material_feedback &&
				same_key(key, p_entry.created) && depth.enable_depth_test && depth.enable_depth_write &&
				depth.depth_compare_operator == RD::COMPARE_OP_GREATER_OR_EQUAL && !depth.enable_stencil &&
				!depth.enable_depth_range && p_entry.output_mask == 3 && p_entry.unblended_color_and_label;
	}

	static bool ready_pair(const Preflight &p_facts, const PipelinePair &p_pair) {
		const auto &a = p_pair.entries[0];
		const auto &b = p_pair.entries[1];
		// Sharing a compiled pipeline is legal only for the same complete key and shader.
		if (a.pipeline == b.pipeline && (a.shader != b.shader || !same_key(a.requested, b.requested))) {
			return false;
		}
		return p_pair.count == 2 && p_facts.camera.matches(p_pair.camera) && p_pair.lighting.eligible() &&
				p_pair.framebuffer.is_valid() && p_pair.framebuffer == p_facts.label_framebuffer && p_pair.format >= 0 &&
				ready(a, p_facts.surfaces[0], p_pair.format) &&
				ready(b, p_facts.surfaces[1], p_pair.format);
	}

public:
	explicit ShadowReadiness(const Scope &p_scope) :
			arm(p_scope) {}

	void cancel() {
		arm.cancel();
		spent = true;
		context = nullptr;
	}

	// Render-thread only. Never poll a cold request. A miss leaves stock
	// scheduling intact and requires a fresh attempt.
	[[nodiscard]] const PassContext *consume(const Preflight &p_facts, const PipelinePair &p_pair) {
		if (spent || context || !ready_pair(p_facts, p_pair) || !Shader::ShaderData::receiver_label_available()) {
			cancel();
			return nullptr;
		}
		context = arm.consume(p_facts);
		if (!context) {
			cancel();
			return nullptr;
		}
		prepared = p_pair;
		return context;
	}

	// A mismatch after admission invalidates the attempt. Never fall back to
	// a stock EQUAL pipeline after the private clear.
	[[nodiscard]] bool confirm(const OpaqueSubmission &p_list) {
		if (spent || !context) {
			cancel();
			return false;
		}
		spent = true;
		const PipelinePair &actual = p_list.bindings;
		const auto &ordinals = p_list.ordinals;
		if (!p_list.sealed || !p_list.epoch || p_list.command < 0 || ordinals[0] < 0 ||
				ordinals[1] <= ordinals[0] || ordinals[1] - ordinals[0] != 1 ||
				!p_list.facts.eligible(context->scope) || !ready_pair(p_list.facts, actual) ||
				p_list.facts.ordinary_depth_framebuffer != context->facts.ordinary_depth_framebuffer ||
				p_list.facts.contact_enabled != context->facts.contact_enabled ||
				p_list.facts.allowed_directional_pass_zero != context->facts.allowed_directional_pass_zero ||
				actual.framebuffer != prepared.framebuffer || actual.format != prepared.format ||
				actual.lighting.directional_light != prepared.lighting.directional_light ||
				!Shader::ShaderData::receiver_label_available()) {
			return false;
		}
		for (uint32_t i = 0; i < 2; ++i) {
			const auto &a = actual.entries[i];
			const auto &b = prepared.entries[i];
			if (!a.owner.matches(b.owner) || a.slot != b.slot || a.shader != b.shader ||
					a.pipeline != b.pipeline || a.input_mask != b.input_mask || !same_key(a.requested, b.requested)) {
				return false;
			}
		}
		return true;
	}
};

} // namespace RendererSceneRenderImplementation::ShadowValidation

#endif // TESTS_ENABLED && EGP_VALIDATE_FORWARD_SHADOW_LABELS
