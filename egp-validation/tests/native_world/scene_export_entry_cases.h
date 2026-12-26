#pragma once

#include "editor_cook_fixture.h"
#include "core/egp_world/scene_export_entry.h"

#include <iostream>
#include <optional>
#include <utility>

namespace egp::native_world_test::scene_export_entry_cases {

using namespace documents;
namespace fixture = editor_cook_fixture;
namespace nested = cooked_scene_cases;

inline CookSelection request(const History &history) {
	return CookSelection(history, history.revision(), nested::entry, nested::instance,
			nested::root, 71, { { nested::root, 71 }, { nested::actor, 19 } });
}

inline bool rows_match(const SceneExportEntry &entry, const char *branch_label) {
	const auto *data = entry.get();
	if (!data || data->picked != 19 || data->rows.size() != 3) {
		return false;
	}
	const auto row = [](const SceneExportRow &actual, StableId id, const Key &key, Pin pin, const char *label) {
		return actual.id == id && authoring_image_cases::same_ordered_key(actual.key, key) &&
				actual.pin.doc == pin.doc && actual.pin.revision == pin.revision && actual.label == label;
	};
	return row(data->rows[0], 19, nested::actor, nested::leaf, "same") &&
			row(data->rows[1], 71, nested::root, nested::entry, "same") &&
			row(data->rows[2], 83, nested::unassigned, nested::branch, branch_label);
}

// Reopen B independently. First prove an identical cook is a different issue.
// Then change only the unassigned placement's definition label.
inline bool check_variants(const History &history, const SceneExportEntry &entry) {
	auto image = encode_authoring(history);
	if (!image || !image->scene.roles || !entry.get()) {
		return false;
	}
	const auto reopened = decode_authoring(*image, history.retained_field_limit());
	if (!reopened) {
		return false;
	}
	const auto recooked = cook_entry(*reopened, request(*reopened));
	const auto &issued = entry.get()->product;
	const auto &roles = *image->scene.roles;
	if (!recooked || !fixture::matches_product(*recooked, fixture::pose_b) ||
			recooked->get() == issued.get() || !entry.matches(issued, roles) || entry.matches(*recooked, roles)) {
		return false;
	}
	for (std::size_t i = 0; i < recooked->get()->nodes.size(); ++i) {
		const auto &left = issued.get()->nodes[i].member;
		const auto &right = recooked->get()->nodes[i].member;
		if (left.owner != right.owner || left.placed_root != right.placed_root ||
				left.cell != right.cell || left.order != right.order) {
			return false;
		}
	}
	auto reordered = roles;
	if (reordered.trees.size() != 1 || reordered.trees[0].child_ids.size() != 2) {
		return false;
	}
	std::swap(reordered.trees[0].child_ids[0], reordered.trees[0].child_ids[1]);
	if (entry.matches(issued, reordered)) {
		return false;
	}

	const auto export_label = [&](AuthoringImage variant, const char *label) -> std::optional<SceneExportEntry> {
		for (auto &definition : variant.scene.definitions) {
			if (definition.pin.doc == nested::branch.doc && definition.pin.revision == nested::branch.revision &&
					definition.nodes.size() == 1 && definition.nodes[0].id == nested::object) {
				definition.nodes[0].label = label;
			}
		}
		const auto renamed = decode_authoring(variant, history.retained_field_limit());
		if (!renamed) {
			return {};
		}
		EditorSession other(renamed->current());
		const auto frame = fixture::capture_actor(other, fixture::pose_b);
		if (!frame) {
			return {};
		}
		return pick_and_export_entry(other, frame, fixture::actor_ray(fixture::pose_b), request(other.history()));
	};

	// Each variant's source image, History, editor and frame expire before comparison.
	const auto changed = export_label(*image, " branch only ");
	const auto empty = export_label(*image, "");
	return changed && rows_match(*changed, " branch only ") && !rows_match(*changed, "same") &&
			rows_match(entry, "same") && !rows_match(entry, " branch only ") &&
			fixture::matches_product(changed->get()->product, fixture::pose_b) &&
			changed->matches(changed->get()->product, roles) &&
			empty && rows_match(*empty, "") && !rows_match(*empty, "same") && !rows_match(entry, "") &&
			fixture::matches_product(empty->get()->product, fixture::pose_b) &&
			empty->matches(empty->get()->product, roles);
}

struct SavedEdit {
	AuthoringImage image;
	std::size_t field_limit = 0;
};

inline std::optional<SceneExportEntry> export_edit(SavedEdit *saved = nullptr) {
	auto editor = fixture::make_editor();
	if (!editor) {
		return {};
	}
	const auto first = fixture::capture_actor(*editor, fixture::pose_a);
	if (!first) {
		return {};
	}
	const auto before = request(editor->history());
	const auto a = pick_and_export_entry(*editor, first, fixture::actor_ray(fixture::pose_a), before);
	const auto actor = fixture::selected_actor(*editor, fixture::pose_a);
	if (!a || !rows_match(*a, "same") || !fixture::matches_product(a->get()->product, fixture::pose_a) ||
			!actor || !editor->set_local(actor->token, fixture::pose_b.local)) {
		return {};
	}

	const auto frame = fixture::capture_actor(*editor, fixture::pose_b);
	const auto current = request(editor->history());
	const auto ray = fixture::actor_ray(fixture::pose_b);
	if (!frame || frame->bounds.revision != first->bounds.revision + 1 ||
			pick_and_export_entry(*editor, first, fixture::actor_ray(fixture::pose_a), current) ||
			pick_and_export_entry(*editor, frame, ray, before) ||
			pick_and_export_entry(*editor, frame, { { 2, 0, 2 }, { 0, 0, -1 } }, current)) {
		return {};
	}
	const auto root = editor->selection();
	if (!root || root->root.row.id != 71) {
		return {};
	}
	const auto b = pick_and_export_entry(*editor, frame, ray, current);
	const auto roles = nested::authored_roles();
	if (!b || !rows_match(*b, "same") || !fixture::selected_actor(*editor, fixture::pose_b) ||
			b->get()->history_revision != frame->bounds.revision || b->get()->draft_revision != frame->draft_revision ||
			!fixture::matches_product(b->get()->product, fixture::pose_b) ||
			!a->matches(a->get()->product, roles) || b->matches(a->get()->product, roles) ||
			a->matches(b->get()->product, roles) || !check_variants(editor->history(), *b)) {
		return {};
	}
	if (saved) {
		auto image = encode_authoring(editor->history());
		if (!image || image->revision != b->get()->draft_revision) {
			return {};
		}
		*saved = { std::move(*image), editor->history().retained_field_limit() };
	}
	return *b;
}

inline bool run() {
	// All editor, frame, image and History owners have already expired.
	const auto retained = export_edit();
	if (!retained || !rows_match(*retained, "same")) {
		return false;
	}
	const auto copy = retained->get()->product;
	return fixture::matches_product(copy, fixture::pose_b) && retained->matches(copy, nested::authored_roles());
}

} // namespace egp::native_world_test::scene_export_entry_cases

inline bool run_scene_export_entry_cases() {
	if (!egp::native_world_test::scene_export_entry_cases::run()) {
		std::cerr << "native_world export entry: selected product or authored row mismatch\n";
		return false;
	}
	return true;
}
