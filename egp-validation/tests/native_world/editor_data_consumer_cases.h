#pragma once

#include "core/egp_world/editor_data_consumer.h"
#include "editor_cook_fixture.h"

#include <cstdint>
#include <optional>
#include <string>
#include <string_view>

namespace egp::native_world_test::editor_data_consumer_cases {

namespace fixture = editor_cook_fixture;
namespace nested = cooked_scene_cases;
namespace images = authoring_image_cases;

inline bool exercise(std::optional<std::string> &retained, std::optional<std::string> &expected) {
	auto editor = fixture::make_editor();
	if (!editor) {
		return false;
	}
	data::EditorDataOwner owner;
	const auto hidden = [&](std::uint32_t acquired, std::uint32_t released) {
		const auto probe = owner.observe();
		return probe.status == data::EditorDataStatus::Refused && probe.size == 0 &&
				probe.acquisitions == acquired && probe.releases == released &&
				!data::serialize_current(owner, *editor);
	};
	if (!hidden(0, 0) || owner.start() != data::EditorDataStatus::Acquired || !hidden(1, 0) ||
			owner.finish(data::EditorDataDecision::Publish) != data::EditorDataStatus::Ready) {
		return false;
	}
	const auto original = owner.observe();
	const auto unchanged = [&] {
		const auto probe = owner.observe();
		return probe.status == data::EditorDataStatus::Ready && probe.acquisitions == 1 && probe.releases == 0 &&
				probe.size == original.size &&
				std::string_view(probe.bytes, probe.size) == std::string_view(original.bytes, original.size);
	};
	if (original.status != data::EditorDataStatus::Ready || original.acquisitions != 1 ||
			original.releases != 0 || original.size != 432) {
		return false;
	}

	const auto &history = editor->history();
	const auto a = documents::encode_authoring(history);
	if (!a || history.revision() != 1 || a->version != 2 || a->revision != 1 || a->high_water != 100 ||
			history.current().id(nested::root) != fixture::root_id ||
			history.current().id(nested::unassigned) != fixture::branch_id ||
			history.current().id(nested::actor) != fixture::actor_id ||
			history.current().activation_snapshot() != fixture::expected_rows(fixture::pose_a) ||
			!a->scene.roles || !images::same_roles(*a->scene.roles, nested::authored_roles()) ||
			a->overrides.size() != 1 || !images::same_ordered_key(a->overrides.front().target, nested::actor_local) ||
			a->overrides.front().value != fixture::pose_a.local) {
		return false;
	}
	const auto text_a = data::serialize_current(owner, *editor);
	if (!text_a || text_a != data::write_authoring_json(*a) || text_a->size() <= sizeof(original.bytes) ||
			!text_a->starts_with(R"({"version":2,)") || !text_a->contains(R"("child_ids":["right","left"])") ||
			!text_a->contains(R"("overrides":[{"target":{"key":{"scene":9,"path":[9,3],"object":7},"component":1,"field":1},"value":{"x":0,"y":6,"z":0}}])") ||
			!unchanged() || !editor->select(history.revision(), fixture::actor_id)) {
		return false;
	}

	// Derive the oracle before editing. Only the draft revision and the explicit local change.
	auto expected_b = *a;
	expected_b.revision = 2;
	expected_b.overrides.front().value = fixture::pose_b.local;
	expected = data::write_authoring_json(expected_b);
	const auto selected = fixture::selected_actor(*editor, fixture::pose_a);
	if (!expected || !selected || !editor->set_local(selected->token, fixture::pose_b.local) ||
			history.revision() != 2 || history.undo_count() != 1 || history.redo_count() != 0 ||
			history.current().activation_snapshot() != fixture::expected_rows(fixture::pose_b)) {
		return false;
	}
	const auto b = documents::encode_authoring(history);
	retained = data::serialize_current(owner, *editor);
	if (!b || !images::same_image(*b, expected_b) || !retained || retained != expected || retained == text_a ||
			retained->size() <= sizeof(original.bytes) || !retained->starts_with(R"({"version":2,)") ||
			!retained->contains(R"("child_ids":["right","left"])") ||
			!retained->contains(R"("overrides":[{"target":{"key":{"scene":9,"path":[9,3],"object":7},"component":1,"field":1},"value":{"x":0,"y":9,"z":0}}])") ||
			!unchanged() || !editor->undo(2)) {
		return false;
	}

	const auto restored = documents::encode_authoring(history);
	const auto again = data::serialize_current(owner, *editor);
	if (history.revision() != 3 || history.undo_count() != 0 || history.redo_count() != 1 ||
			history.current().activation_snapshot() != fixture::expected_rows(fixture::pose_a) ||
			!restored || !images::same_image(*restored, *a) || again != text_a || again == retained || !unchanged()) {
		return false;
	}
	owner.stop();
	return hidden(1, 1) && retained == expected;
}

} // namespace egp::native_world_test::editor_data_consumer_cases

inline bool run_editor_data_consumer_cases() {
	std::optional<std::string> retained, expected;
	return egp::native_world_test::editor_data_consumer_cases::exercise(retained, expected) &&
			retained && retained == expected;
}
