#pragma once

#include "selection_launch.h"

#include "core/egp_world/editor_session.h"

#include <cstdint>
#include <map>
#include <memory>
#include <utility>

namespace egp::bridge {

// C++23 only, on the editor's single-writer barrier. Borrow the current
// committed selection and the complete role assignment for this command.
// A preflight refusal leaves the facade untouched. Launch consumes its attempt.
class EditorLaunch final {
	friend class EditorPlayOwner;
	static Status launch_current(SessionBridge &, documents::EditorSession &, std::uint64_t,
			const std::map<documents::Key, StableId> &, const documents::Key *, StableId, DetachReceipt *) noexcept;
};

inline Status EditorLaunch::launch_current(SessionBridge &bridge, documents::EditorSession &editor,
		std::uint64_t expected_revision, const std::map<documents::Key, StableId> &assigned,
		const documents::Key *target, StableId target_id, DetachReceipt *receipt) noexcept {
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		const auto &history = editor.history();
		const auto revision = history.revision();
		if (editor.playing() || revision != expected_revision) {
			return Status::Refused;
		}
		const auto selection = editor.selection();
		if (!selection) {
			return Status::NoSelection;
		}
		const auto &draft = history.current();
		const auto &scene = draft.scene();
		const auto &row = selection->root.row;
		const auto picked = assigned.find(row.key);
		if (!scene.roles || scene.roles->nodes.size() != assigned.size() ||
				picked == assigned.end() || picked->second != row.id) {
			return Status::Refused;
		}

		// The selected actor can be nested. Its own definition pin and key
		// must never replace the authored scene entry and placed root.
		const documents::Key *root = nullptr;
		bool actor = false;
		for (const auto &node : scene.roles->nodes) {
			const auto binding = assigned.find(node.key);
			if (binding == assigned.end() || draft.id(node.key) != binding->second) {
				return Status::Refused;
			}
			const auto member = draft.member(binding->second);
			if (!member || member->owner != scene.instance || member->placed_root != row.membership.placed_root) {
				return Status::Refused;
			}
			if (node.role == documents::SceneNodeRole::scene_root) {
				if (root || binding->second != member->placed_root) {
					return Status::Refused;
				}
				root = &node.key;
			}
			if (binding == picked && node.role == documents::SceneNodeRole::behavior_player) {
				actor = true;
			}
		}
		if (!root || !actor || row.id == row.membership.placed_root || row.membership.owner != scene.instance) {
			return Status::Refused;
		}

		if (receipt && (!target || row.id != target_id || *target < row.key || row.key < *target ||
				!row.parent || receipt->armed())) {
			return Status::Refused;
		}
		auto request = std::make_unique<const documents::CookSelection>(history, revision, scene.entry,
				scene.instance, *root, row.membership.placed_root, assigned);
		if (receipt) {
			return SelectionLaunch::start_detach(bridge, history, std::move(request), *target, target_id, *receipt);
		}
		return SelectionLaunch::start(bridge, history, std::move(request));
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		return Status::Failed;
	}
#endif
}

} // namespace egp::bridge
