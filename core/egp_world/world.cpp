#include "world.h"

#include <algorithm>
#include <atomic>
#include <cstring>
#include <limits>
#include <utility>

namespace egp {
namespace {

// Epoch 0 is permanently invalid, including after the last usable epoch.
std::uint64_t allocate_epoch() {
	static std::atomic<std::uint64_t> next{ 1 };
	auto value = next.load(std::memory_order_relaxed);
	while (value != 0) {
		if (next.compare_exchange_weak(value, value + 1, std::memory_order_relaxed)) {
			return value;
		}
	}
	return 0;
}

template <typename T>
bool reserve_more(std::vector<T> &items, std::size_t count) {
	if (count > items.max_size() - items.size()) {
		return false;
	}
	const auto required = items.size() + count;
	if (required > items.capacity()) {
		const auto growth = std::min(items.capacity() / 2, items.max_size() - items.capacity());
		items.reserve(std::max(required, items.capacity() + growth));
	}
	return true;
}

std::uint64_t bits(double value) {
	static_assert(sizeof(double) == sizeof(std::uint64_t) && std::numeric_limits<double>::is_iec559);
	std::uint64_t result;
	std::memcpy(&result, &value, sizeof(result));
	return result;
}

// Normalize only signed zero, even when the host treats subnormal operands as zero.
std::uint64_t coordinate_bits(double value) {
	const auto raw = bits(value);
	return (raw & UINT64_C(0x7fffffffffffffff)) == 0 ? 0 : raw;
}

bool same_position(Vec3 a, Vec3 b) {
	return coordinate_bits(a.x) == coordinate_bits(b.x) &&
			coordinate_bits(a.y) == coordinate_bits(b.y) &&
			coordinate_bits(a.z) == coordinate_bits(b.z);
}

bool finite_position(Vec3 value) {
	constexpr std::uint64_t exponent = UINT64_C(0x7ff0000000000000);
	return (bits(value.x) & exponent) != exponent && (bits(value.y) & exponent) != exponent &&
			(bits(value.z) & exponent) != exponent;
}

Vec3 translated(Vec3 origin, Vec3 local) {
	return { origin.x + local.x, origin.y + local.y, origin.z + local.z };
}

} // namespace

World::World(std::uint32_t limit) : current_epoch(allocate_epoch()), generation_limit(limit) {}

World::World(terrain::GeneratorBinding binding, std::uint32_t limit) : World(limit) {
	generator_identity.emplace(binding.identity());
}

bool World::alive(Handle h) const {
	if (h.epoch == 0 || h.epoch != current_epoch || h.slot >= state.slots.size()) {
		return false;
	}
	const Slot &slot = state.slots[h.slot];
	return slot.id != 0 && slot.generation == h.generation;
}

Handle World::find(StableId key) const {
	const auto it = state.entities.find(key);
	if (it == state.entities.end()) {
		return {};
	}
	const auto index = it->second.slot;
	return { current_epoch, index, state.slots[index].generation };
}

StableId World::id(Handle h) const {
	return alive(h) ? state.slots[h.slot].id : 0;
}

const World::Entity *World::lookup(Handle h) const {
	return alive(h) ? &state.entities.at(state.slots[h.slot].id) : nullptr;
}

Handle World::parent(Handle h) const {
	const Entity *entity = lookup(h);
	return entity ? find(entity->parent) : Handle{};
}

std::vector<Handle> World::children(Handle h) const {
	std::vector<Handle> result;
	if (const Entity *entity = lookup(h)) {
		result.reserve(entity->children.size());
		for (StableId child : entity->children) {
			result.push_back(find(child));
		}
	}
	return result;
}

std::optional<Vec3> World::local_position(Handle h) const {
	if (const Entity *entity = lookup(h)) {
		return entity->local;
	}
	return std::nullopt;
}

std::optional<Vec3> World::world_position(Handle h) const {
	if (const Entity *entity = lookup(h)) {
		return entity->world;
	}
	return std::nullopt;
}

Handle World::create(StableId key, Vec3 local, Handle parent_handle) {
	if (parent_handle != Handle{} && !alive(parent_handle)) {
		return {};
	}
	return spawn_batch({ { key, id(parent_handle), local } }) ? find(key) : Handle{};
}

bool World::spawn_batch(const Snapshot &records) {
	if (records.empty()) {
		return true;
	}
	return current_epoch != 0 && generation_limit != 0 && append(state, records, &journal);
}

bool World::append(Storage &target, const Snapshot &records, std::vector<Event> *events_out, bool reloading) {
	const auto reused = std::min(records.size(), target.available.size());
	const auto added = records.size() - reused;
	if (added > UINT32_MAX - target.slots.size()) {
		return false;
	}

	// Stage nodes independently so a failed edge or allocation cannot expose a partial batch.
	std::map<StableId, Entity> pending;
	for (const Record &record : records) {
		const bool retired = target.retired_ids.count(record.id) != 0;
		if (!record.id || !finite_position(record.local) || target.entities.count(record.id) || retired != reloading) {
			return false;
		}
		auto inserted = pending.try_emplace(record.id);
		if (!inserted.second) {
			return false;
		}
		Entity &entity = inserted.first->second;
		entity.parent = record.parent;
		entity.local = record.local;
	}

	std::map<StableId, std::set<StableId>> existing_links;
	std::vector<StableId> order;
	order.reserve(records.size());
	for (auto &[key, entity] : pending) {
		if (entity.parent) {
			auto staged = pending.find(entity.parent);
			if (staged != pending.end()) {
				staged->second.children.insert(key);
				continue;
			}
			const auto existing = target.entities.find(entity.parent);
			if (existing == target.entities.end()) {
				return false;
			}
			existing_links[entity.parent].insert(key);
			entity.world = translated(existing->second.world, entity.local);
		} else {
			entity.world = entity.local;
		}
		order.push_back(key);
	}

	// Every node has at most one parent. The unreachable remainder contains a cycle.
	for (std::size_t i = 0; i < order.size(); ++i) {
		const Entity &entity = pending.at(order[i]);
		if (!finite_position(entity.world)) {
			return false;
		}
		for (StableId child : entity.children) {
			Entity &descendant = pending.at(child);
			descendant.world = translated(entity.world, descendant.local);
			order.push_back(child);
		}
	}
	if (order.size() != records.size() || !reserve_more(target.slots, added) ||
			(events_out && !reserve_more(*events_out, records.size()))) {
		return false;
	}

	// From here on only transfer allocated nodes and write reserved, trivial records.
	for (StableId key : order) {
		Entity &entity = pending.at(key);
		if (target.available.empty()) {
			entity.slot = static_cast<std::uint32_t>(target.slots.size());
			target.slots.push_back(Slot{});
		} else {
			entity.slot = target.available.back();
			target.available.pop_back();
		}
		if (reloading) {
			target.retired_ids.erase(key);
		}
		target.slots[entity.slot].id = key;
		if (events_out) {
			events_out->push_back({ EventKind::Created, key, entity.parent });
		}
	}
	for (auto &[key, links] : existing_links) {
		target.entities.at(key).children.merge(links);
	}
	target.entities.merge(pending);
	return true;
}

bool World::apply_root_translations(const std::vector<RootTranslation> &rows) {
	if (!current_epoch || rows.size() > size()) {
		return false;
	}

	// Unique roots have disjoint subtrees. Stage only moving branches.
	std::vector<std::pair<Entity *, Vec3>> changes;
	StableId previous = 0;
	for (const auto &row : rows) {
		if (row.id <= previous || id(row.owner) != row.id || !finite_position(row.position)) {
			return false;
		}
		previous = row.id;
		Entity &root = state.entities.at(row.id);
		if (root.parent) {
			return false;
		}
		if (!same_position(root.local, row.position)) {
			changes.emplace_back(&root, row.position);
		}
	}

	// Copy each staged pair before growing the vector. Descendants retain
	// their local translations, even if multiple ancestors moved in space.
	for (std::size_t i = 0; i < changes.size(); ++i) {
		const auto [node, position] = changes[i];
		for (StableId child : node->children) {
			Entity &next = state.entities.at(child);
			const Vec3 derived = translated(position, next.local);
			if (!finite_position(derived)) {
				return false;
			}
			changes.emplace_back(&next, derived);
		}
	}

	// No allocation, lookup or fallible operation remains after this point.
	for (const auto &[node, position] : changes) {
		if (!node->parent) {
			node->local = position;
		}
		node->world = position;
	}
	return true;
}

bool World::reparent(Handle child, Handle parent_handle, Preserve mode) {
	if (!alive(child) || (parent_handle != Handle{} && !alive(parent_handle)) ||
			(mode != Preserve::Local && mode != Preserve::World)) {
		return false;
	}
	const StableId key = id(child);
	const StableId destination = id(parent_handle);
	Entity &entity = state.entities.at(key);
	if (entity.parent == destination) {
		return true;
	}
	for (StableId ancestor = destination; ancestor; ancestor = state.entities.at(ancestor).parent) {
		if (ancestor == key) {
			return false;
		}
	}

	const Vec3 origin = destination ? state.entities.at(destination).world : Vec3{};
	Vec3 local = entity.local;
	if (mode == Preserve::World) {
		local = destination ? Vec3{ entity.world.x - origin.x, entity.world.y - origin.y, entity.world.z - origin.z } : entity.world;
		if (!finite_position(local)) {
			return false;
		}
	}

	// Compute the complete branch before linking. A deep child may overflow even if its parent fits.
	std::vector<std::pair<Entity *, Vec3>> changes;
	changes.emplace_back(&entity, destination ? translated(origin, local) : local);
	for (std::size_t i = 0; i < changes.size(); ++i) {
		const auto [node, position] = changes[i];
		if (!finite_position(position) || (mode == Preserve::World && !same_position(position, node->world))) {
			return false;
		}
		for (StableId descendant : node->children) {
			Entity &next = state.entities.at(descendant);
			changes.emplace_back(&next, translated(position, next.local));
		}
	}
	if (!reserve_more(journal, 1)) {
		return false;
	}
	if (destination) {
		state.entities.at(destination).children.insert(key);
	}
	if (entity.parent) {
		state.entities.at(entity.parent).children.erase(key);
	}
	entity.parent = destination;
	entity.local = local;
	for (const auto &[node, position] : changes) {
		node->world = position;
	}
	journal.push_back({ EventKind::Reparented, key, destination });
	return true;
}

bool World::destroy(Handle h) {
	const Entity *entity = lookup(h);
	if (!entity || !entity->children.empty()) {
		return false;
	}
	const Slot &slot = state.slots[h.slot];
	if ((slot.generation < generation_limit && !reserve_more(state.available, 1)) || !reserve_more(journal, 1)) {
		return false;
	}
	state.retired_ids.insert(slot.id);
	release_leaf(slot.id);
	return true;
}

bool World::unload_cell(const Snapshot &records) {
	if (records.empty()) {
		return false;
	}

	// Stage the retirement nodes before changing any live slot. Current links
	// can differ from the draft, so validate both directions on the live forest.
	std::set<StableId> retiring;
	for (const Record &record : records) {
		if (!state.entities.count(record.id) || !retiring.insert(record.id).second) {
			return false;
		}
	}

	std::vector<StableId> order;
	order.reserve(retiring.size());
	std::size_t reusable = 0;
	for (StableId key : retiring) {
		const Entity &entity = state.entities.at(key);
		if (!entity.parent) {
			order.push_back(key);
		} else if (!retiring.count(entity.parent)) {
			return false;
		}
		if (state.slots[entity.slot].generation < generation_limit) {
			++reusable;
		}
	}
	for (std::size_t i = 0; i < order.size(); ++i) {
		for (StableId child : state.entities.at(order[i]).children) {
			if (!retiring.count(child)) {
				return false;
			}
			order.push_back(child);
		}
	}
	if (order.size() != retiring.size() || !reserve_more(state.available, reusable) ||
			!reserve_more(journal, order.size())) {
		return false;
	}

	// Transfer preallocated nodes, then release children before parents.
	state.retired_ids.merge(retiring);
	for (auto it = order.rbegin(); it != order.rend(); ++it) {
		release_leaf(*it);
	}
	return true;
}

bool World::reload_cell(const Snapshot &records) {
	return current_epoch != 0 && generation_limit != 0 && append(state, records, &journal, true);
}

// The caller has reserved both vectors and recorded retirement.
void World::release_leaf(StableId key) {
	const Entity &entity = state.entities.at(key);
	const auto index = entity.slot;
	const StableId former_parent = entity.parent;
	if (former_parent) {
		state.entities.at(former_parent).children.erase(key);
	}
	state.entities.erase(key);
	Slot &slot = state.slots[index];
	slot.id = 0;
	if (slot.generation < generation_limit) {
		++slot.generation;
		state.available.push_back(index);
	}
	journal.push_back({ EventKind::Destroyed, key, former_parent });
}

Snapshot World::snapshot() const {
	Snapshot result;
	result.reserve(size());
	for (const auto &[key, entity] : state.entities) {
		result.push_back({ key, entity.parent, entity.local });
	}
	return result;
}

std::vector<StableId> World::retired_ids() const {
	return { state.retired_ids.begin(), state.retired_ids.end() };
}

bool World::restore(const Snapshot &records) {
	return restore_checkpoint(records, {});
}

bool World::restore_checkpoint(const Snapshot &records, const std::vector<StableId> &reservations) {
	return !generator_identity && restore_rows(records, reservations);
}

bool World::restore_rows(const Snapshot &records, const std::vector<StableId> &reservations) {
	Storage replacement;
	// Validate canonical order before inserting. append rejects a live ID
	// overlapping the staged reservations before anything reaches this World.
	StableId previous = 0;
	for (StableId id : reservations) {
		if (id <= previous) {
			return false;
		}
		replacement.retired_ids.emplace_hint(replacement.retired_ids.end(), id);
		previous = id;
	}
	if ((!generation_limit && !records.empty()) || !append(replacement, records, nullptr) ||
			!reserve_more(journal, 1)) {
		return false;
	}
	const auto fresh_epoch = allocate_epoch();
	if (!fresh_epoch) {
		return false;
	}
	state = std::move(replacement);
	current_epoch = fresh_epoch;
	journal.push_back({ EventKind::Restored, 0, 0 });
	return true;
}

std::uint64_t World::state_hash() const {
	// FNV-1a over the logical snapshot in stable ID order. Encode each word little-endian
	// explicitly, treating +0 and -0 as equal and excluding padding and runtime handles.
	std::uint64_t hash = UINT64_C(14695981039346656037);
	const auto word = [&hash](std::uint64_t value) {
		for (unsigned i = 0; i < 8; ++i) {
			hash ^= value & 0xffU;
			hash *= UINT64_C(1099511628211);
			value >>= 8;
		}
	};
	word(1); // Logical snapshot format.
	word(size());
	for (const auto &[key, entity] : state.entities) {
		word(key);
		word(entity.parent);
		for (double coordinate : { entity.local.x, entity.local.y, entity.local.z }) {
			word(coordinate_bits(coordinate));
		}
	}
	return hash;
}

} // namespace egp
