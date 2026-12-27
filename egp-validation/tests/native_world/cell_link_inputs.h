#pragma once

#include "cell_cases.h"
#include "core/egp_world/authoring_reference.h"
#include "core/egp_world/level_transition.h"

#include <cstdint>
#include <optional>
#include <vector>

namespace egp::native_world_test::cell_link_inputs {

namespace f = cell_cases;

inline const TypeDescriptor reference_id{ 41, "deferred.target", 1, ValueKind::StableId };
inline const TypeDescriptor opaque{ 42, "deferred.number", 1, ValueKind::StableId };

inline bool register_types(TypeRegistry &types) {
	if (types.register_type(opaque) != RegistrationResult::Added ||
			types.register_type(reference_id) != RegistrationResult::Added || !types.freeze()) {
		return false;
	}
	const auto *link = types.find(reference_id.id);
	const auto *number = types.find(opaque.id);
	return link && *link == reference_id && number && *number == opaque;
}

struct Endpoints {
	documents::Pin entry;
	documents::AuthoringReference source;
	documents::AuthoringReference target;
	documents::AuthoringReference substituted;
};

inline std::optional<Endpoints> endpoints(const documents::Draft &draft) {
	using namespace documents;
	const auto entry = draft.scene().entry;
	const auto source = capture_authoring_reference(draft, Key{ f::instance, { Placement{ 1 } }, Object{ 2 } });
	const auto target = capture_authoring_reference(draft, Key{ f::instance, { Placement{ 2 } }, Object{ 2 } });
	const auto west = draft.member(f::west_child), east = draft.member(f::east_child);
	if (entry.doc != Doc{ 1 } || entry.revision != 1 || !source || !target ||
			source->level != entry.doc || source->id != f::west_child || source->cell != f::west ||
			target->level != entry.doc || target->id != f::east_child || target->cell != f::east ||
			!west || west->placed_root != f::west_root || !east || east->placed_root != f::east_root) {
		return std::nullopt;
	}
	// Change only the placement. The key is real but identifies 11, while the claim still says 13.
	auto substituted = *target;
	substituted.key.path = source->key.path;
	if (draft.id(substituted.key) != f::west_child) {
		return std::nullopt;
	}
	return Endpoints{ entry, *source, *target, substituted };
}

// Enable the opaque twin in a second control to isolate descriptor rejection from switch rejection.
inline ComponentSnapshot seeds(ComponentSwitch number = ComponentSwitch{ false }) {
	return {
		{ reference_id, { { f::west_child, StableId{ 13 } } } },
		{ opaque, { { f::west_child, StableId{ 13 }, number } } },
	};
}

inline bool source_intact(LevelTransition &level, Handle source, ComponentSwitch number = ComponentSwitch{ false }) {
	const auto *world = level.world();
	const auto *cells = level.cells();
	const auto *store = level.components();
	return world && cells && store && world->alive(source) && world->find(f::west_child) == source &&
			f::owns(*cells, f::west_child, f::west_root, f::west) && world->id(world->parent(source)) == f::west_root &&
			store->find(source, reference_id.id) == ComponentValue{ StableId{ 13 } } &&
			store->activation(source, reference_id.id) == ComponentSwitch{ true } &&
			store->find(source, opaque.id) == ComponentValue{ StableId{ 13 } } &&
			store->activation(source, opaque.id) == number;
}

// Physical observations only. The caller must separately establish qualified unload and policy.
inline bool absent(LevelTransition &level, const std::vector<StableId> &expected_retired) {
	const auto *world = level.world();
	const auto *cells = level.cells();
	return world && cells && !cells->active(f::east) && !cells->member(f::east_root) &&
			!cells->member(f::east_child) && world->find(f::east_root) == Handle{} &&
			world->find(f::east_child) == Handle{} && world->retired_ids() == expected_retired;
}

inline bool target_matches(LevelTransition &level, Handle resolved) {
	const auto *world = level.world();
	const auto *cells = level.cells();
	return world && cells && world->alive(resolved) && world->find(f::east_child) == resolved &&
			world->id(world->parent(resolved)) == f::east_root && world->retired_ids().empty() &&
			f::owns(*cells, f::east_root, f::east_root, f::east) && f::owns(*cells, f::east_child, f::east_root, f::east);
}

inline bool fresh_target(LevelTransition &level, Handle previous, Handle resolved, std::uint64_t expected_epoch) {
	return previous != Handle{} && previous != resolved && resolved.epoch == expected_epoch &&
			target_matches(level, resolved) && !level.world()->alive(previous);
}

} // namespace egp::native_world_test::cell_link_inputs
