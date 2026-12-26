#pragma once

#include "authoring_image_cases.h"
#include "core/egp_world/cooked_scene.h"

#include <iostream>
#include <map>
#include <optional>
#include <utility>

namespace egp::native_world_test::cooked_scene_cases {

using namespace documents;
namespace images = authoring_image_cases;

inline constexpr Pin entry{ Doc{ 31 }, 4 }, branch{ Doc{ 32 }, 6 }, leaf{ Doc{ 33 }, 2 };
inline constexpr Instance instance{ 9 };
inline constexpr Object object{ 7 };
inline const Key root{ instance, {}, object };
inline const Key unassigned{ instance, { Placement{ 9 } }, object };
inline const Key actor{ instance, { Placement{ 9 }, Placement{ 3 } }, object };
inline const Target actor_local{ actor, Component::transform, Field::local, std::nullopt };
inline constexpr Vec3 original_local{ 0, 4, 0 };

inline SceneRoles authored_roles() {
	return {
		{
			{ actor, " nested actor ", SceneNodeRole::behavior_player, SceneTreeId{ "behavior" } },
			{ root, "entry root", SceneNodeRole::scene_root, {} },
		},
		{ { SceneTreeId{ "behavior" }, SceneSequenceId{ "start" }, { "right", "left" }, { "priority", "note" } } },
		{
			{ SceneSequenceId{ "shared" }, {}, { "channel" } },
			{ SceneSequenceId{ "left" }, { "shared" }, {} },
			{ SceneSequenceId{ "start" }, {}, {} },
			{ SceneSequenceId{ "right" }, { "shared" }, {} },
		},
	};
}

inline std::optional<AuthoringImage> author() {
	Scene scene{ entry, instance, {
		{ entry, { { object, {}, { 2, 0, 0 }, "same" } }, { { Placement{ 9 }, branch, object, Cell{ 2 } } } },
		{ branch, { { object, {}, { 0, 3, 0 }, "same" } }, { { Placement{ 3 }, leaf, object, Cell{ 3 } } } },
		{ leaf, { { object, {}, original_local, "same" } }, {} },
	}, authored_roles() };
	auto draft = Draft::rehydrate(std::move(scene), { { root, 71 }, { unassigned, 83 }, { actor, 19 } }, {}, 100);
	if (!draft) {
		return std::nullopt;
	}
	const History source(std::move(*draft));
	return encode_authoring(source);
}

inline std::optional<CookedScene> cook_from_reopened() {
	const auto document = author();
	if (!document || document->version != 2 || !document->scene.roles) {
		return std::nullopt;
	}
	const auto loaded = decode_authoring(*document);
	const auto foreign = decode_authoring(*document);
	if (!loaded || !foreign || loaded->revision() != foreign->revision()) {
		return std::nullopt;
	}

	// Expected assignments come from the fixture, independently of the reopened Draft.
	const std::map<Key, StableId> assigned{ { root, 71 }, { actor, 19 } };
	const auto revision = loaded->revision();
	const CookSelection selected(*loaded, revision, entry, instance, root, 71, assigned);
	const auto product = cook_entry(*loaded, selected);
	if (!product) {
		return std::nullopt;
	}
	const auto refused_without_edit = [&](const History &history, const CookSelection &selection) {
		const auto before = encode_authoring(history);
		const auto snapshot = history.current().activation_snapshot();
		const auto cursor = &history.current();
		const auto version = history.revision();
		const auto undo = history.undo_count();
		const auto redo = history.redo_count();
		if (!before || !snapshot || cook_entry(history, selection)) {
			return false;
		}
		const auto after = encode_authoring(history);
		return after && images::same_image(*before, *after) && &history.current() == cursor &&
				history.current().activation_snapshot() == snapshot && history.revision() == version &&
				history.undo_count() == undo && history.redo_count() == redo;
	};

	const CookSelection wrong_key(*loaded, revision, entry, instance, root, 71, { { root, 71 }, { unassigned, 19 } });
	const CookSelection wrong_id(*loaded, revision, entry, instance, root, 71, { { root, 71 }, { actor, 83 } });
	const CookSelection wrong_root(*loaded, revision, entry, instance, unassigned, 71, assigned);
	const CookSelection wrong_pin(*loaded, revision, { entry.doc, entry.revision + 1 }, instance, root, 71, assigned);
	const CookSelection wrong_instance(*loaded, revision, entry, Instance{ 10 }, root, 71, assigned);
	const CookSelection wrong_revision(*loaded, revision + 1, entry, instance, root, 71, assigned);
	if (!refused_without_edit(*foreign, selected) || !refused_without_edit(*loaded, wrong_key) ||
			!refused_without_edit(*loaded, wrong_id) || !refused_without_edit(*loaded, wrong_root) ||
			!refused_without_edit(*loaded, wrong_pin) || !refused_without_edit(*loaded, wrong_instance) ||
			!refused_without_edit(*loaded, wrong_revision)) {
		return std::nullopt;
	}

	const Vec3 changed_local{ 0, 8, 0 };
	if (!loaded->commit(revision, { Property{ actor_local, std::nullopt, changed_local } }) ||
			loaded->current().explicit_value(actor_local) != changed_local ||
			!refused_without_edit(*loaded, wrong_revision)) {
		return std::nullopt;
	}
	const auto edited = encode_authoring(*loaded);
	const auto edited_revision = loaded->revision();
	const CookSelection before_undo(*loaded, edited_revision, entry, instance, root, 71, assigned);
	const auto edited_product = cook_entry(*loaded, before_undo);
	if (!edited || !edited_product || !edited_product->get() || !loaded->undo(edited_revision)) {
		return std::nullopt;
	}
	const auto restored = encode_authoring(*loaded);
	const CookSelection refreshed(*loaded, loaded->revision(), entry, instance, root, 71, assigned);
	if (!restored || !images::same_image(*document, *restored) || !refused_without_edit(*loaded, selected) ||
			!cook_entry(*loaded, refreshed)) {
		return std::nullopt;
	}
	// Leave the source on the edited state. The returned product must retain the pre-edit snapshot.
	if (!loaded->redo(loaded->revision()) || loaded->current().explicit_value(actor_local) != changed_local) {
		return std::nullopt;
	}
	// Redo restores the same Draft, but the earlier History selection must stay stale.
	const auto redone = encode_authoring(*loaded);
	if (!redone || !images::same_image(*edited, *redone) || loaded->revision() <= edited_revision ||
			!refused_without_edit(*loaded, before_undo) || !refused_without_edit(*loaded, refreshed)) {
		return std::nullopt;
	}
	const CookSelection after_redo(*loaded, loaded->revision(), entry, instance, root, 71, assigned);
	const auto recooked = cook_entry(*loaded, after_redo);
	if (!recooked || !recooked->get() || recooked->get()->scene != edited_product->get()->scene ||
			recooked->get()->scene.empty() || recooked->get()->scene.front() != Record{ 19, 83, changed_local }) {
		return std::nullopt;
	}
	return product;
}

inline bool run() {
	const auto product = cook_from_reopened();
	if (!product) {
		std::cerr << "cooked scene: reopen, selection, or refusal check failed\n";
		return false;
	}

	// The original document, both Histories, and all selections are gone.
	const auto *data = product->get();
	const Snapshot expected{ { 19, 83, original_local }, { 71, 0, { 2, 0, 0 } }, { 83, 71, { 0, 3, 0 } } };
	if (!data || data->entry.doc != entry.doc || data->entry.revision != entry.revision ||
			data->instance != instance || data->root != 71 || data->scene != expected || data->nodes.size() != 2) {
		std::cerr << "cooked scene: owned snapshot or entry identity differs\n";
		return false;
	}
	const auto &placed = data->nodes[0];
	const auto &origin = data->nodes[1];
	const SceneRoles roles{ { placed.binding, origin.binding }, data->trees, data->sequences };
	const auto member_matches = [](const Member &member) {
		return member.owner == instance && member.placed_root == 71 && member.cell == Cell{ 1 } && member.order == 0;
	};
	return placed.id == 19 && origin.id == 71 && member_matches(placed.member) &&
			member_matches(origin.member) && images::same_roles(roles, authored_roles());
}

} // namespace egp::native_world_test::cooked_scene_cases

inline bool run_cooked_scene_cases() {
	return egp::native_world_test::cooked_scene_cases::run();
}
