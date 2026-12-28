#pragma once

#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)

#include "egp_shadow_pipeline_cache.h"

namespace RendererSceneRenderImplementation::ShadowValidation {

// RD reuses its draw-list ID. The recorder must supply a fresh list token
// scoped to this attempt and the actual graph recording epoch.
struct ShadowListIdentity {
	CameraScope camera;
	RID framebuffer;
	RD::DrawListID list = -1;
	uint64_t token = 0;
	uint64_t epoch = 0;

	bool matches(const ShadowListIdentity &p_other) const {
		return camera.matches(p_other.camera) && framebuffer == p_other.framebuffer &&
				list == p_other.list && token == p_other.token && epoch == p_other.epoch;
	}
};

struct ShadowDrawObservation {
	ShadowListIdentity list;
	PrivatePipelineIdentity live;
	SurfaceFacts surface;
	uint32_t surface_index = UINT32_MAX;
	RID bound_pipeline;
	int32_t ordinal = -1;
};

// All calls, including cache retirement, are serialized on the render thread.
// Both caches and their ShaderData must outlive this non-owning attempt.
class ShadowSubmissionOwner {
public:
	using Identities = std::array<PrivatePipelineIdentity, 2>;

private:
	enum class Stage { FRESH, ADMITTED, RECORDING, ALLOCATED, CLOSED };
	Stage stage = Stage::FRESH;
	ShadowReadiness readiness;
	const std::array<const ShadowPipelineCache *, 2> caches;
	const PassContext *context = nullptr;
	Identities held{};
	ShadowListIdentity list;
	std::array<int32_t, 2> ordinals{ -1, -1 };
	uint32_t count = 0;
	int32_t command = -1;

	bool reject() {
		cancel();
		return false;
	}

	bool current() const {
		for (uint32_t i = 0; i < 2; ++i) {
			const auto receipt = caches[i]->lookup(held[i]);
			if (!receipt || receipt->pipeline != context->facts.surfaces[i].pipeline) {
				return false;
			}
		}
		return true;
	}

	// PipelineObservation omits owner generation. Require the actual creation
	// receipt for the held identity and compare the supplied pair against it.
	// ShadowReadiness also compares the requested and created keys in the pair.
	bool matches_pair(const Preflight &p_facts, const PipelinePair &p_pair) const {
		if (p_pair.count != 2) {
			return false;
		}
		for (uint32_t i = 0; i < 2; ++i) {
			const auto receipt = caches[i]->lookup(held[i]);
			const auto &entry = p_pair.entries[i];
			if (!receipt || receipt->pipeline != p_facts.surfaces[i].pipeline ||
					receipt->pipeline != entry.creation_pipeline || receipt->identity.shader != entry.creation_shader ||
					receipt->identity.variant != entry.shader_version || receipt->identity.input_mask != entry.input_mask) {
				return false;
			}
			const auto &a = receipt->identity.key;
			const auto &b = entry.created;
			if (a.vertex_format_id != b.vertex_format_id || a.framebuffer_format_id != b.framebuffer_format_id ||
					a.cull_mode != b.cull_mode || a.primitive_type != b.primitive_type || a.version != b.version ||
					a.color_pass_flags != b.color_pass_flags || a.wireframe != b.wireframe || a.ubershader != b.ubershader ||
					a.shader_specialization.packed_0 != b.shader_specialization.packed_0 ||
					a.shader_specialization.packed_1 != b.shader_specialization.packed_1 ||
					a.shader_specialization.packed_2 != b.shader_specialization.packed_2) {
				return false;
			}
		}
		return true;
	}

public:
	ShadowSubmissionOwner(const Scope &p_scope, const ShadowPipelineCache &p_first, const ShadowPipelineCache &p_second) :
			readiness(p_scope), caches{ &p_first, &p_second } {}
	ShadowSubmissionOwner(const ShadowSubmissionOwner &) = delete;
	ShadowSubmissionOwner &operator=(const ShadowSubmissionOwner &) = delete;

	void cancel() {
		stage = Stage::CLOSED;
		readiness.cancel();
		context = nullptr;
	}

	// Borrow only for this synchronous submission. Never retain after cancellation.
	[[nodiscard]] const PassContext *consume(const Preflight &p_facts, const PipelinePair &p_pair, const Identities &p_held) {
		if (stage != Stage::FRESH || (p_held[0].owner == p_held[1].owner) != (caches[0] == caches[1])) {
			cancel();
			return nullptr;
		}
		held = p_held;
		if (!matches_pair(p_facts, p_pair)) {
			cancel();
			return nullptr;
		}
		context = readiness.consume(p_facts, p_pair);
		if (!context || !current()) {
			cancel();
			return nullptr;
		}
		stage = Stage::ADMITTED;
		return context;
	}

	[[nodiscard]] bool open(const ShadowListIdentity &p_list) {
		if (stage != Stage::ADMITTED || !current() || !context->scope.camera.matches(p_list.camera) ||
				p_list.framebuffer != context->facts.label_framebuffer || !p_list.token || !p_list.epoch ||
				p_list.list != (int64_t(RD::ID_TYPE_DRAW_LIST) << RD::ID_BASE_SHIFT)) {
			return reject();
		}
		list = p_list;
		stage = Stage::RECORDING;
		return true;
	}

	[[nodiscard]] bool observe_draw(const ShadowDrawObservation &p_draw) {
		if (stage != Stage::RECORDING || count >= 2 || !list.matches(p_draw.list) || !current() ||
				p_draw.ordinal < 0 || (count && (p_draw.ordinal <= ordinals[0] || p_draw.ordinal - ordinals[0] != 1)) ||
				!caches[count]->binding(held[count], p_draw.live, context->facts.surfaces[count],
						p_draw.surface, p_draw.surface_index, p_draw.bound_pipeline)) {
			return reject();
		}
		ordinals[count++] = p_draw.ordinal;
		return true;
	}

	// Only the graph allocation event at list end supplies this index.
	[[nodiscard]] bool allocated(const ShadowListIdentity &p_list, int32_t p_command) {
		if (stage != Stage::RECORDING || count != 2 || !list.matches(p_list) || p_command < 0 || !current()) {
			return reject();
		}
		command = p_command;
		stage = Stage::ALLOCATED;
		return true;
	}

	// Require a separate sealed-list receipt and independently refreshed
	// generation identities. Neither a copied pair nor an ordinal is a lease.
	[[nodiscard]] bool confirm(const ShadowListIdentity &p_list, const OpaqueSubmission &p_submission, const Identities &p_live) {
		if (stage != Stage::ALLOCATED || !list.matches(p_list) || !p_submission.sealed ||
				p_submission.epoch != list.epoch || p_submission.command != command ||
				p_submission.ordinals != ordinals || !current() ||
				!matches_pair(p_submission.facts, p_submission.bindings)) {
			return reject();
		}
		for (uint32_t i = 0; i < 2; ++i) {
			const auto &entry = p_submission.bindings.entries[i];
			if (!caches[i]->binding(held[i], p_live[i], context->facts.surfaces[i],
						p_submission.facts.surfaces[i], entry.surface_index, entry.pipeline)) {
				return reject();
			}
		}
		const bool confirmed = readiness.confirm(p_submission) && current();
		cancel();
		return confirmed;
	}
};

} // namespace RendererSceneRenderImplementation::ShadowValidation

#endif // TESTS_ENABLED && EGP_VALIDATE_FORWARD_SHADOW_LABELS
