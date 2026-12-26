#pragma once

#include "editor_cook_selection.h"

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>
#include <string>
#include <utility>
#include <vector>

namespace egp::documents {

// One row per activated entity, including those without a role. The label
// belongs to the resolved definition and is never used as an identifier.
struct SceneExportRow {
	StableId id;
	Key key;
	Pin pin;
	std::string label;
};

class SceneExportEntry {
public:
	struct Data {
		CookedScene product;
		std::uint64_t history_revision;
		std::uint64_t draft_revision;
		StableId picked;
		std::vector<SceneExportRow> rows; // Same stable-ID order as product.get()->scene.
	};

	// Keep an entry alive while borrowing its data. A moved-from entry has none.
	[[nodiscard]] const Data *get() const noexcept { return data.get(); }

	// Supply the expected graph independently, e.g. from a reopened authored
	// image. A second cook of identical values is still a different issuance.
	[[nodiscard]] bool matches(const CookedScene &candidate, const SceneRoles &expected) const {
		const auto *issued = candidate.get();
		return data && issued && data->product.get() == issued && same_roles(*issued, expected);
	}

private:
	friend std::optional<SceneExportEntry> pick_and_export_entry(EditorSession &,
			const std::shared_ptr<const EditorFrame> &, ViewportRay, const CookSelection &, std::size_t);

	std::shared_ptr<const Data> data;

	explicit SceneExportEntry(Data value) : data(std::make_shared<const Data>(std::move(value))) {}

	static bool same_roles(const CookedScene::Data &product, const SceneRoles &expected) {
		const auto same_node = [](const CookedNode &node, const SceneNodeBinding &b) {
			const auto &a = node.binding;
			return !(a.key < b.key) && !(b.key < a.key) && a.identity == b.identity &&
					a.role == b.role && a.behavior_tree == b.behavior_tree;
		};
		const auto same_task = [](const auto &a, const auto &b) {
			return a.identity == b.identity && a.child_ids == b.child_ids && a.override_names == b.override_names;
		};
		const auto same_tree = [&](const SceneTree &a, const SceneTree &b) {
			return a.root_task == b.root_task && same_task(a, b);
		};
		return std::equal(product.nodes.begin(), product.nodes.end(), expected.nodes.begin(), expected.nodes.end(), same_node) &&
				std::equal(product.trees.begin(), product.trees.end(), expected.trees.begin(), expected.trees.end(), same_tree) &&
				std::equal(product.sequences.begin(), product.sequences.end(), expected.sequences.begin(), expected.sequences.end(), same_task);
	}
};

// Run at the editor's single-writer barrier. The existing click and cook own
// frame admission, History identity, explicit entry/root and assigned keys.
// Never accept a detached product for decoration with a later edit's labels.
[[nodiscard]] inline std::optional<SceneExportEntry> pick_and_export_entry(
		EditorSession &editor, const std::shared_ptr<const EditorFrame> &frame,
		ViewportRay ray, const CookSelection &entry, std::size_t hit_index = 0) {
	const auto &history = editor.history();
	const auto revision = history.revision();
	auto product = pick_and_cook_entry(editor, frame, ray, entry, hit_index);
	if (!product || !product->get()) {
		return std::nullopt;
	}

	const auto picked = editor.selection();
	auto hierarchy = editor.hierarchy();
	const auto &draft = history.current();
	const auto &roles = draft.scene().roles;
	const auto &issued = *product->get();
	if (!picked || !hierarchy || hierarchy->revision != revision || history.revision() != revision ||
			!hierarchy->conflicts.empty() || hierarchy->rows.size() != issued.scene.size() ||
			!roles || !SceneExportEntry::same_roles(issued, *roles)) {
		return std::nullopt;
	}

	auto &rows = hierarchy->rows;
	std::sort(rows.begin(), rows.end(), [](const HierarchyRow &a, const HierarchyRow &b) { return a.id < b.id; });
	std::vector<SceneExportRow> output;
	output.reserve(rows.size());
	for (std::size_t i = 0; i < rows.size(); ++i) {
		auto &row = rows[i];
		const auto &record = issued.scene[i];
		if (row.id != record.id || row.parent != record.parent || row.key.scene != issued.instance ||
				draft.id(row.key) != row.id) {
			return std::nullopt;
		}
		output.push_back({ row.id, std::move(row.key), row.pin, std::move(row.label) });
	}
	return SceneExportEntry({ std::move(*product), revision, draft.revision(), picked->root.row.id, std::move(output) });
}

} // namespace egp::documents
