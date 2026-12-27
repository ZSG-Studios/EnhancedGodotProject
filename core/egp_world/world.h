#pragma once

#include "terrain_identity.h"

#include <cstddef>
#include <cstdint>
#include <map>
#include <optional>
#include <set>
#include <vector>

namespace egp {

namespace terrain {

// A bound World can only be constructed for the exact supported recipe.
class GeneratorBinding {
public:
	[[nodiscard]] static constexpr std::optional<GeneratorBinding> make(GeneratorIdentity identity) noexcept;
	[[nodiscard]] constexpr const GeneratorIdentity &identity() const noexcept { return recipe; }

private:
	explicit constexpr GeneratorBinding(GeneratorIdentity identity) noexcept : recipe(identity) {}
	GeneratorIdentity recipe;
};

constexpr std::optional<GeneratorBinding> GeneratorBinding::make(GeneratorIdentity identity) noexcept {
	if (identity != current_identity()) {
		return std::nullopt;
	}
	return GeneratorBinding(identity);
}

} // namespace terrain

using StableId = std::uint64_t;

// The first native slice supports translations in metres, with identity rotation and unit scale.
struct Vec3 {
	double x = 0;
	double y = 0;
	double z = 0;

	bool operator==(const Vec3 &other) const { return x == other.x && y == other.y && z == other.z; }
	bool operator!=(const Vec3 &other) const { return !(*this == other); }
};

struct Handle {
	std::uint64_t epoch = 0;
	std::uint32_t slot = 0;
	std::uint32_t generation = 0;

	bool operator==(Handle other) const {
		return epoch == other.epoch && slot == other.slot && generation == other.generation;
	}
	bool operator!=(Handle other) const { return !(*this == other); }
};

struct RootTranslation {
	StableId id;
	Handle owner;
	Vec3 position;
};

enum class Preserve { Local, World };
enum class EventKind { Created, Reparented, Destroyed, Restored };

struct Event {
	EventKind kind;
	StableId id;
	StableId parent;

	bool operator==(const Event &other) const {
		return kind == other.kind && id == other.id && parent == other.parent;
	}
	bool operator!=(const Event &other) const { return !(*this == other); }
};

struct Record {
	StableId id;
	StableId parent;
	Vec3 local;

	bool operator==(const Record &other) const {
		return id == other.id && parent == other.parent && local == other.local;
	}
	bool operator!=(const Record &other) const { return !(*this == other); }
};

using Snapshot = std::vector<Record>;

// Single writer at structural barriers. Workers read owned snapshots, never mutable slot storage.
class World {
public:
	explicit World(std::uint32_t generation_limit = UINT32_MAX);
	explicit World(terrain::GeneratorBinding binding, std::uint32_t generation_limit = UINT32_MAX);
	World(const World &) = delete;
	World &operator=(const World &) = delete;

	[[nodiscard]] const std::optional<terrain::GeneratorIdentity> &generator() const noexcept { return generator_identity; }
	std::uint64_t epoch() const { return current_epoch; }
	std::size_t size() const { return state.entities.size(); }
	bool alive(Handle h) const;
	Handle find(StableId id) const;
	StableId id(Handle h) const;
	Handle parent(Handle h) const;
	std::vector<Handle> children(Handle h) const;
	std::optional<Vec3> local_position(Handle h) const;
	std::optional<Vec3> world_position(Handle h) const;

	Handle create(StableId id, Vec3 local = {}, Handle parent = {});
	// Parents may refer to committed entities or any record in this batch.
	bool spawn_batch(const Snapshot &records);
	// Exclusive barrier, strictly increasing stable IDs. Publish the entire
	// batch and derived positions without structural events or handle changes.
	[[nodiscard]] bool apply_root_translations(const std::vector<RootTranslation> &rows);
	bool reparent(Handle child, Handle parent, Preserve mode);
	bool destroy(Handle h); // Detach or remove children first.

	Snapshot snapshot() const;
	// Both row-only restore paths are plain-only. Bound Worlds require
	// CheckpointScene to match the saved generator before replacing rows.
	// A bare snapshot starts a fresh epoch without prior ID reservations.
	bool restore(const Snapshot &records);
	// Checkpoints also carry destroyed and unloaded IDs in strictly ascending order.
	std::vector<StableId> retired_ids() const;
	bool restore_checkpoint(const Snapshot &records, const std::vector<StableId> &retired_ids);
	std::uint64_t state_hash() const;
	const std::vector<Event> &events() const { return journal; }

private:
	struct Slot {
		StableId id = 0;
		std::uint32_t generation = 1;
	};

	struct Entity {
		std::uint32_t slot = 0;
		StableId parent = 0;
		Vec3 local;
		Vec3 world;
		std::set<StableId> children;
	};

	struct Storage {
		std::vector<Slot> slots;
		std::vector<std::uint32_t> available;
		std::map<StableId, Entity> entities;
		std::set<StableId> retired_ids;
	};

	friend class CheckpointScene;
	bool restore_rows(const Snapshot &records, const std::vector<StableId> &reservations);

	// Only the controller holding the pinned group may reclaim unloaded IDs.
	friend class StructuralCommit;
	friend class CellLifecycle;
	bool unload_cell(const Snapshot &records);
	bool reload_cell(const Snapshot &records);
	void release_leaf(StableId key);
	static bool append(Storage &target, const Snapshot &records, std::vector<Event> *events, bool reloading = false);
	const Entity *lookup(Handle h) const;

	std::uint64_t current_epoch;
	const std::uint32_t generation_limit;
	std::optional<terrain::GeneratorIdentity> generator_identity{};
	Storage state;
	std::vector<Event> journal;
};

} // namespace egp
