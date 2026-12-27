#pragma once

#include "project_choice.h"

#include <cstdint>
#include <memory>
#include <new>
#include <utility>

namespace egp::bridge {

// One editor thread. Close and destroy between calls. Never retain the
// command input beyond dispatch. All borrows end before destruction.
class GuardedProject final {
	// Reverse destruction keeps the editor alive through Play teardown.
	std::unique_ptr<documents::EditorSession> session;
	ProjectChoice choice;
	bool dispatching = false;
	bool closed = false;

	explicit GuardedProject(documents::EditorSession &editor) noexcept : choice(editor) {}

public:
	GuardedProject(const GuardedProject &) = delete;
	GuardedProject &operator=(const GuardedProject &) = delete;
	~GuardedProject() noexcept { close(); }

	// Keep the original address, History and selection. No transfer on refusal.
	[[nodiscard]] static std::unique_ptr<GuardedProject> acquire(
			std::unique_ptr<documents::EditorSession> &source) noexcept {
		if (!source) {
			return {};
		}
		std::unique_ptr<GuardedProject> result(new (std::nothrow) GuardedProject(*source));
		if (!result || !result->choice.commands()) {
			return {};
		}
		result->session = std::move(source);
		return result;
	}

	[[nodiscard]] documents::EditorSession *editor() noexcept {
		return closed ? nullptr : session.get();
	}

	[[nodiscard]] PlayOwner *commands() noexcept {
		return closed ? nullptr : choice.commands();
	}

	[[nodiscard]] Status begin(const documents::History &source, std::uint64_t revision,
			ProjectChoice::Begin &dispatch) noexcept {
		if (closed || dispatching) {
			return closed ? Status::Closed : Status::Refused;
		}
		dispatching = true;
		const auto result = choice.begin(source, revision, dispatch);
		dispatching = false;
		return closed ? Status::Closed : result;
	}

	void close() noexcept {
		if (!closed) {
			closed = true;
			if (auto *active = choice.commands()) {
				active->shutdown();
			}
		}
	}
};

} // namespace egp::bridge
