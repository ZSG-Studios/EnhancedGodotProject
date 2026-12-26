#include "tag_snapshot.h"

#include <algorithm>

namespace egp {

TagState::TagState(World &source, const TypeRegistry &types, const std::vector<TagId> &tags, std::size_t capacity) :
		world(source), registry(types), declared(tags), live(source, types, declared, capacity) {
	std::sort(declared.begin(), declared.end());
}

std::unique_ptr<TagState> TagState::create(World &world, const TypeRegistry &registry,
		const std::vector<TagId> &tags, std::size_t capacity) {
	if (!world.epoch() || !registry.frozen() || tags.size() > TypeRegistry::max_types - registry.size()) {
		return nullptr;
	}
	auto owner = std::unique_ptr<TagState>(new TagState(world, registry, tags, capacity));
	if (!owner->live.valid()) {
		return nullptr;
	}
	return owner;
}

TagSnapshot TagState::capture() const {
	TagSnapshot result;
	result.reserve(declared.size());
	for (TagId tag : declared) {
		result.push_back({ tag, live.members(tag) });
	}
	return result;
}

std::unique_ptr<TagState> TagState::stage(World &replacement, const std::optional<TagSnapshot> &saved) const {
	if (&replacement == &world || !saved || saved->size() != declared.size()) {
		return nullptr;
	}

	// Validate the complete shape before reserving any replacement columns.
	// SparseTags::add is idempotent, so duplicate owners must be rejected here.
	std::size_t remaining = live.capacity();
	for (std::size_t i = 0; i < declared.size(); ++i) {
		const TagColumn &column = (*saved)[i];
		if (column.tag != declared[i] || column.members.size() > remaining) {
			return nullptr;
		}
		remaining -= column.members.size();
		StableId previous = 0;
		for (StableId id : column.members) {
			if (id <= previous || !replacement.alive(replacement.find(id))) {
				return nullptr;
			}
			previous = id;
		}
	}

	auto candidate = create(replacement, registry, declared, live.capacity());
	if (!candidate) {
		return nullptr;
	}
	for (const TagColumn &column : *saved) {
		for (StableId id : column.members) {
			if (!candidate->live.add(replacement.find(id), column.tag)) {
				return nullptr;
			}
		}
	}
	return candidate;
}

} // namespace egp
