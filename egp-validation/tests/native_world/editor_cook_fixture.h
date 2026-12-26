#pragma once

#include "cooked_scene_cases.h"
#include "core/egp_world/editor_session.h"

#include <memory>
#include <optional>
#include <vector>

namespace egp::native_world_test::editor_cook_fixture {

using namespace documents;
namespace nested = cooked_scene_cases;
namespace images = authoring_image_cases;

inline constexpr StableId actor_id = 19, root_id = 71, branch_id = 83;

struct Pose {
	Vec3 local;
	Vec3 projected;
};

// World positions include the root's X=2 and the intermediate placement's Y=3.
inline constexpr Pose pose_a{ { 0, 6, 0 }, { 2, 9, 0 } };
inline constexpr Pose pose_b{ { 0, 9, 0 }, { 2, 12, 0 } };

inline Snapshot expected_rows(const Pose &pose) {
	return { { actor_id, branch_id, pose.local }, { root_id, 0, { 2, 0, 0 } },
		{ branch_id, root_id, { 0, 3, 0 } } };
}

inline std::unique_ptr<EditorSession> make_editor() {
	auto seed = nested::author();
	if (!seed || seed->version != 2 || !seed->overrides.empty()) {
		return {};
	}
	seed->overrides.push_back({ nested::actor_local, pose_a.local });
	const auto reopened = decode_authoring(*seed);
	if (!reopened || reopened->current().activation_snapshot() != expected_rows(pose_a)) {
		return {};
	}
	return std::make_unique<EditorSession>(reopened->current());
}

inline ViewportRay actor_ray(const Pose &pose) {
	return { { pose.projected.x, pose.projected.y, pose.projected.z + 2 }, { 0, 0, -1 } };
}

inline std::shared_ptr<const EditorFrame> capture_actor(EditorSession &editor, const Pose &expected) {
	// Give every placement the same bounds. The ray must hit the nested actor
	// through the real projection while avoiding the root and middle placement.
	const LocalBounds box{ { -0.5, -0.5, -0.5 }, { 0.5, 0.5, 0.5 } };
	auto frame = editor.capture({ { actor_id, box }, { root_id, box }, { branch_id, box } });
	const auto &history = editor.history();
	if (!frame || !frame->presentation || frame->bounds.revision != history.revision() ||
			frame->draft_revision != history.current().revision() ||
			history.current().activation_snapshot() != expected_rows(expected)) {
		return {};
	}
	const auto &poses = frame->presentation->transforms;
	const auto actor = poses.find(actor_id);
	const auto root = poses.find(root_id);
	const auto branch = poses.find(branch_id);
	if (poses.size() != 3 || actor == poses.end() || root == poses.end() || branch == poses.end() ||
			actor->second.origin != expected.projected || root->second.origin != Vec3{ 2, 0, 0 } ||
			branch->second.origin != Vec3{ 2, 3, 0 }) {
		return {};
	}

	return frame;
}

inline std::optional<HierarchySelection> selected_actor(EditorSession &editor, const Pose &expected) {
	auto selection = editor.selection();
	if (!selection || selection->ids != std::vector<StableId>{ actor_id } ||
			selection->root.row.id != actor_id || selection->root.row.parent != branch_id ||
			selection->root.row.depth != 2 ||
			!images::same_ordered_key(selection->root.row.key, nested::actor) ||
			!images::same_ordered_key(selection->root.target, nested::actor_local) ||
			selection->root.explicit_value != expected.local || selection->root.effective != expected.local) {
		return {};
	}
	return selection;
}

struct PickedActor {
	std::shared_ptr<const EditorFrame> frame;
	HierarchySelection selection;
};

inline std::optional<PickedActor> pick_actor(EditorSession &editor, const Pose &expected) {
	const auto frame = capture_actor(editor, expected);
	if (!frame) {
		return {};
	}
	editor.clear();
	if (editor.click(frame, actor_ray(expected)) != ViewportAction::Selected) {
		return {};
	}
	const auto selection = selected_actor(editor, expected);
	if (!selection) {
		return {};
	}
	return PickedActor{ frame, *selection };
}

// Compare against authored fixture values, independently of the picked frame
// and of either product. No product selection or launch belongs in this helper.
inline bool matches_product(const CookedScene &product, const Pose &expected) {
	const auto *data = product.get();
	if (!data || data->entry.doc != nested::entry.doc || data->entry.revision != nested::entry.revision ||
			data->instance != nested::instance || data->root != root_id ||
			data->scene != expected_rows(expected) || data->nodes.size() != 2) {
		return false;
	}
	const auto &actor = data->nodes[0];
	const auto &root = data->nodes[1];
	const SceneRoles roles{ { actor.binding, root.binding }, data->trees, data->sequences };
	return actor.id == actor_id && root.id == root_id &&
			images::same_roles(roles, nested::authored_roles());
}

} // namespace egp::native_world_test::editor_cook_fixture
