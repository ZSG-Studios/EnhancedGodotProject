#pragma once

#include "component_store.h"

#include <deque>
#include <span>
#include <tuple>

namespace egp {

struct BufferSlot {
	std::uint64_t slot;
	ComponentValue value;

	bool operator==(const BufferSlot &) const = default;
};

struct BufferChange {
	std::uint64_t revision;
	StableId id;
	Handle owner;
	std::size_t offset;
	std::vector<BufferSlot> before;
	std::vector<BufferSlot> after;

	bool operator==(const BufferChange &) const = default;
};

enum class BufferResult { Changed, Unchanged, StaleOwner, InvalidRange, InvalidValue, Capacity, Exhausted };

// One typed column at a structural barrier. World and its component store
// outlive the buffer. Slot numbers are local to this buffer, never World IDs.
class ComponentBuffer {
public:
	ComponentBuffer(const World &world, const ComponentStore &store, TypeId type,
			std::size_t per_owner, std::size_t total, std::size_t history_limit);
	ComponentBuffer(const ComponentBuffer &) = delete;
	ComponentBuffer &operator=(const ComponentBuffer &) = delete;

	// Replace [offset, offset + count). Overlapping positions retain their
	// slots. Extra inserted elements get fresh slots. The suffix shifts intact.
	[[nodiscard]] BufferResult replace(Handle owner, std::size_t offset, std::size_t count,
			std::span<const ComponentValue> values);
	std::optional<std::vector<BufferSlot>> read(Handle owner) const;
	std::optional<ComponentValue> find(Handle owner, std::uint64_t slot) const;
	std::size_t size() const { return used; }
	std::uint64_t revision() const { return version; }
	// Null means an expired or future revision. Reads never consume history.
	std::optional<std::vector<BufferChange>> changes_since(std::uint64_t revision) const;
	std::size_t prune_stale();

private:
	using Key = std::tuple<StableId, std::uint64_t, std::uint32_t, std::uint32_t>;
	const World &world;
	const ComponentStore &store;
	const TypeId type;
	const std::size_t per_owner, total, history_limit;
	std::map<Key, std::vector<BufferSlot>> rows;
	std::deque<BufferChange> history;
	std::size_t used = 0;
	std::uint64_t version = 0, last_slot = 0;

	void record(BufferChange change);
};

} // namespace egp
