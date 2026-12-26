#include "transform.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>

namespace egp {

Vec3 WorldTransform::transform_vector(Vec3 v) const {
	return {
		x.x * v.x + y.x * v.y + z.x * v.z,
		x.y * v.x + y.y * v.y + z.y * v.z,
		x.z * v.x + y.z * v.y + z.z * v.z
	};
}

Vec3 WorldTransform::transform_point(Vec3 p) const {
	const Vec3 v = transform_vector(p);
	return { origin.x + v.x, origin.y + v.y, origin.z + v.z };
}

namespace {

bool finite_value(double value) {
	static_assert(sizeof(double) == sizeof(std::uint64_t) && std::numeric_limits<double>::is_iec559);
	std::uint64_t raw;
	std::memcpy(&raw, &value, sizeof(raw));
	constexpr std::uint64_t exponent = UINT64_C(0x7ff0000000000000);
	return (raw & exponent) != exponent;
}

bool finite_vector(Vec3 v) {
	return finite_value(v.x) && finite_value(v.y) && finite_value(v.z);
}

bool apply_basis(const LocalBasis &basis, WorldTransform &local) {
	const Quaternion &q = basis.rotation;
	const Vec3 s = basis.scale;
	if (!finite_vector(s) || s.x <= 0 || s.y <= 0 || s.z <= 0 ||
			!finite_value(q.x) || !finite_value(q.y) || !finite_value(q.z) || !finite_value(q.w)) {
		return false;
	}

	// Rescale before squaring so a large quaternion does not overflow its norm.
	const double peak = std::max({ std::abs(q.x), std::abs(q.y), std::abs(q.z), std::abs(q.w) });
	if (peak == 0) {
		return false;
	}
	const double x = q.x / peak, y = q.y / peak, z = q.z / peak, w = q.w / peak;
	const double k = 2.0 / (x * x + y * y + z * z + w * w);
	local.x = { (1 - k * (y * y + z * z)) * s.x, k * (x * y + w * z) * s.x, k * (x * z - w * y) * s.x };
	local.y = { k * (x * y - w * z) * s.y, (1 - k * (x * x + z * z)) * s.y, k * (y * z + w * x) * s.y };
	local.z = { k * (x * z + w * y) * s.z, k * (y * z - w * x) * s.z, (1 - k * (x * x + y * y)) * s.z };
	return true;
}

bool rescale_axis(Vec3 &v) {
	if (!finite_vector(v)) {
		return false;
	}
	const double peak = std::max({ std::abs(v.x), std::abs(v.y), std::abs(v.z) });
	if (peak == 0) {
		return false;
	}
	v = { v.x / peak, v.y / peak, v.z / peak };
	return true;
}

bool usable_basis(Vec3 a, Vec3 b, Vec3 c) {
	// Check orientation and near-coplanarity independently of axis magnitudes.
	if (!rescale_axis(a) || !rescale_axis(b) || !rescale_axis(c)) {
		return false;
	}
	const double volume = a.x * (b.y * c.z - b.z * c.y) +
			a.y * (b.z * c.x - b.x * c.z) + a.z * (b.x * c.y - b.y * c.x);
	return volume > 64 * std::numeric_limits<double>::epsilon();
}

struct Node {
	StableId parent = 0;
	const LocalBasis *basis = nullptr;
	std::vector<StableId> children;
};

} // namespace

bool compose_transforms(const Snapshot &records, const std::vector<LocalBasis> &bases, TransformView &out) {
	std::map<StableId, Node> nodes;
	TransformView staged;
	for (const Record &record : records) {
		if (!record.id || !finite_vector(record.local) || !nodes.try_emplace(record.id).second) {
			return false;
		}
		nodes.at(record.id).parent = record.parent;
		staged[record.id].origin = record.local;
	}
	for (const LocalBasis &basis : bases) {
		auto it = nodes.find(basis.id);
		if (it == nodes.end() || it->second.basis) {
			return false;
		}
		it->second.basis = &basis;
	}

	// Ordered roots and siblings, without recursion even for a deep hierarchy.
	std::vector<StableId> order;
	order.reserve(nodes.size());
	for (const auto &[id, node] : nodes) {
		if (!node.parent) {
			order.push_back(id);
		} else {
			auto parent = nodes.find(node.parent);
			if (parent == nodes.end()) {
				return false;
			}
			parent->second.children.push_back(id);
		}
	}
	for (std::size_t i = 0; i < order.size(); ++i) {
		const Node &node = nodes.at(order[i]);
		WorldTransform &pose = staged.at(order[i]);
		if (node.basis && !apply_basis(*node.basis, pose)) {
			return false;
		}
		if (node.parent) {
			const WorldTransform &parent = staged.at(node.parent);
			pose.origin = parent.transform_point(pose.origin);
			pose.x = parent.transform_vector(pose.x);
			pose.y = parent.transform_vector(pose.y);
			pose.z = parent.transform_vector(pose.z);
		}
		if (!finite_vector(pose.origin) || !usable_basis(pose.x, pose.y, pose.z)) {
			return false;
		}
		order.insert(order.end(), node.children.begin(), node.children.end());
	}
	if (order.size() != nodes.size()) {
		return false; // Unvisited component contains a cycle.
	}
	out.swap(staged);
	return true;
}

} // namespace egp
