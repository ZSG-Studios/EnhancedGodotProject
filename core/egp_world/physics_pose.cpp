#include "physics_pose.h"

#include <algorithm>
#include <bit>
#include <limits>
#include <map>

namespace egp {
namespace {

// Match World's binary64 representation even with fast floating point.
// Accept both signs of zero and both quaternion signs of identity.
std::uint64_t magnitude_bits(double value) {
	static_assert(std::numeric_limits<double>::is_iec559);
	return std::bit_cast<std::uint64_t>(value) & UINT64_C(0x7fffffffffffffff);
}

bool translation_only(const PhysicsPose &pose) {
	const auto &q = pose.rotation;
	const auto &s = pose.scale;
	constexpr auto one = std::bit_cast<std::uint64_t>(1.0);
	return magnitude_bits(q.x) == 0 && magnitude_bits(q.y) == 0 && magnitude_bits(q.z) == 0 &&
			magnitude_bits(q.w) == one && std::bit_cast<std::uint64_t>(s.x) == one &&
			std::bit_cast<std::uint64_t>(s.y) == one && std::bit_cast<std::uint64_t>(s.z) == one;
}

} // namespace

bool replace_physics_frame(World &world, std::uint64_t expected_tick,
		const std::vector<PhysicsPoseOwner> &owners, const PhysicsPoseFrame &frame) {
	if (!expected_tick || frame.tick != expected_tick || frame.epoch != world.epoch() ||
			owners.size() != frame.poses.size() || owners.size() > world.size()) {
		return false;
	}

	std::map<StableId, Handle> pending;
	for (const auto &binding : owners) {
		if (!pending.emplace(binding.id, binding.owner).second) {
			return false;
		}
	}
	std::vector<RootTranslation> rows;
	rows.reserve(frame.poses.size());
	for (const auto &pose : frame.poses) {
		auto entry = pending.find(pose.id);
		if (entry == pending.end() || !translation_only(pose)) {
			return false;
		}
		rows.push_back({ pose.id, entry->second, pose.position });
		pending.erase(entry);
	}
	// Each pose consumed a distinct owner. Canonicalize before World preflight.
	std::sort(rows.begin(), rows.end(), [](const RootTranslation &a, const RootTranslation &b) {
		return a.id < b.id;
	});
	return world.apply_root_translations(rows);
}

} // namespace egp
