#include "cell_lifecycle.h"

namespace egp {

CellLifecycle::CellLifecycle(World &source, const documents::Draft &draft) :
		world(source) {
	// Use the draft's own expansion and conflict checks. Only immutable input
	// records survive this temporary World, never handles or computed poses.
	World staging;
	if (!source.epoch() || !draft.spawn(staging)) {
		return;
	}
	for (const Record &record : staging.snapshot()) {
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

bool CellLifecycle::activate(Ticket ticket) {
	Group *group = request(ticket);
	// Recheck after preparation. The coordinator may have published other work.
	if (!group || !available(*group)) {
		return false;
	}
	const bool published = group->unloaded ? world.reload_cell(group->records) : world.spawn_batch(group->records);
	if (!published) {
		return false;
	}
	group->pending = 0;
	group->unloaded = false;
	group->live = true;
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
	if (!active(cell)) {
		return false;
	}
	auto &group = groups.at(cell);
	if (!world.unload_cell(group.records)) {
		return false;
	}
	group.live = false;
	group.unloaded = true;
	return true;
}

} // namespace egp
