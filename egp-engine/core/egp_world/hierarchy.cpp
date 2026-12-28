#include "hierarchy.h"

#include <algorithm>
#include <iterator>
#include <utility>

namespace egp::documents {
namespace {

using Row = std::vector<HierarchyRow>::const_iterator;

Row locate(const Hierarchy &tree, StableId id) {
	return std::find_if(tree.rows.begin(), tree.rows.end(), [id](const HierarchyRow &row) {
		return row.id == id;
	});
}

// Inspector emits preorder, so descendants form one contiguous range.
Row subtree_end(const Hierarchy &tree, Row root) {
	return std::find_if(std::next(root), tree.rows.end(), [depth = root->depth](const HierarchyRow &row) {
		return row.depth <= depth;
	});
}

bool same_placement(const HierarchyRow &a, const HierarchyRow &b) {
	return a.key.scene == b.key.scene && a.key.path == b.key.path && a.pin.doc == b.pin.doc;
}

} // namespace

bool HierarchyController::select(std::uint64_t revision, StableId id, SelectionScope mode) {
	if (mode != SelectionScope::Node && mode != SelectionScope::Subtree) {
		return false;
	}
	auto next = std::make_shared<const SelectionScope>(mode);
	if (!inspector.select(revision, id)) {
		return false;
	}
	scope = std::move(next);
	return true;
}

void HierarchyController::clear() {
	inspector.clear();
	scope.reset();
}

bool HierarchyController::current(const HierarchyToken &token) const {
	return scope && token.scope == scope && token.revision == history.revision();
}

std::optional<HierarchySelection> HierarchyController::selection() {
	auto view = inspector.inspect();
	if (!scope || !view) {
		return {};
	}
	std::vector<StableId> ids{ view->row.id };
	if (*scope == SelectionScope::Subtree) {
		const auto tree = inspector.hierarchy();
		if (!tree) {
			return {};
		}
		const auto root = locate(*tree, view->row.id);
		if (root == tree->rows.end()) {
			return {};
		}
		const auto end = subtree_end(*tree, root);
		for (auto it = std::next(root); it != end; ++it) {
			ids.push_back(it->id);
		}
	}
	return HierarchySelection{ std::move(*view), std::move(ids), HierarchyToken(scope, history.revision()) };
}

bool HierarchyController::reparent(const HierarchyToken &token, StableId destination, Preserve mode) {
	if (!current(token)) {
		return false;
	}
	const auto view = inspector.inspect();
	if (!view || view->row.parent == destination) {
		return false;
	}
	const auto tree = inspector.hierarchy();
	if (!tree) {
		return false;
	}
	const auto root = locate(*tree, view->row.id);
	const auto end = tree->rows.end();
	if (root == end) {
		return false;
	}

	// A prefab's placement anchor is not a definition-local object parent.
	std::optional<Object> before;
	if (root->parent) {
		const auto parent = locate(*tree, root->parent);
		if (parent == end || !same_placement(*root, *parent)) {
			return false;
		}
		before = parent->key.object;
	}
	std::optional<Object> after;
	if (destination) {
		const auto target = locate(*tree, destination);
		if (target == end || !same_placement(*root, *target) ||
				(target >= root && target < subtree_end(*tree, root))) {
			return false;
		}
		after = target->key.object;
	}
	return history.commit(token.revision, { Reparent{ root->pin, root->key.object, before, after, mode } });
}

bool HierarchyController::override_local(const HierarchyToken &token, std::optional<Vec3> value) {
	if (!current(token)) {
		return false;
	}
	const auto view = inspector.inspect();
	if (!view) {
		return false;
	}
	if (*scope == SelectionScope::Node) {
		return value ? inspector.set_local(view->token, *value) : inspector.clear_local(view->token);
	}

	const auto tree = inspector.hierarchy();
	if (!tree) {
		return false;
	}
	const auto root = locate(*tree, view->row.id);
	if (root == tree->rows.end()) {
		return false;
	}
	const auto end = subtree_end(*tree, root);
	std::vector<Operation> batch;
	for (auto it = root; it != end; ++it) {
		Target target{ it->key, Component::transform, Field::local, {} };
		const auto before = history.current().explicit_value(target);
		if (before != value) {
			batch.emplace_back(Property{ std::move(target), before, value });
		}
	}
	return !batch.empty() && history.commit(token.revision, batch);
}

bool HierarchyController::set_local(const HierarchyToken &token, Vec3 value) {
	return override_local(token, value);
}

bool HierarchyController::clear_local(const HierarchyToken &token) {
	return override_local(token, {});
}

} // namespace egp::documents
