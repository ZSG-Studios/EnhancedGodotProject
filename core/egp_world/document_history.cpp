#include "document_history.h"

#include <algorithm>
#include <iterator>
#include <utility>

namespace egp::documents {
namespace {

struct InstanceNode {
	StableId id;
	std::optional<Key> parent;
	Vec3 local;
	std::optional<Vec3> value;
};

using Nodes = std::map<Key, InstanceNode>;

Target translation(const Key &key) {
	return { key, Component::transform, Field::local, {} };
}

// Walk only a validated draft. The adapter currently exposes lookup by key,
// but no iterator over its stable bindings or explicit property values.
bool collect(const Draft &draft, Doc affected, Object object, Nodes &nodes, std::vector<Key> &targets) {
	const Scene &scene = draft.scene();
	std::map<Doc, const Definition *> definitions;
	for (const Definition &def : scene.definitions) {
		definitions.emplace(def.pin.doc, &def);
	}
	struct Task {
		Doc doc;
		std::vector<Placement> path;
		std::optional<Key> anchor;
	};
	std::vector<Task> pending{ { scene.entry.doc, {}, {} } };
	while (!pending.empty()) {
		Task task = std::move(pending.back());
		pending.pop_back();
		const Definition &def = *definitions.at(task.doc);
		for (const Node &node : def.nodes) {
			const Key key{ scene.instance, task.path, node.id };
			const auto id = draft.id(key);
			if (!id) {
				return false;
			}
			auto parent = task.anchor;
			if (node.parent) {
				parent = Key{ scene.instance, task.path, *node.parent };
			}
			const auto value = draft.explicit_value(translation(key));
			nodes.emplace(key, InstanceNode{ *id, parent, value.value_or(node.local), value });
			if (task.doc == affected && node.id == object) {
				targets.push_back(key);
			}
		}
		for (const Place &place : def.placements) {
			Task child{ place.source.doc, task.path, {} };
			if (place.parent) {
				child.anchor = Key{ scene.instance, task.path, *place.parent };
			}
			child.path.push_back(place.id);
			pending.push_back(std::move(child));
		}
	}
	return !targets.empty();
}

// Match World's root-to-leaf addition order, including enclosing prefab anchors.
Vec3 position(const Nodes &nodes, const Key &key) {
	std::vector<Vec3> chain;
	const InstanceNode *node = &nodes.at(key);
	while (node) {
		chain.push_back(node->local);
		node = node->parent ? &nodes.at(*node->parent) : nullptr;
	}
	Vec3 result;
	for (auto it = chain.rbegin(); it != chain.rend(); ++it) {
		result = { result.x + it->x, result.y + it->y, result.z + it->z };
	}
	return result;
}

// Advance each containing pin once, even with shared nested dependencies.
bool revise(Scene &scene, Doc changed) {
	std::map<Doc, std::vector<Doc>> parents;
	for (const Definition &def : scene.definitions) {
		for (const Place &place : def.placements) {
			parents[place.source.doc].push_back(def.pin.doc);
		}
	}
	std::set<Doc> affected{ changed };
	std::vector<Doc> pending{ changed };
	while (!pending.empty()) {
		const Doc doc = pending.back();
		pending.pop_back();
		for (Doc parent : parents[doc]) {
			if (affected.insert(parent).second) {
				pending.push_back(parent);
			}
		}
	}
	for (Definition &def : scene.definitions) {
		if (affected.count(def.pin.doc)) {
			if (def.pin.revision == UINT64_MAX) {
				return false;
			}
			++def.pin.revision;
		}
	}
	for (Definition &def : scene.definitions) {
		for (Place &place : def.placements) {
			if (affected.count(place.source.doc)) {
				++place.source.revision;
			}
		}
	}
	++scene.entry.revision;
	return true;
}

// Validate the final hierarchy without evaluating an unoverridden pose.
// Draft::apply expands after each edit. With zero defaults, applying effective
// translations parent first makes every unvisited descendant inherit a finite
// ancestor position, even when the authored defaults would overflow.
bool rebuild_effective(Draft &draft, Scene scene, const Nodes &nodes) {
	Scene neutral = scene;
	for (Definition &def : neutral.definitions) {
		for (Node &node : def.nodes) {
			node.local = {};
		}
	}
	Draft staged(std::move(neutral), nodes.begin()->second.id);
	std::set<Key> applied;
	for (const auto &[key, node] : nodes) {
		if (staged.id(key) != node.id) {
			return false;
		}
		std::vector<Key> chain;
		for (auto next = std::optional<Key>{ key }; next && applied.insert(*next).second; next = nodes.at(*next).parent) {
			chain.push_back(*next);
		}
		for (auto it = chain.rbegin(); it != chain.rend(); ++it) {
			const auto &row = nodes.at(*it);
			if (!staged.apply({ staged.revision(), translation(*it), {}, row.value.value_or(row.local) })) {
				return false;
			}
		}
	}

	// Every local is now explicit. Restore the authored defaults underneath
	// those values without changing any effective pose. Only this unpublished,
	// non-const scratch Draft is touched. Re-expand from its checkpoint before
	// exposing any state. Draft has no bulk scene + override constructor.
	const_cast<Scene &>(staged.scene()) = std::move(scene);
	auto saved = staged.save();
	if (!saved) {
		return false;
	}
	Draft rebuilt(std::move(*saved));
	for (const auto &[key, node] : nodes) {
		if (rebuilt.id(key) != node.id || (!node.value &&
				!rebuilt.apply({ rebuilt.revision(), translation(key), node.local, {} }))) {
			return false;
		}
	}
	if (!rebuilt.conflicts().empty()) {
		return false;
	}
	draft = std::move(rebuilt);
	return true;
}

bool apply(Draft &draft, const Reparent &op) {
	if (op.before == op.after || (op.mode != Preserve::Local && op.mode != Preserve::World)) {
		return false;
	}
	Scene scene = draft.scene();
	if (op.pin.doc != scene.entry.doc && (!op.before || !op.after)) {
		return false;
	}
	auto def = std::find_if(scene.definitions.begin(), scene.definitions.end(), [&](const Definition &candidate) {
		return candidate.pin.doc == op.pin.doc && candidate.pin.revision == op.pin.revision;
	});
	if (def == scene.definitions.end()) {
		return false;
	}
	auto child = std::find_if(def->nodes.begin(), def->nodes.end(), [&](const Node &node) { return node.id == op.object; });
	if (child == def->nodes.end() || child->parent != op.before || !revise(scene, op.pin.doc)) {
		return false;
	}
	child->parent = op.after;

	Nodes nodes;
	std::vector<Key> targets;
	if (!collect(draft, op.pin.doc, op.object, nodes, targets)) {
		return false;
	}

	if (op.mode == Preserve::World) {
		for (const Key &key : targets) {
			const Vec3 old = position(nodes, key);
			const Key destination{ key.scene, key.path, op.after.value_or(Object{}) };
			if (op.after && !nodes.contains(destination)) {
				return false;
			}
			const Vec3 base = op.after ? position(nodes, destination) : Vec3{};
			const Vec3 local{ old.x - base.x, old.y - base.y, old.z - base.z };
			const Vec3 restored{ base.x + local.x, base.y + local.y, base.z + local.z };
			if (restored != old) {
				return false;
			}
			auto &node = nodes.at(key);
			if (local != node.local) {
				node.value = local;
			}
		}
	}
	for (const Key &key : targets) {
		auto &parent = nodes.at(key).parent;
		if (op.after) {
			parent = Key{ key.scene, key.path, *op.after };
		} else {
			parent.reset();
		}
	}

	// Prefer sparse replay when defaults and intermediate poses are valid.
	Draft rebuilt(scene, nodes.begin()->second.id);
	for (const auto &[key, node] : nodes) {
		if (rebuilt.id(key) != node.id ||
				(node.value && !rebuilt.apply({ rebuilt.revision(), translation(key), {}, node.value }))) {
			return rebuild_effective(draft, std::move(scene), nodes);
		}
	}
	if (!rebuilt.conflicts().empty()) {
		return false;
	}
	draft = std::move(rebuilt);
	return true;
}

bool apply(Draft &draft, const Property &op) {
	return draft.apply({ draft.revision(), op.target, op.before, op.after }).has_value();
}

bool apply(Draft &draft, const Rename &op) {
	return draft.rename(op.pin, op.object, op.label);
}

bool apply(Draft &draft, const MoveRoot &op) {
	return draft.move(op.root, op.expected, op.destination);
}

} // namespace

History::History(Draft initial) {
	states.push_back(std::move(initial));
	cursor = states.begin();
}

bool History::commit(std::uint64_t expected, const std::vector<Operation> &batch) {
	if (version != expected || version == UINT64_MAX || batch.empty() || !current().conflicts().empty()) {
		return false;
	}
	const auto saved = current().save();
	if (!saved) {
		return false;
	}
	Draft next(*saved);
	for (const Operation &op : batch) {
		if (op.valueless_by_exception() || !std::visit([&](const auto &edit) { return apply(next, edit); }, op) ||
				!next.conflicts().empty()) {
			return false;
		}
	}

	// Allocate the new state before discarding any redo states. List insertion
	// preserves the previous cursor. Only nonthrowing operations follow it.
	cursor = states.insert(std::next(cursor), std::move(next));
	states.erase(std::next(cursor), states.end());
	++depth;
	++version;
	return true;
}

bool History::undo(std::uint64_t expected) {
	if (version != expected || version == UINT64_MAX || !undo_count()) {
		return false;
	}
	--cursor;
	--depth;
	++version;
	return true;
}

bool History::redo(std::uint64_t expected) {
	if (version != expected || version == UINT64_MAX || !redo_count()) {
		return false;
	}
	++cursor;
	++depth;
	++version;
	return true;
}

} // namespace egp::documents
