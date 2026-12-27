#pragma once

#ifdef EGP_SELECTED_DESKTOP

#include "guarded_project.h"

#include <cstdint>
#include <memory>

namespace egp::bridge {

// C++23 editor thread, between passes. The desktop host supplies one exclusive
// slot, empty until a successful launch. Never replace or reset it directly.
[[nodiscard]] Status begin_project_selection(std::unique_ptr<GuardedProject> &opened,
		const documents::History &issuer, std::uint64_t initiating_revision,
		std::unique_ptr<GuardedProject> &active) noexcept;

// Stop between passes and return the same editor for further editing or Play.
[[nodiscard]] Status end_project_selection(std::unique_ptr<GuardedProject> &active,
		std::unique_ptr<GuardedProject> &opened) noexcept;

// Terminal close of an admitted project. Retire editor borrows before calling.
[[nodiscard]] Status close_selected_project(std::unique_ptr<GuardedProject> &active) noexcept;

} // namespace egp::bridge

#endif
