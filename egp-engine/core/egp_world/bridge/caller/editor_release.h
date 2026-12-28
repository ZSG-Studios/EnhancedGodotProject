#pragma once

#ifdef EGP_SELECTED_DESKTOP
namespace egp::bridge {

// A refused idle handback cannot progress just by repeating it every frame.
class EditorRelease final {
public:
	enum class Mode { Normal, Deferred, Blocked, Requested };

	constexpr Mode mode() const noexcept { return current; }

	template <class Handback>
	[[nodiscard]] constexpr bool finish(bool in_dispatch, Handback handback) noexcept {
		if (current == Mode::Blocked) {
			return false;
		}
		if (!in_dispatch && handback()) {
			return true;
		}
		current = in_dispatch && current == Mode::Normal ? Mode::Deferred : Mode::Blocked;
		return false;
	}

	constexpr bool retry() noexcept {
		if (current != Mode::Blocked) {
			return false;
		}
		current = Mode::Requested;
		return true;
	}

	constexpr bool cancel() noexcept {
		if (current != Mode::Requested && current != Mode::Deferred) {
			return false;
		}
		current = Mode::Blocked;
		return true;
	}

private:
	Mode current = Mode::Normal;
};

} // namespace egp::bridge
#endif
