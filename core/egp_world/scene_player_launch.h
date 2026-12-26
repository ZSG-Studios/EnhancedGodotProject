#pragma once

#include "scene_export_entry.h"
#include "standalone.h"

#include <algorithm>
#include <optional>
#include <utility>

namespace egp::documents {

// Value observation at startup. Query the owning session for later ticks.
struct ScenePlayerLaunch {
	StableId picked;
	BehaviorObservation player;
};

// The pick identifies the requested actor. All authored players must bind.
// A failed preflight leaves the session untouched. Once startup begins the
// ordinary one-attempt Standalone contract applies.
[[nodiscard]] inline std::optional<ScenePlayerLaunch> launch_scene_player(
		Standalone &session, const SceneExportEntry &entry, const CookedScene &product,
		const SceneRoles &expected_roles, const Key &expected_actor, RuntimeConfig config) {
	const auto *data = entry.get();
	if (session.running() || !data || !entry.matches(product, expected_roles)) {
		return std::nullopt;
	}
	const auto picked = data->picked;
	const auto row = std::lower_bound(data->rows.begin(), data->rows.end(), picked,
			[](const SceneExportRow &value, StableId id) { return value.id < id; });
	if (row == data->rows.end() || row->id != picked || row->key < expected_actor || expected_actor < row->key) {
		return std::nullopt;
	}

	const auto *issued = data->product.get();
	const auto node = std::find_if(issued->nodes.begin(), issued->nodes.end(),
			[picked](const CookedNode &value) { return value.id == picked; });
	if (node == issued->nodes.end() || node->binding.role != SceneNodeRole::behavior_player ||
			node->binding.key < row->key || row->key < node->binding.key) {
		return std::nullopt;
	}

	if (!session.start_cooked_with_players(data->product, std::move(config))) {
		return std::nullopt;
	}
	const auto player = session.player(picked);
	const auto *world = session.world();
	if (session.cooked_scene() != issued || session.role(picked) != &*node || !player || player->last_tick != 0 ||
			!world || !world->alive(player->actor) || world->find(picked) != player->actor) {
		session.stop();
		return std::nullopt;
	}
	return ScenePlayerLaunch{ picked, *player };
}

} // namespace egp::documents
