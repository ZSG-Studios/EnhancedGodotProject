#pragma once

#include "change_set.h"
#include "checkpoint.h"
#include "component_state.h"

namespace egp {

struct ComponentChange {
	TypeDescriptor type;
	StableId owner;
	std::optional<ComponentValue> before;
	std::optional<ComponentValue> after;
	// Optional values determine membership. Absent sides use the default
	// switch, while disabled components retain their value.
	ComponentSwitch before_activation{};
	ComponentSwitch after_activation{};

	bool operator==(const ComponentChange &) const = default;
};

struct StateDelta {
	ChangeSet records;
	std::uint64_t before_tick;
	std::uint64_t after_tick;
	std::vector<ComponentChange> components;
	std::vector<StableId> retired_added;
	std::vector<StableId> retired_removed;
};

// Canonical captures from the same frozen registry, paired with their
// barrier epochs. Component changes are ordered by type ID, then owner.
StateDelta diff_checkpoints(const WorldCheckpoint &before, std::uint64_t before_epoch,
		const WorldCheckpoint &after, std::uint64_t after_epoch);

} // namespace egp
