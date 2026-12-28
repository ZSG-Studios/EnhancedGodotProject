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

// The coordinator must account for stores outside World and ComponentStore.
// Tagged, cell-managed or otherwise externally bound leaves are unsupported.
enum class LeafParticipants { Unspecified, WorldAndComponentsOnly, Additional };

struct LeafReplacement {
	Handle player;
	Handle character;
	StableId replacement = 0;
	TypeId character_link = 0;
	// Exact set on the old leaf. StableId values are links unless explicitly
	// declared opaque for the entire column. Only the player link may refer
	// to the retiring leaf. No outgoing links on the leaf are supported.
	std::vector<TypeId> carry_types;
	std::vector<TypeId> opaque_types;
	LeafParticipants participants = LeafParticipants::Unspecified;
};

// Keep the component validation dependency out of entity-only targets.
// Only the public overload below can enter the prevalidated commit path.
class StructuralCommit {
public:
	// Exclusive barrier. Keep the parent and local pose. Return the new
	// handle, or an empty handle on rejection. No retained caller data.
	[[nodiscard]] static Handle replace_leaf(World &world, ComponentStore &store, const LeafReplacement &request) {
		if (request.participants != LeafParticipants::WorldAndComponentsOnly ||
				&world != &store.world || !store.registry.frozen()) {
			return {};
		}
		for (TypeId type : request.opaque_types) {
			if (type == request.character_link || !store.accepts(type, StableId{})) {
				return {};
			}
		}
		return replace_leaf_impl(world, store, request);
	}

private:
	static Handle replace_leaf_impl(World &world, ComponentStore &store, const LeafReplacement &request);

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
