#include <cstdio>
#include <cstdlib>

#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS) && defined(TOOLS_ENABLED)

#include "forward_shadow_material_cases.h"
#include "servers/rendering/renderer_rd/forward_clustered/egp_shadow_private_proof.h"

#include <cstddef>
#include <utility>

namespace {

using namespace RendererSceneRenderImplementation::ShadowValidation;
namespace materials = egp::shadow::material_cases;

static_assert(!ShadowMaterialInventory::generation_enabled && !ShadowPrivateProof::activation_enabled);

bool check_owner_metadata(bool shared, bool caster_first) {
	const auto scope = materials::arm(Phase::ON);
	const auto manifest = materials::expected(shared);
	const auto rows = materials::observe(scope.camera, shared, caster_first);

	// Addresses and RIDs are equality tokens only. No shader object exists.
	std::max_align_t stock{}, separate{}, replacement{};
	using Stock = const SceneForwardClusteredShaderRD *;
	using Private = const SceneForwardClusteredValidationShaderRD *;
	ShadowPrivateShaderPair pair;
	pair.stock_owner = static_cast<Stock>(static_cast<const void *>(&stock));
	pair.private_owner = static_cast<Private>(static_cast<const void *>(&separate));
	pair.private_generation = 71;
	pair.camera = rows.camera;
	pair.inventory_generation = rows.generation;
	pair.device_generation = rows.device_generation;
	pair.specialization_generation = rows.specialization_generation;
	pair.recipe = rows.recipe;
	pair.resolved_header = materials::identity(72);
	pair.abi = 1;
	pair.variant_count = 1;
	pair.version_count = manifest.version_count;
	for (unsigned i = 0; i < 2; ++i) {
		const auto &row = rows.draws[i];
		const unsigned role = row.owner.matches(scope.receiver) ? 0 : 1;
		const unsigned version = shared ? 0 : role;
		pair.draws[i] = { row.owner, row.input, row.material_generation, row.shader_generation,
			RID::from_uint64(100 + role), RID::from_uint64(110 + role),
			RID::from_uint64(120 + version), RID::from_uint64(130 + version), 0, 7 };
	}

	ShadowPrivateProof proof(manifest, pair);
	const auto observed = pair;
	if (!proof.bind(scope, rows, observed) || !proof.recheck(rows, observed)) {
		return false;
	}
	proof.retire();
	if (proof.recheck(rows, observed) || proof.bind(scope, rows, observed)) {
		return false;
	}

	// Change both copies together to isolate intrinsic constraints from equality.
	const auto refuses = [&](auto change) {
		auto invalid = pair;
		change(invalid);
		ShadowPrivateProof attempt(manifest, invalid);
		return !attempt.bind(scope, rows, invalid);
	};
	if (!refuses([](auto &p) { p.stock_owner = nullptr; }) ||
			!refuses([](auto &p) { p.private_owner = nullptr; }) ||
			!refuses([&](auto &p) { p.private_owner = static_cast<Private>(static_cast<const void *>(&stock)); }) ||
			!refuses([](auto &p) { p.draws[0].private_version = p.draws[1].stock_shader; }) ||
			!refuses([](auto &p) { p.draws[1].private_shader = p.draws[0].private_version; }) ||
			!refuses([](auto &p) { p.draws[0].local_variant = 50; }) ||
			!refuses([](auto &p) { p.resolved_header = {}; }) ||
			!refuses([](auto &p) { std::swap(p.draws[0], p.draws[1]); }) ||
			!refuses([&](auto &p) { p.version_count = shared ? 2 : 1; }) ||
			!refuses([&](auto &p) { p.draws[1].private_version = shared ? RID::from_uint64(141) : p.draws[0].private_version; }) ||
			!refuses([&](auto &p) { p.draws[1].private_shader = shared ? RID::from_uint64(142) : p.draws[0].private_shader; }) ||
			(shared && !refuses([](auto &p) { ++p.draws[1].vertex_mask; })) ||
			(!shared && !refuses([](auto &p) { p.draws[0].private_version = p.draws[1].stock_version; }))) {
		return false;
	}

	// One changed observation spends the attempt even if the original returns.
	const auto stale = [&](auto change) {
		auto changed = observed;
		change(changed);
		ShadowPrivateProof attempt(manifest, pair);
		return attempt.bind(scope, rows, observed) && !attempt.recheck(rows, changed) &&
				!attempt.recheck(rows, observed) && !attempt.bind(scope, rows, observed);
	};
	return stale([&](auto &p) { p.private_owner = static_cast<Private>(static_cast<const void *>(&replacement)); }) &&
			stale([](auto &p) { ++p.private_generation; }) &&
			stale([](auto &p) { ++p.draws[0].material_generation; }) &&
			stale([](auto &p) { ++p.draws[1].stock_shader_generation; }) &&
			stale([](auto &p) { p.draws[0].local_variant = 50; }) &&
			stale([](auto &p) { ++p.resolved_header.back(); });
}

} // namespace

int main() {
	bool passed = run_forward_shadow_material_cases();
	for (bool shared : { false, true }) {
		for (bool caster_first : { false, true }) {
			passed = check_owner_metadata(shared, caster_first) && passed;
		}
	}
	std::puts(passed ? "forward_shadow_owner_metadata: PASS" : "forward_shadow_owner_metadata: FAIL");
	return passed ? EXIT_SUCCESS : EXIT_FAILURE;
}

#else

int main() {
	std::puts("forward_shadow_owner_metadata: GUARD_EXCLUDED");
	return EXIT_FAILURE;
}

#endif
