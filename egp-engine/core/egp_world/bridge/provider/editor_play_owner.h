#pragma once

#include "editor_launch.h"
#include "play_owner.h"

#include <cstdint>
#include <map>
#include <memory>
#include <new>
#include <utility>

namespace egp::bridge {

// C++23 command payload. Only the caller's receipt is borrowed.
struct EditorDetach {
	documents::Key actor;
	StableId actor_id;
	DetachReceipt &receipt;
};

// C++23 only. The editor outlives this context. Finish edits before launch.
class EditorPlayOwner final {
	struct Port final : PlayOwner::Editor {
		documents::EditorSession &editor;

		explicit Port(documents::EditorSession &source) noexcept : editor(source) {}

		std::uint64_t epoch() const noexcept override { return editor.runtime().epoch(); }

		template <class Action>
		static Status invoke(Action action) noexcept {
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
			try {
#endif
				const bool ok = action();
				return ok ? Status::Ok : Status::Failed;
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
			} catch (...) {
				return Status::Failed;
			}
#endif
		}

		Status start() noexcept override {
			return invoke([&] { return editor.start_play_impl(); });
		}
		Status stop(std::uint64_t value) noexcept override {
			return invoke([&] { return editor.stop_play_impl(value); });
		}
	};

	Port port;
	PlayOwner owner; // Destroy first, while the editor port is still alive.

	explicit EditorPlayOwner(documents::EditorSession &editor) noexcept : port(editor), owner(port) {
		editor.play_bound = true;
	}

public:
	// Single editor barrier. A refused acquisition must never construct a
	// PlayOwner, whose shutdown would cancel the incumbent's local Play.
	[[nodiscard]] static std::unique_ptr<EditorPlayOwner> acquire(documents::EditorSession &editor) noexcept {
		if (editor.play_bound || editor.playing()) {
			return {};
		}
		return std::unique_ptr<EditorPlayOwner>(new (std::nothrow) EditorPlayOwner(editor));
	}

	EditorPlayOwner(const EditorPlayOwner &) = delete;
	EditorPlayOwner &operator=(const EditorPlayOwner &) = delete;
	EditorPlayOwner(EditorPlayOwner &&) = delete;
	EditorPlayOwner &operator=(EditorPlayOwner &&) = delete;

	[[nodiscard]] PlayOwner &commands() noexcept { return owner; }

	[[nodiscard]] Status start_selected(std::uint64_t expected_revision,
			const std::map<documents::Key, StableId> &assigned, std::uint64_t origin_us) noexcept {
		return launch(expected_revision, assigned, origin_us, nullptr);
	}

	[[nodiscard]] Status start_selected(std::uint64_t expected_revision,
			const std::map<documents::Key, StableId> &assigned, std::uint64_t origin_us,
			const EditorDetach &detach) noexcept {
		return launch(expected_revision, assigned, origin_us, &detach);
	}

private:
	Status launch(std::uint64_t revision, const std::map<documents::Key, StableId> &assigned,
			std::uint64_t origin_us, const EditorDetach *detach) noexcept {
		DetachReceipt staged;
		const auto result = owner.start_selected(origin_us, [&](SessionBridge &bridge) noexcept {
			if (detach && detach->receipt.armed()) {
				return Status::Refused;
			}
			return EditorLaunch::launch_current(bridge, port.editor, revision, assigned,
					detach ? &detach->actor : nullptr, detach ? detach->actor_id : 0, detach ? &staged : nullptr);
		});
		// A successful cook alone does not prove that the loop was attached.
		if (result == Status::Ok && detach) {
			detach->receipt.count = std::move(staged.count);
		}
		return result;
	}
};

} // namespace egp::bridge
