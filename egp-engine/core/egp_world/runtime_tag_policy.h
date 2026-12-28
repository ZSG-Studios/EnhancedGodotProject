#pragma once

#include "sparse_tags.h"

#include <cstddef>
#include <vector>

namespace egp {

// Supplied by the coordinator independently of any saved membership.
struct TagPolicy {
	std::vector<TagId> declarations;
	std::size_t capacity = 0;
};

struct TagSeed {
	TagId tag{};
	StableId owner{};
};

struct RuntimeTags {
	TagPolicy policy;
	std::vector<TagSeed> seeds;
};

} // namespace egp
