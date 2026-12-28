#pragma once

#if defined(TOOLS_ENABLED) && defined(EGP_SELECTED_DESKTOP)

#include "editor_document_host.h"

#include <memory>
#include <optional>

namespace egp::bridge {

// Editor-thread owner for a new, independent, memory-only authoring project.
// Own this IN PLACE OF the bare host. No existing catalog can be attached.
class EditorProject final {
	struct Identity final {};
	std::shared_ptr<const Identity> identity;
	EditorDocumentHost host;

public:
	class Key final {
		friend class EditorProject;
		std::weak_ptr<const Identity> origin;

	public:
		Key() = default;
	};

	EditorProject() = default;
	EditorProject(const EditorProject &) = delete;
	EditorProject &operator=(const EditorProject &) = delete;

	// Explicit New Project only. The host has never escaped, so there are
	// no previous documents, retired IDs or outstanding reservations.
	[[nodiscard]] std::optional<Key> create_empty() & {
		if (identity) {
			return {};
		}
		auto fresh = std::make_shared<Identity>();
		if (!host.begin_project({ 0, 0, 0, 0 })) {
			return {};
		}
		identity = fresh;
		Key key;
		key.origin = identity;
		return key;
	}

	// Synchronous borrow only. Unknown keys never create or reset a project.
	// Preserve the owner through refused shutdown and checked handback.
	[[nodiscard]] EditorDocumentHost *resolve(const Key &key) & noexcept {
		if (!identity || key.origin.lock() != identity || !host.project_floor()) {
			return nullptr;
		}
		return &host;
	}
};

} // namespace egp::bridge

#endif
