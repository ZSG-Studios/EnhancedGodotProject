#include "inspector.h"

#include <algorithm>
#include <utility>

namespace egp::documents {
namespace {

struct Branch {
	Doc definition;
	std::vector<Placement> path;
	StableId anchor;
};

std::shared_ptr<const Hierarchy> project(const Draft &draft, std::uint64_t revision) {
	// save() is the current adapter's validity check. Never walk an invalid
	// dependency graph. Conflicts remain visible in a valid authoring draft.
	if (!draft.save()) {
		return {};
	}
	const Scene &scene = draft.scene();
	std::map<Doc, const Definition *> catalog;
	for (const Definition &definition : scene.definitions) {
		catalog.emplace(definition.pin.doc, &definition);
	}

	std::map<StableId, std::vector<HierarchyRow>> children;
	std::vector<Branch> pending{ { scene.entry.doc, {}, 0 } };
	while (!pending.empty()) {
		Branch branch = std::move(pending.back());
		pending.pop_back();
		const Definition &definition = *catalog.at(branch.definition);
		const auto parent_id = [&](std::optional<Object> object) {
			return object ? draft.id({ scene.instance, branch.path, *object }).value_or(0) : branch.anchor;
		};
		for (const Node &node : definition.nodes) {
			Key key{ scene.instance, branch.path, node.id };
			const auto id = draft.id(key);
			const auto member = id ? draft.member(*id) : std::nullopt;
			const StableId parent = parent_id(node.parent);
			if (!member || (node.parent && !parent)) {
				return {};
			}
			children[parent].push_back({ *id, parent, 0, std::move(key), definition.pin, node.label, *member, node.local });
		}
		for (const Place &place : definition.placements) {
			const StableId anchor = parent_id(place.parent);
			if (place.parent && !anchor) {
				return {};
			}
			pending.push_back({ place.source.doc, branch.path, anchor });
			pending.back().path.push_back(place.id);
		}
	}

	// Use a stack so deep nesting does not consume the editor's call stack.
	Hierarchy result{ revision, {}, draft.conflicts() };
	std::vector<HierarchyRow> stack;
	const auto queue_children = [&](StableId parent, std::size_t depth) {
		auto group = children.find(parent);
		if (group == children.end()) {
			return;
		}
		auto &rows = group->second;
		std::sort(rows.begin(), rows.end(), [](const HierarchyRow &a, const HierarchyRow &b) {
			return std::tie(a.membership.order, a.id) > std::tie(b.membership.order, b.id);
		});
		for (HierarchyRow &row : rows) {
			row.depth = depth;
			stack.push_back(std::move(row));
		}
		children.erase(group);
	};
	queue_children(0, 0);
	while (!stack.empty()) {
		result.rows.push_back(std::move(stack.back()));
		stack.pop_back();
		const HierarchyRow &row = result.rows.back();
		queue_children(row.id, row.depth + 1);
	}
	if (!children.empty()) {
		return {};
	}
	return std::make_shared<const Hierarchy>(std::move(result));
}

} // namespace

void Inspector::refresh() {
	const auto revision = history.revision();
	if (cached_revision == revision) {
		return;
	}
	auto next = project(history.current(), revision);
	std::map<StableId, std::size_t> positions;
	if (next) {
		for (std::size_t i = 0; i < next->rows.size(); ++i) {
			positions.emplace(next->rows[i].id, i);
		}
	}
	if (selection && (!positions.count(selected_id) || history.current().id(*selection) != selected_id)) {
		clear();
	}
	tree = std::move(next);
	indices = std::move(positions);
	cached_revision = revision;
}

std::optional<Hierarchy> Inspector::hierarchy() {
	refresh();
	return tree ? std::optional<Hierarchy>(*tree) : std::nullopt;
}

std::shared_ptr<const Hierarchy> Inspector::conflict_view() {
	refresh();
	return tree && !tree->conflicts.empty() ? tree : nullptr;
}

bool Inspector::discard_conflict(const std::shared_ptr<const Hierarchy> &view, std::size_t index) {
	if (!view || view != tree || view->revision != history.revision() || index >= view->conflicts.size()) {
		return false;
	}
	const Conflict &conflict = view->conflicts[index];
	const auto before = history.current().explicit_value(conflict.target);
	return before && history.discard_conflict(view->revision, conflict, *before);
}

bool Inspector::select(std::uint64_t expected_revision, StableId id) {
	if (expected_revision != history.revision()) {
		return false;
	}
	refresh();
	const auto found = indices.find(id);
	if (found == indices.end()) {
		return false;
	}
	selection = std::make_shared<const Key>(tree->rows[found->second].key);
	selected_id = id;
	return true;
}

void Inspector::clear() {
	selection.reset();
	selected_id = 0;
}

std::optional<InspectorView> Inspector::inspect() {
	refresh();
	if (!selection) {
		return {};
	}
	const HierarchyRow &row = tree->rows[indices.at(selected_id)];
	Target target{ *selection, Component::transform, Field::local, {} };
	const auto value = history.current().explicit_value(target);
	return InspectorView{ row, InspectorToken(selection, cached_revision), std::move(target),
		row.inherited, value, value.value_or(row.inherited) };
}

bool Inspector::edit(const InspectorToken &token, std::optional<Vec3> value) {
	if (!selection || token.selection != selection || token.revision != history.revision()) {
		return false;
	}
	const auto view = inspect();
	if (!view) {
		return false;
	}
	return history.commit(token.revision, { Property{ view->target, view->explicit_value, value } });
}

bool Inspector::set_local(const InspectorToken &token, Vec3 value) {
	return edit(token, value);
}

bool Inspector::clear_local(const InspectorToken &token) {
	return edit(token, {});
}

bool Inspector::undo(std::uint64_t expected_revision) {
	return history.undo(expected_revision);
}

bool Inspector::redo(std::uint64_t expected_revision) {
	return history.redo(expected_revision);
}

} // namespace egp::documents
