#pragma once

#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS) && defined(TOOLS_ENABLED)

#include "core/templates/rid.h"
#include "servers/rendering/rendering_device_commons.h"

#include <thirdparty/spirv-reflect/spirv_reflect.h>

#include <array>
#include <cstdint>
#include <optional>
#include <string_view>

namespace RendererSceneRenderImplementation::ShadowValidation {

// Issued by the isolated compile owner. Module-local IDs are meaningful
// only within this fresh attempt. Index is not exposed by the descriptor.
struct ShadowOutputSelection {
	uint64_t attempt = 0;
	uint64_t private_generation = 0;
	RID private_version;
	uint16_t local_variant = UINT16_MAX;
	uint32_t entry_id = 0;
	std::array<uint32_t, 2> variable_ids{}; // Indexed by actual location.
	bool selected_main = false;
	bool single_source_verified = false;
	bool fresh_compile = false;

	bool matches(const ShadowOutputSelection &p_live) const {
		return attempt && attempt == p_live.attempt && private_generation && private_generation == p_live.private_generation &&
				private_version.is_valid() && private_version == p_live.private_version &&
				local_variant == 0 && p_live.local_variant == 0 && fresh_compile && p_live.fresh_compile &&
				selected_main && p_live.selected_main && entry_id && entry_id == p_live.entry_id &&
				variable_ids[0] && variable_ids[1] && variable_ids[0] != variable_ids[1] &&
				variable_ids == p_live.variable_ids && single_source_verified && p_live.single_source_verified;
	}
};

// Only value facts survive the post-reflection callback.
struct ShadowOutputRow {
	uint32_t variable_id;
	uint32_t location;
	uint32_t component;
	SpvStorageClass storage;
	int built_in;
	SpvReflectFormat format;
	SpvReflectTypeFlags flags;
	uint32_t width;
	uint32_t signedness;
	uint32_t vector_components;
	uint32_t lanes;
};

struct PendingShadowOutputs {
	ShadowOutputSelection selection;
	RenderingDeviceCommons::ShaderStage stage;
	std::array<ShadowOutputRow, 2> outputs;
};

// One synchronous inspection per attempt, including failures. This has no
// shader RID yet and cannot authorize pipeline creation or a draw.
class ShadowOutputTypes {
	using Commons = RenderingDeviceCommons;
	const ShadowOutputSelection expected;
	bool spent = false;

	static bool numeric(const SpvReflectNumericTraits &p_traits, uint32_t p_components) {
		return p_traits.scalar.width == 32 && p_traits.scalar.signedness == 0 &&
				p_traits.vector.component_count == p_components && !p_traits.matrix.column_count &&
				!p_traits.matrix.row_count && !p_traits.matrix.stride;
	}

	static bool plain(const SpvReflectInterfaceVariable &p_var) {
		const auto *type = p_var.type_description;
		if (!type || p_var.location > 1 || p_var.component != 0 || p_var.storage_class != SpvStorageClassOutput ||
				p_var.built_in != -1 || (p_var.decoration_flags & SPV_REFLECT_DECORATION_BUILT_IN) ||
				p_var.member_count || p_var.members || p_var.array.dims_count || type->traits.array.dims_count ||
				type->struct_type_description || type->member_count || type->members || type->struct_member_name) {
			return false;
		}
		const bool color = p_var.location == 0;
		const uint32_t components = color ? 4u : 0u;
		if (!numeric(p_var.numeric, components) || !numeric(type->traits.numeric, components)) {
			return false;
		}
		if (color) {
			return type->op == SpvOpTypeVector &&
					type->type_flags == (SPV_REFLECT_TYPE_FLAG_FLOAT | SPV_REFLECT_TYPE_FLAG_VECTOR) &&
					p_var.format == SPV_REFLECT_FORMAT_R32G32B32A32_SFLOAT;
		}
		return type->op == SpvOpTypeInt && type->type_flags == SPV_REFLECT_TYPE_FLAG_INT &&
				p_var.format == SPV_REFLECT_FORMAT_R32_UINT;
	}

public:
	explicit ShadowOutputTypes(const ShadowOutputSelection &p_expected) :
			expected(p_expected) {}
	ShadowOutputTypes(const ShadowOutputTypes &) = delete;
	ShadowOutputTypes &operator=(const ShadowOutputTypes &) = delete;

	void retire() { spent = true; }

	// Deduce the protected ReflectShader from the existing post hook.
	// Never retain a module, name, entry or variable pointer.
	template <typename Reflection>
	[[nodiscard]] std::optional<PendingShadowOutputs> capture(const Reflection &p_reflection, const ShadowOutputSelection &p_live) {
		if (spent) {
			return std::nullopt;
		}
		spent = true;
		const auto &stages = p_reflection.shader_stages;
		if (!expected.matches(p_live) || p_reflection.pipeline_type != Commons::PIPELINE_TYPE_RASTERIZATION ||
				p_reflection.has_multiview || p_reflection.fragment_output_mask != 3 || stages.size() != 2) {
			return std::nullopt;
		}
		const uint32_t fragment = stages[0].shader_stage == Commons::SHADER_STAGE_FRAGMENT ? 0u : 1u;
		if (stages[fragment].shader_stage != Commons::SHADER_STAGE_FRAGMENT ||
				stages[1 - fragment].shader_stage != Commons::SHADER_STAGE_VERTEX) {
			return std::nullopt;
		}
		const SpvReflectShaderModule &module = stages[fragment].module();
		if (module.entry_point_count != 1 || !module.entry_points || !module.entry_point_name ||
				std::string_view(module.entry_point_name) != "main" || module.entry_point_id != expected.entry_id ||
				module.shader_stage != SPV_REFLECT_SHADER_STAGE_FRAGMENT_BIT || module.spirv_execution_model != SpvExecutionModelFragment) {
			return std::nullopt;
		}
		const auto &entry = module.entry_points[0];
		if (!entry.name || std::string_view(entry.name) != "main" || entry.id != expected.entry_id ||
				entry.shader_stage != module.shader_stage || entry.spirv_execution_model != module.spirv_execution_model ||
				entry.output_variable_count != 2 || !entry.output_variables) {
			return std::nullopt;
		}
		PendingShadowOutputs result{ expected, stages[fragment].shader_stage, {} };
		for (uint32_t i = 0; i < 2; ++i) {
			const auto *v = entry.output_variables[i];
			if (!v || !plain(*v) || v->spirv_id != expected.variable_ids[v->location] ||
					v->spirv_id == entry.id || result.outputs[v->location].variable_id) {
				return std::nullopt;
			}
			const auto &n = v->numeric;
			result.outputs[v->location] = { v->spirv_id, v->location, v->component, v->storage_class,
				v->built_in, v->format, v->type_description->type_flags, n.scalar.width,
				n.scalar.signedness, n.vector.component_count, v->location == 0 ? 4u : 1u };
		}
		return result;
	}
};

} // namespace RendererSceneRenderImplementation::ShadowValidation

#endif // TESTS_ENABLED && EGP_VALIDATE_FORWARD_SHADOW_LABELS && TOOLS_ENABLED
