#pragma once

#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)

#include "egp_shadow_pipeline_cache.h"

namespace RendererSceneRenderImplementation::ShadowValidation {

// Borrowed from the exact framebuffer creation, including the unused velocity slot.
// Owners are resolved backing texture RIDs, never inferred from view inequality.
struct PrivateFramebufferEvidence {
	RID framebuffer;
	RD::FramebufferFormatID format;
	Size2i extent;
	uint32_t views;
	int32_t vrs_attachment;
	const Vector<RD::FramebufferPass> &passes;
	const Vector<RD::AttachmentFormat> &attachments;
	const Vector<RID> &textures;
	const Vector<RID> &owners;

	bool matches(RID p_framebuffer, RD::FramebufferFormatID p_format) const {
		if (framebuffer != p_framebuffer || format != p_format || extent != Size2i(384, 288) ||
				views != 1 || vrs_attachment != RD::ATTACHMENT_UNUSED || passes.size() != 1 ||
				attachments.size() != 4 || textures.size() != 4 || owners.size() != 4) {
			return false;
		}
		const auto &pass = passes[0];
		const auto &colors = pass.color_attachments;
		if (colors.size() != 3 || colors[0] != 0 || colors[1] != 1 || colors[2] != RD::ATTACHMENT_UNUSED ||
				pass.depth_attachment != 3 || pass.depth_resolve_attachment != RD::ATTACHMENT_UNUSED ||
				!pass.input_attachments.is_empty() || !pass.resolve_attachments.is_empty() || !pass.preserve_attachments.is_empty() ||
				attachments[2].usage_flags != RD::AttachmentFormat::UNUSED_ATTACHMENT || textures[2].is_valid() || owners[2].is_valid()) {
			return false;
		}
		for (int i = 0; i < 4; ++i) {
			if (i == 2) {
				continue;
			}
			if (textures[i].is_null() || owners[i].is_null() || attachments[i].samples != RD::TEXTURE_SAMPLES_1) {
				return false;
			}
			for (int j = 0; j < i; ++j) {
				if (textures[i] == textures[j] || owners[i] == owners[j] || owners[i] == textures[j] || textures[i] == owners[j]) {
					return false;
				}
			}
			const uint32_t usage = attachments[i].usage_flags;
			const uint32_t required = (i == 3 ? RD::TEXTURE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT : RD::TEXTURE_USAGE_COLOR_ATTACHMENT_BIT) |
					(i == 1 ? RD::TEXTURE_USAGE_CAN_COPY_FROM_BIT : RD::TEXTURE_USAGE_SAMPLING_BIT);
			const uint32_t forbidden = RD::TEXTURE_USAGE_TRANSIENT_BIT | RD::TEXTURE_USAGE_VRS_ATTACHMENT_BIT |
					RD::TEXTURE_USAGE_DEPTH_RESOLVE_ATTACHMENT_BIT |
					(i == 3 ? RD::TEXTURE_USAGE_COLOR_ATTACHMENT_BIT : RD::TEXTURE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT);
			if ((usage & required) != required || (usage & forbidden) != 0) {
				return false;
			}
		}
		return attachments[0].format == RD::DATA_FORMAT_R16G16B16A16_SFLOAT && attachments[1].format == RD::DATA_FORMAT_R32_UINT &&
				(attachments[3].format == RD::DATA_FORMAT_D24_UNORM_S8_UINT || attachments[3].format == RD::DATA_FORMAT_D32_SFLOAT_S8_UINT);
	}
};

// Capture at the private render_pipeline_create boundary. No references escape finish().
struct PrivateCreationParameters {
	const PrivatePipelineIdentity &live;
	RID shader;
	const RD::ShaderReflection &reflection;
	RD::FramebufferFormatID format;
	RD::VertexFormatID vertex;
	RD::RenderPrimitive primitive;
	const RD::PipelineRasterizationState &raster;
	const RD::PipelineMultisampleState &samples;
	const RD::PipelineDepthStencilState &depth;
	const RD::PipelineColorBlendState &blend;
	BitField<RD::PipelineDynamicStateFlags> dynamic_flags;
	uint32_t pass_index;
	const Vector<RD::PipelineSpecializationConstant> &constants;
	RID pipeline;

