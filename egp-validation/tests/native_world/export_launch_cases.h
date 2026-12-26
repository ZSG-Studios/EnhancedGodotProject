#pragma once

#include "editor_cook_cases.h"
#include "scene_export_entry_cases.h"
#include "core/egp_world/play_session.h"
#include "core/egp_world/standalone.h"

#include <iostream>
#include <optional>

namespace egp::native_world_test::export_launch_cases {

using namespace documents;
namespace entries = scene_export_entry_cases;
namespace fixture = editor_cook_fixture;
namespace nested = cooked_scene_cases;

struct Comparison {
	SceneExportEntry entry;
	Snapshot initial;
	Handle play_actor;
};

inline std::optional<Comparison> compare_play() {
	entries::SavedEdit saved;
	const auto entry = entries::export_edit(&saved);
	if (!entry || !entries::rows_match(*entry, "same") || saved.image.version != 2) {
		return {};
	}
	// The editor is gone. Reopen the authored values without using the cooked rows.
	const auto history = decode_authoring(saved.image, saved.field_limit);
	if (!history || history->current().explicit_value(nested::actor_local) != fixture::pose_b.local) {
		return {};
	}
	const auto &roles = history->current().scene().roles;
	const auto &issued = entry->get()->product;
	const auto other = cook_entry(*history, entries::request(*history));
	if (!roles || !entry->matches(issued, *roles) || !other || !fixture::matches_product(*other, fixture::pose_b) ||
			other->get() == issued.get() || entry->matches(*other, *roles)) {
		return {};
	}

	PlaySession play;
	if (!play.start(*history) || play.source_revision() != history->revision()) {
		return {};
	}
	auto &runtime = play.runtime();
	const auto initial = runtime.snapshot();
	const auto actor = runtime.find(fixture::actor_id);
	const auto root = runtime.find(fixture::root_id);
	const auto branch = runtime.find(fixture::branch_id);
	if (initial != fixture::expected_rows(fixture::pose_b) || !runtime.alive(actor) ||
			!runtime.destroy(actor) || runtime.alive(actor) || runtime.snapshot().size() != 2 ||
			!runtime.alive(root) || !runtime.alive(branch) || !play.cancel(actor.epoch) ||
			play.active() || runtime.alive(root) || runtime.alive(branch)) {
		return {};
	}
	const auto after = encode_authoring(*history);
	if (!after || !authoring_image_cases::same_image(saved.image, *after)) {
		return {};
	}
	return Comparison{ *entry, initial, actor };
}

inline bool run() {
	Standalone fresh;
	Handle live;
	{
		// Play, the image, the reopened History and the comparison cook have expired.
		const auto comparison = compare_play();
		if (!comparison) {
			return false;
		}
		const auto &issued = comparison->entry.get()->product;
		if (!fresh.start_cooked(issued, RuntimeConfig{}) || fresh.cooked_scene() != issued.get() ||
				!editor_cook_cases::at_tick_zero(fresh) || !fresh.world() ||
				fresh.world()->snapshot() != comparison->initial ||
				!editor_cook_cases::matches_launch(fresh, fixture::pose_b)) {
			return false;
		}
		live = fresh.world()->find(fixture::actor_id);
		if (live.epoch == comparison->play_actor.epoch || fresh.world()->alive(comparison->play_actor)) {
			return false;
		}
	}
	// Only Standalone owns the issued product now.
	if (!editor_cook_cases::matches_launch(fresh, fixture::pose_b) || !fresh.world()->alive(live)) {
		return false;
	}
	fresh.stop();
	return !fresh.running() && !fresh.world() && !fresh.outcome() && !fresh.cooked_scene() &&
			!fresh.role(fixture::actor_id);
}

} // namespace egp::native_world_test::export_launch_cases

inline bool run_export_launch_cases() {
	if (!egp::native_world_test::export_launch_cases::run()) {
		std::cerr << "native_world export launch: reopened Play or retained entry mismatch\n";
		return false;
	}
	return true;
}
