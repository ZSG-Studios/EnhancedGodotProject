#pragma once

#include "core/egp_world/play_session.h"
#include "scene_export_entry_cases.h"

namespace egp::native_world_test::play_restart_cases {

using namespace documents;
namespace entries = scene_export_entry_cases;
namespace fixture = editor_cook_fixture;

inline bool stale_cancel_preserves_edited_restart() {
	entries::SavedEdit saved;
	const auto entry = entries::export_edit(&saved);
	if (!entry || !entries::rows_match(*entry, "same")) {
		return false;
	}
	const auto &issued = entry->get()->product;
	const auto picked = entry->get()->picked;
	const auto baseline = fixture::expected_rows(fixture::pose_b);
	const auto original = saved.image;
	const auto unchanged = [&](const History &history) {
		const auto image = encode_authoring(history);
		const auto &roles = history.current().scene().roles;
		return image && authoring_image_cases::same_image(*image, original) &&
				authoring_image_cases::same_image(saved.image, original) && roles && entry->matches(issued, *roles) &&
				entries::rows_match(*entry, "same") && fixture::matches_product(issued, fixture::pose_b);
	};

	PlaySession play;
	auto &runtime = play.runtime();
	const auto closed = [&] {
		return !play.active() && !play.source_revision() && !runtime.epoch() && runtime.snapshot().empty();
	};
	constexpr StableId temporary = 99;
	Handle first;
	{
		const auto author = decode_authoring(saved.image, saved.field_limit);
		if (!author || !unchanged(*author) || !play.start(*author) || runtime.snapshot() != baseline) {
			return false;
		}
		first = runtime.create(runtime.epoch(), temporary, { 1, 0, 0 }, runtime.find(picked));
		auto edited = baseline;
		edited.push_back({ temporary, picked, { 1, 0, 0 } });
		if (!runtime.alive(first) || runtime.snapshot() != edited || !play.cancel(first.epoch) ||
				!closed() || runtime.alive(first) || !unchanged(*author)) {
			return false;
		}
	}

	// Reuse the temporary ID with a different pose. Resetting to either the old
	// session or the unmodified draft on a refused cancel must be observable.
	{
		const auto author = decode_authoring(saved.image, saved.field_limit);
		if (!author || !play.start(*author) || runtime.epoch() == first.epoch ||
				runtime.snapshot() != baseline || runtime.find(temporary) != Handle{}) {
			return false;
		}
		const auto actor = runtime.find(picked);
		const auto second = runtime.create(runtime.epoch(), temporary, { 0, 0, 2 }, actor);
		auto edited = baseline;
		edited.push_back({ temporary, picked, { 0, 0, 2 } });
		if (!runtime.alive(second) || runtime.alive(first) || runtime.snapshot() != edited ||
				play.cancel(first.epoch) || !play.active() || play.source_revision() != author->revision() ||
				runtime.epoch() != second.epoch || runtime.find(picked) != actor || runtime.find(temporary) != second ||
				!runtime.alive(second) || runtime.snapshot() != edited || !unchanged(*author) ||
				!play.cancel(second.epoch) || !closed() || runtime.alive(second) || !unchanged(*author)) {
			return false;
		}
	}

	const auto reopened = decode_authoring(saved.image, saved.field_limit);
	return reopened && unchanged(*reopened) && reopened->current().activation_snapshot() == baseline &&
			reopened->current().id(cooked_scene_cases::actor) == picked;
}

} // namespace egp::native_world_test::play_restart_cases

inline bool run_play_restart_cases() {
	return egp::native_world_test::play_restart_cases::stale_cancel_preserves_edited_restart();
}
