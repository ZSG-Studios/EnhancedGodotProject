#pragma once

#include "authoring_image_cases.h"
#include "core/egp_world/authoring_record.h"

#include <iostream>
#include <memory>
#include <optional>
#include <string>
#include <utility>
#include <vector>

namespace egp::native_world_test::scene_role_record_cases {

using namespace documents;
namespace images = authoring_image_cases;

inline constexpr Pin entry{ Doc{ 31 }, 4 };
inline constexpr Instance instance{ 9 };
inline const Key game{ instance, {}, Object{ 40 } };
inline const Key player{ instance, {}, Object{ 7 } };
inline const Target local{ player, Component::transform, Field::local, std::nullopt };
inline constexpr Vec3 edited{ 0, 4, 0 };

inline bool roles_match(const Scene &scene, const std::vector<std::string> &overrides) {
	if (scene.entry.doc != entry.doc || scene.entry.revision != entry.revision || scene.instance != instance ||
			!scene.roles || scene.roles->nodes.size() != 2 || scene.roles->trees.size() != 1 ||
			scene.roles->sequences.size() != 1) {
		return false;
	}
	const auto &actor = scene.roles->nodes[0];
	const auto &root = scene.roles->nodes[1];
	const auto &tree = scene.roles->trees.front();
	const auto &sequence = scene.roles->sequences.front();
	return images::same_ordered_key(actor.key, player) && actor.identity == "actor_53" &&
			actor.role == SceneNodeRole::behavior_player && actor.behavior_tree == tree.identity &&
			images::same_ordered_key(root.key, game) && root.identity == "scene_17" &&
			root.role == SceneNodeRole::scene_root && !root.behavior_tree &&
			tree.identity.value == "behavior_28" && tree.root_task == sequence.identity &&
			tree.child_ids.empty() && tree.override_names == overrides &&
			sequence.identity.value == "task_89" && sequence.child_ids.empty() && sequence.override_names.empty();
}

inline bool membership(const Draft &draft) {
	const auto root = draft.member(71);
	const auto actor = draft.member(19);
	const Snapshot expected{ { 19, 71, edited }, { 71, 0, { 2, 0, 0 } } };
	return draft.id(game) == 71 && draft.id(player) == 19 && root && actor &&
			root->owner == instance && actor->owner == instance && root->placed_root == 71 &&
			actor->placed_root == 71 && root->cell == Cell{ 1 } && actor->cell == root->cell &&
			draft.high_water() == 100 && draft.explicit_value(local) == edited &&
			draft.activation_snapshot() == expected;
}

// The record alone survives the authoring scope. IDs and links are independent of labels.
inline std::optional<AuthoringRecord> author() {
	Scene scene{ entry, instance, { { entry, {
		{ player.object, game.object, { 0, 3, 0 }, "Player" },
		{ game.object, {}, { 2, 0, 0 }, "Game" },
	}, {} } }, SceneRoles{
		{ { player, "actor_53", SceneNodeRole::behavior_player, SceneTreeId{ "behavior_28" } },
				{ game, "scene_17", SceneNodeRole::scene_root, {} } },
		{ { SceneTreeId{ "behavior_28" }, SceneSequenceId{ "task_89" }, {}, {} } },
		{ { SceneSequenceId{ "task_89" }, {}, {} } },
	} };
	auto draft = Draft::rehydrate(std::move(scene), { { player, 19 }, { game, 71 } }, {}, 100);
	if (!draft) {
		return {};
	}
	History history(std::move(*draft));
	if (!history.commit(history.revision(), { Property{ local, std::nullopt, edited } }) ||
			!membership(history.current()) || !roles_match(history.current().scene(), {})) {
		return {};
	}
	const auto image = encode_authoring(history);
	if (!image || image->version != 2 || !roles_match(image->scene, {}) ||
			image->bindings.size() != 2 || image->overrides.size() != 1 ||
			!images::same_ordered_key(image->overrides.front().target, local) ||
			image->overrides.front().value != edited) {
		return {};
	}
	auto record = make_authoring_record(*image);
	const auto projected = make_authoring_image(record);
	if (!projected || !images::same_image(*image, *projected) || !roles_match(projected->scene, {})) {
		return {};
	}
	return record;
}

inline std::unique_ptr<History> reopen(const AuthoringRecord &record) {
	const auto image = make_authoring_image(record);
	return image ? decode_authoring(*image) : nullptr;
}

inline bool run() {
	const auto saved = author();
	if (!saved || saved->version != 2 || !roles_match(saved->scene, {})) {
		return false;
	}
	const auto loaded = reopen(*saved);
	if (!loaded || loaded->undo_count() || loaded->redo_count() || !membership(loaded->current()) ||
			!roles_match(loaded->current().scene(), {})) {
		return false;
	}
	const auto original = make_authoring_image(*saved);
	const auto again = encode_authoring(*loaded);
	if (!original || !again || !images::same_image(*original, *again) ||
			!roles_match(original->scene, {}) || !roles_match(again->scene, {})) {
		return false;
	}

	// Change only the reopened image's tree overrides, then persist that copy.
	auto role_edit = *again;
	const std::vector<std::string> names{ "priority", "note" };
	role_edit.scene.roles->trees.front().override_names = names;
	if (images::same_image(*again, role_edit) || !images::same_image(*original, *again)) {
		return false;
	}
	const auto modified = reopen(make_authoring_record(role_edit));
	if (!modified || !membership(modified->current()) || !roles_match(modified->current().scene(), names)) {
		return false;
	}
	const auto projected = encode_authoring(*modified);
	if (!projected || !images::same_image(role_edit, *projected) || images::same_image(*again, *projected) ||
			!roles_match(projected->scene, names) || !roles_match(saved->scene, {}) ||
			!roles_match(loaded->current().scene(), {}) || !membership(loaded->current()) ||
			modified->current().activation_snapshot() != loaded->current().activation_snapshot()) {
		return false;
	}

	auto changed = *saved;
	for (auto &binding : changed.bindings) {
		binding.id = binding.id == 71 ? 37 : 83;
	}
	const auto remapped = reopen(changed);
	const Snapshot other_ids{ { 37, 0, { 2, 0, 0 } }, { 83, 37, edited } };
	if (!remapped || !roles_match(remapped->current().scene(), {}) || membership(remapped->current()) ||
			remapped->current().activation_snapshot() != other_ids) {
		return false;
	}
	changed = *saved;
	changed.scene.roles->nodes.erase(changed.scene.roles->nodes.begin());
	if (reopen(changed)) {
		return false;
	}
	changed = *saved;
	std::swap(changed.scene.roles->nodes[0].key, changed.scene.roles->nodes[1].key);
	if (reopen(changed)) {
		return false;
	}
	changed = *saved;
	changed.scene.roles->nodes.front().behavior_tree = SceneTreeId{ "task_89" };
	if (reopen(changed)) {
		return false;
	}
	changed = *saved;
	changed.scene.roles->trees.front().root_task = SceneSequenceId{ "behavior_28" };
	if (reopen(changed)) {
		return false;
	}
	changed = *saved;
	changed.version = 3;
	if (make_authoring_image(changed)) {
		return false;
	}
	changed = *saved;
	changed.scene.roles.reset();
	if (make_authoring_image(changed)) {
		return false;
	}
	// The identical role-free scene remains a legal v1 record.
	changed.version = 1;
	const auto legacy = reopen(changed);
	if (!legacy || legacy->current().scene().roles || !membership(legacy->current())) {
		return false;
	}
	const auto legacy_image = encode_authoring(*legacy);
	changed = *saved;
	changed.version = 1;
	return legacy_image && legacy_image->version == 1 && !legacy_image->scene.roles && !make_authoring_image(changed);
}

} // namespace egp::native_world_test::scene_role_record_cases

inline bool run_scene_role_record_cases() {
	if (!egp::native_world_test::scene_role_record_cases::run()) {
		std::cerr << "native_world scene role record: persisted membership or links differ\n";
		return false;
	}
	return true;
}
