#include "document_history.h"
#include "scene_operations.h"
#include "field_migration.h"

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
	// Expand the final graph and overrides together. No transient default
	// pose can overflow and existing noncontiguous IDs remain unchanged.
	if (draft.revision() == UINT64_MAX) {
		return false;
	}
	std::map<Key, StableId> bindings;
	std::map<Target, Vec3> overrides;
	for (const auto &[key, node] : nodes) {
		bindings.emplace(key, node.id);
		if (node.value) {
			overrides.emplace(translation(key), *node.value);
		}
	}
	// Preserve the previous rebuilt Draft revision (base plus replayed fields).
	// Only the History revision is monotonic across structural changes.
	const auto revision = std::uint64_t{ 1 } + overrides.size();
	auto rebuilt = Draft::rehydrate(std::move(scene), std::move(bindings), std::move(overrides),
			draft.high_water(), revision);
	if (!rebuilt) {
		return false;
	}
	draft = std::move(*rebuilt);
	return true;
}

bool apply(Draft &draft, const Property &op) {
	return draft.apply({ draft.revision(), op.target, op.before, op.after }).has_value();
}

bool apply(Draft &draft, const DefinitionLocal &op) {
	return draft.apply_definition(op);
}

bool apply(Draft &draft, const Rename &op) {
	return draft.rename(op.pin, op.object, op.label);
}

bool apply(Draft &draft, const MoveRoot &op) {
	return draft.move(op.root, op.expected, op.destination);
}

} // namespace

History::History(Draft initial, std::size_t field_budget) :
		field_limit(field_budget), reserved(initial.high_water()) {
	states.push_back(std::move(initial));
	cursor = states.begin();
}

std::optional<Checkpoint> History::save_authoring() const {
	return current().save_with_floor(reserved);
}

std::unique_ptr<History> History::reopen_authoring(const Checkpoint &saved, std::size_t field_budget) {
	if (!Draft::fits_field_budget(saved, field_budget)) {
		return {};
	}
	// Require exact bindings, but keep unresolved overrides editable.
	Draft initial(saved, true);
	if (!initial.valid) {
		return {};
	}
	return std::make_unique<History>(std::move(initial), field_budget);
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

	// Reparent can rebuild the graph. Reattach immutable metadata by ID.
	return next.carry_fields(current(), 0, 0, field_limit) && append(std::move(next));
}

bool History::discard_conflict(std::uint64_t expected, const Conflict &conflict, Vec3 before) {
	if (version != expected || version == UINT64_MAX) {
		return false;
	}
	const auto &conflicts = current().conflicts();
	const auto match = std::find_if(conflicts.begin(), conflicts.end(), [&](const Conflict &entry) {
		return entry.reason == conflict.reason && !(entry.target < conflict.target) && !(conflict.target < entry.target);
	});
	if (match == conflicts.end()) {
		return false;
	}

	// Draft checks the explicit prior value and recomputes the remaining conflicts.
	Draft next = current();
	if (!next.apply({ next.revision(), match->target, before, std::nullopt })) {
		return false;
	}
	return append(std::move(next));
}

bool History::commit_fields(std::uint64_t expected, StableId id, const AuthoredFields &group) {
	if (expected != version || version == UINT64_MAX || current().id(group.key) != id ||
			!current().conflicts().empty()) {
		return false;
	}
	Draft next = current();
	return next.replace_fields(group, field_limit) && append(std::move(next));
}

bool History::commit_bound_scene(std::uint64_t expected, const SceneCandidate &candidate) {
	if (version != expected || version == UINT64_MAX || candidate.revision != expected ||
			candidate.owner.lock() != identity || candidate.high_water < reserved ||
			current().revision() == UINT64_MAX || !current().conflicts().empty()) {
		return false;
	}
	const Scene &source = current().scene();
	if (source.instance != candidate.scene.instance || source.entry.doc != candidate.scene.entry.doc ||
			source.entry.revision == UINT64_MAX || candidate.scene.entry.revision != source.entry.revision + 1) {
		return false;
	}
	// A surviving key keeps its identity. New keys may not claim IDs from
	// discarded redo states, deleted entities or reserved allocation ranges.
	for (const auto &[key, id] : candidate.ids) {
		const auto prior = current().id(key);
		if (prior ? *prior != id : id <= reserved) {
			return false;
		}
	}

	auto next = Draft::rehydrate(candidate.scene, candidate.ids, candidate.overrides,
			candidate.high_water, current().revision() + 1);
	if (!next || next->activation_snapshot() != candidate.records ||
			!next->carry_fields(current(), candidate.selection_before, candidate.selection_after, field_limit)) {
		return false;
	}
	const StableId floor = candidate.high_water;
	append(std::move(*next));
	reserved = floor;
	return true;
}

bool History::append(Draft next) {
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
