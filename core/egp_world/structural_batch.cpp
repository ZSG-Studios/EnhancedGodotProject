#include "structural_batch.h"

#include <algorithm>
#include <map>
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

} // namespace egp
