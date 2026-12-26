#include "prefab_edits.h"
#include "inspector.h"

#include <algorithm>
#include <map>
#include <utility>

namespace egp::documents {

std::shared_ptr<const PrefabPreview> PrefabEdits::preview_local(std::uint64_t expected, StableId anchor,
		const std::vector<PrefabLocalEdit> &edits) {
	pending.reset();
	definition.reset();
	if (!anchor || edits.empty() || expected != history.revision() || expected == UINT64_MAX) {
		return {};
	}
	const auto tree = Inspector(history).hierarchy();
	if (!tree || !tree->conflicts.empty() || edits.size() > tree->rows.size()) {
		return {};
	}
	const auto root = std::find_if(tree->rows.begin(), tree->rows.end(), [anchor](const HierarchyRow &row) {
		return row.id == anchor;
	});
	if (root == tree->rows.end() || root->key.path.empty()) {
		return {};
	}

	std::map<StableId, std::optional<Vec3>> requested;
	for (const auto &edit : edits) {
		if (!requested.emplace(edit.id, edit.value).second) {
			return {};
		}
	}

	// Use the same Draft checks and order as the eventual Property batch.
	// Inspector preorder ends this instance subtree at the next peer or ancestor.
	Draft staged = history.current();
	PrefabPreview result{ expected, anchor, {} };
	result.changes.reserve(edits.size());
	for (auto row = root; row != tree->rows.end(); ++row) {
		if (row != root && row->depth <= root->depth) {
			break;
		}
		const auto found = requested.find(row->id);
		if (found == requested.end()) {
			continue;
		}
		Target target{ row->key, Component::transform, Field::local, {} };
		const auto before = staged.explicit_value(target);
		if (!staged.apply({ staged.revision(), target, before, found->second }) || !staged.conflicts().empty()) {
			return {};
		}
		result.changes.push_back({ row->id, row->pin, { std::move(target), before, found->second }, row->inherited });
	}
	if (result.changes.size() != edits.size()) {
		return {};
	}
	pending = std::make_shared<const PrefabPreview>(std::move(result));
	return pending;
}

bool PrefabEdits::commit(const std::shared_ptr<const PrefabPreview> &preview) {
	if (!pending || preview != pending || pending->revision != history.revision()) {
		return false;
	}
	std::vector<Operation> batch;
	batch.reserve(pending->changes.size());
	for (const auto &change : pending->changes) {
		batch.emplace_back(change.property);
	}
	const auto revision = pending->revision;
	pending.reset();
	return history.commit(revision, batch);
}

bool PrefabEdits::cancel(const std::shared_ptr<const PrefabPreview> &preview) {
	if (!pending || preview != pending) {
		return false;
	}
	pending.reset();
	return true;
}

std::shared_ptr<const DefinitionPreview> PrefabEdits::preview_definition(std::uint64_t expected, StableId source) {
	pending.reset();
	definition.reset();
	if (!source || expected != history.revision() || expected == UINT64_MAX) {
		return {};
	}
	const auto tree = Inspector(history).hierarchy();
	if (!tree || !tree->conflicts.empty()) {
		return {};
	}
	const auto selected = std::find_if(tree->rows.begin(), tree->rows.end(), [source](const HierarchyRow &row) {
		return row.id == source;
	});
	if (selected == tree->rows.end()) {
		return {};
	}
	const Draft &current = history.current();
	Target target{ selected->key, Component::transform, Field::local, {} };
	const auto value = current.explicit_value(target);
	if (!value) {
		return {};
	}

	DefinitionLocal edit{ source, std::move(target), selected->pin, selected->inherited, *value };
	// Re-expand the entire candidate before offering the edit. An inherited
	// change can invalidate a transform far below a different placement.
	Draft staged = current;
	if (!staged.apply_definition(edit)) {
		return {};
	}
	DefinitionPreview result{ expected, std::move(edit), {} };
	for (const HierarchyRow &row : tree->rows) {
		if (row.pin.doc != selected->pin.doc || row.key.object != selected->key.object) {
			continue;
		}
		Target occurrence{ row.key, Component::transform, Field::local, {} };
		const auto local = current.explicit_value(occurrence);
		result.instances.push_back({ row.id, std::move(occurrence), local,
				local.value_or(row.inherited), local.value_or(*value) });
	}
	definition = std::make_shared<const DefinitionPreview>(std::move(result));
	return definition;
}

bool PrefabEdits::commit_definition(const std::shared_ptr<const DefinitionPreview> &preview) {
	if (!definition || preview != definition || definition->revision != history.revision()) {
		return false;
	}
	auto accepted = std::move(definition);
	return history.commit(accepted->revision, { accepted->edit });
}

bool PrefabEdits::cancel_definition(const std::shared_ptr<const DefinitionPreview> &preview) {
	if (!definition || preview != definition) {
		return false;
	}
	definition.reset();
	return true;
}

} // namespace egp::documents
