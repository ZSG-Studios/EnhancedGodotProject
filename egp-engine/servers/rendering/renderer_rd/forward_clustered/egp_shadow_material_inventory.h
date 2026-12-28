#pragma once

#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)

#include "egp_shadow_validation.h"

namespace RendererSceneRenderImplementation::ShadowValidation {

// Trusted, independently prepared content identities. Zero denotes missing.
// compiler_input covers source revision, sections, uniforms, stage globals,
// defines and effective macros. material includes parameters and bindings.
struct ShadowMaterialInput {
	using Digest = std::array<uint8_t, 32>;
	Digest compiler_input{};
	Digest material{};

	bool valid() const {
		return compiler_input != Digest{} && material != Digest{};
	}

	bool matches(const ShadowMaterialInput &p_other) const {
		return compiler_input == p_other.compiler_input && material == p_other.material;
	}
};

// Role order is independent of draw order. No runtime RIDs in this manifest.
struct ShadowMaterialManifest {
	ShadowMaterialInput receiver;
	ShadowMaterialInput caster;
	ShadowMaterialInput::Digest recipe{}; // Template, dependency closure and build configuration.
	uint64_t generation = 0;
	uint32_t version_count = 0;
	bool sealed_editor_test = false;
	bool private_group_checked = false;

	bool valid() const {
		return sealed_editor_test && private_group_checked && generation && recipe != ShadowMaterialInput::Digest{} &&
				receiver.valid() && caster.valid() && receiver.material != caster.material &&
				version_count == (receiver.compiler_input == caster.compiler_input ? 1u : 2u);
	}
};

struct ShadowMaterialBinding {
	Producer owner;
	ShadowMaterialInput input;
	RID mesh_material;
	RID effective_material;
	uint64_t material_generation = 0;
	uint64_t shader_generation = 0;
	uint32_t surface_index = UINT32_MAX;
	Observed surface_override = Observed::UNKNOWN;
	Observed instance_override = Observed::UNKNOWN;
	Observed overlay = Observed::UNKNOWN;
	Observed next_pass = Observed::UNKNOWN;
	Observed fallback = Observed::UNKNOWN;

	bool matches(const Producer &p_expected, const ShadowMaterialInput &p_input) const {
		return p_expected.matches(owner) && input.matches(p_input) && surface_index == 0 &&
				mesh_material == owner.material && effective_material == mesh_material &&
				material_generation && shader_generation && surface_override == Observed::DISABLED &&
				instance_override == Observed::DISABLED && overlay == Observed::DISABLED &&
				next_pass == Observed::DISABLED && fallback == Observed::DISABLED;
	}
};

struct ShadowMaterialObservation {
	CameraScope camera;
	ShadowMaterialInput::Digest recipe{};
	uint64_t generation = 0;
	uint64_t device_generation = 0;
	uint64_t specialization_generation = 0;
	uint32_t count = 0;
	std::array<ShadowMaterialBinding, 2> draws{};
};

// Single render-thread attempt. A match establishes metadata continuity
// only. This object never creates shaders or authorizes generation.
class ShadowMaterialInventory {
	const ShadowMaterialManifest manifest;
	ShadowMaterialObservation held{};
	enum class Stage { FRESH, BOUND, RETIRED };
	Stage stage = Stage::FRESH;

	bool reject() {
		retire();
		return false;
	}

	bool eligible(const ShadowMaterialObservation &p_live) const {
		return p_live.count == 2 && p_live.generation == manifest.generation && p_live.recipe == manifest.recipe &&
				p_live.device_generation && p_live.specialization_generation;
	}

public:
	static constexpr bool generation_enabled = false;

	explicit ShadowMaterialInventory(const ShadowMaterialManifest &p_manifest) :
			manifest(p_manifest) {}
	ShadowMaterialInventory(const ShadowMaterialInventory &) = delete;
	ShadowMaterialInventory &operator=(const ShadowMaterialInventory &) = delete;

	[[nodiscard]] bool bind(const Scope &p_arm, const ShadowMaterialObservation &p_live) {
		const Producer &r = p_arm.receiver;
		const Producer &c = p_arm.caster;
		const auto &a = p_live.draws[0];
		const auto &b = p_live.draws[1];
		if (stage != Stage::FRESH || !manifest.valid() || !eligible(p_live) || !p_arm.camera.matches(p_live.camera) ||
				r.instance == c.instance || r.object == c.object || r.mesh == c.mesh || r.material == c.material ||
				!((a.matches(r, manifest.receiver) && b.matches(c, manifest.caster)) ||
						(a.matches(c, manifest.caster) && b.matches(r, manifest.receiver)))) {
			return reject();
		}
		held = p_live;
		stage = Stage::BOUND;
		return true;
	}

	[[nodiscard]] bool recheck(const ShadowMaterialObservation &p_live) {
		if (stage != Stage::BOUND || !eligible(p_live) || !held.camera.matches(p_live.camera) ||
				held.device_generation != p_live.device_generation ||
				held.specialization_generation != p_live.specialization_generation) {
			return reject();
		}
		for (uint32_t i = 0; i < 2; ++i) {
			const auto &before = held.draws[i];
			const auto &now = p_live.draws[i];
			if (!now.matches(before.owner, before.input) || now.material_generation != before.material_generation ||
					now.shader_generation != before.shader_generation) {
				return reject();
			}
		}
		return true;
	}

	void retire() {
		stage = Stage::RETIRED;
		held = {};
	}
};

} // namespace RendererSceneRenderImplementation::ShadowValidation

#endif // TESTS_ENABLED && EGP_VALIDATE_FORWARD_SHADOW_LABELS
