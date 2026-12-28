#pragma once

#ifdef EGP_SELECTED_DESKTOP

#include "editor_document_host.h"

#include <cstdint>
#include <optional>

namespace egp::bridge {

// One member of the editor host's lifetime, editor thread only. No queued
// callbacks. The host must report every activation transition synchronously.
class EditorStartIntent final {
	struct Request {
		EditorDocumentHost::Tab tab;
		std::uint64_t revision;
	};
	std::optional<Request> pending;
	bool dispatching = false;

	friend class EditorDocumentHost;
	EditorStartIntent() = default;
	EditorStartIntent(const EditorStartIntent &) = delete;
	EditorStartIntent &operator=(const EditorStartIntent &) = delete;

	// Called at the actual gesture, never from a delayed signal carrying an index.
	[[nodiscard]] bool request(EditorDocumentHost &host) {
		if (dispatching || pending) {
			return false;
		}
		const auto tab = host.current();
		if (!tab) {
			return false;
		}
		const auto revision = host.revision(tab);
		if (!revision) {
			return false;
		}
		pending.emplace(Request{ tab, revision });
		return true;
	}

	// Call after each successful open/select/close, before any further event.
	// Observing the final tab only at dispatch would miss A -> B -> A.
	void current_changed(EditorDocumentHost &host) {
		if (pending && pending->tab != host.current()) {
			cancel();
		}
	}

	// Also invalidate on a new pick, stop, context departure or shutdown.
	void cancel() noexcept { pending.reset(); }

	// Sole drain at the ordinary desktop barrier. Never call from a draw,
	// an input handler or a legacy iteration. Empty means no action.
	[[nodiscard]] std::optional<Status> dispatch(EditorDocumentHost &host) {
		if (dispatching) {
			return Status::Refused;
		}
		if (!pending) {
			return std::nullopt;
		}
		const auto captured = *pending;
		pending.reset();
		dispatching = true;
		struct Reset {
			bool &flag;
			~Reset() { flag = false; }
		} reset{ dispatching };
		if (host.current() != captured.tab || host.revision(captured.tab) != captured.revision) {
			return Status::Refused;
		}
		return host.begin(captured.tab, captured.revision);
	}
};

} // namespace egp::bridge

#endif
