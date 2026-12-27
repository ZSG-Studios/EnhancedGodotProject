#include "sparse_tags.h"

#include <algorithm>
#include <utility>

namespace egp {

SparseTags::SparseTags(World &source, const TypeRegistry &registry, const std::vector<TagId> &tags, std::size_t capacity) :
		SparseTags(source, registry, tags, capacity, registry.view()) {}

SparseTags::SparseTags(World &source, const TypeRegistry &registry, const std::vector<TagId> &tags,
		std::size_t capacity, std::span<const TypeDescriptor> expected_types) :
		world(source), limit(capacity) {
	const auto schema = registry.view();
	if (!registry.frozen() || tags.size() > TypeRegistry::max_types - schema.size() ||
			!std::equal(schema.begin(), schema.end(), expected_types.begin(), expected_types.end())) {
		return;
	}
	std::map<TagId, Column> pending;
	for (TagId tag : tags) {
		if (tag == TagId{} || registry.find(static_cast<TypeId>(tag)) || !pending.try_emplace(tag).second) {
			return;
		}
	}
	// A zero-capacity probe can never hold a membership or block a writer.
	if (limit && !pending.empty()) {
		std::vector<TypeId> ids;
		ids.reserve(pending.size());
		for (const auto &entry : pending) {
			ids.push_back(static_cast<TypeId>(entry.first));
		}
		declaration = registry.claim_tags(world, std::move(ids));
		if (!declaration) {
			return;
		}
	}
	columns.swap(pending);
	initialized = true;
}

bool SparseTags::stage_reload(std::span<const std::pair<TagId, StableId>> pairs,
		std::size_t other_dormant, Reload &out) const {
	if (!initialized || other_dormant > limit || pairs.size() > limit - other_dormant) {
		return false;
	}

	// Copy only membership and revisions. The active declaration stays claimed.
	Reload candidate;
	candidate.columns = columns;
	candidate.stored = stored;
	candidate.changes = changes;
	for (auto &[tag, column] : candidate.columns) {
		const auto removed = std::erase_if(column.owners, [this](const auto &row) {
			return !world.alive(row.second);
		});
		candidate.stored -= removed;
		candidate.changes += removed;
		column.changes += removed;
	}

	// Pruning spends the removals already reserved by add(). Each incoming or
	// still dormant pair needs both an addition and its eventual removal.
	const auto remaining = UINT64_MAX - candidate.changes;
	if (candidate.stored > limit - other_dormant - pairs.size() || candidate.stored > remaining ||
			pairs.size() + other_dormant > (remaining - candidate.stored) / 2) {
		return false;
	}

	candidate.bindings.reserve(pairs.size());
	std::pair<TagId, StableId> previous{};
	for (const auto &pair : pairs) {
		const auto &[tag, id] = pair;
		auto column = candidate.columns.find(tag);
		if (pair <= previous || !id || column == candidate.columns.end() || world.find(id) != Handle{}) {
			return false;
		}
		auto [entry, inserted] = column->second.owners.try_emplace(id, Handle{});
		if (!inserted) {
			return false;
		}
		candidate.bindings.emplace_back(id, &entry->second);
		++column->second.changes;
		++candidate.changes;
		++candidate.stored;
		previous = pair;
	}

	// Swapping maps preserves the binding addresses, including for shared owners.
	out.columns.swap(candidate.columns);
	out.bindings.swap(candidate.bindings);
	out.stored = candidate.stored;
	out.changes = candidate.changes;
	return true;
}

void SparseTags::publish_reload(Reload &staged) noexcept {
	// World has published the entire validated forest. Only bind fresh handles
	// and exchange preallocated storage before allowing readers to resume.
	static_assert(noexcept(columns.swap(staged.columns)));
	for (const auto &[id, handle] : staged.bindings) {
		*handle = world.find(id);
	}
	columns.swap(staged.columns);
	stored = staged.stored;
	changes = staged.changes;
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
