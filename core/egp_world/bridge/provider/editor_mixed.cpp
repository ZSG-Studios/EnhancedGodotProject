#include "editor_launch_input.h"

namespace egp::bridge {

Status begin_editor_launch(PlayOwner &commands, const EditorLaunchInput &input,
        std::uint64_t origin_us) noexcept {
    if (&commands != &input.owner_.commands()) {
        return Status::Refused;
    }
    if (input.detach_) {
        return input.owner_.start_selected(input.revision_, input.assigned_, origin_us, *input.detach_);
    }
    return input.owner_.start_selected(input.revision_, input.assigned_, origin_us);
}

} // namespace egp::bridge
