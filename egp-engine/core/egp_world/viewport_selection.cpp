#include "viewport_selection.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>

namespace egp::documents {
namespace {

bool finite_value(double value) {
	// Match transform.cpp even under finite-math assumptions.
	std::uint64_t bits;
	static_assert(sizeof(bits) == sizeof(value) && std::numeric_limits<double>::is_iec559);
	std::memcpy(&bits, &value, sizeof(bits));
	constexpr std::uint64_t exponent = UINT64_C(0x7ff0000000000000);
	return (bits & exponent) != exponent;
}

bool finite_vector(Vec3 v) {
	return finite_value(v.x) && finite_value(v.y) && finite_value(v.z);
}

double peak(Vec3 v) {
	return std::max({ std::abs(v.x), std::abs(v.y), std::abs(v.z) });
}

Vec3 divide(Vec3 v, double scale) {
	return { v.x / scale, v.y / scale, v.z / scale };
}

double dot(Vec3 a, Vec3 b) {
	return a.x * b.x + a.y * b.y + a.z * b.z;
}

Vec3 cross(Vec3 a, Vec3 b) {
	return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}

// Clip in local coordinates without renormalizing the inverse direction.
// The interval parameter therefore remains a distance in world metres.
bool clip(double origin, double direction, double lower, double upper, double &enter, double &leave) {
	if (direction == 0) {
		return origin >= lower && origin <= upper;
	}
	double a = (lower - origin) / direction;
	double b = (upper - origin) / direction;
	if (a > b) {
		std::swap(a, b);
	}
	enter = std::max(enter, a);
	leave = std::min(leave, b);
	return enter <= leave;
}

PickStatus intersect(const WorldTransform &pose, const LocalBounds &box, ViewportRay ray, double &enter) {
	if (!finite_vector(pose.origin) || !finite_vector(pose.x) || !finite_vector(pose.y) || !finite_vector(pose.z)) {
		return PickStatus::InvalidTransform;
	}
	const Vec3 scale{ peak(pose.x), peak(pose.y), peak(pose.z) };
	if (!scale.x || !scale.y || !scale.z) {
		return PickStatus::InvalidTransform;
	}
	// Invert the complete affine basis, including inherited shear. Normalize
	// columns separately so large scales do not overflow the determinant.
	const Vec3 x = divide(pose.x, scale.x);
	const Vec3 y = divide(pose.y, scale.y);
	const Vec3 z = divide(pose.z, scale.z);
	const Vec3 u = cross(y, z), v = cross(z, x), w = cross(x, y);
	const double determinant = dot(x, u);
	if (determinant <= 64 * std::numeric_limits<double>::epsilon()) {
		return PickStatus::InvalidTransform;
	}
	const auto inverse = [&](Vec3 p) -> Vec3 {
		return { dot(u, p) / determinant / scale.x, dot(v, p) / determinant / scale.y, dot(w, p) / determinant / scale.z };
	};
	const Vec3 o = inverse({ ray.origin.x - pose.origin.x, ray.origin.y - pose.origin.y, ray.origin.z - pose.origin.z });
	const Vec3 d = inverse(ray.direction);
	if (!finite_vector(o) || !finite_vector(d) || peak(d) == 0) {
		return PickStatus::InvalidTransform;
	}
	enter = 0;
	double leave = std::numeric_limits<double>::infinity();
	if (!clip(o.x, d.x, box.lower.x, box.upper.x, enter, leave) ||
			!clip(o.y, d.y, box.lower.y, box.upper.y, enter, leave) ||
			!clip(o.z, d.z, box.lower.z, box.upper.z, enter, leave)) {
		return PickStatus::Miss;
	}
	return finite_value(enter) ? PickStatus::Hit : PickStatus::InvalidTransform;
}

} // namespace

ViewportSelection pick_viewport(const PresentationFrame &frame, const ViewportBounds &bounds,
		std::uint64_t current_epoch, ViewportRay ray) {
	const auto failure = [&](PickStatus status) {
		return ViewportSelection{ status, frame.epoch, frame.tick, bounds.revision, {} };
	};
	if (!current_epoch || frame.epoch != current_epoch || bounds.epoch != current_epoch) {
		return failure(PickStatus::StaleEpoch);
	}
	if (!finite_vector(ray.origin) || !finite_vector(ray.direction) || peak(ray.direction) == 0) {
		return failure(PickStatus::InvalidRay);
	}
	const Vec3 scaled = divide(ray.direction, peak(ray.direction));
	ray.direction = divide(scaled, std::sqrt(dot(scaled, scaled)));

	ViewportSelection result{ PickStatus::Miss, frame.epoch, frame.tick, bounds.revision, {} };
	for (const auto &[id, box] : bounds.boxes) {
		if (!id || !finite_vector(box.lower) || !finite_vector(box.upper) ||
				box.lower.x > box.upper.x || box.lower.y > box.upper.y || box.lower.z > box.upper.z) {
			return failure(PickStatus::InvalidBounds);
		}
		const auto pose = frame.transforms.find(id);
		if (pose == frame.transforms.end()) {
			return failure(PickStatus::InvalidTransform);
		}
		double distance = 0;
		const PickStatus status = intersect(pose->second, box, ray, distance);
		if (status == PickStatus::Hit) {
			result.hits.push_back({ id, distance });
		} else if (status != PickStatus::Miss) {
			return failure(status);
		}
	}
	if (!result.hits.empty()) {
		std::sort(result.hits.begin(), result.hits.end(), [](const ViewportHit &a, const ViewportHit &b) {
			return a.distance == b.distance ? a.id < b.id : a.distance < b.distance;
		});
		result.status = PickStatus::Hit;
	}
	return result;
}

} // namespace egp::documents
