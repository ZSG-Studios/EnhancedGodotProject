#pragma once

#include "component_state.h"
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
	ComponentSwitch activation{};

	bool operator==(const ComponentRow &) const = default;
};

// One store per World, used by the coordinator at structural barriers.
// Both dependencies must outlive the store. Parent and local position stay
// exclusively in World. A bare World restore invalidates all store bindings.
class ComponentStore {
public:
	ComponentStore(World &world, TypeRegistry &registry);
	ComponentStore(const ComponentStore &) = delete;
	ComponentStore &operator=(const ComponentStore &) = delete;

	// Check the frozen schema and payload before a prospective owner exists.
	// Ownership and duplicates are checked separately at insertion.
	[[nodiscard]] bool accepts(TypeId type, const ComponentValue &value) const;
	[[nodiscard]] bool insert(Handle owner, TypeId type, ComponentValue value);
	[[nodiscard]] bool insert(Handle owner, TypeId type, ComponentValue value, ComponentSwitch activation);
	// Disabled components remain present for raw lookup, capture and removal.
	std::optional<ComponentValue> find(Handle owner, TypeId type) const;
	std::optional<ComponentSwitch> activation(Handle owner, TypeId type) const;
	[[nodiscard]] SwitchResult set_enabled(Handle owner, TypeId type, bool enabled);
	[[nodiscard]] bool remove(Handle owner, TypeId type);

	// All live rows, including disabled ones, ordered by stable entity ID.
	std::vector<ComponentRow> snapshot(TypeId type) const;
	// Call after structural changes. Stale rows are invisible even before cleanup.
	std::size_t prune_stale();

private:
	friend class StructuralCommit;
	friend class LevelTransition; // Preallocate replacement entries before a qualified cell reload.

	struct Entry {
		Handle owner;
		ComponentValue value;
		ComponentSwitch activation{};
	};

	const World &world;
	const TypeRegistry &registry;
	std::map<std::pair<TypeId, StableId>, Entry> entries;
};

} // namespace egp
