#include "documents.h"
#include "field_migration.h"

#include <algorithm>
#include <cstring>
#include <string_view>
#include <type_traits>
#include <utility>

namespace egp::documents {

// Immutable checkpoint payload. The live local value remains in the normal
// override/default path and is never cached here.
struct RetainedFields {
	std::uint32_t version;
	bool local_required;
	std::vector<AuthoredField> optional;
	std::size_t charge;
};

namespace {

// Include the local field in the group charge even though its value is
// derived from the scene and overrides. Charge each owner independently.
std::optional<std::size_t> retained_charge(std::span<const AuthoredField> fields, std::size_t remaining) {
	constexpr auto header = std::max(sizeof(RetainedFields), sizeof(AuthoredField));
	if (remaining < header || fields.size() > (remaining - header) / sizeof(AuthoredField)) {
		return {};
	}
	std::size_t charge = header + fields.size() * sizeof(AuthoredField);
	Field previous = Field::local;
	for (const auto &field : fields) {
		if (field.required || field.id <= previous) {
			return {};
		}
		previous = field.id;
		if (const auto *opaque = std::get_if<OpaqueField>(&field.value)) {
			if (opaque->bytes.size() > remaining - charge) {
				return {};
			}
			charge += opaque->bytes.size();
		}
	}
	return charge;
}

bool finite_coordinate(double value) {
	std::uint64_t bits;
	static_assert(sizeof(bits) == sizeof(value));
	std::memcpy(&bits, &value, sizeof(bits));
	constexpr auto exponent = UINT64_C(0x7ff0000000000000);
	return (bits & exponent) != exponent;
}

bool finite_position(Vec3 value) {
	return finite_coordinate(value.x) && finite_coordinate(value.y) && finite_coordinate(value.z);
}

using Catalog = std::map<Doc, const Definition *>;

// Validate pins before expansion. Multiple placements of the same definition
// are separate edges, not recursion. The entry scene cannot itself be a prefab.
bool index_scene(const Scene &scene, Catalog &catalog) {
	if (scene.instance == Instance{}) {
		return false;
	}
	std::map<Doc, std::size_t> incoming;
	for (const Definition &def : scene.definitions) {
		if (def.pin.doc == Doc{} || !def.pin.revision || !catalog.emplace(def.pin.doc, &def).second) {
			return false;
		}
		incoming.emplace(def.pin.doc, 0);
	}
	const auto entry = catalog.find(scene.entry.doc);
	if (entry == catalog.end() || entry->second->pin.revision != scene.entry.revision) {
		return false;
	}
	for (const Definition &def : scene.definitions) {
		std::set<Object> objects;
		std::size_t roots = 0;
		for (const Node &node : def.nodes) {
			if (node.id == Object{} || !objects.insert(node.id).second || !finite_position(node.local)) {
				return false;
			}
			if (!node.parent) {
				++roots;
			}
		}
		const bool prefab = def.pin.doc != scene.entry.doc;
		if (prefab && roots != 1) {
			return false;
		}
		std::set<Placement> placements;
		for (const Place &place : def.placements) {
			const auto source = catalog.find(place.source.doc);
			if (place.id == Placement{} || !placements.insert(place.id).second || place.cell == Cell{} ||
					(prefab && !place.parent) || (place.parent && !objects.count(*place.parent)) ||
					place.source.doc == scene.entry.doc || source == catalog.end() ||
					source->second->pin.revision != place.source.revision) {
				return false;
			}
			++incoming.at(place.source.doc);
		}
	}

	std::vector<Doc> ready{ scene.entry.doc };
	for (std::size_t i = 0; i < ready.size(); ++i) {
		for (const Place &place : catalog.at(ready[i])->placements) {
			if (--incoming.at(place.source.doc) == 0) {
				ready.push_back(place.source.doc);
			}
		}
	}
	// The catalog is exactly the pinned closure. Disconnected definitions are invalid.
	return ready.size() == catalog.size();
}

struct PlacementTask {
	const Definition *definition;
	std::vector<Placement> path;
	std::optional<Key> parent;
	Cell cell;
	std::size_t order;
};

struct Row {
	std::optional<Key> parent;
	Vec3 local;
	Cell cell;
	std::size_t order;
};

// Test only for a blank authored name. Keep all bytes of nonblank identities,
// including surrounding whitespace, for exact entry-local comparisons.
bool blank_role_name(std::string_view name) {
	static constexpr std::string_view spaces[] = {
		"\t", "\n", "\v", "\f", "\r", "\x1c", "\x1d", "\x1e", "\x1f", " ",
		"\xc2\x85", "\xc2\xa0", "\xe1\x9a\x80",
		"\xe2\x80\x80", "\xe2\x80\x81", "\xe2\x80\x82", "\xe2\x80\x83",
		"\xe2\x80\x84", "\xe2\x80\x85", "\xe2\x80\x86", "\xe2\x80\x87",
		"\xe2\x80\x88", "\xe2\x80\x89", "\xe2\x80\x8a", "\xe2\x80\xa8",
		"\xe2\x80\xa9", "\xe2\x80\xaf", "\xe2\x81\x9f", "\xe3\x80\x80",
	};
	while (!name.empty()) {
		const auto before = name.size();
		for (auto space : spaces) {
			if (name.substr(0, space.size()) == space) {
				name.remove_prefix(space.size());
				break;
			}
		}
		if (name.size() == before) {
			return false;
		}
	}
	return true;
}

bool valid_roles(const SceneRoles &roles, const std::map<Key, Row> &rows,
		const std::map<Key, StableId> &ids, const std::map<StableId, Member> &members) {
	std::set<std::string_view> names;
	const auto unique = [&](std::string_view name) {
		return !blank_role_name(name) && names.insert(name).second;
	};
	std::set<StableId> bound;
	std::set<std::string_view> trees;
	StableId root = 0;
	for (const auto &node : roles.nodes) {
		// Check the current expansion as well as the checkpoint, which can
		// retain IDs for objects that no longer exist.
		const auto row = rows.find(node.key);
		const auto id = ids.find(node.key);
		if (row == rows.end() || id == ids.end() || !id->second || !members.count(id->second) ||
				!bound.insert(id->second).second || !unique(node.identity)) {
			return false;
		}
		switch (node.role) {
			case SceneNodeRole::scene_root:
				if (root || row->second.parent || node.behavior_tree) {
					return false;
				}
				root = id->second;
				break;
			case SceneNodeRole::behavior_player:
				if (!node.behavior_tree) {
					return false;
				}
				trees.insert(node.behavior_tree->value);
				break;
			default:
				return false;
		}
	}
	if (!root || std::any_of(bound.begin(), bound.end(), [&](StableId id) {
			return members.at(id).placed_root != root;
		})) {
		return false;
	}

	// Only sequences are task targets. Count incoming edges so shared tasks
	// are legal, while cycles and unreachable definitions cannot pass.
	struct Task {
		const SceneSequence *definition;
		std::size_t incoming;
	};
	std::map<std::string_view, Task> tasks;
	for (const auto &sequence : roles.sequences) {
		if (!unique(sequence.identity.value)) {
			return false;
		}
		tasks.emplace(sequence.identity.value, Task{ &sequence, 0 });
	}
	const auto links = [&](const auto &resource, const SceneSequenceId *first) {
		std::set<std::string_view> overrides;
		for (const auto &name : resource.override_names) {
			if (blank_role_name(name) || !overrides.insert(name).second) {
				return false;
			}
		}
		std::set<std::string_view> children;
		const auto add = [&](std::string_view child) {
			auto target = tasks.find(child);
			if (target == tasks.end() || !children.insert(child).second) {
				return false;
			}
			++target->second.incoming;
			return true;
		};
		return (!first || add(first->value)) &&
				std::all_of(resource.child_ids.begin(), resource.child_ids.end(), add);
	};
	for (const auto &tree : roles.trees) {
		if (!unique(tree.identity.value) || !trees.erase(tree.identity.value) || !links(tree, &tree.root_task)) {
			return false;
		}
	}
	if (!trees.empty()) {
		return false;
	}
	for (const auto &sequence : roles.sequences) {
		if (!links(sequence, nullptr)) {
			return false;
		}
	}

	// Consume tree edges first, then each newly resolved sequence once.
	std::vector<const SceneSequence *> ready;
	const auto resolve = [&](std::string_view child) {
		auto &task = tasks.at(child);
		if (--task.incoming == 0) {
			ready.push_back(task.definition);
		}
	};
	for (const auto &tree : roles.trees) {
		resolve(tree.root_task.value);
		for (const auto &child : tree.child_ids) {
			resolve(child);
		}
	}
	for (std::size_t i = 0; i < ready.size(); ++i) {
		for (const auto &child : ready[i]->child_ids) {
			resolve(child);
		}
	}
	return ready.size() == roles.sequences.size();
}

} // namespace

Checkpoint::Checkpoint(Scene source) : scene(std::move(source)) {}

bool Checkpoint::append_override(const Target &target, Vec3 value) {
	if ((!overrides.empty() && !(overrides.rbegin()->first < target)) || !finite_position(value)) {
		return false;
	}
	overrides.emplace_hint(overrides.end(), target, value);
	return true;
}

void Checkpoint::copy_retained(const RetainedFields &group, std::uint32_t &version,
		bool &local_required, std::vector<AuthoredField> &optional) {
	version = group.version;
	local_required = group.local_required;
	optional = group.optional;
}

bool Checkpoint::append_retained(StableId owner, std::uint32_t version, bool local_required,
		const std::vector<AuthoredField> &optional, std::size_t &remaining) {
	const auto charge = retained_charge(optional, remaining);
	if (!charge) {
		return false;
	}
	RetainedFields stored{ version, local_required, optional, *charge };
	retained.emplace_hint(retained.end(), owner, std::make_shared<const RetainedFields>(std::move(stored)));
	remaining -= *charge;
	return true;
}

Draft::Draft(Scene source, StableId first_id) : data(std::move(source)) {
	if (first_id) {
		data.high_water = first_id - 1;
		valid = expand();
	}
}

Draft::Draft(Checkpoint saved) : Draft(std::move(saved), false) {}

Draft::Draft(Checkpoint saved, bool require_complete) : data(std::move(saved)) {
	valid = expand(require_complete);
}

std::optional<Draft> Draft::rehydrate(Scene scene, std::map<Key, StableId> ids,
		std::map<Target, Vec3> overrides, StableId high_water, std::uint64_t revision) {
	if (!revision) {
		return {};
	}
	std::set<StableId> used;
	for (const auto &[key, id] : ids) {
		if (key.scene != scene.instance || !id || id > high_water || !used.insert(id).second) {
			return {};
		}
	}
	for (const auto &[target, value] : overrides) {
		if (!ids.contains(target.key) || !finite_position(value)) {
			return {};
		}
	}

	Checkpoint saved(std::move(scene));
	saved.revision = revision;
	saved.ids = std::move(ids);
	saved.overrides = std::move(overrides);
	saved.high_water = high_water;
	Draft result(std::move(saved), true);
	if (!result.ready_for_activation()) {
		return {};
	}
	return result;
}

bool Draft::expand(bool require_complete) {
	const Scene &scene = data.scene;
	Catalog catalog;
	if (!index_scene(scene, catalog)) {
		return false;
	}

	std::map<Key, Row> rows;
	std::vector<PlacementTask> tasks{ { catalog.at(scene.entry.doc), {}, {}, Cell{ 1 }, 0 } };
	while (!tasks.empty()) {
		PlacementTask task = std::move(tasks.back());
		tasks.pop_back();
		const Definition &def = *task.definition;
		std::map<std::optional<Object>, std::size_t> next_order;
		for (const Node &node : def.nodes) {
			const Key key{ scene.instance, task.path, node.id };
			auto parent = task.parent;
			if (node.parent) {
				parent = Key{ scene.instance, task.path, *node.parent };
			}
			const auto order = !node.parent && !task.path.empty() ? task.order : next_order[node.parent]++;
			if (!rows.emplace(key, Row{ parent, node.local, task.cell, order }).second) {
				return false;
			}
		}
		// Within a sibling group authored nodes precede authored placements.
		for (const Place &place : def.placements) {
			PlacementTask child{ catalog.at(place.source.doc), task.path, {}, place.cell, next_order[place.parent]++ };
			if (place.parent) {
				child.parent = Key{ scene.instance, task.path, *place.parent };
			}
			child.path.push_back(place.id);
			tasks.push_back(std::move(child));
		}
	}

	// Equal cardinality plus every expanded key excludes stale and foreign bindings.
	if (require_complete && rows.size() != data.ids.size()) {
		return false;
	}
	for (const auto &entry : rows) {
		if (!data.ids.count(entry.first)) {
			if (require_complete || data.high_water == UINT64_MAX) {
				return false;
			}
			data.ids.emplace(entry.first, ++data.high_water);
		}
	}
	for (const auto &[target, value] : data.overrides) {
		auto row = rows.find(target.key);
		if (row == rows.end()) {
			unresolved.push_back({ target, ConflictReason::MissingObject });
		} else if (target.component != Component::transform || target.field != Field::local || target.element) {
			unresolved.push_back({ target, ConflictReason::UnsupportedField });
		} else {
			row->second.local = value;
		}
	}

	// Evaluate parents before children without depending on stable ID ordering.
	// Derived positions are scratch only. World owns actual runtime transforms.
	std::map<StableId, std::vector<StableId>> children;
	std::map<StableId, Vec3> positions;
	std::vector<StableId> ready;
	for (const auto &[key, row] : rows) {
		const StableId value = data.ids.at(key);
		StableId parent = 0;
		if (row.parent) {
			const auto found = data.ids.find(*row.parent);
			if (found == data.ids.end()) {
				return false;
			}
			parent = found->second;
			children[parent].push_back(value);
		} else {
			ready.push_back(value);
		}
		positions.emplace(value, row.local);
		members.emplace(value, Member{ scene.instance, value, row.cell, row.order });
		records.push_back({ value, parent, row.local });
	}
	for (std::size_t i = 0; i < ready.size(); ++i) {
		const StableId parent = ready[i];
		const auto group = children.find(parent);
		if (group == children.end()) {
			continue;
		}
		const Vec3 origin = positions.at(parent);
		const Member &owner = members.at(parent);
		for (StableId child : group->second) {
			Vec3 &p = positions.at(child);
			p = { origin.x + p.x, origin.y + p.y, origin.z + p.z };
			if (!finite_position(p)) {
				return false;
			}
			Member &member = members.at(child);
			member.placed_root = owner.placed_root;
			member.cell = owner.cell;
			ready.push_back(child);
		}
	}
	std::sort(records.begin(), records.end(), [](const Record &a, const Record &b) { return a.id < b.id; });
	return ready.size() == records.size() && (!scene.roles || valid_roles(*scene.roles, rows, data.ids, members));
}

std::shared_ptr<const AuthoredFields> Draft::authored_fields(const Key &key) const {
	const auto stable = id(key);
	if (!stable) {
		return {};
	}
	const auto found = data.retained.find(*stable);
	if (found == data.retained.end()) {
		return {};
	}
	const auto &stored = *found->second;
	const auto record = std::lower_bound(records.begin(), records.end(), *stable,
			[](const Record &row, StableId value) { return row.id < value; });
	if (record == records.end() || record->id != *stable) {
		return {};
	}
	AuthoredFields result{ key, Component::transform, stored.version, {} };
	result.fields.reserve(stored.optional.size() + 1);
	result.fields.push_back({ Field::local, stored.local_required, record->local });
	result.fields.insert(result.fields.end(), stored.optional.begin(), stored.optional.end());
	return std::make_shared<const AuthoredFields>(std::move(result));
}

bool Draft::replace_fields(const AuthoredFields &group, std::size_t limit) {
	const auto stable = id(group.key);
	if (!stable || !group.version || group.component != Component::transform || group.fields.empty() ||
			group.fields.front().id != Field::local || !ready_for_activation()) {
		return false;
	}
	const auto &first = group.fields.front();
	const auto *local = std::get_if<Vec3>(&first.value);
	if (!local || !finite_position(*local)) {
		return false;
	}
	std::size_t remaining = limit;
	for (const auto &[other, stored] : data.retained) {
		if (other != *stable) {
			if (stored->charge > remaining) {
				return false;
			}
			remaining -= stored->charge;
		}
	}
	const auto charge = retained_charge(std::span<const AuthoredField>(group.fields).subspan(1), remaining);
	if (!charge) {
		return false;
	}
	auto next = data;
	RetainedFields stored{ group.version, first.required, { group.fields.begin() + 1, group.fields.end() }, *charge };
	next.retained[*stable] = std::make_shared<const RetainedFields>(std::move(stored));
	// A cleared override still has an effective local. A metadata-only upgrade
	// must leave it inherited so later prefab changes continue to propagate.
	const Target target{ group.key, Component::transform, Field::local, {} };
	const auto prior = std::lower_bound(records.begin(), records.end(), *stable,
			[](const Record &record, StableId id) { return record.id < id; });
	if (prior == records.end() || prior->id != *stable) {
		return false;
	}
	if (!data.retained.contains(*stable) || prior->local != *local) {
		next.overrides.insert_or_assign(target, *local);
	}
	return commit(std::move(next));
}

// Rehydration builds a fresh binding table. Carry metadata only for survivors
// and follow corresponding authored child order for an entire duplicated branch.
bool Draft::carry_fields(const Draft &source, StableId selected, StableId created, std::size_t limit) {
	if (source.data.retained.empty() || !data.retained.empty()) {
		return true;
	}
	std::size_t remaining = limit;
	for (const auto &[stable, stored] : source.data.retained) {
		if (members.contains(stable)) {
			data.retained.emplace(stable, stored);
			// A restored checkpoint may predate a tighter History limit. Keep
			// surviving data, but never use an underflow to admit new copies.
			remaining -= std::min(remaining, stored->charge);
		}
	}
	if (!selected || !created || source.members.contains(created)) {
		return true;
	}
	using Children = std::map<StableId, std::map<std::size_t, StableId>>;
	Children children;
	for (const Record &record : records) {
		if (record.id == created && record.parent == selected) {
			return true; // Inserted a new child, not a copy of the selected node.
		}
		children[record.parent].emplace(members.at(record.id).order, record.id);
	}
	std::vector<std::pair<StableId, StableId>> pending{ { selected, created } };
	while (!pending.empty()) {
		const auto [from, to] = pending.back();
		pending.pop_back();
		const auto stored = source.data.retained.find(from);
		if (stored != source.data.retained.end()) {
			if (stored->second->charge > remaining) {
				return false;
			}
			remaining -= stored->second->charge;
			data.retained.emplace(to, stored->second);
		}
		const auto &original = children[from];
		const auto &copy = children[to];
		if (original.size() != copy.size()) {
			return false;
		}
		for (const auto &[order, id] : original) {
			if (!copy.contains(order)) {
				return false;
			}
			pending.emplace_back(id, copy.at(order));
		}
	}
	return true;
}

bool Draft::commit(Checkpoint next) {
	if (data.revision == UINT64_MAX) {
		return false;
	}
	++next.revision;
	Draft staged(std::move(next));
	if (!staged.valid) {
		return false;
	}
	static_assert(std::is_nothrow_move_assignable_v<Draft>);
	*this = std::move(staged);
	return true;
}

std::optional<StableId> Draft::id(const Key &key) const {
	const auto found = data.ids.find(key);
	if (!valid || found == data.ids.end()) {
		return {};
	}
	return found->second;
}

std::optional<Member> Draft::member(StableId value) const {
	const auto found = members.find(value);
	if (!valid || found == members.end()) {
		return {};
	}
	return found->second;
}

std::optional<Vec3> Draft::explicit_value(const Target &target) const {
	const auto found = data.overrides.find(target);
	if (found == data.overrides.end()) {
		return {};
	}
	return found->second;
}

std::optional<Edit> Draft::apply(const Edit &edit) {
	if (!valid || edit.revision != revision() || edit.before != explicit_value(edit.target) ||
			edit.before == edit.after || (edit.after && !finite_position(*edit.after))) {
		return {};
	}
	std::optional<Edit> inverse{ edit };
	std::swap(inverse->before, inverse->after);
	auto next = data;
	if (edit.after) {
		next.overrides.insert_or_assign(edit.target, *edit.after);
	} else {
		next.overrides.erase(edit.target);
	}
	if (!commit(std::move(next))) {
		return {};
	}
	inverse->revision = revision();
	return inverse;
}

bool Draft::apply_definition(const DefinitionLocal &edit) {
	const Target &target = edit.target;
	if (!ready_for_activation() || target.key.path.empty() || target.component != Component::transform ||
			target.field != Field::local || target.element || id(target.key) != edit.source ||
			explicit_value(target) != edit.after || edit.before == edit.after) {
		return false;
	}

	// Resolve the actual placement chain. Object IDs alone are definition-local.
	auto next = data;
	std::map<Doc, Definition *> definitions;
	for (Definition &definition : next.scene.definitions) {
		definitions.emplace(definition.pin.doc, &definition);
	}
	Definition *definition = definitions.at(next.scene.entry.doc);
	for (Placement placement : target.key.path) {
		const auto &places = definition->placements;
		const auto found = std::find_if(places.begin(), places.end(), [placement](const Place &place) {
			return place.id == placement;
		});
		if (found == places.end()) {
			return false;
		}
		definition = definitions.at(found->source.doc);
	}
	if (definition->pin.doc != edit.pin.doc || definition->pin.revision != edit.pin.revision) {
		return false;
	}
	for (Node &node : definition->nodes) {
		if (node.id == target.key.object) {
			// A root's translation positions the instance. Never promote it.
			if (!node.parent || node.local != edit.before) {
				return false;
			}
			node.local = edit.after;
			return commit_definition_change(std::move(next), edit.pin.doc);
		}
	}
	return false;
}

bool Draft::rename(Pin pin, Object object, std::string label) {
	if (!valid) {
		return false;
	}
	auto next = data;
	for (Definition &def : next.scene.definitions) {
		if (def.pin.doc == pin.doc && def.pin.revision == pin.revision) {
			for (Node &node : def.nodes) {
				if (node.id == object && node.label != label) {
					node.label = std::move(label);
					return commit_definition_change(std::move(next), pin.doc);
				}
			}
		}
	}
	return false;
}

bool Draft::commit_definition_change(Checkpoint next, Doc changed) {
	std::map<Doc, std::vector<Doc>> dependents;
	for (const Definition &def : next.scene.definitions) {
		for (const Place &place : def.placements) {
			dependents[place.source.doc].push_back(def.pin.doc);
		}
	}

	// A changed dependency pin changes its containing definition. Advance each
	// ancestor once, even when several placements share the same prefab.
	std::set<Doc> affected{ changed };
	std::vector<Doc> pending{ changed };
	while (!pending.empty()) {
		const Doc child = pending.back();
		pending.pop_back();
		for (Doc parent : dependents[child]) {
			if (affected.insert(parent).second) {
				pending.push_back(parent);
			}
		}
	}
	// Validate all pins before incrementing even the first incoming reference.
	for (const Definition &def : next.scene.definitions) {
		if (affected.count(def.pin.doc) && def.pin.revision == UINT64_MAX) {
			return false;
		}
	}
	for (Definition &def : next.scene.definitions) {
		if (affected.count(def.pin.doc)) {
			++def.pin.revision;
		}
		for (Place &place : def.placements) {
			if (affected.count(place.source.doc)) {
				++place.source.revision;
			}
		}
	}
	++next.scene.entry.revision;
	return commit(std::move(next));
}

bool Draft::move(const Key &root, Cell expected, Cell destination) {
	const auto value = id(root);
	if (!value || root.path.size() != 1 || members.at(*value).placed_root != *value ||
			expected == destination || destination == Cell{} || data.scene.entry.revision == UINT64_MAX) {
		return false;
	}
	auto next = data;
	for (Definition &def : next.scene.definitions) {
		if (def.pin.doc != next.scene.entry.doc) {
			continue;
		}
		for (Place &place : def.placements) {
			if (place.id == root.path.front() && !place.parent && place.cell == expected) {
				place.cell = destination;
				++def.pin.revision;
				++next.scene.entry.revision;
				return commit(std::move(next));
			}
		}
	}
	return false;
}

std::optional<Checkpoint> Draft::save() const {
	if (!valid) {
		return {};
	}
	return data;
}

std::optional<Checkpoint> Draft::save_with_floor(StableId floor) const {
	auto saved = save();
	if (saved) {
		saved->high_water = std::max(saved->high_water, floor);
	}
	return saved;
}

bool Draft::fits_field_budget(const Checkpoint &saved, std::size_t remaining) {
	// Charge every owner, even when duplicated nodes share immutable fields.
	for (const auto &entry : saved.retained) {
		const auto charge = entry.second->charge;
		if (charge > remaining) {
			return false;
		}
		remaining -= charge;
	}
	return true;
}

std::optional<Snapshot> Draft::activation_snapshot() const {
	if (!ready_for_activation()) {
		return std::nullopt;
	}
	return records;
}

bool Draft::spawn(World &world) const {
	return ready_for_activation() && world.spawn_batch(records);
}

bool Draft::publish(World &world) const {
	return ready_for_activation() && world.restore(records);
}

} // namespace egp::documents
