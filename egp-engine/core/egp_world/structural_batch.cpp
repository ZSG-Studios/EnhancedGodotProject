#include "structural_batch.h"

#include <algorithm>
#include <map>
#include <set>
#include <utility>

namespace egp {
namespace {

BatchResult resolve(const World &world, const std::vector<SpawnRow> &rows, Snapshot &records) {
	// Index every definition before resolving edges. Zero takes precedence
	// over duplicates regardless of submission order.
	std::map<TemporaryId, const SpawnRow *> definitions;
	for (const SpawnRow &row : rows) {
		const auto *parent = std::get_if<TemporaryId>(&row.parent);
		if (row.temporary == TemporaryId{} || (parent && *parent == TemporaryId{})) {
			return { BatchStatus::InvalidTemporary, {} };
		}
		definitions.emplace(row.temporary, &row);
	}
	if (definitions.size() != rows.size()) {
		return { BatchStatus::DuplicateTemporary, {} };
	}

	// Resolve in label order so multiple invalid edges report consistently.
	// Reserve and populate the entire result before asking World to commit.
	records.reserve(rows.size());
	BatchResult result{ BatchStatus::Committed, {} };
	result.bindings.reserve(rows.size());
	for (const auto &[temporary, row] : definitions) {
		StableId parent = 0;
		if (const auto *label = std::get_if<TemporaryId>(&row->parent)) {
			const auto target = definitions.find(*label);
			if (target == definitions.end()) {
				return { BatchStatus::MissingTemporary, {} };
			}
			parent = target->second->id;
		} else if (const auto *handle = std::get_if<Handle>(&row->parent)) {
			parent = world.id(*handle);
			if (!parent) {
				return { BatchStatus::InvalidParent, {} };
			}
		} else if (!std::holds_alternative<std::monostate>(row->parent)) {
			return { BatchStatus::InvalidParent, {} };
		}
		records.push_back({ row->id, parent, row->local });
		result.bindings.push_back({ temporary, row->id, {} });
	}

	return result;
}

void bind_handles(const World &world, BatchResult &result) {
	for (SpawnBinding &binding : result.bindings) {
		binding.handle = world.find(binding.id);
	}
}

} // namespace

BatchResult commit_structural_batch(World &world, const std::vector<SpawnRow> &rows) {
	Snapshot records;
	auto result = resolve(world, rows, records);
	if (result.status != BatchStatus::Committed) {
		return result;
	}
	if (!world.spawn_batch(records)) {
		return { BatchStatus::WorldRejected, {} };
	}
	bind_handles(world, result);
	return result;
}

BatchResult StructuralCommit::commit(World &world, ComponentStore &store,
		const std::vector<SpawnRow> &rows, const std::vector<SpawnSeed> &seeds) {
	if (&world != &store.world || !store.registry.frozen()) {
		return { BatchStatus::ComponentRejected, {} };
	}

	Snapshot records;
	auto result = resolve(world, rows, records);
	if (result.status != BatchStatus::Committed) {
		return result;
	}

	// Use the store's exact node type and allocator. Every allocation and
	// owner/type uniqueness check must finish before World publication.
	decltype(store.entries) staged;
	for (const SpawnSeed &seed : seeds) {
		const auto owner = std::lower_bound(result.bindings.begin(), result.bindings.end(), seed.owner,
				[](const SpawnBinding &binding, TemporaryId label) { return binding.temporary < label; });
		if (owner == result.bindings.end() || owner->temporary != seed.owner) {
			return { BatchStatus::ComponentRejected, {} };
		}
		const auto key = std::make_pair(seed.type, owner->id);
		if (!staged.try_emplace(key, ComponentStore::Entry{ {}, seed.value, seed.activation }).second) {
			return { BatchStatus::ComponentRejected, {} };
		}
	}

	if (!world.spawn_batch(records)) {
		return { BatchStatus::WorldRejected, {} };
	}

	// All owners are newly created, so only stale entries can collide.
	// No callbacks, allocations or further rejection between the two writes.
	bind_handles(world, result);
	for (auto &[key, entry] : staged) {
		entry.owner = world.find(key.second);
		store.entries.erase(key);
	}
	store.entries.merge(staged);
	return result;
}

Handle StructuralCommit::replace_leaf_impl(World &world, ComponentStore &store, const LeafReplacement &request) {
	const auto player = world.id(request.player);
	const auto old = world.id(request.character);
	const auto next = request.replacement;
	auto &state = world.state;
	if (!player || !old || player == old || !next || state.entities.contains(next) ||
			state.retired_ids.contains(next) || !state.entities.at(old).children.empty()) {
		return {};
	}

	const auto link = store.entries.find({ request.character_link, player });
	if (link == store.entries.end() || link->second.owner != request.player ||
			!link->second.activation.enabled() || link->second.value != ComponentValue{ old }) {
		return {};
	}
	const std::set<TypeId> opaque(request.opaque_types.begin(), request.opaque_types.end());
	if (opaque.size() != request.opaque_types.size()) {
		return {};
	}
	std::set<TypeId> carry(request.carry_types.begin(), request.carry_types.end());
	if (carry.size() != request.carry_types.size()) {
		return {};
	}

	// Check disabled rows as well. An unresolved reference to the proposed
	// ID must not silently acquire the new character as its target.
	decltype(store.entries) staged;
	for (const auto &[key, entry] : store.entries) {
		const auto [type, owner] = key;
		if (world.id(entry.owner) != owner || owner == next) {
			return {};
		}
		if (const auto *target = std::get_if<StableId>(&entry.value); target && !opaque.contains(type)) {
			if (owner == old || *target == next || (*target == old && key != link->first)) {
				return {};
			}
		}
		if (owner == old) {
			if (!carry.erase(type)) {
				return {};
			}
			staged.emplace(std::make_pair(type, next), entry);
		}
	}
	if (!carry.empty()) {
		return {};
	}

	// Reserve both events and the old slot's possible return before append.
	// Spawn allocates its own nodes before committing, with the old leaf
	// still live. Its slot therefore cannot be mistaken for the new one.
	const auto &leaf = state.entities.at(old);
	const Snapshot spawn{ { next, leaf.parent, leaf.local } };
	std::set<StableId> retirement{ old };
	if (world.journal.max_size() - world.journal.size() < 2 || state.retired_ids.size() == state.retired_ids.max_size()) {
		return {};
	}
	if (request.character.generation < world.generation_limit && state.available.empty()) {
		state.available.reserve(1);
	}
	auto &events = world.journal;
	if (events.capacity() - events.size() < 2) {
		const auto growth = std::min(events.capacity() / 2, events.max_size() - events.capacity());
		events.reserve(std::max(events.size() + 2, events.capacity() + growth));
	}
	if (!world.spawn_batch(spawn)) {
		return {};
	}

	// No further allocation, callbacks or refusal. A nonempty free list
	// lost one slot to spawn, so release_leaf always has space if needed.
	const Handle fresh = world.find(next);
	state.retired_ids.merge(retirement);
	world.release_leaf(old);
	for (auto &[key, entry] : staged) {
		entry.owner = fresh;
		store.entries.erase({ key.first, old });
	}
	store.entries.merge(staged);
	std::get<StableId>(link->second.value) = next;
	return fresh;
}

} // namespace egp
