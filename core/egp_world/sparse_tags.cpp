#include "sparse_tags.h"

namespace egp {

SparseTags::SparseTags(World &source, const TypeRegistry &registry, const std::vector<TagId> &tags, std::size_t capacity) :
		world(source), limit(capacity) {
	if (!registry.frozen() || tags.size() > TypeRegistry::max_types - registry.size()) {
		return;
	}
	for (TagId tag : tags) {
		if (tag == TagId{} || registry.find(static_cast<TypeId>(tag)) || !columns.try_emplace(tag).second) {
			columns.clear();
			return;
		}
	}
	initialized = true;
}

bool SparseTags::contains(Handle owner, TagId tag) const {
	const auto column = columns.find(tag);
	const StableId id = world.id(owner);
	if (!id || column == columns.end()) {
		return false;
	}
	const auto it = column->second.owners.find(id);
	return it != column->second.owners.end() && it->second == owner;
}

bool SparseTags::add(Handle owner, TagId tag) {
	const auto column = columns.find(tag);
	const StableId id = world.id(owner);
	if (!id || column == columns.end()) {
		return false;
	}
	Column &target = column->second;
	const auto existing = target.owners.find(id);
	if (existing != target.owners.end() && existing->second == owner) {
		return true;
	}

	// Reserve one future removal for every stored handle. Removal and pruning
	// cannot wrap either counter because column revisions never exceed changes.
	const auto remaining = UINT64_MAX - changes;
	if (remaining < 2 || stored > remaining - 2) {
		return false;
	}

	if (existing != target.owners.end()) {
		// Same stable ID after restore or reload, but a different lifetime.
		existing->second = owner;
		changes += 2;
		target.changes += 2;
		return true;
	}
	if (stored == limit) {
		prune_stale();
		if (stored == limit) {
			return false;
		}
	}
	target.owners.emplace(id, owner);
	++stored;
	++changes;
	++target.changes;
	return true;
}

bool SparseTags::remove(Handle owner, TagId tag) {
	const auto column = columns.find(tag);
	const StableId id = world.id(owner);
	if (!id || column == columns.end()) {
		return false;
	}
	Column &target = column->second;
	const auto it = target.owners.find(id);
	if (it != target.owners.end() && it->second == owner) {
		target.owners.erase(it);
		--stored;
		++changes;
		++target.changes;
	}
	return true;
}

std::vector<StableId> SparseTags::members(TagId tag) const {
	std::vector<StableId> result;
	const auto column = columns.find(tag);
	if (column != columns.end()) {
		result.reserve(column->second.owners.size());
		for (const auto &[id, owner] : column->second.owners) {
			if (world.alive(owner)) {
				result.push_back(id);
			}
		}
	}
	return result;
}

std::size_t SparseTags::size() const {
	std::size_t live = 0;
	for (const auto &entry : columns) {
		for (const auto &row : entry.second.owners) {
			if (world.alive(row.second)) {
				++live;
			}
		}
	}
	return live;
}

std::size_t SparseTags::prune_stale() {
	const auto before = stored;
	for (auto &entry : columns) {
		Column &column = entry.second;
		const auto removed = std::erase_if(column.owners, [this](const auto &row) {
			return !world.alive(row.second);
		});
		stored -= removed;
		changes += removed;
		column.changes += removed;
	}
	return before - stored;
}

std::uint64_t SparseTags::revision(TagId tag) const {
	const auto column = columns.find(tag);
	return column == columns.end() ? 0 : column->second.changes;
}

} // namespace egp
