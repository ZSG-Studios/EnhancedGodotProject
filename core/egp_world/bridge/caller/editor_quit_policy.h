#pragma once

#ifdef EGP_SELECTED_DESKTOP
namespace egp::bridge::editor_quit {

// The caller owns the ordered observations. Equality includes the whole
// report, not just whether it was dirty at the time of approval.
template <class Observations>
[[nodiscard]] constexpr bool current(const Observations &approved, const Observations &observed, bool history_changed) {
	return !history_changed && approved == observed;
}

enum class Exit { Idle, Quit, Reload, Manager };
enum class NextClose { RemoveOne, ResumeQuit };

struct Traversal {
	int closing_option = -1;
	int current_option = -1;
	Exit pending = Exit::Idle;
	int exit_code = 0;
	bool cache_staged = false;
	bool tabs_queued = false;
	bool stop_confirmation = false;

	[[nodiscard]] constexpr Traversal abandoned() const noexcept {
		return {};
	}
};

// The ordinary editor supplies its own menu constants. The same decision
// governs removal of the requested tab and continuation at list exhaustion.
[[nodiscard]] constexpr NextClose next_close(int closing_option, int quit, int manager, int reload) noexcept {
	return closing_option == quit || closing_option == manager || closing_option == reload ?
			NextClose::ResumeQuit : NextClose::RemoveOne;
}

} // namespace egp::bridge::editor_quit
#endif
