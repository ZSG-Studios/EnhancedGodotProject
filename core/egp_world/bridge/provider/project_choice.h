#pragma once

#include "editor_launch_input.h"

#include <cstdint>
#include <map>
#include <memory>
#include <utility>

namespace egp::bridge {

// C++23 editor thread. Bind once for the open editor's lifetime. End the
// desktop binding between calls before destroying this object, then the editor.
class ProjectChoice final {
	documents::EditorSession &editor;
	std::unique_ptr<EditorPlayOwner> owner;

public:
	using Begin = Status(PlayOwner &, const EditorLaunchInput &) noexcept;

	explicit ProjectChoice(documents::EditorSession &source) noexcept :
			editor(source), owner(EditorPlayOwner::acquire(source)) {}
	ProjectChoice(const ProjectChoice &) = delete;
	ProjectChoice &operator=(const ProjectChoice &) = delete;

	// A failed acquisition never borrows or stops the incumbent's commands.
	[[nodiscard]] PlayOwner *commands() noexcept {
		return owner ? &owner->commands() : nullptr;
	}

	// Pass the live History and its cursor from the initiating gesture.
	// Selection is current at synchronous dispatch. Never queue the input.
	[[nodiscard]] Status begin(const documents::History &source, std::uint64_t revision, Begin &dispatch) noexcept {
		if (!owner || &source != &editor.history() || source.revision() != revision ||
				editor.playing() || owner->commands().selected_id()) {
			return Status::Refused;
		}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
		try {
#endif
			if (!editor.selection()) {
				return Status::NoSelection;
			}
			const auto &draft = source.current();
			const auto &roles = draft.scene().roles;
			if (!roles || roles->nodes.empty()) {
				return Status::Refused;
			}
			std::map<documents::Key, StableId> assigned;
			for (const auto &node : roles->nodes) {
				const auto id = draft.id(node.key);
				if (!id || !*id || !assigned.emplace(node.key, *id).second) {
					return Status::Refused;
				}
			}
			const EditorLaunchInput input(*owner, revision, std::move(assigned));
			return dispatch(owner->commands(), input);
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
		} catch (...) {
			return Status::Failed;
		}
#endif
	}
};

} // namespace egp::bridge
