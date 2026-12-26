#pragma once

#include "cooked_scene.h"
#include "editor_session.h"

#include <cstddef>
#include <memory>
#include <optional>

namespace egp::documents {

// One editor-thread gesture. The click retains its normal selection semantics
// even if export is refused. Pass the returned owner directly to the consumer.
[[nodiscard]] inline std::optional<CookedScene> pick_and_cook_entry(
		EditorSession &editor, const std::shared_ptr<const EditorFrame> &frame,
		ViewportRay ray, const CookSelection &entry, std::size_t hit_index = 0) {
	// Only the session knows whether this exact frame is still displayed.
	// It also checks the projection epoch and both History and Draft revisions.
	const auto action = editor.click(frame, ray, hit_index);
	if (action != ViewportAction::Selected && action != ViewportAction::Unchanged) {
		return std::nullopt;
	}
	// A miss with no prior selection also reports Unchanged.
	const auto picked = editor.selection();
	if (!picked) {
		return std::nullopt;
	}

	auto product = cook_entry(editor.history(), entry);
	if (!product || !product->get()) {
		return std::nullopt;
	}
	const auto &data = *product->get();
	const auto &row = picked->root.row;
	if (row.id == data.root || row.membership.placed_root != data.root) {
		return std::nullopt;
	}
	// Match the full placement, not just the prefab's local object number.
	for (const auto &node : data.nodes) {
		const auto &key = node.binding.key;
		if (node.id == row.id && !(key < row.key) && !(row.key < key)) {
			return product;
		}
	}
	return std::nullopt;
}

} // namespace egp::documents
