#include "scene_operations.h"

#include "inspector.h"

#include <algorithm>
#include <set>
#include <utility>

namespace egp::documents {

SceneCandidate::SceneCandidate(const std::shared_ptr<const int> &origin, std::uint64_t version, Scene source,
		std::map<Key, StableId> bindings, std::map<Target, Vec3> values, StableId floor,
		Snapshot snapshot, StableId before, StableId after) :
		revision(version), scene(std::move(source)), ids(std::move(bindings)), overrides(std::move(values)),
		high_water(floor), records(std::move(snapshot)), selection_before(before), selection_after(after), owner(origin) {}

struct SceneStager {
	static StableId floor(const History &history) { return history.reserved; }

	static SceneCandidate finish(const History &history, Scene scene, std::map<Key, StableId> ids,
			std::map<Target, Vec3> overrides, StableId high_water, Snapshot records, StableId before, StableId after) {
		return SceneCandidate(history.identity, history.revision(), std::move(scene), std::move(ids),
				std::move(overrides), high_water, std::move(records), before, after);
	}
};

namespace {

struct Proposal {
	std::uint64_t revision;
	Scene scene;
	std::map<Key, StableId> ids;
	std::map<Target, Vec3> overrides;
	StableId high_water;
	Snapshot records;
	StableId selection_before;
	StableId selection_after;
};

Target local_target(const Key &key) {
	return { key, Component::transform, Field::local, {} };
}

Proposal begin_proposal(const History &history, const std::vector<HierarchyRow> &rows,
		StableId selected, StableId reserved_through) {
	const Draft &draft = history.current();
	Proposal result{ history.revision(), draft.scene(), {}, {}, std::max(reserved_through, SceneStager::floor(history)), {}, selected, 0 };
	for (const auto &row : rows) {
		result.high_water = std::max(result.high_water, row.id);
		result.ids.emplace(row.key, row.id);
		const Target target = local_target(row.key);
		if (const auto value = draft.explicit_value(target)) {
			result.overrides.emplace(target, *value);
		}
	}
	return result;
}

// Draft requires exactly the dependency closure. Removing the last instance
// drops unused definitions from this scene only.
void prune(Scene &scene) {
	std::map<Doc, const Definition *> definitions;
	for (const auto &def : scene.definitions) {
		definitions.emplace(def.pin.doc, &def);
	}
	std::set<Doc> used{ scene.entry.doc };
	std::vector<Doc> pending{ scene.entry.doc };
	while (!pending.empty()) {
		const auto doc = pending.back();
		pending.pop_back();
		for (const auto &place : definitions.at(doc)->placements) {
			if (used.insert(place.source.doc).second) {
				pending.push_back(place.source.doc);
			}
		}
	}
	std::erase_if(scene.definitions, [&](const Definition &def) { return !used.contains(def.pin.doc); });
}

// Reserve new IDs in key order, then validate the same final graph that
// History will install. Inherited defaults alone may overflow before overrides.
bool validate(Proposal &result) {
	for (auto &binding : result.ids) {
		if (!binding.second) {
			if (result.high_water == UINT64_MAX) {
				return false;
			}
			binding.second = ++result.high_water;
		}
	}
	const auto check = Draft::rehydrate(result.scene, result.ids, result.overrides, result.high_water);
	if (!check) {
		return false;
	}
	auto records = check->activation_snapshot();
	if (!records) {
		return false;
	}
	result.records = std::move(*records);
	return true;
}

struct BranchRemap {
	std::map<Object, Object> objects;
	std::map<Placement, Placement> placements;

