#pragma once

#include "editor_mixed.h"
#include "editor_play_owner.h"

#include <cstdint>
#include <map>
#include <optional>
#include <utility>

namespace egp::bridge {

// C++23 only. Construct at the editor barrier with the caller's complete
// assignment at expected_revision. The editor and owner outlive this command.
// Selection itself remains live until dispatch. Do not enqueue this borrow.
class EditorLaunchInput final {
public:
    EditorLaunchInput(EditorPlayOwner &owner, std::uint64_t expected_revision,
            std::map<documents::Key, StableId> assigned)
        : owner_(owner), revision_(expected_revision), assigned_(std::move(assigned)) {}
    // Keep the receipt alive for the synchronous call. No worker borrows it.
    EditorLaunchInput(EditorPlayOwner &owner, std::uint64_t expected_revision,
            std::map<documents::Key, StableId> assigned, documents::Key actor,
            StableId actor_id, DetachReceipt &receipt)
        : owner_(owner), revision_(expected_revision), assigned_(std::move(assigned)),
          detach_(EditorDetach{ std::move(actor), actor_id, receipt }) {}
    EditorLaunchInput(const EditorLaunchInput &) = delete;
    EditorLaunchInput &operator=(const EditorLaunchInput &) = delete;

private:
    friend Status begin_editor_launch(PlayOwner &, const EditorLaunchInput &, std::uint64_t) noexcept;
    EditorPlayOwner &owner_;
    const std::uint64_t revision_;
    const std::map<documents::Key, StableId> assigned_;
    const std::optional<EditorDetach> detach_{};
};

} // namespace egp::bridge
