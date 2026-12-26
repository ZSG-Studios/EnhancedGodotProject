#pragma once

#include "type_registry.h"
#include "world.h"

#include <map>
#include <optional>
#include <utility>
#include <variant>
#include <vector>

namespace egp {

using ComponentValue = std::variant<StableId, Vec3>;

struct ComponentRow {
	StableId id;
	Handle owner;
	ComponentValue value;

	bool operator==(const ComponentRow &) const = default;
};

// One store per World, used by the coordinator at structural barriers.
// Both dependencies must outlive the store. Parent and local position stay
// exclusively in World. Additional components are transient across restore.
class ComponentStore {
public:
	ComponentStore(World &world, TypeRegistry &registry);
	ComponentStore(const ComponentStore &) = delete;
	ComponentStore &operator=(const ComponentStore &) = delete;

	// Check the frozen schema and payload before a prospective owner exists.
	// Ownership and duplicates are checked separately at insertion.
	[[nodiscard]] bool accepts(TypeId type, const ComponentValue &value) const;
	[[nodiscard]] bool insert(Handle owner, TypeId type, ComponentValue value);
	std::optional<ComponentValue> find(Handle owner, TypeId type) const;
	[[nodiscard]] bool remove(Handle owner, TypeId type);

	// Owned copies ordered by stable entity ID, independent of slot order.
	std::vector<ComponentRow> snapshot(TypeId type) const;
	// Call after structural changes. Stale rows are invisible even before cleanup.
	std::size_t prune_stale();

private:
	friend class StructuralCommit;

	struct Entry {
		Handle owner;
		ComponentValue value;
	};

	const World &world;
	const TypeRegistry &registry;
	std::map<std::pair<TypeId, StableId>, Entry> entries;
};

} // namespace egp
