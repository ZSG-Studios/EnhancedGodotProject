#pragma once

#include "type_registry.h"
#include "world.h"

#include <cstddef>
#include <cstdint>
#include <map>
#include <span>
#include <utility>
#include <vector>

namespace egp {

// The frozen registry has no payload-free kind. Declare disjoint tag IDs
// at startup. Writable views in one World must be disjoint. Across Worlds
// the same registry counts each live tag identity once.
enum class TagId : TypeId {};

class SparseTags {
public:
	// Single writer at World barriers. Only the World must outlive this store.
	SparseTags(World &world, const TypeRegistry &registry, const std::vector<TagId> &tags, std::size_t capacity);
	// Optionally require the complete ordered payload schema of the coordinator.
	SparseTags(World &world, const TypeRegistry &registry, const std::vector<TagId> &tags, std::size_t capacity,
			std::span<const TypeDescriptor> expected_types);
	SparseTags(const SparseTags &) = delete;
	SparseTags &operator=(const SparseTags &) = delete;

	bool valid() const { return initialized; }
	bool contains(Handle owner, TagId tag) const;
	// True includes an already satisfied request for a valid owner and tag.
	[[nodiscard]] bool add(Handle owner, TagId tag);
	[[nodiscard]] bool remove(Handle owner, TagId tag);
	std::vector<StableId> members(TagId tag) const;

	// Stale entries are invisible immediately. Prune after structural writes
	// before comparing revisions. Each erased membership counts separately.
	std::size_t prune_stale();
	std::size_t size() const;
	std::size_t capacity() const { return limit; }
	std::uint64_t revision() const { return changes; }
	std::uint64_t revision(TagId tag) const;

private:
	friend class LevelTransition;

	struct Column {
		std::map<StableId, Handle> owners;
		std::uint64_t changes = 0;
	};

	// One coordinator barrier. Bindings point into this candidate's own map nodes.
	struct Reload {
		std::map<TagId, Column> columns;
		std::size_t stored = 0;
		std::uint64_t changes = 0;
		std::vector<std::pair<StableId, Handle *>> bindings;

		Reload() = default;
		Reload(const Reload &) = delete;
		Reload &operator=(const Reload &) = delete;
	};

	// LevelTransition validates the reserved forest and holds the exclusive barrier
	// through World reload. Discard on failure, publish once on the same store.
	[[nodiscard]] bool stage_reload(std::span<const std::pair<TagId, StableId>> pairs,
			std::size_t other_dormant, Reload &out) const;
	void publish_reload(Reload &staged) noexcept;

	TypeRegistry::TagClaim declaration;
	const World &world;
	const std::size_t limit;
	std::map<TagId, Column> columns;
	std::size_t stored = 0;
	std::uint64_t changes = 0;
	bool initialized = false;
};

} // namespace egp
