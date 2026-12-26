#pragma once

#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS) && defined(TOOLS_ENABLED)

#include "egp_shadow_pipeline_creator.h"
#include "egp_shadow_private_proof.h"
#include "egp_shadow_output_types.h"

namespace RendererSceneRenderImplementation::ShadowValidation {

// One render-thread inspection per attempt. The caller pins the private owner,
// both material versions and the target while capturing fresh device facts.
// Neither result grants a pass. The device mask cannot attest output types.
class ShadowLocalReadiness {
	const Scope scope;
	ShadowPrivateProof proof;

	static bool matches(const ShadowPrivateShaderBinding &p_binding, const SurfaceFacts &p_surface,
			const RD::ShadowPipelineFacts &p_device, const PrivateFramebufferEvidence &p_target) {
		const auto &reflection = p_device.reflection;
		if (p_binding.local_variant != 0 || !p_binding.producer.matches(p_surface.owner) ||
				p_device.pipeline != p_surface.pipeline || p_device.shader != p_binding.private_shader ||
				reflection.pipeline_type != RD::PIPELINE_TYPE_RASTERIZATION || reflection.has_multiview ||
				reflection.vertex_input_mask != p_binding.vertex_mask || reflection.fragment_output_mask != 3 ||
				p_device.pass_index != 0 || p_device.format != p_target.format) {
			return false;
		}

		// Check the resolved layout separately from the retained target. Both
		// must satisfy the same single-pass contract, including the unused slot.
		const PrivateFramebufferEvidence resolved{ p_target.framebuffer, p_device.format, p_target.extent,
			p_device.views, p_device.vrs_attachment, p_device.passes, p_device.attachments,
			p_target.textures, p_target.owners };
		if (!resolved.matches(p_target.framebuffer, p_target.format)) {
			return false;
		}
		for (int i = 0; i < p_target.attachments.size(); ++i) {
			const auto &a = p_target.attachments[i];
			const auto &b = p_device.attachments[i];
			if (a.format != b.format || a.samples != b.samples || a.usage_flags != b.usage_flags) {
				return false;
			}
		}
		return true;
	}

public:
	using DeviceFacts = std::array<std::optional<RD::ShadowPipelineFacts>, 2>;
	enum class Result { REJECTED, OUTPUT_TYPES_UNVERIFIED };
	static constexpr bool activation_enabled = false;

	ShadowLocalReadiness(const Scope &p_scope, const ShadowMaterialManifest &p_manifest,
			const ShadowPrivateShaderPair &p_created) :
			scope(p_scope), proof(p_manifest, p_created) {}

	[[nodiscard]] bool bind(const ShadowMaterialObservation &p_materials, const ShadowPrivateShaderPair &p_live) {
		return proof.bind(scope, p_materials, p_live);
	}

	void retire() {
		proof.retire();
	}

	// The two independent queries must follow the actual sorted surface order.
	// Consume even a failed observation. A corrected retry needs a fresh owner.
	[[nodiscard]] Result inspect(const ShadowMaterialObservation &p_materials, const ShadowPrivateShaderPair &p_live,
			const Preflight &p_facts, const LightingFacts &p_lighting,
			const PrivateFramebufferEvidence &p_target, const DeviceFacts &p_devices) {
		const bool current = proof.recheck(p_materials, p_live);
		retire();
		if (!current || !p_facts.eligible(scope) || !p_lighting.eligible() || p_target.format < 0 ||
				!p_target.matches(p_facts.label_framebuffer, p_target.format)) {
			return Result::REJECTED;
		}
		for (uint32_t i = 0; i < 2; ++i) {
			if (!p_devices[i] || !matches(p_live.draws[i], p_facts.surfaces[i], *p_devices[i], p_target)) {
				return Result::REJECTED;
			}
		}
		return Result::OUTPUT_TYPES_UNVERIFIED;
	}

	// One row per sorted draw. For a shared private version both rows
	// reference the same compile attempt, never a second inferred attempt.
	struct OutputObservation {
		ShadowOutputSelection reservation;
		PendingShadowOutputs pending{};
	};
	using OutputFacts = std::array<std::optional<OutputObservation>, 2>;

