#pragma once

#include "scene_role_observation.h"

namespace egp::native_world_test::scene_role_cases {

using namespace documents;
using namespace scene_roles;

inline constexpr Pin entry{ Doc{ 31 }, 4 };
inline constexpr Instance instance{ 9 };
inline constexpr Object game{ 40 };
inline constexpr Object player{ 7 };
inline constexpr StableId game_id = 71;
inline constexpr StableId player_id = 19;
inline const Key game_key{ instance, {}, game };
inline const Key player_key{ instance, {}, player };

inline std::optional<Draft> make_draft(std::optional<Object> player_parent = game,
		StableId root_id = game_id, StableId child_id = player_id) {
	Scene scene{ entry, instance, { { entry, {
		{ player, player_parent, { 0, 3, 0 }, "Player" },
		{ game, {}, { 2, 0, 0 }, "Game" },
	}, {} } } };
	return Draft::rehydrate(scene, { { player_key, child_id }, { game_key, root_id } }, {}, 100);
}

inline Roles default_roles() {
	return { entry, instance, {
		{ player_key, "Player", NodeRole::behavior_player, TreeId{ "tree" } },
		{ game_key, "Game", NodeRole::scene_root, {} },
	}, {
		{ TreeId{ "tree" }, SequenceId{ "seq" }, {}, {} },
	}, {
		{ SequenceId{ "seq" }, {}, {} },
	} };
}

inline bool matches(const SceneObservation &actual, const SceneIdentities &ids,
		const std::vector<std::string> &tree_overrides) {
	if (actual.nodes.size() != 2 || actual.resources.size() != 2) {
		return false;
	}
	const auto &root = actual.nodes[0];
	const auto &child = actual.nodes[1];
	const auto &tree = actual.resources[0];
	const auto &sequence = actual.resources[1];
	return root.identity == ids.game && root.name == "Game" && root.role == NodeRole::scene_root &&
			!root.parent_id && !root.behavior_tree_id &&
			child.identity == ids.player && child.name == "Player" && child.role == NodeRole::behavior_player &&
			child.parent_id == ids.game && child.behavior_tree_id == ids.tree &&
			tree.identity == ids.tree && tree.role == ResourceRole::behavior_tree &&
			tree.root_task_id == ids.sequence && tree.child_ids.empty() && tree.override_names == tree_overrides &&
			sequence.identity == ids.sequence && sequence.role == ResourceRole::sequence &&
			!sequence.root_task_id && sequence.child_ids.empty() && sequence.override_names.empty();
}

inline std::optional<SceneObservation> alternate_observation() {
	// The default snapshot sorts Player first. Reverse the numeric order so
	// neither ascending nor descending IDs can define the observed role order.
	constexpr StableId remapped_game = 37;
	constexpr StableId remapped_player = 83;
	const auto draft = make_draft(game, remapped_game, remapped_player);
	const Snapshot activated{ { remapped_game, 0, { 2, 0, 0 } }, { remapped_player, remapped_game, { 0, 3, 0 } } };
	if (!draft || draft->id(game_key) != remapped_game || draft->id(player_key) != remapped_player ||
			draft->activation_snapshot() != activated) {
		return {};
	}
	const Roles roles{ entry, instance, {
		{ game_key, "scene_17", NodeRole::scene_root, {} },
		{ player_key, "actor_53", NodeRole::behavior_player, TreeId{ "behavior_28" } },
	}, {
		{ TreeId{ "behavior_28" }, SequenceId{ "task_89" }, {}, { "tree_note", "tree_priority" } },
	}, {
		{ SequenceId{ "task_89" }, {}, {} },
	} };
	const Expected expected{ entry, instance, game, player, { "scene_17", "actor_53", "behavior_28", "task_89" } };
	return observe(*draft, roles, expected);
}

inline bool identity_spaces(const Draft &draft, const Roles &roles, const Expected &expected) {
	auto candidate = roles;
	auto mapping = expected;
	// Change both endpoints and the independent expectation together. A
	// mismatched reference must not be the reason a blank ID is refused.
	for (const char *blank : { "", " \t\r\n", "\x1c\x1f", "\xc2\xa0", "\xc2\x85",
				 "\xe3\x80\x80", " \xe2\x80\x83\t\xc2\xa0\xe2\x80\xa9" }) {
		mapping.identities.tree = blank;
		candidate.nodes[0].behavior_tree = TreeId{ blank };
		candidate.trees[0].identity = TreeId{ blank };
		if (observe(draft, candidate, mapping)) return false;
	}

	// U+200B and U+FEFF are not stripped by Python. Retain them as well
	// as the exact spacing of an international ID (Japanese for "tree").
	for (const char *name : { "\xe2\x80\x8b", "\xef\xbb\xbf", "  two  words  ",
				 "\xc2\xa0\xe6\x9c\xa8\xe3\x80\x80\xe6\x9c\xa8\xc2\xa0" }) {
		mapping.identities.tree = name;
		candidate.nodes[0].behavior_tree = TreeId{ name };
		candidate.trees[0].identity = TreeId{ name };
		const auto observed = observe(draft, candidate, mapping);
		if (!observed || !matches(*observed, mapping.identities, {})) return false;
	}
	return true;
}

inline bool rejects_bad_roles(const Draft &draft, const Roles &roles, const Expected &expected) {
	auto candidate = roles;
	candidate.nodes[0].role = NodeRole::scene_root;
	candidate.nodes[1].role = NodeRole::behavior_player;
	if (observe(draft, candidate, expected)) {
		return false;
	}
	candidate = roles;
	candidate.instance = Instance{ 10 };
	if (observe(draft, candidate, expected)) {
		return false;
	}
	candidate = roles;
	candidate.nodes[0].identity = "other_player";
	if (observe(draft, candidate, expected)) {
		return false;
	}
	candidate = roles;
	candidate.nodes[0].identity = candidate.nodes[1].identity;
	if (observe(draft, candidate, expected)) {
		return false;
	}
	candidate = roles;
	candidate.nodes[0].behavior_tree = TreeId{ "unbound_tree" };
	if (observe(draft, candidate, expected)) {
		return false;
	}
	candidate = roles;
	candidate.trees[0].root_task = SequenceId{ "unbound_task" };
	if (observe(draft, candidate, expected)) {
		return false;
	}
	candidate = roles;
	candidate.nodes[0].behavior_tree = TreeId{ "other_tree" };
	candidate.trees[0].identity = TreeId{ "other_tree" };
	if (observe(draft, candidate, expected)) {
		return false;
	}
	candidate = roles;
	candidate.trees[0].root_task = SequenceId{ "other_task" };
	candidate.sequences[0].identity = SequenceId{ "other_task" };
	return !observe(draft, candidate, expected);
}

inline bool rejects_bad_resources(const Draft &draft, const Roles &roles, const Expected &expected) {
	auto candidate = roles;
	candidate.trees.clear();
	if (observe(draft, candidate, expected)) {
		return false;
	}
	candidate = roles;
	candidate.sequences.clear();
	if (observe(draft, candidate, expected)) {
		return false;
	}
	candidate = roles;
	const Tree duplicate = roles.trees.front();
	candidate.trees.push_back(duplicate);
	if (observe(draft, candidate, expected)) {
		return false;
	}
	candidate = roles;
	candidate.sequences.push_back({ SequenceId{ "extra" }, {}, {} });
	if (observe(draft, candidate, expected)) {
		return false;
	}
	candidate = roles;
	candidate.trees[0].child_ids.push_back("extra_child");
	if (observe(draft, candidate, expected)) {
		return false;
	}
	candidate = roles;
	candidate.sequences[0].child_ids.push_back("extra_child");
	if (observe(draft, candidate, expected)) {
		return false;
	}
	candidate = roles;
	candidate.sequences[0].override_names.push_back("extra_override");
	return !observe(draft, candidate, expected);
}

inline bool run() {
	const auto draft = make_draft();
	const Snapshot activated{ { player_id, game_id, { 0, 3, 0 } }, { game_id, 0, { 2, 0, 0 } } };
	if (!draft || draft->id(game_key) != game_id || draft->id(player_key) != player_id ||
			draft->activation_snapshot() != activated) {
		return false;
	}
	const Roles roles = default_roles();
	const Expected expected{ entry, instance, game, player };
	const auto observed = observe(*draft, roles, expected);
	const auto alternate = alternate_observation();
	if (!observed || !matches(*observed, { "Game", "Player", "tree", "seq" }, {}) ||
			!alternate || !matches(*alternate, { "scene_17", "actor_53", "behavior_28", "task_89" },
								  { "tree_note", "tree_priority" })) {
		return false;
	}

	// An entry can activate with two roots; the scene role contract cannot.
	const auto detached = make_draft(std::nullopt);
	const Snapshot detached_snapshot{ { player_id, 0, { 0, 3, 0 } }, { game_id, 0, { 2, 0, 0 } } };
	if (!detached || detached->activation_snapshot() != detached_snapshot || observe(*detached, roles, expected)) {
		return false;
	}

	Draft conflicted = *draft;
	const Target unsupported{ player_key, Component::transform, Field{ 77 }, {} };
	return conflicted.apply({ conflicted.revision(), unsupported, {}, Vec3{ 1, 2, 3 } }) &&
			!conflicted.activation_snapshot() && !observe(conflicted, roles, expected) &&
			identity_spaces(*draft, roles, expected) && rejects_bad_roles(*draft, roles, expected) &&
			rejects_bad_resources(*draft, roles, expected);
}

} // namespace egp::native_world_test::scene_role_cases

inline bool run_scene_role_cases() {
	return egp::native_world_test::scene_role_cases::run();
}
