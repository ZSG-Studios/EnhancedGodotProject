#pragma once

#include "sparse_tags.h"

#include <cstddef>
#include <memory>
#include <optional>
#include <vector>

namespace egp {

struct TagColumn {
	TagId tag{};
	std::vector<StableId> members;

	bool operator==(const TagColumn &) const = default;
};

// One ordered column per declaration, including tags with no live members.
// An absent optional denotes an unconfigured scene, distinct from zero columns.
using TagSnapshot = std::vector<TagColumn>;

// Coordinator only. The bound World and frozen registry must outlive this
// owner. Keep it after World in the state that is swapped at publication.
class TagState {
public:
	[[nodiscard]] static std::unique_ptr<TagState> create(World &world, const TypeRegistry &registry,
			const std::vector<TagId> &tags, std::size_t capacity);
	TagState(const TagState &) = delete;
	TagState &operator=(const TagState &) = delete;

	SparseTags &store() { return live; }
	const SparseTags &store() const { return live; }
	[[nodiscard]] TagSnapshot capture() const;

	// Stage into a distinct, already restored World. No live state changes on
	// rejection. Publish the returned owner together with its World or discard it.
	[[nodiscard]] std::unique_ptr<TagState> stage(World &replacement,
			const std::optional<TagSnapshot> &saved) const;

private:
	TagState(World &source, const TypeRegistry &types, const std::vector<TagId> &tags, std::size_t capacity);

	const World &world;
	const TypeRegistry &registry;
	std::vector<TagId> declared;
	SparseTags live;
};

} // namespace egp
