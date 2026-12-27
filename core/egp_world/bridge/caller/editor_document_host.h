#pragma once

#ifdef EGP_SELECTED_DESKTOP

#include "editor_release.h"
#include "session_bridge.h"

#include <cstdint>
#include <memory>
#include <optional>
#ifdef TOOLS_ENABLED
#include <string>
#include <string_view>
#include <vector>
#endif

namespace egp::documents {
struct AuthoringImage;
#ifdef TOOLS_ENABLED
class History;
#endif
}

namespace egp::bridge {

// One member of EditorNode. All calls are synchronous on its editor thread.
// Finish shutdown between passes before destroying the editor.
class EditorDocumentHost final {
public:
	class Tab final {
		friend class EditorDocumentHost;
		std::shared_ptr<const void> key;

	public:
		Tab() = default;
		explicit operator bool() const noexcept { return bool(key); }
		bool operator==(const Tab &other) const noexcept { return key == other.key; }
		bool operator!=(const Tab &other) const noexcept { return !(*this == other); }
	};

	EditorDocumentHost();
	~EditorDocumentHost() noexcept;
	EditorDocumentHost(const EditorDocumentHost &) = delete;
	EditorDocumentHost &operator=(const EditorDocumentHost &) = delete;

	[[nodiscard]] Tab open(const documents::AuthoringImage &image);
	[[nodiscard]] Tab open_trial(const documents::AuthoringImage &image);
#ifdef TOOLS_ENABLED
	// Inclusive high-water marks of the four distinct ID spaces. Supply
	// the project's real reservations once, before using this host.
	struct ProjectFloor {
		std::uint64_t document, instance, object, stable;
		ProjectFloor(std::uint64_t doc, std::uint64_t scene, std::uint64_t node, std::uint64_t entity) noexcept :
				document(doc), instance(scene), object(node), stable(entity) {}
	};
	[[nodiscard]] bool begin_project(ProjectFloor floor);
	[[nodiscard]] std::optional<ProjectFloor> project_floor() const noexcept;
	class Document;

	// Native New command. Text is borrowed only for this synchronous call.
	struct NewNode {
		std::uint64_t object = 0;
		std::string_view label;
		std::string_view identity;
		double x = 0, y = 0, z = 0;
	};
	struct EmptySequencePlayer {
		NewNode node;
		std::string_view tree;
		std::string_view sequence;
	};
	struct NewDocument {
		std::uint64_t document = 0, revision = 0, instance = 0, first_id = 0;
		NewNode root;
		std::optional<EmptySequencePlayer> player;
	};
	struct CreatedDocument {
		Tab tab;
		std::uint64_t root_id;
		std::optional<std::uint64_t> player_id;
		// Keep this key across tab close to reopen the creation snapshot.
		std::shared_ptr<const Document> document{};
	};
	// Project mode takes only authored values and a nonzero pin revision.
	// All allocation fields must be zero. Explicit-ID hosts remain separate.
	[[nodiscard]] std::optional<CreatedDocument> reopen_created(const std::shared_ptr<const Document> &document);
	[[nodiscard]] std::optional<CreatedDocument> create_document(const NewDocument &input);

	// Synchronous editor commands. Copies start unpicked with a fresh cursor.
	[[nodiscard]] Tab open_committed(const documents::History &source, std::uint64_t revision);
	struct TabChoice {
		Tab tab;
		std::uint64_t revision, document, instance, order;
		bool trial, copy, running;
	};
	[[nodiscard]] std::vector<TabChoice> document_tabs() const;
	[[nodiscard]] bool navigate(const Tab &from, std::uint64_t cursor, const TabChoice &to);
	[[nodiscard]] bool can_close_copy(const Tab &tab, std::uint64_t cursor) const;
	[[nodiscard]] bool close_copy(const Tab &tab, std::uint64_t cursor);

	struct ActorChoice {
		std::uint64_t id;
		std::string identity;
	};
	[[nodiscard]] bool can_copy_document(const Tab &tab, std::uint64_t revision) const;
	[[nodiscard]] std::vector<ActorChoice> trial_actors(const Tab &tab, std::uint64_t revision) const;
	[[nodiscard]] bool pick_trial_actor(const Tab &tab, std::uint64_t revision, const ActorChoice &actor);
	[[nodiscard]] Tab open_trial_copy(const Tab &source, std::uint64_t revision);
	struct DiscardTarget {
		Tab tab;
		std::uint64_t revision, document, instance;
	};
	[[nodiscard]] std::optional<DiscardTarget> discard_target() const;
	[[nodiscard]] bool can_discard(const Tab &tab, std::uint64_t cursor) const;
	[[nodiscard]] bool request_discard(const Tab &tab, std::uint64_t cursor);
	void cancel_discard() noexcept;
	[[nodiscard]] bool confirm_discard();

	// Recovery only. These are values captured when the menu opens.
	struct Review {
		Tab from, to;
		std::uint64_t from_revision, to_revision, document, instance;
	};
	[[nodiscard]] std::optional<Review> next_unsaved() const;
	[[nodiscard]] bool review_unsaved(const Review &choice);
	[[nodiscard]] Tab held_trial() const noexcept;
	[[nodiscard]] bool request_blocked_stop(const Tab &held) noexcept;
	[[nodiscard]] bool in_dispatch() const noexcept;
	[[nodiscard]] std::optional<Status> drain_blocked_stop() noexcept;
#endif
	[[nodiscard]] Tab current() const noexcept;
	[[nodiscard]] bool select(const Tab &tab);
	// Explicit disposition only. Never close an edited tab as incidental cleanup.
	[[nodiscard]] bool close(const Tab &tab);
	[[nodiscard]] bool has_unsaved() const noexcept;
	[[nodiscard]] bool needs_handback() const noexcept;
	[[nodiscard]] std::uint64_t revision(const Tab &tab) const;
	[[nodiscard]] bool pick(const Tab &tab, std::uint64_t revision, std::uint64_t stable_id);

	[[nodiscard]] bool trial_actor_selected() const;
	// Capture in the gesture, drain only at the ordinary pre-iteration barrier.
	[[nodiscard]] bool request_start();
	void cancel_start() noexcept;
	[[nodiscard]] bool can_stop_trial() const noexcept;
	void request_stop() noexcept;
	// The same ordinary barrier services checked stop before any start.
	[[nodiscard]] std::optional<Status> drain_start();

	// Independent synchronous starts supersede any deferred gesture.
	[[nodiscard]] Status begin(const Tab &tab, std::uint64_t initiating_revision) noexcept;
	[[nodiscard]] Status stop(const Tab &tab) noexcept;
	[[nodiscard]] Status observe(const Tab &tab, Info &out) const noexcept;
	[[nodiscard]] bool shutdown() noexcept;
	// Between passes only. A blocked editor requires an explicit retry.
	[[nodiscard]] bool finish_desktop(bool keep_changes) noexcept;
	[[nodiscard]] EditorRelease::Mode release_mode() const noexcept { return release.mode(); }
	[[nodiscard]] bool retry_shutdown() noexcept;
	[[nodiscard]] bool cancel_shutdown_retry() noexcept { return release.cancel(); }

private:
	EditorRelease release;
	struct State;
	std::unique_ptr<State> state;
};

} // namespace egp::bridge

#endif
