#pragma once

#include "world.h"

#include <map>
#include <vector>

namespace egp {

struct Quaternion {
	double x = 0, y = 0, z = 0, w = 1;
};

// Optional local inputs for one snapshot. The Record supplies translation and parent.
struct LocalBasis {
	StableId id;
	Quaternion rotation{};
	Vec3 scale{ 1, 1, 1 };
};

// Affine columns for right-handed column vectors. Nonuniform scale followed
// by a descendant rotation can yield shear, so retain all three axes.
struct WorldTransform {
	Vec3 x{ 1, 0, 0 }, y{ 0, 1, 0 }, z{ 0, 0, 1 }, origin{};

	Vec3 transform_vector(Vec3 v) const;
	Vec3 transform_point(Vec3 p) const;
};

using TransformView = std::map<StableId, WorldTransform>;

// Compose parent * translation * rotation * positive scale, with identity
// defaults for omitted bases. Invalid inputs leave the previous view intact.
bool compose_transforms(const Snapshot &records, const std::vector<LocalBasis> &bases, TransformView &out);

} // namespace egp
