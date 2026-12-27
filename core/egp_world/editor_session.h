#pragma once

#include "manipulation.h"
#include "play_session.h"
#include "viewport_controller.h"

namespace egp::bridge {
class EditorPlayOwner;
}

namespace egp::documents {

struct EditorFrame {
	std::shared_ptr<const PresentationFrame> presentation;
	ViewportBounds bounds;
	std::uint64_t draft_revision;
};

// Single editor thread. History outlives its readers. Only the current frame
// can initiate a pick, even if an older frame has identical document pins.
class EditorSession {
	History author;
	HierarchyController tree;
	SelectionScope scope = SelectionScope::Node;
	std::optional<Manipulation> drag;
	std::unique_ptr<World> projection;
	std::shared_ptr<const EditorFrame> displayed;
	PlaySession play;

	// One managed gameplay lifetime. No borrowed owner survives shutdown.
	friend class egp::bridge::EditorPlayOwner;
	bool play_bound = false;
	bool start_play_impl();
	bool stop_play_impl(std::uint64_t epoch);

	bool changed(bool accepted);

public:
	explicit EditorSession(Draft initial);

	const History &history() const { return author; }
	std::optional<Hierarchy> hierarchy() { return tree.hierarchy(); }
	// Use the issued list, not a hierarchy copy. Reopening the same document
	// creates a new Inspector even when all IDs and revisions are identical.
	[[nodiscard]] std::shared_ptr<const Hierarchy> conflict_view();
	[[nodiscard]] bool discard_conflict(const std::shared_ptr<const Hierarchy> &view, std::size_t index);

	std::optional<HierarchySelection> selection() { return tree.selection(); }
	bool select(std::uint64_t revision, StableId id, SelectionScope mode = SelectionScope::Node);
	void clear();
	bool set_local(const HierarchyToken &token, Vec3 value);
	bool clear_local(const HierarchyToken &token);
	bool reparent(const HierarchyToken &token, StableId destination, Preserve mode);
	bool undo(std::uint64_t revision);
	bool redo(std::uint64_t revision);

	std::shared_ptr<const EditorFrame> capture(std::map<StableId, LocalBounds> boxes);
	ViewportAction click(const std::shared_ptr<const EditorFrame> &frame, ViewportRay ray, std::size_t hit_index = 0);

	std::optional<DragId> begin_drag(std::uint64_t revision, Preserve basis);
	bool update_drag(const DragId &id, Vec3 absolute_position);
	std::optional<TranslationPreview> preview(const DragId &id) const;
	bool cancel_drag(const DragId &id);
	bool commit_drag(const DragId &id);

	bool start_play();
	bool stop_play(std::uint64_t epoch);
	bool playing() const { return play.active(); }
	PlayRuntime &runtime() { return play.runtime(); }
};

} // namespace egp::documents
