#pragma once

#include "documents.h"

#include <cstdint>
#include <map>
#include <optional>

namespace egp {

// One coordinator at structural barriers. The World must outlive this owner.
// The immutable draft inputs are copied at construction, never borrowed.
class CellLifecycle {
public:
	using Cell = documents::Cell;
	using Ticket = std::uint64_t;

	CellLifecycle(World &world, const documents::Draft &draft);
	CellLifecycle(const CellLifecycle &) = delete;
	CellLifecycle &operator=(const CellLifecycle &) = delete;

	bool valid() const;
	// Zero is failure. Tickets belong to this controller and are never recycled.
	[[nodiscard]] Ticket prepare(Cell cell);
	[[nodiscard]] bool cancel(Ticket ticket);
	[[nodiscard]] bool activate(Ticket ticket);
	bool active(Cell cell) const;
	std::optional<documents::Member> member(StableId id) const;

	// Only this closed forest is removed. Survivors retain their exact handles.
	[[nodiscard]] bool deactivate(Cell cell);

private:
	struct Group {
		Snapshot records;
		Ticket pending = 0;
		bool live = false;
		bool unloaded = false;
	};

	World &world;
	std::uint64_t epoch = 0;
	Ticket next = 1;
	std::map<Cell, Group> groups;
	std::map<StableId, documents::Member> membership;

	Group *request(Ticket ticket);
	bool available(const Group &group) const;
};

} // namespace egp
