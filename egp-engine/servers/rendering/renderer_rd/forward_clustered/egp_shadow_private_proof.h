#pragma once

#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS) && defined(TOOLS_ENABLED)

#include "egp_shadow_material_inventory.h"

// Generated global types. Neither header nor any shader instance is required
// to declare this metadata contract. Identity pointers are never dereferenced.
class SceneForwardClusteredShaderRD;
class SceneForwardClusteredValidationShaderRD;

namespace RendererSceneRenderImplementation::ShadowValidation {

// Per surface, in observed draw order. Stock material and private shader
// generations are independent domains, even when their counters coincide.
struct ShadowPrivateShaderBinding {
	Producer producer;
	ShadowMaterialInput input;
	uint64_t material_generation = 0;
	uint64_t stock_shader_generation = 0;
	RID stock_version;
	RID stock_shader;
	RID private_version;
	RID private_shader;
	uint16_t local_variant = UINT16_MAX;
	uint64_t vertex_mask = 0;

	bool matches(const ShadowMaterialBinding &p_material, const ShadowPrivateShaderBinding &p_live) const {
		return p_material.matches(producer, input) && producer.matches(p_live.producer) && input.matches(p_live.input) &&
				material_generation == p_material.material_generation && material_generation == p_live.material_generation &&
				stock_shader_generation == p_material.shader_generation && stock_shader_generation == p_live.stock_shader_generation &&
				stock_version.is_valid() && stock_version == p_live.stock_version &&
				stock_shader.is_valid() && stock_shader == p_live.stock_shader &&
				private_version.is_valid() && private_version == p_live.private_version &&
				private_shader.is_valid() && private_shader == p_live.private_shader &&
				local_variant == 0 && p_live.local_variant == 0 && vertex_mask && vertex_mask == p_live.vertex_mask;
	}
};

// A creation receipt and a separately observed live lookup must agree.
// The private owner has exactly one local variant, irrespective of the
// number of material versions. No shared ShaderData index is accepted.
struct ShadowPrivateShaderPair {
	const SceneForwardClusteredShaderRD *stock_owner = nullptr;
	const SceneForwardClusteredValidationShaderRD *private_owner = nullptr;
	uint64_t private_generation = 0;
	CameraScope camera;
	uint64_t inventory_generation = 0;
	uint64_t device_generation = 0;
	uint64_t specialization_generation = 0;
	ShadowMaterialInput::Digest recipe{};
	ShadowMaterialInput::Digest resolved_header{};
	uint32_t abi = 0;
	uint32_t variant_count = 0;
	uint32_t version_count = 0;
	std::array<ShadowPrivateShaderBinding, 2> draws{};

private:
	friend class ShadowPrivateProof;
	bool matches(const ShadowMaterialObservation &p_materials, const ShadowPrivateShaderPair &p_live) const {
		if (!stock_owner || !private_owner || static_cast<const void *>(stock_owner) == static_cast<const void *>(private_owner) ||
				stock_owner != p_live.stock_owner || private_owner != p_live.private_owner ||
				!private_generation || private_generation != p_live.private_generation ||
				!camera.matches(p_materials.camera) || !camera.matches(p_live.camera) ||
				device_generation != p_materials.device_generation || device_generation != p_live.device_generation ||
				specialization_generation != p_materials.specialization_generation ||
				specialization_generation != p_live.specialization_generation ||
				inventory_generation != p_materials.generation || inventory_generation != p_live.inventory_generation ||
				recipe != p_materials.recipe || recipe != p_live.recipe ||
				resolved_header == ShadowMaterialInput::Digest{} || resolved_header != p_live.resolved_header ||
				abi != 1 || p_live.abi != 1 || variant_count != 1 || p_live.variant_count != 1 ||
				version_count != p_live.version_count) {
			return false;
		}
		for (uint32_t i = 0; i < 2; ++i) {
			const auto &binding = draws[i];
			if (!binding.matches(p_materials.draws[i], p_live.draws[i])) {
				return false;
			}
			for (const auto &other : draws) {
				if (binding.private_version == other.private_shader || binding.stock_version == other.stock_shader) {
					return false;
				}
				if (binding.private_version == other.stock_version || binding.private_shader == other.stock_shader ||
						binding.private_version == other.stock_shader || binding.private_shader == other.stock_version) {
					return false;
				}
			}
		}
		const auto &a = draws[0];
		const auto &b = draws[1];
		const bool shared = a.input.compiler_input == b.input.compiler_input;
		return version_count == (shared ? 1u : 2u) && (a.private_version == b.private_version) == shared &&
				(a.private_shader == b.private_shader) == shared && (!shared || a.vertex_mask == b.vertex_mask);
	}
};

// Single render-thread attempt. The caller pins both owners and resources
// through retirement. Matching metadata never enables generation or drawing.
class ShadowPrivateProof {
	ShadowMaterialInventory inventory;
	const ShadowPrivateShaderPair created;
	bool bound = false;

	bool reject() {
		retire();
		return false;
	}

public:
	static constexpr bool activation_enabled = false;

	ShadowPrivateProof(const ShadowMaterialManifest &p_manifest, const ShadowPrivateShaderPair &p_created) :
			inventory(p_manifest), created(p_created) {}

	[[nodiscard]] bool bind(const Scope &p_arm, const ShadowMaterialObservation &p_materials, const ShadowPrivateShaderPair &p_live) {
		if (!inventory.bind(p_arm, p_materials) || !created.matches(p_materials, p_live)) {
			return reject();
		}
		bound = true;
		return true;
	}

	[[nodiscard]] bool recheck(const ShadowMaterialObservation &p_materials, const ShadowPrivateShaderPair &p_live) {
		if (!bound || !inventory.recheck(p_materials) || !created.matches(p_materials, p_live)) {
			return reject();
		}
		return true;
	}

	void retire() {
		bound = false;
		inventory.retire();
	}
};

} // namespace RendererSceneRenderImplementation::ShadowValidation

#endif // TESTS_ENABLED && EGP_VALIDATE_FORWARD_SHADOW_LABELS && TOOLS_ENABLED
