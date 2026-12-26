#pragma once

#include "editor_cook_fixture.h"
#include "core/egp_world/editor_cook_selection.h"
#include "core/egp_world/standalone.h"

#include <iostream>
#include <optional>
#include <utility>

namespace egp::native_world_test::editor_cook_cases {

using namespace documents;
namespace fixture = editor_cook_fixture;
namespace nested = cooked_scene_cases;

struct Exports {
	CookedScene retained;
	CookedScene edited;
};

inline CookSelection request(const EditorSession &editor, const EditorFrame &frame) {
	return CookSelection(editor.history(), frame.bounds.revision, nested::entry, nested::instance,
			nested::root, fixture::root_id, { { nested::root, fixture::root_id }, { nested::actor, fixture::actor_id } });
}

inline std::optional<Exports> capture_exports() {
	auto editor = fixture::make_editor();
	if (!editor) {
		return {};
	}
	const auto frame_a = fixture::capture_actor(*editor, fixture::pose_a);
	if (!frame_a) {
		return {};
	}
	const auto entry_a = request(*editor, *frame_a);
	const auto ray_a = fixture::actor_ray(fixture::pose_a);
	const auto ray_b = fixture::actor_ray(fixture::pose_b);
	// Start each miss with a real actor selection. A stale-frame refusal
	// would preserve it, whereas a valid miss must clear it.
	if (editor->click(frame_a, ray_a) != ViewportAction::Selected || !fixture::selected_actor(*editor, fixture::pose_a) ||
			pick_viewport(*frame_a->presentation, frame_a->bounds, frame_a->bounds.epoch, ray_b).status != PickStatus::Miss ||
			pick_and_cook_entry(*editor, frame_a, ray_b, entry_a) || editor->selection()) {
		return {};
	}
	auto a = pick_and_cook_entry(*editor, frame_a, ray_a, entry_a);
	const auto actor = fixture::selected_actor(*editor, fixture::pose_a);
	if (!a || !fixture::matches_product(*a, fixture::pose_a) || !actor ||
			actor->root.row.id == fixture::root_id || !editor->set_local(actor->token, fixture::pose_b.local)) {
		return {};
	}

	// Two captures at B share a projection epoch and revision. Only the
	// displayed frame may pick, even when the earlier ray would hit B.
	const auto replaced = fixture::capture_actor(*editor, fixture::pose_b);
	const auto frame_b = fixture::capture_actor(*editor, fixture::pose_b);
	if (!replaced || !frame_b || replaced == frame_b || replaced->bounds.epoch != frame_b->bounds.epoch ||
			replaced->bounds.revision != frame_b->bounds.revision || frame_b->bounds.epoch == frame_a->bounds.epoch ||
			frame_b->bounds.revision != frame_a->bounds.revision + 1) {
		return {};
	}
	const auto entry_b = request(*editor, *frame_b);
	if (pick_and_cook_entry(*editor, frame_a, ray_a, entry_b) ||
			pick_and_cook_entry(*editor, replaced, ray_b, entry_b) ||
			pick_and_cook_entry(*editor, frame_b, ray_b, entry_a)) {
		return {};
	}

	// A valid click can change selection even when cooking is refused.
	const ViewportRay root_ray{ { 2, 0, 2 }, { 0, 0, -1 } };
	const ViewportRay branch_ray{ { 2, 3, 2 }, { 0, 0, -1 } };
	const auto refused_hit = [&](ViewportRay ray, StableId expected) {
		const auto product = pick_and_cook_entry(*editor, frame_b, ray, entry_b);
		const auto selected = editor->selection();
		return !product && selected && selected->root.row.id == expected;
	};
	if (!refused_hit(root_ray, fixture::root_id) || !refused_hit(branch_ray, fixture::branch_id)) {
		return {};
	}
	if (editor->click(frame_b, ray_b) != ViewportAction::Selected || !fixture::selected_actor(*editor, fixture::pose_b) ||
			pick_viewport(*frame_b->presentation, frame_b->bounds, frame_b->bounds.epoch, ray_a).status != PickStatus::Miss ||
			pick_and_cook_entry(*editor, frame_b, ray_a, entry_b) || editor->selection()) {
		return {};
	}
	auto b = pick_and_cook_entry(*editor, frame_b, ray_b, entry_b);
	if (!b || !fixture::selected_actor(*editor, fixture::pose_b) || editor->history().revision() != frame_b->bounds.revision ||
			!fixture::matches_product(*b, fixture::pose_b) || fixture::matches_product(*b, fixture::pose_a) ||
			!fixture::matches_product(*a, fixture::pose_a) || fixture::matches_product(*a, fixture::pose_b)) {
		return {};
	}
	return Exports{ std::move(*a), std::move(*b) };
}

inline bool matches_launch(const Standalone &session, const fixture::Pose &pose) {
	const auto *world = session.world();
	const auto *data = session.cooked_scene();
	const auto *actor = session.role(fixture::actor_id);
	const auto *root = session.role(fixture::root_id);
	if (!world || !data || !actor || !root || session.role(fixture::branch_id) ||
			data->root != fixture::root_id || data->nodes.size() != 2 ||
			data->scene != fixture::expected_rows(pose) || world->snapshot() != fixture::expected_rows(pose)) {
		return false;
	}
	const auto leaf = world->find(fixture::actor_id);
	const SceneRoles graph{ { actor->binding, root->binding }, data->trees, data->sequences };
	return leaf.generation && world->alive(leaf) && world->world_position(leaf) == pose.projected &&
			world->alive(world->find(fixture::branch_id)) && actor->id == fixture::actor_id &&
			root->id == fixture::root_id && authoring_image_cases::same_roles(graph, nested::authored_roles());
}

inline bool at_tick_zero(const Standalone &session) {
	const auto outcome = session.outcome();
	return outcome && !outcome->scheduled && !outcome->completed && !outcome->outstanding && !outcome->remainder;
}

inline bool run() {
	Standalone fresh;
	Standalone previous;
	{
		// The editor, frames and requests are gone. No second lookup or cook.
		const auto exports = capture_exports();
		if (!exports || fresh.outcome() || previous.outcome() ||
				!fresh.start_cooked(exports->edited, RuntimeConfig{}) ||
				!at_tick_zero(fresh) || fresh.cooked_scene() != exports->edited.get() ||
				!previous.start_cooked(exports->retained, RuntimeConfig{}) ||
				!at_tick_zero(previous) || previous.cooked_scene() != exports->retained.get()) {
			return false;
		}
	}

	// Both products are legitimate. Only B must satisfy the edited launch oracle.
	if (!matches_launch(fresh, fixture::pose_b) || !matches_launch(previous, fixture::pose_a) ||
			matches_launch(previous, fixture::pose_b) || matches_launch(fresh, fixture::pose_a)) {
		return false;
	}
	const auto live = fresh.world()->find(fixture::actor_id);
	const auto old = previous.world()->find(fixture::actor_id);
	if (live.epoch == old.epoch || fresh.world()->alive(old) || previous.world()->alive(live)) {
		return false;
	}
	previous.stop();
	const bool retained = !previous.world() && !previous.cooked_scene() && fresh.world()->alive(live) &&
			matches_launch(fresh, fixture::pose_b);
	fresh.stop();
	return retained && !fresh.world() && !fresh.cooked_scene() && !fresh.role(fixture::actor_id);
}

} // namespace egp::native_world_test::editor_cook_cases

inline bool run_editor_cook_cases() {
	if (!egp::native_world_test::editor_cook_cases::run()) {
		std::cerr << "native_world editor cook: frame selection or independent launch mismatch\n";
		return false;
	}
	return true;
}
