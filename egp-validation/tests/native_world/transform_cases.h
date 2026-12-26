#pragma once

#include "core/egp_world/transform.h"

#include <cmath>
#include <iostream>
#include <vector>

namespace egp::native_world_test::transform_cases {

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world transform: " << description << '\n';
	}
	return condition;
}

inline bool near(Vec3 actual, Vec3 expected) {
	constexpr double tolerance = 1e-12;
	return std::abs(actual.x - expected.x) <= tolerance &&
			std::abs(actual.y - expected.y) <= tolerance &&
			std::abs(actual.z - expected.z) <= tolerance;
}

inline bool same_view(const TransformView &actual, const TransformView &expected) {
	if (actual.size() != expected.size()) {
		return false;
	}
	for (const auto &[id, pose] : expected) {
		const auto entry = actual.find(id);
		if (entry == actual.end() || !near(entry->second.origin, pose.origin) ||
				!near(entry->second.x, pose.x) || !near(entry->second.y, pose.y) || !near(entry->second.z, pose.z)) {
			return false;
		}
	}
	return true;
}

} // namespace egp::native_world_test::transform_cases

inline bool run_transform_cases() {
	using namespace egp;
	using namespace egp::native_world_test::transform_cases;

	World world;
	if (!check(world.spawn_batch({ { 1, 0, { 2, -1, 4 } }, { 2, 1, { 1, 2, -1 } }, { 3, 2, { 1, 1, 2 } } }),
				"seed the three-level World hierarchy")) {
		return false;
	}
	const Snapshot records = world.snapshot();
	TransformView identity;
	const TransformView translation_only{
		{ 1, WorldTransform{ .origin = { 2, -1, 4 } } },
		{ 2, WorldTransform{ .origin = { 3, 1, 3 } } },
		{ 3, WorldTransform{ .origin = { 4, 2, 5 } } },
	};
	if (!check(compose_transforms(records, {}, identity) && same_view(identity, translation_only),
				"omitted bases use identity axes and compose local translations")) {
		return false;
	}

	// The unnormalized quaternions specify +90 and +45 degrees about Z.
	constexpr double tangent_22_5 = 0.4142135623730950488;
	constexpr double diagonal = 0.7071067811865475244;
	const std::vector<LocalBasis> bases{
		{ 1, { 0, 0, 1, 1 }, { 2, 3, 4 } },
		{ 2, { 0, 0, tangent_22_5, 1 }, { 1, 2, 1 } },
	};

	// Root maps (x,y,z) to (-3y,2x,4z) before translation. The child
	// maps local X and Y along the two 45-degree diagonals before that root map.
	const WorldTransform expected_child{
		{ -3 * diagonal, 2 * diagonal, 0 },
		{ -6 * diagonal, -4 * diagonal, 0 },
		{ 0, 0, 4 },
		{ -4, 1, 0 },
	};
	const TransformView expected{
		{ 1, WorldTransform{ { 0, 2, 0 }, { -3, 0, 0 }, { 0, 0, 4 }, { 2, -1, 4 } } },
		{ 2, expected_child },
		{ 3, WorldTransform{ expected_child.x, expected_child.y, expected_child.z,
						{ -4 - 9 * diagonal, 1 - 2 * diagonal, 8 } } },
	};
	TransformView composed;
	if (!check(compose_transforms(records, bases, composed) && same_view(composed, expected),
				"compose rotated and scaled axes, shear, and translated descendants")) {
		return false;
	}
	const WorldTransform &child = composed.at(2);
	if (!check(near(child.transform_vector({ 1, -1, 0.5 }), { 3 * diagonal, 6 * diagonal, 2 }) &&
						near(child.transform_point({ 1, -1, 0.5 }), { -4 + 3 * diagonal, 1 + 6 * diagonal, 2 }),
				"child point mapping includes its origin and vector mapping uses only its axes")) {
		return false;
	}

	const Snapshot reversed_records(records.rbegin(), records.rend());
	const std::vector<LocalBasis> reversed_bases(bases.rbegin(), bases.rend());
	TransformView reordered;
	if (!check(compose_transforms(reversed_records, reversed_bases, reordered) && same_view(reordered, expected),
				"reversed records and basis inputs yield the same by-ID result")) {
		return false;
	}

	const Snapshot cycle{ { 1, 0, {} }, { 2, 3, {} }, { 3, 2, {} } };
	return check(!compose_transforms(cycle, {}, composed) && same_view(composed, expected),
					"reject a disconnected cycle without changing the prior transform view") &&
			check(!compose_transforms(records, { { 1, {}, { 2, 0, 4 } } }, composed) && same_view(composed, expected),
					"reject a zero scale without changing the prior transform view");
}
