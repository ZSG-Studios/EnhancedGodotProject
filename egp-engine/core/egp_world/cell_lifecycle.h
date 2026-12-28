#pragma once

#include "documents.h"

#include <cstdint>
#include <map>
#include <memory>
#include <optional>
#include <vector>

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
	friend class CellMovePublication;
	friend class LevelTransition;

	// Only for unpublished controllers over an already restored live forest.
	CellLifecycle(World &source, const documents::Draft &draft, const Snapshot &live, const std::vector<Cell> &active_cells);
	void initialize(const documents::Draft &draft, const Snapshot &records);
	bool bind_resident(const Snapshot &live, const std::vector<Cell> &active_cells);
	bool fully_resident() const;
	void adopt(CellLifecycle &candidate) noexcept;

	struct Group {
		Snapshot records;
		// One immutable override shared with the qualified unload evidence.
		std::shared_ptr<const Snapshot> resume_rows;
		Ticket pending = 0;
		bool live = false;
		bool unloaded = false;
		// Only LevelTransition can attest an uninterrupted, captured unload.
		bool resume_qualified = false;
		bool requires_scalar = false;
		bool requires_tags = false;
	};

	World &world;
	bool resume_origin = true;
	bool tagged_controller = false;
	bool linked_controller = false;
	std::uint64_t epoch = 0;
	Ticket next = 1;
	std::map<Cell, Group> groups;
	std::map<StableId, documents::Member> membership;

	Group *request(Ticket ticket);
	bool deactivate_group(Cell cell);
	bool reload_payload_group(const Group &group);
	bool available(const Group &group) const;
};

} // namespace egp
