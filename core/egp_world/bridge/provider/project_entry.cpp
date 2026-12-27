#ifdef EGP_SELECTED_DESKTOP

#include "project_entry.h"

#include "main/main.h"

#include <utility>

namespace egp::bridge {

Status begin_project_selection(std::unique_ptr<GuardedProject> &opened,
		const documents::History &issuer, std::uint64_t initiating_revision,
		std::unique_ptr<GuardedProject> &active) noexcept {
	if (!Thread::is_main_thread() || Main::is_iterating() || active || !opened) {
		return Status::Refused;
	}
	const auto *editor = opened->editor();
	if (!editor) {
		return Status::Closed;
	}
	const auto &current = editor->history();
	if (&issuer != &current || initiating_revision != current.revision()) {
		return Status::Refused;
	}
	const auto result = opened->begin(current, initiating_revision, Main::begin_selected);
	if (result == Status::Ok) {
		// Moving the owning pointer preserves Main's borrow of the commands.
		active = std::move(opened);
	}
	return result;
}

Status end_project_selection(std::unique_ptr<GuardedProject> &active,
		std::unique_ptr<GuardedProject> &opened) noexcept {
	if (!Thread::is_main_thread() || Main::is_iterating() || opened) {
		return Status::Refused;
	}
	if (!active) {
		return Status::Closed;
	}
	auto *commands = active->commands();
	if (!commands) {
		return Status::Refused;
	}
	// The same serial can be live on another project. Even zero requires
	// confirmation that Main has relinquished its borrow before handback.
	const auto id = commands->selected_id();
	if (!Main::end_selected_for(*commands, id)) {
		return Status::Refused;
	}
	opened = std::move(active);
	return Status::Ok;
}

Status close_selected_project(std::unique_ptr<GuardedProject> &active) noexcept {
	std::unique_ptr<GuardedProject> retired;
	const auto result = end_project_selection(active, retired);
	if (result != Status::Ok) {
		return result;
	}
	retired->close();
	return Status::Ok;
}

} // namespace egp::bridge

#endif