	enum class OutputIssue {
		BASE_REJECTED,
		DESCRIPTOR_MISSING,
		SELECTION_MISMATCH,
		COLOR_MISMATCH,
		LABEL_MISMATCH,
		ATTEMPT_CONFLICT,
		GENERATION_OWNER_UNVERIFIED,
	};

	struct Diagnosis {
		Result result;
		OutputIssue issue;
		uint32_t draw = UINT32_MAX;
	};

private:
	static bool output_matches(const ShadowOutputRow &p_row, uint32_t p_location, const ShadowOutputSelection &p_selection) {
		if (p_location > 1 || p_row.location != p_location || p_row.variable_id != p_selection.variable_ids[p_location] ||
				p_row.variable_id == p_selection.entry_id || p_row.component != 0 || p_row.storage != SpvStorageClassOutput ||
				p_row.built_in != -1 || p_row.width != 32 || p_row.signedness != 0) {
			return false;
		}
		if (p_location == 0) {
			return p_row.flags == (SPV_REFLECT_TYPE_FLAG_FLOAT | SPV_REFLECT_TYPE_FLAG_VECTOR) &&
					p_row.format == SPV_REFLECT_FORMAT_R32G32B32A32_SFLOAT && p_row.vector_components == 4 && p_row.lanes == 4;
		}
		return p_row.flags == SPV_REFLECT_TYPE_FLAG_INT && p_row.format == SPV_REFLECT_FORMAT_R32_UINT &&
				p_row.vector_components == 0 && p_row.lanes == 1;
	}

public:
	// This overload consumes the same one-shot inspection. A caller-provided
	// reservation and descriptor cannot establish successful shader creation.
	[[nodiscard]] Diagnosis inspect(const ShadowMaterialObservation &p_materials, const ShadowPrivateShaderPair &p_live,
			const Preflight &p_facts, const LightingFacts &p_lighting,
			const PrivateFramebufferEvidence &p_target, const DeviceFacts &p_devices, const OutputFacts &p_outputs) {
		if (inspect(p_materials, p_live, p_facts, p_lighting, p_target, p_devices) == Result::REJECTED) {
			return { Result::REJECTED, OutputIssue::BASE_REJECTED };
		}

		// Missing evidence for one draw must not hide a contradiction on the other.
		for (uint32_t i = 0; i < p_outputs.size(); ++i) {
			if (!p_outputs[i]) {
				continue;
			}
			const auto &observation = *p_outputs[i];
			const auto &pending = observation.pending;
			const auto &selection = pending.selection;
			if (!observation.reservation.matches(selection) || pending.stage != RenderingDeviceCommons::SHADER_STAGE_FRAGMENT ||
					selection.private_generation != p_live.private_generation || selection.private_version != p_live.draws[i].private_version ||
					selection.local_variant != 0 || selection.local_variant != p_live.draws[i].local_variant) {
				return { Result::REJECTED, OutputIssue::SELECTION_MISMATCH, i };
			}
			if (!output_matches(pending.outputs[0], 0, selection)) {
				return { Result::REJECTED, OutputIssue::COLOR_MISMATCH, i };
			}
			if (!output_matches(pending.outputs[1], 1, selection)) {
				return { Result::REJECTED, OutputIssue::LABEL_MISMATCH, i };
			}
		}
		if (!p_outputs[0] || !p_outputs[1]) {
			return { Result::OUTPUT_TYPES_UNVERIFIED, OutputIssue::DESCRIPTOR_MISSING, p_outputs[0] ? 1u : 0u };
		}

		const auto &a = p_outputs[0]->pending.selection;
		const auto &b = p_outputs[1]->pending.selection;
		if (a.private_version == b.private_version ? !a.matches(b) : a.attempt == b.attempt) {
			return { Result::REJECTED, OutputIssue::ATTEMPT_CONFLICT };
		}
		// No independent completion ties this module to the retained owner,
		// resolved header and shader RID. Even exact descriptors stop here.
		return { Result::OUTPUT_TYPES_UNVERIFIED, OutputIssue::GENERATION_OWNER_UNVERIFIED };
	}
};

} // namespace RendererSceneRenderImplementation::ShadowValidation

#endif // TESTS_ENABLED && EGP_VALIDATE_FORWARD_SHADOW_LABELS && TOOLS_ENABLED
