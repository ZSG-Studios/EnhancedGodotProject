#pragma once

#include "component_store.h"

#include <memory>
#include <optional>
#include <vector>

namespace egp {

struct ComponentRecord {
	StableId owner;
	ComponentValue value;
	ComponentSwitch activation{};

	bool operator==(const ComponentRecord &) const = default;
};

struct ComponentColumn {
	TypeDescriptor type;
	std::vector<ComponentRecord> rows;

	bool operator==(const ComponentColumn &) const = default;
};

using ComponentSnapshot = std::vector<ComponentColumn>;

// Coordinator only. World and registry must outlive this owner. Binding both
// here keeps the captured schemas and restored handles tied to the same store.
class ComponentState {
public:
	ComponentState(World &world, TypeRegistry &registry);
	ComponentState(const ComponentState &) = delete;
	ComponentState &operator=(const ComponentState &) = delete;

	// Borrow until the next successful restore.
	ComponentStore &store() { return *active; }
	const ComponentStore &store() const { return *active; }

	// No snapshot until freeze. Live rows only, sorted by type then stable ID.
	std::optional<ComponentSnapshot> capture() const;

	// Replace all extra components or leave the current store untouched.
	// The caller must establish the target World before restoring components.
	[[nodiscard]] bool restore(const ComponentSnapshot &snapshot);

private:
	World &world;
	TypeRegistry &registry;
	std::unique_ptr<ComponentStore> active;
};

} // namespace egp
