#pragma once

#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)

#include "egp_shadow_readiness.h"

namespace RendererSceneRenderImplementation::ShadowValidation {

struct PrivatePipelineIdentity {
	const SceneShaderForwardClustered::ShaderData *owner = nullptr;
	uint64_t generation = 0;
	RID version;
	RID shader;
	uint16_t variant = UINT16_MAX;
	uint64_t input_mask = 0;
	LabelPipelineKey key{};
};

// Supplied by the private creator, independently of the queued request.
struct PrivatePipelineCreation {
	PrivatePipelineIdentity identity;
	RID pipeline;
	RD::PipelineDepthStencilState depth{};
	RD::TextureSamples samples = RD::TEXTURE_SAMPLES_MAX;
	uint32_t output_mask = 0;
	bool unblended_color_and_label = false;
	PipelineResult result = PipelineResult::MISSING;
};

// Render-thread metadata only. The isolated owner retains all RIDs, marshals
// completions here and drains work before destroying this generation.
class ShadowPipelineCache {
	using Shader = SceneShaderForwardClustered;
	using Data = Shader::ShaderData;

	struct Entry {
		PrivatePipelineIdentity request;
		PrivatePipelineCreation creation;
		PipelineResult state = PipelineResult::MISSING;
	};

	const Data &owner;
	const RID version;
	const uint64_t generation;
	std::array<Entry, 2> entries{};
	bool retired = false;

	static bool same(const PrivatePipelineIdentity &p_a, const PrivatePipelineIdentity &p_b) {
		const auto &a = p_a.key;
		const auto &b = p_b.key;
		return p_a.owner == p_b.owner && p_a.generation == p_b.generation && p_a.version == p_b.version &&
				p_a.shader == p_b.shader && p_a.variant == p_b.variant && p_a.input_mask == p_b.input_mask &&
				a.vertex_format_id == b.vertex_format_id && a.framebuffer_format_id == b.framebuffer_format_id &&
				a.cull_mode == b.cull_mode && a.primitive_type == b.primitive_type && a.version == b.version &&
				a.color_pass_flags == b.color_pass_flags && a.wireframe == b.wireframe && a.ubershader == b.ubershader &&
				a.shader_specialization.packed_0 == b.shader_specialization.packed_0 &&
				a.shader_specialization.packed_1 == b.shader_specialization.packed_1 &&
				a.shader_specialization.packed_2 == b.shader_specialization.packed_2;
	}

	bool eligible(const PrivatePipelineIdentity &p_id) const {
		const auto &key = p_id.key;
		const auto &spec = key.shader_specialization;
		return !retired && generation && p_id.generation == generation && p_id.owner == &owner &&
				version.is_valid() && p_id.version == version && owner.version == version &&
				p_id.shader.is_valid() && p_id.variant == Data::RECEIVER_LABEL_VERSION && p_id.input_mask &&
				key.version == Shader::PIPELINE_VERSION_COLOR_PASS &&
				key.color_pass_flags == Shader::PIPELINE_COLOR_PASS_FLAG_RECEIVER_LABEL &&
				key.vertex_format_id >= 0 && key.framebuffer_format_id >= 0 &&
				key.primitive_type == RSE::PRIMITIVE_TRIANGLES && static_cast<uint32_t>(key.cull_mode) < RD::POLYGON_CULL_MAX &&
				!key.wireframe && !key.ubershader && !spec.bits_0.use_forward_gi &&
				!spec.bits_0.use_directional_soft_shadows && !spec.bits_1.cluster_has_area_light &&
				!spec.bits_1.multimesh && !spec.bits_1.multimesh_format_2d && !spec.bits_1.multimesh_has_color &&
				!spec.bits_1.multimesh_has_custom_data && !spec.bits_1.use_lightmap_specular && !spec.bits_1.material_feedback &&
				!owner.wireframe && !owner.uses_point_size && !owner.uses_particle_trails && !owner.uses_alpha_pass() &&
				!owner.uses_alpha_clip && !owner.uses_alpha_antialiasing && !owner.uses_depth_prepass_alpha &&
				!owner.uses_discard && !owner.stencil_enabled && owner.depth_test == Data::DEPTH_TEST_ENABLED &&
				owner.depth_draw == Data::DEPTH_DRAW_OPAQUE && Data::receiver_label_available();
	}

