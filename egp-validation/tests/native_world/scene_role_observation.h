#pragma once

#include "core/egp_world/documents.h"

#include <optional>
#include <set>
#include <string>
#include <string_view>
#include <vector>

namespace egp::native_world_test::scene_roles {

// Independent fixture mapping. Document object IDs are not runtime StableIds.
struct SceneIdentities {
	std::string game = "Game";
	std::string player = "Player";
	std::string tree = "tree";
	std::string sequence = "seq";
};

struct Expected {
	documents::Pin entry{};
	documents::Instance instance{};
	documents::Object game{}, player{};
	SceneIdentities identities{};
};

struct TreeId {
	std::string value;
	bool operator==(const TreeId &) const = default;
};

struct SequenceId {
	std::string value;
	bool operator==(const SequenceId &) const = default;
};

enum class NodeRole { unknown, scene_root, behavior_player };
enum class ResourceRole { behavior_tree, sequence };

struct NodeBinding {
	documents::Key key{};
	std::string identity;
	NodeRole role{};
	std::optional<TreeId> behavior_tree{};
};

struct Tree {
	TreeId identity;
	SequenceId root_task;
	std::vector<std::string> child_ids{}, override_names{};
};

struct Sequence {
	SequenceId identity;
	std::vector<std::string> child_ids{}, override_names{};
};

// Resource IDs are local to this entry. Keep all rows until cardinality and
// resolution have been checked. A duplicate must never replace another row.
struct Roles {
	documents::Pin entry{};
	documents::Instance instance{};
	std::vector<NodeBinding> nodes;
	std::vector<Tree> trees;
	std::vector<Sequence> sequences;
};

struct NodeObservation {
	std::string identity, name;
	NodeRole role;
	std::optional<std::string> parent_id, behavior_tree_id;
};

struct ResourceObservation {
	std::string identity;
	ResourceRole role;
	std::optional<std::string> root_task_id;
	std::vector<std::string> child_ids, override_names;
};

struct SceneObservation {
	std::vector<NodeObservation> nodes;
	std::vector<ResourceObservation> resources;
};

// Match Python's empty-after-strip rule on trusted UTF-8 fixture constants.
// Consume only whole whitespace literals. Never trim or normalize the ID.
inline bool blank_identity(std::string_view id) {
	static constexpr std::string_view spaces[] = {
		"\t", "\n", "\v", "\f", "\r", "\x1c", "\x1d", "\x1e", "\x1f", " ",
		"\xc2\x85", "\xc2\xa0", "\xe1\x9a\x80", // U+0085, U+00A0, U+1680
		"\xe2\x80\x80", "\xe2\x80\x81", "\xe2\x80\x82", "\xe2\x80\x83", // U+2000..2003
		"\xe2\x80\x84", "\xe2\x80\x85", "\xe2\x80\x86", "\xe2\x80\x87", // U+2004..2007
		"\xe2\x80\x88", "\xe2\x80\x89", "\xe2\x80\x8a", // U+2008..200A
		"\xe2\x80\xa8", "\xe2\x80\xa9", "\xe2\x80\xaf", // U+2028, U+2029, U+202F
		"\xe2\x81\x9f", "\xe3\x80\x80", // U+205F, U+3000
	};
	while (!id.empty()) {
		const auto before = id.size();
		for (auto space : spaces) {
			if (id.starts_with(space)) {
				id.remove_prefix(space.size());
				break;
			}
		}
		if (id.size() == before) return false;
	}
	return true;
}

[[nodiscard]] inline std::optional<SceneObservation> observe(const documents::Draft &draft,
		const Roles &roles, const Expected &expected) {
	const auto &scene = draft.scene();
	const auto matches_entry = [&](documents::Pin pin) {
		return pin.doc == expected.entry.doc && pin.revision == expected.entry.revision;
	};
	if (!matches_entry(scene.entry) || !matches_entry(roles.entry) ||
			scene.instance != expected.instance || roles.instance != expected.instance ||
			scene.definitions.size() != 1 || roles.nodes.size() != 2 ||
			roles.trees.size() != 1 || roles.sequences.size() != 1) {
		return std::nullopt;
	}
	const auto &definition = scene.definitions.front();
	if (!matches_entry(definition.pin) || !definition.placements.empty() ||
			definition.nodes.size() != 2 || expected.game == expected.player) {
		return std::nullopt;
	}

	const auto &ids = expected.identities;
	const std::set<std::string> identities{ ids.game, ids.player, ids.tree, ids.sequence };
	if (identities.size() != 4) return std::nullopt;
	for (const auto &identity : identities) {
		if (blank_identity(identity)) return std::nullopt;
	}

	const auto node_for = [&](documents::Object object) -> const documents::Node * {
		for (const auto &node : definition.nodes) {
			if (node.id == object) return &node;
		}
		return nullptr;
	};
	const auto binding_for = [&](documents::Object object) -> const NodeBinding * {
		for (const auto &binding : roles.nodes) {
			if (binding.key.scene == scene.instance && binding.key.path.empty() && binding.key.object == object) {
				return &binding;
			}
		}
		return nullptr;
	};
	const auto *root = node_for(expected.game);
	const auto *child = node_for(expected.player);
	const auto *game = binding_for(expected.game);
	const auto *player = binding_for(expected.player);
	if (!root || !child || !game || !player || root->label != "Game" || child->label != "Player" ||
			root->parent || child->parent != root->id || game->identity != ids.game || player->identity != ids.player ||
			game->role != NodeRole::scene_root || player->role != NodeRole::behavior_player ||
			game->behavior_tree || !player->behavior_tree) {
		return std::nullopt;
	}

	// Resolve the actual references against the only two authored resources,
	// then check their identities separately to catch coherent substitutions.
	const Tree &tree = roles.trees.front();
	const Sequence &sequence = roles.sequences.front();
	if (*player->behavior_tree != tree.identity || tree.root_task != sequence.identity ||
			tree.identity.value != ids.tree || sequence.identity.value != ids.sequence ||
			!tree.child_ids.empty() || !sequence.child_ids.empty() || !sequence.override_names.empty()) {
		return std::nullopt;
	}

	const auto game_id = draft.id(game->key);
	const auto player_id = draft.id(player->key);
	if (!game_id || !player_id || !*game_id || !*player_id || *game_id == *player_id) {
		return std::nullopt;
	}
	World world;
	if (!draft.spawn(world) || world.size() != 2) return std::nullopt;
	const Handle game_handle = world.find(*game_id);
	const Handle player_handle = world.find(*player_id);
	if (world.id(game_handle) != *game_id || world.id(player_handle) != *player_id ||
			world.parent(game_handle) != Handle{} || !world.children(player_handle).empty()) {
		return std::nullopt;
	}
	const auto children = world.children(game_handle);
	const Handle parent = world.parent(player_handle);
	if (children.size() != 1 || children.front() != player_handle || parent != game_handle ||
			world.id(parent) != *game_id) {
		return std::nullopt;
	}

	// Copy the resolved Game binding for the observed parent. No borrowed
	// document rows, local handles or expected identity strings escape.
	return SceneObservation{
		{
				{ game->identity, root->label, game->role, std::nullopt, std::nullopt },
				{ player->identity, child->label, player->role, game->identity, player->behavior_tree->value },
		},
		{
				{ tree.identity.value, ResourceRole::behavior_tree, tree.root_task.value, tree.child_ids, tree.override_names },
				{ sequence.identity.value, ResourceRole::sequence, std::nullopt, sequence.child_ids, sequence.override_names },
		}
	};
}

} // namespace egp::native_world_test::scene_roles
