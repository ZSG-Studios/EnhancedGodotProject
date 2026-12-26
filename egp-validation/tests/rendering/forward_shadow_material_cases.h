#pragma once

#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)

#include "servers/rendering/renderer_rd/forward_clustered/egp_shadow_material_inventory.h"

#include <initializer_list>
#include <type_traits>
#include <utility>

namespace egp::shadow::material_cases {

using namespace RendererSceneRenderImplementation::ShadowValidation;

static_assert(!ShadowMaterialInventory::generation_enabled);
static_assert(!std::is_copy_constructible_v<ShadowMaterialInventory>);
static_assert(!std::is_move_constructible_v<ShadowMaterialInventory>);

inline ShadowMaterialInput::Digest identity(uint8_t value) {
	ShadowMaterialInput::Digest result{};
	result.back() = value;
	return result;
}

// Authored expectations and observed rows are separate values. These IDs
// are inert tokens and are never passed to a resource owner.
inline ShadowMaterialManifest expected(bool shared) {
	return { { identity(1), identity(11) }, { identity(shared ? 1 : 2), identity(12) },
		identity(30), 40, shared ? 1u : 2u, true, true };
}

inline Scope arm(Phase phase) {
	return {
		{ 7, 41, 120, 3, 981, RID::from_uint64(11), RID::from_uint64(12), RID::from_uint64(13),
				ObjectID(uint64_t{ 201 }), ObjectID(uint64_t{ 202 }), phase, 0 },
		{ RID::from_uint64(21), ObjectID(uint64_t{ 301 }), RID::from_uint64(22), RID::from_uint64(23) },
		{ RID::from_uint64(31), ObjectID(uint64_t{ 302 }), RID::from_uint64(32), RID::from_uint64(33) },
	};
}

inline ShadowMaterialObservation observe(const CameraScope &camera, bool shared, bool caster_first) {
	constexpr auto off = Observed::DISABLED;
	ShadowMaterialObservation live;
	live.camera = camera;
	live.recipe = identity(30);
	live.generation = 40;
	live.device_generation = 50;
	live.specialization_generation = 60;
	live.count = 2;
	live.draws[caster_first ? 1 : 0] = {
		{ RID::from_uint64(21), ObjectID(uint64_t{ 301 }), RID::from_uint64(22), RID::from_uint64(23) },
		{ identity(1), identity(11) }, RID::from_uint64(23), RID::from_uint64(23),
		101, 201, 0, off, off, off, off, off
	};
	live.draws[caster_first ? 0 : 1] = {
		{ RID::from_uint64(31), ObjectID(uint64_t{ 302 }), RID::from_uint64(32), RID::from_uint64(33) },
		{ identity(shared ? 1 : 2), identity(12) }, RID::from_uint64(33), RID::from_uint64(33),
		102, shared ? 201u : 202u, 0, off, off, off, off, off
	};
	return live;
}

inline bool exercise(Phase phase, bool shared, bool caster_first) {
	const Scope scope = arm(phase);
	const auto manifest = expected(shared);
	const auto live = observe(scope.camera, shared, caster_first);
	auto source = manifest;
	ShadowMaterialInventory inventory(source);
	source = {};
	auto initial = live;
	if (!inventory.bind(scope, initial)) {
		return false;
	}
	initial = {};
	if (!inventory.recheck(observe(scope.camera, shared, caster_first)) || !inventory.recheck(live)) {
		return false;
	}
	inventory.retire();
	if (inventory.recheck(live) || inventory.bind(scope, live)) {
		return false;
	}

	ShadowMaterialInventory early(manifest), premature(manifest), duplicate(manifest);
	early.retire();
	if (early.bind(scope, live) || premature.recheck(live) || premature.bind(scope, live) ||
			!duplicate.bind(scope, live) || duplicate.bind(scope, live) || duplicate.recheck(live)) {
		return false;
	}

	const auto invalid_manifest = [&](auto change) {
		auto bad = manifest;
		change(bad);
		ShadowMaterialInventory attempt(bad);
		return !bad.valid() && !attempt.bind(scope, live);
	};
	if (!invalid_manifest([](auto &m) { m.sealed_editor_test = false; }) ||
			!invalid_manifest([](auto &m) { m.private_group_checked = false; }) ||
			!invalid_manifest([](auto &m) { m.generation = 0; }) ||
			!invalid_manifest([](auto &m) { m.recipe = {}; }) ||
			!invalid_manifest([](auto &m) { m.version_count = 0; }) ||
			!invalid_manifest([&](auto &m) { m.version_count = shared ? 2u : 1u; }) ||
			!invalid_manifest([](auto &m) { m.receiver.compiler_input = {}; }) ||
			!invalid_manifest([](auto &m) { m.caster.material = {}; }) ||
			!invalid_manifest([](auto &m) { m.caster.material = m.receiver.material; })) {
		return false;
	}

	// A generation change can be legal for a new attempt but never for a
	// previously bound one. A failed check must also reject a corrected retry.
	const auto stale = [&](auto change) {
		ShadowMaterialInventory attempt(manifest);
		auto later = live;
		change(later);
		return attempt.bind(scope, live) && !attempt.recheck(later) && !attempt.recheck(live);
	};
	const auto refuses = [&](auto change) {
		ShadowMaterialInventory attempt(manifest);
		auto bad = live;
		change(bad);
		return !attempt.bind(scope, bad) && !attempt.bind(scope, live) && stale(change);
	};
	if (!refuses([](auto &o) { o.count = 1; }) || !refuses([](auto &o) { o.count = 3; }) ||
			!refuses([](auto &o) { o.recipe = {}; }) || !refuses([](auto &o) { ++o.generation; }) ||
			!refuses([](auto &o) { ++o.camera.frame; }) || !refuses([](auto &o) { ++o.camera.draw_token; }) ||
			!refuses([](auto &o) { o.camera.phase = Phase::UNKNOWN; }) ||
			!refuses([&](auto &o) { o.camera.phase = phase == Phase::ON ? Phase::OFF : Phase::ON; }) ||
			!refuses([](auto &o) { o.device_generation = 0; }) ||
			!refuses([](auto &o) { o.specialization_generation = 0; }) ||
			!refuses([](auto &o) { o.draws[1] = o.draws[0]; }) ||
			!refuses([](auto &o) { std::swap(o.draws[0].input, o.draws[1].input); }) ||
			!stale([](auto &o) { std::swap(o.draws[0], o.draws[1]); }) ||
			!stale([](auto &o) { ++o.device_generation; }) ||
			!stale([](auto &o) { ++o.specialization_generation; })) {
		return false;
	}

	using Binding = ShadowMaterialBinding;
	for (uint32_t i = 0; i < 2; ++i) {
		for (auto field : { &Binding::material_generation, &Binding::shader_generation }) {
			if (!refuses([&](auto &o) { o.draws[i].*field = 0; }) ||
					!stale([&](auto &o) { ++(o.draws[i].*field); })) {
				return false;
			}
		}
		for (auto field : { &Binding::surface_override, &Binding::instance_override, &Binding::overlay,
					 &Binding::next_pass, &Binding::fallback }) {
			for (auto state : { Observed::UNKNOWN, Observed::ENABLED }) {
				if (!refuses([&](auto &o) { o.draws[i].*field = state; })) {
					return false;
				}
			}
		}
		if (!refuses([&](auto &o) { o.draws[i].surface_index = 1; }) ||
				!refuses([&](auto &o) { o.draws[i].mesh_material = o.draws[1 - i].mesh_material; }) ||
				!refuses([&](auto &o) { o.draws[i].effective_material = o.draws[1 - i].effective_material; }) ||
				!refuses([&](auto &o) { o.draws[i].owner.object = o.draws[1 - i].owner.object; }) ||
				!refuses([&](auto &o) { o.draws[i].input.compiler_input = identity(99); }) ||
				!refuses([&](auto &o) { o.draws[i].input.material = identity(99); })) {
			return false;
		}
	}
	return true;
}

} // namespace egp::shadow::material_cases

inline bool run_forward_shadow_material_cases() {
	using RendererSceneRenderImplementation::ShadowValidation::Phase;
	for (Phase phase : { Phase::OFF, Phase::ON, Phase::RESTORED }) {
		for (bool shared : { false, true }) {
			for (bool caster_first : { false, true }) {
				if (!egp::shadow::material_cases::exercise(phase, shared, caster_first)) {
					return false;
				}
			}
		}
	}
	return true;
}

#endif // TESTS_ENABLED && EGP_VALIDATE_FORWARD_SHADOW_LABELS