	const Entry *find(const PrivatePipelineIdentity &p_id) const {
		if (eligible(p_id)) {
			for (const Entry &entry : entries) {
				if (entry.state != PipelineResult::MISSING && same(entry.request, p_id)) {
					return &entry;
				}
			}
		}
		return nullptr;
	}

public:
	ShadowPipelineCache(const Data &p_owner, uint64_t p_generation) :
			owner(p_owner), version(p_owner.version), generation(p_generation) {}
	ShadowPipelineCache(const ShadowPipelineCache &) = delete;
	ShadowPipelineCache &operator=(const ShadowPipelineCache &) = delete;

	[[nodiscard]] PipelineResult status(const PrivatePipelineIdentity &p_id) const {
		const Entry *entry = find(p_id);
		return entry ? entry->state : PipelineResult::MISSING;
	}

	// Reserve before dispatch. No eviction or retry within this generation.
	[[nodiscard]] bool begin(const PrivatePipelineIdentity &p_request) {
		if (!eligible(p_request)) {
			return false;
		}
		Entry *free_entry = nullptr;
		for (Entry &entry : entries) {
			if (entry.state == PipelineResult::MISSING) {
				free_entry = &entry;
			} else if (same(entry.request, p_request)) {
				return false;
			}
		}
		if (!free_entry) {
			return false;
		}
		free_entry->request = p_request;
		free_entry->state = PipelineResult::PENDING;
		return true;
	}

	// Match the original ticket even after retirement, so late completions
	// can drain. Only a matching, still-live creation may become visible.
	[[nodiscard]] bool finish(const PrivatePipelineIdentity &p_ticket, const PrivatePipelineCreation &p_created) {
		for (Entry &entry : entries) {
			if (entry.state != PipelineResult::PENDING || !same(entry.request, p_ticket)) {
				continue;
			}
			entry.state = PipelineResult::FAILED;
			const auto &depth = p_created.depth;
			if (!eligible(p_ticket) || !same(entry.request, p_created.identity) ||
					p_created.result != PipelineResult::SPECIALIZED || !p_created.pipeline.is_valid() ||
					p_created.samples != RD::TEXTURE_SAMPLES_1 || p_created.output_mask != 3 ||
					!p_created.unblended_color_and_label || !depth.enable_depth_test || !depth.enable_depth_write ||
					depth.depth_compare_operator != RD::COMPARE_OP_GREATER_OR_EQUAL || depth.enable_stencil || depth.enable_depth_range) {
				return false;
			}
			for (const Entry &other : entries) {
				if (other.state == PipelineResult::SPECIALIZED && other.creation.pipeline == p_created.pipeline) {
					return false;
				}
			}
			entry.creation = p_created;
			entry.state = PipelineResult::SPECIALIZED;
			return true;
		}
		return false;
	}

	[[nodiscard]] std::optional<PrivatePipelineCreation> lookup(const PrivatePipelineIdentity &p_live) const {
		const Entry *entry = find(p_live);
		if (!entry || entry->state != PipelineResult::SPECIALIZED) {
			return std::nullopt;
		}
		return entry->creation;
	}

	// Recompute the live key at submission. Preserve independent creator
	// evidence instead of reconstructing it from the current request.
	[[nodiscard]] std::optional<PipelineObservation> binding(const PrivatePipelineIdentity &p_prepared,
			const PrivatePipelineIdentity &p_live, const SurfaceFacts &p_expected,
			const SurfaceFacts &p_surface, uint32_t p_surface_index, RID p_bound) const {
		const Entry *entry = find(p_live);
		if (!entry || entry->state != PipelineResult::SPECIALIZED || !same(p_prepared, p_live) ||
				!p_expected.eligible() || !p_surface.eligible() || p_expected.slot != p_surface.slot ||
				p_surface_index != 0 || !p_expected.owner.matches(p_surface.owner) || p_bound != p_expected.pipeline ||
				p_bound != p_surface.pipeline || p_bound != entry->creation.pipeline) {
			return std::nullopt;
		}
		const auto &created = entry->creation;
		return PipelineObservation{ p_surface.owner, p_surface.slot, p_surface_index, p_live.shader, p_bound,
			p_live.input_mask, p_live.key.vertex_format_id, p_live.key, created.identity.key,
			created.identity.shader, created.pipeline, created.depth, created.result,
			created.identity.variant, created.output_mask, created.unblended_color_and_label };
	}

	void invalidate() { retired = true; }

	[[nodiscard]] bool drained() const {
		for (const Entry &entry : entries) {
			if (entry.state == PipelineResult::PENDING) {
				return false;
			}
		}
		return true;
	}
};

} // namespace RendererSceneRenderImplementation::ShadowValidation

#endif // TESTS_ENABLED && EGP_VALIDATE_FORWARD_SHADOW_LABELS
