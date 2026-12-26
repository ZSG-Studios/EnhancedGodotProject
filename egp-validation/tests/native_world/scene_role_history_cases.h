#pragma once

#include "authoring_budget_cases.h"
#include "scene_role_record_cases.h"

#include <cstddef>
#include <cstdint>
#include <iostream>
#include <optional>
#include <string>
#include <vector>

namespace egp::native_world_test::scene_role_history_cases {

using namespace documents;
namespace records = scene_role_record_cases;
namespace images = authoring_image_cases;
namespace budget = authoring_budget_cases;

inline bool matches(const History &history, const AuthoringImage &expected, const std::vector<std::string> &names,
		std::size_t allowance, std::uint64_t revision, std::size_t undo, std::size_t redo) {
	if (expected.overrides.size() != 1) {
		return false;
	}
	const auto image = encode_authoring(history);
	const auto &draft = history.current();
	const Vec3 local = expected.overrides.front().value;
	const Snapshot rows{ { 19, 71, local }, { 71, 0, { 2, 0, 0 } } };
	return history.revision() == revision && history.undo_count() == undo && history.redo_count() == redo &&
			history.retained_field_limit() == allowance && draft.revision() == expected.revision &&
			draft.id(records::player) == 19 && draft.id(records::game) == 71 && draft.high_water() == 100 &&
			draft.explicit_value(records::local) == local && draft.activation_snapshot() == rows &&
			records::roles_match(draft.scene(), names) && image && image->version == 2 &&
			records::roles_match(image->scene, names) && images::same_image(*image, expected);
}

inline bool run() {
	const auto record = records::author();
	auto base = record ? make_authoring_image(*record) : std::nullopt;
	if (!base || base->version != 2 || !records::roles_match(base->scene, {}) ||
			base->overrides.size() != 1 || base->overrides.front().value != records::edited ||
			!base->retained.empty() || !decode_authoring(*base, 0)) {
		return false;
	}
	const std::vector<std::string> names{ "priority", "note" };
	base->scene.roles->trees.front().override_names = names;
	base->retained.push_back({ 19, 1, true, budget::left_optional });

	// Derive the allowance from the same owner in a role-free image.
	auto plain = *base;
	plain.version = 1;
	plain.scene.roles.reset();
	const auto limit = budget::minimum_budget(plain);
	if (!limit || !*limit || decode_authoring(*base, *limit - 1)) {
		return false;
	}
	auto history = decode_authoring(*base, *limit);
	if (!history || !matches(*history, *base, names, *limit, 1, 0, 0)) {
		return false;
	}
	const auto original = encode_authoring(*history);
	const Vec3 edited{ 1, 5, 0 };
	const Vec3 divergent{ -2, 6, 1 };
	const Property change{ records::local, records::edited, edited };
	const Property branch{ records::local, records::edited, divergent };
	auto first = *base;
	++first.revision;
	first.overrides.front().value = edited;
	auto other = first;
	other.overrides.front().value = divergent;

	if (!original || !history->commit(1, { change }) || !matches(*history, first, names, *limit, 2, 1, 0)) {
		return false;
	}
	const auto retained = encode_authoring(*history);
	if (!retained || !history->undo(2) || !matches(*history, *base, names, *limit, 3, 0, 1)) {
		return false;
	}

	// The second operation expects the old local after the first changed it.
	// Neither a stale revision nor this failed batch may consume the redo state.
	if (history->commit(2, { branch }) || !matches(*history, *base, names, *limit, 3, 0, 1) ||
			history->commit(3, { change, branch }) || !matches(*history, *base, names, *limit, 3, 0, 1) ||
			!history->redo(3) || !matches(*history, first, names, *limit, 4, 1, 0) ||
			!history->undo(4) || !matches(*history, *base, names, *limit, 5, 0, 1)) {
		return false;
	}

	// Both branches have the same Draft revision. Only their values differ.
	if (!history->commit(5, { branch }) || !matches(*history, other, names, *limit, 6, 1, 0) ||
			history->redo(6) || !matches(*history, other, names, *limit, 6, 1, 0) ||
			history->commit(6, { change }) || !matches(*history, other, names, *limit, 6, 1, 0)) {
		return false;
	}
	const auto branched = encode_authoring(*history);
	history.reset();
	// Reopen the discarded branch using only its saved value.
	const auto reopened = decode_authoring(*retained, *limit);
	return branched && images::same_image(*original, *base) && images::same_image(*retained, first) &&
			images::same_image(*branched, other) && !images::same_image(*retained, *branched) &&
			records::roles_match(original->scene, names) && records::roles_match(retained->scene, names) &&
			records::roles_match(branched->scene, names) && reopened && matches(*reopened, first, names, *limit, 1, 0, 0);
}

} // namespace egp::native_world_test::scene_role_history_cases

inline bool run_scene_role_history_cases() {
	if (!egp::native_world_test::scene_role_history_cases::run()) {
		std::cerr << "native_world scene role history: v2 edit, rejection or branch mismatch\n";
		return false;
	}
	return true;
}
