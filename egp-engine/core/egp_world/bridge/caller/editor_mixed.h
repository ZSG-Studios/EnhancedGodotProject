#pragma once

#include "play_owner.h"

#include <cstdint>

namespace egp::bridge {

// C++17 borrows the opaque selection only for this synchronous editor command.
// Use the same PlayOwner for all subsequent observation, updates and stop.
class EditorLaunchInput;
[[nodiscard]] Status begin_editor_launch(PlayOwner &commands, const EditorLaunchInput &input,
        std::uint64_t origin_us) noexcept;

} // namespace egp::bridge
