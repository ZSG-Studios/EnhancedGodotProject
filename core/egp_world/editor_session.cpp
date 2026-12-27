#include "editor_session.h"

#include <utility>

namespace egp::documents {

EditorSession::EditorSession(Draft initial) : author(std::move(initial)), tree(author) {}

bool EditorSession::select(std::uint64_t revision, StableId id, SelectionScope mode) {
	if (playing() || !tree.select(revision, id, mode)) {
		return false;
	}
	drag.reset();
	scope = mode;
	return true;
}

void EditorSession::clear() {
	if (!playing()) {
		drag.reset();
		tree.clear();
	}
}

bool EditorSession::changed(bool accepted) {
	if (accepted) {
		drag.reset();
		displayed.reset();
		projection.reset();
		// Inspector resolves its selected key and ID on the next read.
	}
	return accepted;
}

std::shared_ptr<const Hierarchy> EditorSession::conflict_view() {
	return playing() ? nullptr : tree.conflict_view();
}

bool EditorSession::discard_conflict(const std::shared_ptr<const Hierarchy> &view, std::size_t index) {
	return !playing() && changed(tree.discard_conflict(view, index));
}

bool EditorSession::set_local(const HierarchyToken &token, Vec3 value) {
	return !playing() && changed(tree.set_local(token, value));
}

bool EditorSession::clear_local(const HierarchyToken &token) {
	return !playing() && changed(tree.clear_local(token));
}

bool EditorSession::reparent(const HierarchyToken &token, StableId destination, Preserve mode) {
	return !playing() && changed(tree.reparent(token, destination, mode));
}

bool EditorSession::undo(std::uint64_t revision) {
	return !playing() && changed(tree.undo(revision));
}

bool EditorSession::redo(std::uint64_t revision) {
	return !playing() && changed(tree.redo(revision));
}

std::shared_ptr<const EditorFrame> EditorSession::capture(std::map<StableId, LocalBounds> boxes) {
	if (playing()) {
		return {};
	}
	// This private projection is immutable between authoring transitions.
	// Reuse it when only the displayed bounds change.
	if (!projection) {
		auto staged = std::make_unique<World>();
		if (!staged->epoch() || !author.current().spawn(*staged)) {
			return {};
		}
		projection = std::move(staged);
	}
	const auto epoch = projection->epoch();
	const auto revision = author.revision();
	const Snapshot records = projection->snapshot();
	const std::vector<LocalBasis> bases;
	auto frame = extract_presentation({ records, bases, epoch, revision });
	if (!frame) {
		return {};
	}
	displayed = std::make_shared<const EditorFrame>(EditorFrame{
			std::move(frame), { epoch, revision, std::move(boxes) }, author.current().revision() });
	return displayed;
}

ViewportAction EditorSession::click(const std::shared_ptr<const EditorFrame> &frame, ViewportRay ray, std::size_t hit_index) {
	if (playing() || !projection || !frame || frame != displayed) {
		return ViewportAction::StaleEpoch;
	}
	ViewportController viewport(*projection, author, tree);
	const auto action = viewport.click(*frame->presentation, frame->bounds, frame->draft_revision, ray, hit_index);
	if (action == ViewportAction::Selected || action == ViewportAction::Cleared) {
		drag.reset();
		scope = SelectionScope::Node;
	}
	return action;
}

std::optional<DragId> EditorSession::begin_drag(std::uint64_t revision, Preserve basis) {
	if (playing() || drag || revision != author.revision()) {
		return {};
	}
	const auto selected = tree.selection();
	if (!selected) {
		return {};
	}
	// Manipulation owns its own private controller. Bind it only for the
	// lifetime of this gesture, never as a second persistent selection.
	drag.emplace(author);
	if (drag->select(revision, selected->root.row.id, scope)) {
		if (auto id = drag->begin(revision, basis)) {
			return id;
		}
	}
	drag.reset();
	return {};
}

bool EditorSession::update_drag(const DragId &id, Vec3 absolute_position) {
	return drag && drag->update(id, absolute_position);
}

std::optional<TranslationPreview> EditorSession::preview(const DragId &id) const {
	return drag ? drag->preview(id) : std::nullopt;
}

bool EditorSession::cancel_drag(const DragId &id) {
	if (!drag || !drag->cancel(id)) {
		return false;
	}
	drag.reset();
	return true;
}

bool EditorSession::commit_drag(const DragId &id) {
	// An unrelated stale release must not discard the current gesture.
	if (!preview(id)) {
		return false;
	}
	const bool accepted = drag->commit(id);
	drag.reset();
	return changed(accepted);
}

bool EditorSession::start_play() {
	return !play_bound && start_play_impl();
}

bool EditorSession::start_play_impl() {
	if (playing()) {
		return false;
	}
	drag.reset();
	if (!play.start(author)) {
		return false;
	}
	displayed.reset();
	projection.reset();
	return true;
}

bool EditorSession::stop_play(std::uint64_t epoch) {
	return !play_bound && stop_play_impl(epoch);
}

bool EditorSession::stop_play_impl(std::uint64_t epoch) {
	if (!play.cancel(epoch)) {
		return false;
	}
	// Play does not advance History. Renew selection identity so delayed
	// pre-Play hierarchy gestures cannot edit the restored authoring view.
	const auto selected = tree.selection();
	if (selected && !tree.select(author.revision(), selected->root.row.id, scope)) {
		tree.clear();
	}
	return true;
}

} // namespace egp::documents
