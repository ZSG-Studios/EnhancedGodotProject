#pragma once

#include "editor_cook_fixture.h"

#include <cstddef>
#include <cstdint>
#include <map>
#include <memory>
#include <optional>

namespace play_cases {
namespace doc = egp::documents;
namespace fixture = egp::native_world_test::editor_cook_fixture;
namespace nested = egp::native_world_test::cooked_scene_cases;
using Count = std::uint64_t;
using Bindings = std::map<doc::Key, egp::StableId>;

inline Bindings assigned() {
	return { { nested::root, 71 }, { nested::actor, 19 } };
}

// Capture after deliberate authoring edits and before any launch command.
struct HistoryWitness {
	const doc::History &history;
	const doc::Draft *cursor;
	Count revision;
	std::size_t undo, redo;
	std::optional<doc::AuthoringImage> image;

	explicit HistoryWitness(const doc::EditorSession &editor) :
			history(editor.history()), cursor(&history.current()), revision(history.revision()),
			undo(history.undo_count()), redo(history.redo_count()), image(doc::encode_authoring(history)) {}

	bool unchanged() const {
		const auto current = doc::encode_authoring(history);
		return image && current && &history.current() == cursor && history.revision() == revision &&
				history.undo_count() == undo && history.redo_count() == redo &&
				fixture::images::same_image(*image, *current);
	}
};

inline bool local(doc::EditorSession &editor, Count epoch) {
	return epoch && editor.playing() && editor.runtime().epoch() == epoch &&
			editor.runtime().snapshot() == fixture::expected_rows(fixture::pose_a);
}

inline bool inactive(doc::EditorSession &editor) {
	return !editor.playing() && !editor.runtime().epoch() && editor.runtime().snapshot().empty();
}

inline bool pick(doc::EditorSession &editor) {
	return inactive(editor) && fixture::pick_actor(editor, fixture::pose_a).has_value();
}

// A real missing target leaves the authored image editable but prevents Play spawn.
inline std::unique_ptr<doc::EditorSession> conflicted() {
	auto image = nested::author();
	if (!image || !image->overrides.empty()) {
		return {};
	}
	const doc::Target missing{ { nested::instance, nested::actor.path, doc::Object{ 999 } },
		doc::Component::transform, doc::Field::local, {} };
	image->overrides.push_back({ nested::actor_local, fixture::pose_a.local });
	image->overrides.push_back({ missing, { 0, 8, 0 } });
	auto source = doc::decode_authoring(*image);
	if (!source || source->current().activation_snapshot() || source->current().conflicts().size() != 1 ||
			source->current().conflicts().front().reason != doc::ConflictReason::MissingObject) {
		return {};
	}
	return std::make_unique<doc::EditorSession>(source->current());
}

inline bool repair(doc::EditorSession &editor) {
	const auto view = editor.conflict_view();
	const auto revision = editor.history().revision();
	return inactive(editor) && view && view->conflicts.size() == 1 &&
			editor.discard_conflict(view, 0) && editor.history().revision() == revision + 1 &&
			editor.history().current().activation_snapshot() == fixture::expected_rows(fixture::pose_a);
}
} // namespace play_cases