	Key copy(Key key) const {
		if (key.path.empty()) {
			key.object = objects.at(key.object);
		} else {
			key.path.front() = placements.at(key.path.front());
		}
		return key;
	}
};

bool duplicate(Definition &entry, BranchRemap &branch, std::uint64_t object_max) {
	std::uint64_t place_max = 0;
	for (const Place &place : entry.placements) {
		place_max = std::max(place_max, static_cast<std::uint64_t>(place.id));
	}
	for (auto &item : branch.objects) {
		if (object_max == UINT64_MAX) {
			return false;
		}
		item.second = Object{ ++object_max };
	}
	for (auto &item : branch.placements) {
		if (place_max == UINT64_MAX) {
			return false;
		}
		item.second = Placement{ ++place_max };
	}
	const auto remap = [&](std::optional<Object> &parent) {
		if (parent && branch.objects.contains(*parent)) {
			parent = branch.objects.at(*parent);
		}
	};
	const auto count = entry.nodes.size();
	for (std::size_t i = 0; i < count; ++i) {
		if (branch.objects.contains(entry.nodes[i].id)) {
			Node node = entry.nodes[i];
			node.id = branch.objects.at(node.id);
			remap(node.parent);
			entry.nodes.push_back(std::move(node));
		}
	}
	const auto placements = entry.placements.size();
	for (std::size_t i = 0; i < placements; ++i) {
		if (branch.placements.contains(entry.placements[i].id)) {
			Place place = entry.placements[i];
			place.id = branch.placements.at(place.id);
			remap(place.parent);
			entry.placements.push_back(place);
		}
	}
	return true;
}

} // namespace

std::optional<SceneCandidate> stage_scene(History &history, std::uint64_t expected,
		StableId selected, const SceneCommand &command, StableId reserved_through) {
	if (expected != history.revision() || expected == UINT64_MAX || command.valueless_by_exception()) {
		return {};
	}
	const Draft &draft = history.current();
	const auto tree = Inspector(history).hierarchy();
	if (!tree || !tree->conflicts.empty() || draft.scene().entry.revision == UINT64_MAX) {
		return {};
	}
	const auto &rows = tree->rows;
	const auto root = std::find_if(rows.begin(), rows.end(), [selected](const HierarchyRow &row) {
		return row.id == selected;
	});
	const auto *insert = std::get_if<InsertNode>(&command);
	if (root == rows.end() && (selected || !insert)) {
		return {};
	}
	Proposal result = begin_proposal(history, rows, selected, reserved_through);
	auto &scene = result.scene;
	auto entry = std::find_if(scene.definitions.begin(), scene.definitions.end(), [&](const Definition &def) {
		return def.pin.doc == scene.entry.doc;
	});
	++scene.entry.revision;
	entry->pin = scene.entry;
	std::uint64_t object_max = 0;
	for (const auto &node : entry->nodes) {
		object_max = std::max(object_max, static_cast<std::uint64_t>(node.id));
	}
	std::optional<Key> created;
	if (insert) {
		if (object_max == UINT64_MAX || (selected && !root->key.path.empty())) {
			return {};
		}
		const Object id{ object_max + 1 };
		const auto parent = selected ? std::optional<Object>{ root->key.object } : std::nullopt;
		entry->nodes.push_back({ id, parent, insert->local, insert->label });
		created = Key{ scene.instance, {}, id };
		result.ids.emplace(*created, 0);
	} else {
		// Only a complete top-level placement may be changed as a unit.
		if (!root->key.path.empty()) {
			if (root->key.path.size() != 1 || (root->parent && std::none_of(rows.begin(), rows.end(),
					[&](const HierarchyRow &row) { return row.id == root->parent && row.key.path.empty(); }))) {
				return {};
			}
		}
		BranchRemap branch;
		auto end = root;
		do {
			if (end->key.path.empty()) {
				branch.objects.emplace(end->key.object, Object{});
			} else {
				branch.placements.emplace(end->key.path.front(), Placement{});
			}
			++end;
		} while (end != rows.end() && end->depth > root->depth);

		if (std::holds_alternative<DeleteSubtree>(command)) {
			std::erase_if(entry->nodes, [&](const Node &node) { return branch.objects.contains(node.id); });
			std::erase_if(entry->placements, [&](const Place &place) { return branch.placements.contains(place.id); });
			for (auto it = root; it != end; ++it) {
				result.ids.erase(it->key);
				result.overrides.erase(local_target(it->key));
			}
			result.selection_after = root->parent;
			prune(scene);
		} else {
			if (!duplicate(*entry, branch, object_max)) {
				return {};
			}
			for (auto it = root; it != end; ++it) {
				const Key key = branch.copy(it->key);
				result.ids.emplace(key, 0);
				if (const auto value = draft.explicit_value(local_target(it->key))) {
					result.overrides.emplace(local_target(key), *value);
				}
			}
			created = branch.copy(root->key);
		}
	}
	if (!validate(result)) {
		return {};
	}
	if (created) {
		result.selection_after = result.ids.at(*created);
	}
	return SceneStager::finish(history, std::move(result.scene), std::move(result.ids),
			std::move(result.overrides), result.high_water, std::move(result.records),
			result.selection_before, result.selection_after);
}

std::optional<SceneCandidate> stage_behavior_replacement(History &history, std::uint64_t expected,
		StableId selected, const Key &prior, const Node &replacement, const SceneRoles &roles,
		StableId reserved_through) {
	const Draft &draft = history.current();
	const Scene &source = draft.scene();
	if (expected != history.revision() || expected == UINT64_MAX || draft.revision() == UINT64_MAX ||
			source.entry.revision == UINT64_MAX || source.roles || source.definitions.size() != 1 ||
			!source.definitions.front().placements.empty() || !selected || !prior.path.empty() ||
			draft.id(prior) != selected || !replacement.parent || roles.nodes.size() != 2) {
		return {};
	}
	// The old leaf must have no authored payload to discard or implicitly
	// duplicate through History's selection-based retained field handling.
	if (draft.explicit_value(local_target(prior)) || draft.authored_fields(prior)) {
		return {};
	}
	const auto tree = Inspector(history).hierarchy();
	if (!tree || !tree->conflicts.empty()) {
		return {};
	}
	const Key player{ source.instance, {}, *replacement.parent };
	const Key created{ source.instance, {}, replacement.id };
	const auto parent = draft.id(player);
	if (!parent || *parent == selected || !draft.member(selected) || !draft.member(*parent)) {
		return {};
	}
	for (const auto &row : tree->rows) {
		if (row.key.object >= replacement.id || row.parent != (row.id == *parent ? 0 : *parent)) {
			return {};
		}
	}
	// Match both full keys independently of binding order. Draft validation
	// checks uniqueness, tree reachability and the root sequence.
	for (const auto &binding : roles.nodes) {
		const Key &required = binding.role == SceneNodeRole::scene_root ? player : created;
		if ((binding.role != SceneNodeRole::scene_root && binding.role != SceneNodeRole::behavior_player) ||
				binding.key < required || required < binding.key) {
			return {};
		}
	}

	Proposal result = begin_proposal(history, tree->rows, selected, reserved_through);
	auto &entry = result.scene.definitions.front();
	++result.scene.entry.revision;
	entry.pin = result.scene.entry;
	std::erase_if(entry.nodes, [&](const Node &node) { return node.id == prior.object; });
	entry.nodes.push_back(replacement);
	result.scene.roles = roles;
	result.ids.erase(prior);
	result.ids.emplace(created, 0);
	if (!validate(result)) {
		return {};
	}
	const StableId after = result.ids.at(created);
	return SceneStager::finish(history, std::move(result.scene), std::move(result.ids),
			std::move(result.overrides), result.high_water, std::move(result.records), selected, after);
}

bool History::commit_scene(std::uint64_t expected, const SceneCandidate &candidate) {
	return commit_bound_scene(expected, candidate);
}

} // namespace egp::documents
