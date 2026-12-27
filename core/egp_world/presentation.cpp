#include "presentation.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <utility>

namespace egp {
namespace {

bool valid_fraction(double alpha) {
	// Reject nonfinite values even in builds with finite-math assumptions.
	std::uint64_t bits;
	static_assert(sizeof(bits) == sizeof(alpha));
	std::memcpy(&bits, &alpha, sizeof(bits));
	constexpr std::uint64_t exponent = UINT64_C(0x7ff0000000000000);
	return (bits & exponent) != exponent && alpha >= 0 && alpha <= 1;
}

Vec3 blend(Vec3 a, Vec3 b, double t) {
	return { std::lerp(a.x, b.x, t), std::lerp(a.y, b.y, t), std::lerp(a.z, b.z, t) };
}

// Both endpoint bases have passed compose_transforms. Scale before taking
// the norm to avoid squaring very large or very small components directly.
Quaternion unit(Quaternion q) {
	const double peak = std::max({ std::abs(q.x), std::abs(q.y), std::abs(q.z), std::abs(q.w) });
	q = { q.x / peak, q.y / peak, q.z / peak, q.w / peak };
	// Canonicalize signs so q and -q choose the same path at a half turn.
	const double leading = q.w != 0 ? q.w : (q.x != 0 ? q.x : (q.y != 0 ? q.y : q.z));
	const double length = std::copysign(std::sqrt(q.x * q.x + q.y * q.y + q.z * q.z + q.w * q.w), leading);
	return { q.x / length, q.y / length, q.z / length, q.w / length };
}

Quaternion blend(Quaternion a, Quaternion b, double t) {
	a = unit(a);
	b = unit(b);
	if (a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w < 0) {
		b = { -b.x, -b.y, -b.z, -b.w };
	}
	// compose_transforms normalizes the blended quaternion.
	return { std::lerp(a.x, b.x, t), std::lerp(a.y, b.y, t),
		std::lerp(a.z, b.z, t), std::lerp(a.w, b.w, t) };
}

bool compose_endpoint(const PresentationInput &input, TransformView &out) {
	// A basis can mask overflow in the translation-only World hierarchy.
	// Check every logical pose, including unchanged rows omitted by the delta.
	if (!compose_transforms(input.records, {}, out)) {
		return false;
	}
	return input.bases.empty() || compose_transforms(input.records, input.bases, out);
}

bool sample(const PresentationInput &previous, const PresentationInput &current, double alpha, TransformView &out) {
	std::map<StableId, const Record *> old_records;
	for (const Record &record : previous.records) {
		old_records.emplace(record.id, &record);
	}
	std::map<StableId, LocalBasis> old_bases;
	std::map<StableId, LocalBasis> new_bases;
	for (const LocalBasis &basis : previous.bases) {
		old_bases.emplace(basis.id, basis);
	}
	for (const LocalBasis &basis : current.bases) {
		new_bases.emplace(basis.id, basis);
	}

	Snapshot records = current.records;
	std::vector<LocalBasis> bases;
	for (Record &row : records) {
		const auto old = old_records.find(row.id);
		const auto from = old_bases.find(row.id);
		const auto to = new_bases.find(row.id);
		if (old == old_records.end() || old->second->parent != row.parent) {
			// Local coordinates are incomparable across a parent change.
			if (to != new_bases.end()) {
				bases.push_back(to->second);
			}
			continue;
		}
		row.local = blend(old->second->local, row.local, alpha);
		if (from != old_bases.end() || to != new_bases.end()) {
			const LocalBasis a = from == old_bases.end() ? LocalBasis{ row.id } : from->second;
			const LocalBasis b = to == new_bases.end() ? LocalBasis{ row.id } : to->second;
			const bool same_rotation = a.rotation.x == b.rotation.x && a.rotation.y == b.rotation.y &&
					a.rotation.z == b.rotation.z && a.rotation.w == b.rotation.w;
			const Quaternion rotation = alpha == 0 || same_rotation ? a.rotation : blend(a.rotation, b.rotation, alpha);
			bases.push_back({ row.id, rotation, blend(a.scale, b.scale, alpha) });
		}
	}
	return compose_transforms(records, bases, out);
}

} // namespace

std::shared_ptr<const PresentationFrame> extract_presentation(const PresentationInput &current,
		const PresentationInput *previous, double alpha) {
	if (!current.epoch || !valid_fraction(alpha) || (previous && !previous->epoch)) {
		return nullptr;
	}
	const bool continuous = previous && previous->epoch == current.epoch;
	if (continuous && current.tick <= previous->tick) {
		return nullptr;
	}
	if (!continuous || current.tick - previous->tick != 1) {
		alpha = 1;
	}

	TransformView transforms;
	if (previous && !compose_endpoint(*previous, transforms)) {
		return nullptr;
	}
	if (!compose_endpoint(current, transforms)) {
		return nullptr;
	}
	if (alpha < 1 && !sample(*previous, current, alpha, transforms)) {
		return nullptr;
	}

	const Snapshot empty;
	auto delta = try_diff_snapshots(previous ? previous->records : empty, previous ? previous->epoch : 0,
			current.records, current.epoch);
	if (!delta) {
		return nullptr;
	}
	return std::make_shared<const PresentationFrame>(PresentationFrame{
			current.epoch, current.tick, alpha, std::move(*delta), std::move(transforms) });
}

} // namespace egp