	bool specialized() const {
		const auto &key = live.key;
		const auto &spec = key.shader_specialization;
		return pipeline.is_valid() && shader == live.shader && reflection.pipeline_type == RD::PIPELINE_TYPE_RASTERIZATION &&
				!reflection.has_multiview && reflection.vertex_input_mask == live.input_mask && reflection.fragment_output_mask == 3 &&
				format == key.framebuffer_format_id && vertex == key.vertex_format_id && primitive == RD::RENDER_PRIMITIVE_TRIANGLES &&
				pass_index == 0 && dynamic_flags.is_empty() && raster.cull_mode == key.cull_mode &&
				raster.front_face == RD::POLYGON_FRONT_FACE_CLOCKWISE && !raster.enable_depth_clamp && !raster.discard_primitives &&
				!raster.wireframe && !raster.depth_bias_enabled && samples.sample_count == RD::TEXTURE_SAMPLES_1 &&
				!samples.enable_sample_shading && samples.sample_mask.is_empty() && !samples.enable_alpha_to_coverage && !samples.enable_alpha_to_one &&
				constants.size() == 3 && constants[0].constant_id == 0 && constants[0].type == RD::PIPELINE_SPECIALIZATION_CONSTANT_TYPE_INT &&
				constants[0].int_value == spec.packed_0 && constants[1].constant_id == 1 && constants[1].type == RD::PIPELINE_SPECIALIZATION_CONSTANT_TYPE_INT &&
				constants[1].int_value == spec.packed_1 && constants[2].constant_id == 2 &&
				constants[2].type == RD::PIPELINE_SPECIALIZATION_CONSTANT_TYPE_BOOL && !constants[2].bool_value;
	}

	bool unblended() const {
		if (blend.enable_logic_op || blend.attachments.size() != 3) {
			return false;
		}
		const auto &color = blend.attachments[0];
		const auto &label = blend.attachments[1];
		return !color.enable_blend && color.write_r && color.write_g && color.write_b && color.write_a &&
				!label.enable_blend && label.write_r && !blend.attachments[2].enable_blend;
	}
};

// Serialized owner thread only. The cache and its shader generation outlive the
// ticket. An early return drains a reservation without publishing a pipeline.
class PrivatePipelineTicket {
	ShadowPipelineCache &cache;
	const PrivatePipelineIdentity request;
	const RID framebuffer;
	bool pending;

public:
	PrivatePipelineTicket(ShadowPipelineCache &p_cache, const PrivatePipelineIdentity &p_request, RID p_framebuffer) :
			cache(p_cache), request(p_request), framebuffer(p_framebuffer), pending(framebuffer.is_valid() && cache.begin(request)) {}
	PrivatePipelineTicket(const PrivatePipelineTicket &) = delete;
	PrivatePipelineTicket &operator=(const PrivatePipelineTicket &) = delete;

	~PrivatePipelineTicket() {
		if (pending) {
			(void)cache.finish(request, {});
		}
	}

	[[nodiscard]] bool is_pending() const { return pending; }

	[[nodiscard]] bool finish(const PrivateCreationParameters &p_actual, const PrivateFramebufferEvidence &p_frame) {
		if (!pending) {
			return false;
		}
		pending = false;
		PrivatePipelineCreation created;
		if (p_actual.specialized() && p_frame.matches(framebuffer, p_actual.format)) {
			created.identity = p_actual.live;
			created.pipeline = p_actual.pipeline;
			created.depth = p_actual.depth;
			created.samples = p_actual.samples.sample_count;
			created.output_mask = p_actual.reflection.fragment_output_mask;
			created.unblended_color_and_label = p_actual.unblended();
			created.result = PipelineResult::SPECIALIZED;
		}
		// Cache rechecks the entire live identity, generation, depth and blend.
		return cache.finish(request, created);
	}
};

} // namespace RendererSceneRenderImplementation::ShadowValidation

#endif
