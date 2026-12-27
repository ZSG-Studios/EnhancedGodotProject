#pragma once

#include "cooked_scene_cases.h"
#include "prefab_definition_cases.h"

#include <memory>
#include <optional>
#include <utility>

namespace egp::native_world_test::cook_cache_prefab_setup {

using namespace documents;
namespace nested = cooked_scene_cases;
namespace images = authoring_image_cases;
namespace lamps = prefab_definition_cases;

inline constexpr Vec3 retained{ 0, 6, 0 };
inline constexpr Vec3 discarded{ 0, 8, 0 };

inline std::unique_ptr<History> author_local(Vec3 value) {
	const auto seed = nested::author();
	auto history = seed ? decode_authoring(*seed) : nullptr;
	if (!history || !history->commit(1, { Property{ nested::actor_local, {}, value } })) {
		return {};
	}
	return history;
}

inline CookSelection select_local(const History &history) {
	return { history, history.revision(), nested::entry, nested::instance, nested::root, 71,
		{ { nested::root, 71 }, { nested::actor, 19 } } };
}

inline bool matches_local(const std::optional<CookedScene> &product, Vec3 value) {
	const auto *data = product ? product->get() : nullptr;
	const Snapshot expected{ { 19, 83, value }, { 71, 0, { 2, 0, 0 } }, { 83, 71, { 0, 3, 0 } } };
	if (!data || !images::same_pin(data->entry, nested::entry) || data->instance != nested::instance ||
			data->root != 71 || data->scene != expected || data->nodes.size() != 2) {
		return false;
	}
	const auto &actor = data->nodes[0];
	const auto &root = data->nodes[1];
	const auto member = [](const Member &m) {
		return m.owner == nested::instance && m.placed_root == 71 && m.cell == Cell{ 1 } && m.order == 0;
	};
	return actor.id == 19 && root.id == 71 && member(actor.member) && member(root.member) &&
			images::same_roles({ { actor.binding, root.binding }, data->trees, data->sequences }, nested::authored_roles());
}

inline bool independent_locals() {
	auto a = author_local(retained);
	auto b = author_local(discarded);
	if (!a || !b || a->revision() != 2 || b->revision() != 2) {
		return false;
	}
	auto left = encode_authoring(*a);
	const auto right = encode_authoring(*b);
	if (!left || !right || left->overrides.size() != 1 || right->overrides.size() != 1 ||
			!images::same_ordered_key(left->overrides.front().target, nested::actor_local) ||
			left->overrides.front().value != retained || right->overrides.front().value != discarded) {
		return false;
	}
	// Normalize just the differing value on a detached copy. Every other field must agree.
	auto normalized = *left;
	normalized.overrides.front().value = discarded;
	if (!images::same_image(normalized, *right)) {
		return false;
	}
	const auto first = select_local(*a);
	const auto second = select_local(*b);
	const auto six = cook_entry(*a, first);
	const auto eight = cook_entry(*b, second);
	if (!matches_local(six, retained) || !matches_local(eight, discarded) ||
			cook_entry(*a, second) || cook_entry(*b, first) || !b->undo(2) || b->revision() != 3 ||
			b->current().explicit_value(nested::actor_local) || cook_entry(*b, second)) {
		return false;
	}
	const auto undone = select_local(*b);
	if (!matches_local(cook_entry(*b, undone), nested::original_local) || !b->redo(3) ||
			b->revision() != 4 || cook_entry(*b, undone) || cook_entry(*b, second) ||
			!matches_local(cook_entry(*b, select_local(*b)), discarded)) {
		return false;
	}
	auto reopened_a = decode_authoring(*left);
	auto reopened_b = decode_authoring(*right);
	return reopened_a && reopened_b && reopened_a->revision() == 1 && reopened_b->revision() == 1 &&
			!cook_entry(*reopened_a, first) && !cook_entry(*reopened_b, select_local(*reopened_a)) &&
			matches_local(cook_entry(*reopened_b, select_local(*reopened_b)), discarded) &&
			matches_local(cook_entry(*reopened_a, select_local(*reopened_a)), retained) &&
			matches_local(six, retained) && matches_local(eight, discarded);
}

// Only the left anchor has a role. The other two branches must still be cooked.
inline const Key anchor{ lamps::instance, {}, lamps::root };

inline std::unique_ptr<History> author_masked() {
	auto scene = lamps::fixture_scene();
	scene.roles = SceneRoles{ { { anchor, "left", SceneNodeRole::scene_root, {} } }, {}, {} };
	auto history = std::make_unique<History>(Draft(std::move(scene)));
	if (!history->commit(1, { Property{ lamps::translation(lamps::left), {}, lamps::promoted_local },
				Property{ lamps::translation(lamps::right), {}, lamps::old_local } })) {
		return {};
	}
	return history;
}

inline CookSelection select_masked(const History &history) {
	return { history, history.revision(), history.current().scene().entry, lamps::instance, anchor, 1, { { anchor, 1 } } };
}

inline bool promote(History &history) {
	return history.commit(history.revision(), { DefinitionLocal{ 6, lamps::translation(lamps::left),
			lamps::lamp_pin, lamps::old_local, lamps::promoted_local } });
}

inline bool matches_masked(const History &history, const std::optional<CookedScene> &product, bool promoted) {
	const auto *data = product ? product->get() : nullptr;
	const auto &draft = history.current();
	const SceneRoles expected{ { { anchor, "left", SceneNodeRole::scene_root, {} } }, {}, {} };
	if (!data || !lamps::same_pin(data->entry, lamps::scene_pin.doc, promoted ? 2 : 1) ||
			data->instance != lamps::instance || data->root != 1 || data->nodes.size() != 1 ||
			data->scene.size() != 12 || draft.activation_snapshot() != data->scene) {
		return false;
	}
	const auto &root = data->nodes.front();
	return root.id == 1 && root.member.owner == lamps::instance && root.member.placed_root == 1 &&
			images::same_roles({ { root.binding }, data->trees, data->sequences }, expected) &&
			data->scene[5] == Record{ 6, 5, lamps::promoted_local } &&
			data->scene[8] == Record{ 9, 8, promoted ? lamps::promoted_local : lamps::old_local } &&
			data->scene[11] == Record{ 12, 11, lamps::old_local };
}

inline bool masked_inheritance() {
	auto history = author_masked();
	if (!history || !lamps::committed_state(*history, 2, 1, 0, false)) {
		return false;
	}
	const auto before = select_masked(*history);
	const auto original = cook_entry(*history, before);
	if (!matches_masked(*history, original, false) || !promote(*history) ||
			!lamps::committed_state(*history, 3, 2, 0, true) || cook_entry(*history, before)) {
		return false;
	}
	const auto after = select_masked(*history);
	const auto changed = cook_entry(*history, after);
	if (!matches_masked(*history, changed, true) || !history->undo(3) ||
			!lamps::committed_state(*history, 4, 1, 1, false) || cook_entry(*history, before) ||
			!matches_masked(*history, original, false) ||
			!matches_masked(*history, cook_entry(*history, select_masked(*history)), false)) {
		return false;
	}
	return history->redo(4) && lamps::committed_state(*history, 5, 2, 0, true) &&
			!cook_entry(*history, after) && matches_masked(*history, changed, true) &&
			matches_masked(*history, cook_entry(*history, select_masked(*history)), true);
}

} // namespace egp::native_world_test::cook_cache_prefab_setup

inline bool run_cook_cache_prefab_setup() {
	namespace setup = egp::native_world_test::cook_cache_prefab_setup;
	const bool locals = setup::independent_locals();
	const bool masked = setup::masked_inheritance();
	return locals && masked;
}
