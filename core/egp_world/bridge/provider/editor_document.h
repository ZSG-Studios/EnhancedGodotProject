#pragma once

#include "core/egp_world/authoring_image.h"
#include "core/egp_world/editor_session.h"

#ifdef EGP_SELECTED_DESKTOP
#include "project_entry.h"
#endif

#include <cstdint>
#include <map>
#include <memory>
#include <optional>
#include <utility>

namespace egp::bridge {

// Editor thread only. UI tab order holds keys, never editors or map iterators.
class EditorDocuments final {
	struct Identity {};

public:
	using Tab = std::shared_ptr<const Identity>;

#ifdef EGP_SELECTED_DESKTOP
	// The desktop host retains this exclusive slot until after all handbacks.
	explicit EditorDocuments(std::unique_ptr<GuardedProject> &slot) noexcept : active(slot) {}
#else
	EditorDocuments() = default;
#endif
	EditorDocuments(const EditorDocuments &) = delete;
	EditorDocuments &operator=(const EditorDocuments &) = delete;

	[[nodiscard]] Tab open(const documents::AuthoringImage &image) {
		return insert(image, false);
	}

	[[nodiscard]] Tab current() const noexcept { return selected; }

	[[nodiscard]] bool select(const Tab &tab) {
		if (busy || !tabs.contains(tab)) {
			return false;
		}
		selected = tab;
		return true;
	}

	// Borrow between commands only. The editor address survives tab moves.
	[[nodiscard]] documents::EditorSession *editor(const Tab &tab) {
		const auto found = tabs.find(tab);
		if (busy || found == tabs.end()) {
			return nullptr;
		}
		auto &entry = found->second;
#ifdef EGP_SELECTED_DESKTOP
		if (running == tab) {
			return active && active.get() == borrowed ? active->editor() : nullptr;
		}
		if (entry.project) {
			return entry.project->editor();
		}
#endif
		return entry.local.get();
	}

	// Retire UI borrows first. Active gameplay requires explicit stop.
	[[nodiscard]] bool close(const Tab &tab) {
		const auto found = tabs.find(tab);
		if (busy || found == tabs.end()) {
			return false;
		}
#ifdef EGP_SELECTED_DESKTOP
		if (running == tab) {
			return false;
		}
#endif
		const auto *session = editor(tab);
		if (!session || session->playing()) {
			return false;
		}
#ifdef EGP_SELECTED_DESKTOP
		if (found->second.project) {
			found->second.project->close();
		}
#endif
		if (selected == tab) {
			selected.reset();
		}
		tabs.erase(found);
		return true;
	}

#ifdef EGP_SELECTED_DESKTOP
	// No decision on projection failure. Preserve at shutdown, refuse discard.
	[[nodiscard]] std::optional<bool> dirty(const Tab &tab) const noexcept {
		const auto found = tabs.find(tab);
		if (found == tabs.end() || !found->second.local) {
			return false;
		}
		const auto &entry = found->second;
		const auto &history = entry.local->history();
		if (entry.created || history.undo_count()) {
			return true;
		}
		if (history.revision() == entry.opened_revision) {
			return false;
		}
		// An undone allocation can still raise the saved ID floor.
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
		try {
#endif
			const auto image = documents::encode_authoring(history);
			if (!image) {
				return {};
			}
			return image->high_water != history.current().high_water();
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
		} catch (...) {
			return {};
		}
#endif
	}

	[[nodiscard]] bool has_unsaved() const noexcept {
		for (const auto &pair : tabs) {
			if (dirty(pair.first).value_or(true)) {
				return true;
			}
		}
		return false;
	}

	[[nodiscard]] bool discardable(const Tab &tab, std::uint64_t cursor) {
		if (busy || active || running || !tab || tab != selected || !cursor) {
			return false;
		}
		const auto *session = editor(tab);
		return session && !session->playing() && session->history().revision() == cursor && dirty(tab).value_or(false);
	}

	[[nodiscard]] bool empty() const noexcept { return tabs.empty(); }

	[[nodiscard]] bool current_trial_available() const noexcept {
		if (busy || active || running || !selected) {
			return false;
		}
		const auto found = tabs.find(selected);
		return found != tabs.end() && found->second.project && found->second.project->editor();
	}

	[[nodiscard]] Tab open_trial(const documents::AuthoringImage &image) {
		return insert(image, true);
	}

	[[nodiscard]] Status begin(const Tab &tab, std::uint64_t initiating_revision) noexcept {
		if (busy || active || running || !tab || selected != tab) {
			return Status::Refused;
		}
		auto found = tabs.find(tab);
		if (found == tabs.end() || !found->second.project) {
			return Status::Refused;
		}
		auto &opened = found->second.project;
		auto *session = opened->editor();
		if (!session) {
			return Status::Closed;
		}
		busy = true;
		const auto result = begin_project_selection(opened, session->history(), initiating_revision, active);
		if (result == Status::Ok) {
			running = tab;
			borrowed = active.get();
		}
		busy = false;
		return result;
	}

	[[nodiscard]] Status stop(const Tab &tab) noexcept {
		if (busy || !tab || running != tab || !active || active.get() != borrowed) {
			return Status::Refused;
		}
		auto found = tabs.find(tab);
		if (found == tabs.end()) {
			return Status::Refused;
		}
		busy = true;
		const auto result = end_project_selection(active, found->second.project);
		if (result == Status::Ok) {
			borrowed = nullptr;
			running.reset();
		}
		busy = false;
		return result;
	}
#endif

private:
	struct Entry {
		std::unique_ptr<documents::EditorSession> local;
#ifdef EGP_SELECTED_DESKTOP
		std::unique_ptr<GuardedProject> project;
		std::uint64_t opened_revision = 0;
		bool created = false;
		Tab copied_from;
		std::uint64_t display_order = 0;
#endif
	};

	std::map<Tab, Entry> tabs;
	Tab selected;
	bool busy = false;
#ifdef EGP_SELECTED_DESKTOP
	friend class EditorDocumentHost;
	std::uint64_t last_order = 0;
	// Called synchronously on the freshly inserted New tab, before publication.
	void mark_created(const Tab &tab) noexcept {
		const auto found = tabs.find(tab);
		if (found != tabs.end()) {
			found->second.created = true;
		}
	}

	std::unique_ptr<GuardedProject> &active;
	Tab running;
	GuardedProject *borrowed = nullptr;
#endif

	Tab insert(const documents::AuthoringImage &image, bool trial) {
		if (busy) {
			return {};
		}
		// Only a strict fresh reopen, with the ordinary default field budget.
		// The saved ID floor is already in this Draft. Never clone a live tab.
		const auto initial = documents::decode_authoring(image);
		if (!initial) {
			return {};
		}
		Entry next;
		next.local = std::make_unique<documents::EditorSession>(initial->current());
#ifdef EGP_SELECTED_DESKTOP
		next.opened_revision = next.local->history().revision();
		if (trial) {
			next.project = GuardedProject::acquire(next.local);
			if (!next.project) {
				return {};
			}
		}
#else
		(void)trial;
#endif
#ifdef EGP_SELECTED_DESKTOP
		if (last_order == UINT64_MAX) {
			return {};
		}
		next.display_order = last_order + 1;
#endif
		auto key = std::make_shared<const Identity>();
		if (!tabs.emplace(key, std::move(next)).second) {
			return {};
		}
#ifdef EGP_SELECTED_DESKTOP
		++last_order;
#endif
		selected = key;
		return key;
	}
};

} // namespace egp::bridge
