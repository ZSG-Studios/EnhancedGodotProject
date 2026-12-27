#pragma once

#include "editor_mixed.h"

namespace mixed_play {
using namespace egp::bridge;

struct Copy {
	Key key{};
	RecordRow rows[3]{};
	EventRow events[3]{};
};

Status launch(PlayOwner &commands, const EditorLaunchInput &input) noexcept;
bool retry_matching(PlayOwner &foreign, PlayOwner &matching, const EditorLaunchInput &input) noexcept;
bool detached_tick(PlayOwner &commands) noexcept;
bool first_tick(PlayOwner &commands, Copy &copy) noexcept;
bool replace_and_close(PlayOwner &commands, const Copy &old, std::uint64_t retired, Copy &fresh) noexcept;
bool retained(const Copy &old, const Copy &fresh) noexcept;
} // namespace mixed_play
