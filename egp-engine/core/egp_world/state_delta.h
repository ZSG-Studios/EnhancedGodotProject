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

struct TagColumnChange {
	TagId tag;
	bool before_declared;
	bool after_declared;
	std::vector<StableId> added;
	std::vector<StableId> removed;

	bool operator==(const TagColumnChange &) const = default;
};

// Live counters are barrier metadata, never reconstructed from saved members.
struct TagRevisions {
	std::optional<std::uint64_t> before{};
	std::optional<std::uint64_t> after{};

	bool operator==(const TagRevisions &) const = default;
};

struct StateDelta {
	ChangeSet records;
	std::uint64_t before_tick;
	std::uint64_t after_tick;
	std::vector<ComponentChange> components;
	std::vector<StableId> retired_added;
	std::vector<StableId> retired_removed;
	bool before_tags_configured = false;
	bool after_tags_configured = false;
	std::vector<TagColumnChange> tags{};
	TagRevisions tag_revisions{};
};

// Canonical captures from the same frozen registry, paired with their
// barrier epochs. Component changes are ordered by type ID, then owner.
StateDelta diff_checkpoints(const WorldCheckpoint &before, std::uint64_t before_epoch,
		const WorldCheckpoint &after, std::uint64_t after_epoch);

// Capture each configured SparseTags::revision() after pruning stale owners
// at the same barrier as its checkpoint. A reset can restart the counter.
StateDelta diff_checkpoints(const WorldCheckpoint &before, std::uint64_t before_epoch,
		const WorldCheckpoint &after, std::uint64_t after_epoch, TagRevisions revisions);

} // namespace egp
