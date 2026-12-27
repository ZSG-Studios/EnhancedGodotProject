#include "cell_lifecycle.h"

#include <algorithm>

namespace egp {

CellLifecycle::CellLifecycle(World &source, const documents::Draft &draft) :
		world(source) {
	// Use the draft's own expansion and conflict checks. Only immutable input
	// records survive this temporary World, never handles or computed poses.
	World staging;
	if (!source.epoch() || !draft.spawn(staging)) {
		return;
	}
	initialize(draft, staging.snapshot());
}

CellLifecycle::CellLifecycle(World &source, const documents::Draft &draft, const Snapshot &live,
		const std::vector<Cell> &active_cells) :
		world(source), resume_origin(false) {
	// The restored World already validates the live forest. Match it against
	// the complete authored activation plan without spawning a second World.
	if (const auto records = draft.activation_snapshot()) {
		initialize(draft, *records);
		if (!bind_resident(live, active_cells)) {
			epoch = 0;
		}
	}
}

void CellLifecycle::initialize(const documents::Draft &draft, const Snapshot &records) {
	for (const Record &record : records) {
		const auto info = draft.member(record.id);
		if (!info || info->owner != draft.scene().instance || !info->placed_root ||
				!membership.emplace(record.id, *info).second) {
			return;
		}
		groups[info->cell].records.push_back(record);
	}
	// Activation must never bind a parent to a coincident ID in another cell.
	for (const auto &[cell, group] : groups) {
		for (const Record &record : group.records) {
			const auto &info = membership.at(record.id);
			const auto root = membership.find(info.placed_root);
			if (root == membership.end() || root->second.cell != cell) {
				return;
			}
			if (record.parent) {
				const auto parent = membership.find(record.parent);
				if (parent == membership.end() || parent->second.cell != cell ||
						parent->second.placed_root != info.placed_root) {
					return;
				}
			} else if (info.placed_root != record.id) {
				return;
			}
		}
	}
	epoch = world.epoch();
}

bool CellLifecycle::bind_resident(const Snapshot &live, const std::vector<Cell> &active_cells) {
	if (!valid() || live.size() != membership.size()) {
		return false;
	}
	for (Cell cell : active_cells) {
		// A move can leave a resident cell empty.
		if (cell == Cell{} || groups[cell].live) {
			return false;
		}
		groups[cell].live = true;
	}
	if (!fully_resident()) {
		return false;
	}
	// Both inputs are canonical World snapshots. Retain runtime transforms
	// but refuse any change of entity or parent, including cross-cell edges.
	for (auto &[cell, group] : groups) {
		for (auto &row : group.records) {
			const auto actual = std::lower_bound(live.begin(), live.end(), row.id,
					[](const Record &record, StableId id) { return record.id < id; });
			if (actual == live.end() || actual->id != row.id || actual->parent != row.parent) {
				return false;
			}
			row.local = actual->local;
		}
	}
	return true;
}

bool CellLifecycle::fully_resident() const {
	if (!valid() || groups.empty()) {
		return false;
	}
	for (const auto &[cell, group] : groups) {
		if (!group.live || group.pending || group.unloaded) {
			return false;
		}
	}
	return true;
}

void CellLifecycle::adopt(CellLifecycle &candidate) noexcept {
	// Keep this controller's World, epoch and ticket high-water mark.
	groups.swap(candidate.groups);
	membership.swap(candidate.membership);
	resume_origin = false;
}

bool CellLifecycle::valid() const {
	return epoch != 0 && epoch == world.epoch();
}

bool CellLifecycle::available(const Group &group) const {
	for (const Record &record : group.records) {
		if (world.find(record.id) != Handle{}) {
			return false;
		}
	}
	return true;
}

CellLifecycle::Ticket CellLifecycle::prepare(Cell cell) {
	auto it = groups.find(cell);
	if (!valid() || !next || it == groups.end() || it->second.live || it->second.pending || !available(it->second)) {
		return 0;
	}
	it->second.pending = next++;
	return it->second.pending;
}

CellLifecycle::Group *CellLifecycle::request(Ticket ticket) {
	if (valid() && ticket) {
		for (auto &entry : groups) {
			if (entry.second.pending == ticket) {
				return &entry.second;
			}
		}
	}
	return nullptr;
}

bool CellLifecycle::cancel(Ticket ticket) {
	Group *group = request(ticket);
	if (!group) {
		return false;
	}
	group->pending = 0;
	return true;
}

// Only LevelTransition may enter between staging payloads and binding them.
bool CellLifecycle::reload_payload_group(const Group &group) {
	return (linked_controller || group.requires_scalar || group.requires_tags) && group.unloaded &&
			group.resume_qualified && group.resume_rows &&
			available(group) && world.reload_cell(*group.resume_rows);
}

bool CellLifecycle::activate(Ticket ticket) {
	Group *group = request(ticket);
	// Recheck after preparation. The coordinator may have published other work.
	if (!group || (linked_controller && group->unloaded) || group->requires_scalar || group->requires_tags || !available(*group)) {
		return false;
	}
	if (group->resume_rows && (!group->unloaded || !group->resume_qualified)) {
		return false;
	}
	const auto &rows = group->resume_rows ? *group->resume_rows : group->records;
	const bool published = group->records.empty() || (group->unloaded ? world.reload_cell(rows) : world.spawn_batch(group->records));
	if (!published) {
		return false;
	}
	group->pending = 0;
	group->unloaded = false;
	group->live = true;
	group->resume_qualified = false;
	group->resume_rows.reset();
	return true;
}

bool CellLifecycle::active(Cell cell) const {
	const auto it = groups.find(cell);
	return valid() && it != groups.end() && it->second.live;
}

std::optional<documents::Member> CellLifecycle::member(StableId id) const {
	const auto it = membership.find(id);
	if (it == membership.end() || !active(it->second.cell) || world.find(id) == Handle{}) {
		return std::nullopt;
	}
	return it->second;
}

bool CellLifecycle::deactivate(Cell cell) {
	// Only the level coordinator can preserve memberships across removal.
	return !linked_controller && !tagged_controller && deactivate_group(cell);
}

bool CellLifecycle::deactivate_group(Cell cell) {
	if (!active(cell)) {
		return false;
	}
	auto &group = groups.at(cell);
	if (!group.records.empty() && !world.unload_cell(group.records)) {
		return false;
	}
	group.live = false;
	group.unloaded = true;
	group.resume_qualified = false;
	return true;
}

} // namespace egp
