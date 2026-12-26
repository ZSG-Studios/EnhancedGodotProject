#pragma once

#include "component_store.h"

#include <cstdint>
#include <variant>
#include <vector>

namespace egp {

// Nonzero labels live only within a single call. A monostate is a root.
// Handle parents refer to existing entities, temporary parents to new rows.
enum class TemporaryId : std::uint64_t {};
using SpawnParent = std::variant<std::monostate, TemporaryId, Handle>;

struct SpawnRow {
	TemporaryId temporary;
	StableId id;
	Vec3 local{};
	SpawnParent parent{};
};

struct SpawnBinding {
	TemporaryId temporary;
	StableId id;
	Handle handle;
};

enum class BatchStatus {
	Committed,
	InvalidTemporary,
	DuplicateTemporary,
	MissingTemporary,
	InvalidParent,
	WorldRejected,
	ComponentRejected,
};

struct BatchResult {
	BatchStatus status;
	std::vector<SpawnBinding> bindings; // Ascending temporary ID, empty on failure.
};

// Single coordinator at a structural barrier. The caller assigns stable IDs.
// The result owns its bindings and retains no references to the input.
[[nodiscard]] BatchResult commit_structural_batch(World &world, const std::vector<SpawnRow> &rows);

struct SpawnSeed {
	TemporaryId owner;
	TypeId type;
	ComponentValue value;
	ComponentSwitch activation{};
};

// Keep the component validation dependency out of entity-only targets.
// Only the public overload below can enter the prevalidated commit path.
class StructuralCommit {
	friend BatchResult commit_structural_batch(World &, ComponentStore &,
			const std::vector<SpawnRow> &, const std::vector<SpawnSeed> &);

	static BatchResult commit(World &world, ComponentStore &store,
			const std::vector<SpawnRow> &rows, const std::vector<SpawnSeed> &seeds);
};

// Seeds refer only to temporary labels in this transaction. Store and World
// must be paired and used exclusively by this coordinator through publication.
[[nodiscard]] inline BatchResult commit_structural_batch(World &world, ComponentStore &store,
		const std::vector<SpawnRow> &rows, const std::vector<SpawnSeed> &seeds) {
	for (const SpawnSeed &seed : seeds) {
		if (!store.accepts(seed.type, seed.value)) {
			return { BatchStatus::ComponentRejected, {} };
		}
	}
	return StructuralCommit::commit(world, store, rows, seeds);
}

} // namespace egp
