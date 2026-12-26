#pragma once

#include "core/egp_world/viewport_selection.h"

#include <cmath>
#include <iostream>
#include <limits>

namespace egp::native_world_test::viewport_cases {

using namespace documents;

inline constexpr LocalBounds cube{ { -1, -1, -1 }, { 1, 1, 1 } };
inline constexpr ViewportRay forward{ {}, { 0, 0, -4 } };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world viewport: " << description << '\n';
	}
	return condition;
}

inline bool within_tolerance(double actual, double expected) {
	return std::abs(actual - expected) <= 1e-12;
}

inline bool single_hit(const ViewportSelection &pick, StableId id, double distance) {
	return pick.status == PickStatus::Hit && pick.hits.size() == 1 &&
			pick.hits.front().id == id && within_tolerance(pick.hits.front().distance, distance);
}

inline bool empty_result(const ViewportSelection &pick, PickStatus status) {
	return pick.status == status && pick.hits.empty();
}

inline bool check_depth_and_rejections() {
	World world;
	if (!check(world.spawn_batch({ { 7, 0, { 0, 0, -5 } }, { 3, 0, { 0, 0, -5 } },
					{ 1, 0, { 0, 0, -9 } }, { 8, 0, { 0, 0, 5 } },
					{ 9, 0, {} }, { 10, 0, { 4, 0, -4 } } }), "create depth, tie and ray boundary candidates")) {
		return false;
	}
	const Snapshot records = world.snapshot();
	const std::vector<LocalBasis> identity;
	const auto epoch = world.epoch();
	const auto frame = extract_presentation({ records, identity, epoch, 8 });
	if (!check(frame != nullptr, "extract the depth fixture frame")) {
		return false;
	}
	const ViewportBounds depth{ epoch, 17, { { 7, cube }, { 1, cube }, { 3, cube }, { 8, cube } } };
	const auto result = pick_viewport(*frame, depth, epoch, forward);
	if (!check(result.status == PickStatus::Hit && result.epoch == epoch && result.tick == 8 &&
					result.revision == 17 && result.hits.size() == 3 &&
					result.hits[0].id == 3 && within_tolerance(result.hits[0].distance, 4) &&
					result.hits[1].id == 7 && within_tolerance(result.hits[1].distance, 4) &&
					result.hits[2].id == 1 && within_tolerance(result.hits[2].distance, 8),
					"sort by metre distance then stable ID, exclude the box behind the ray, and preserve metadata")) {
		return false;
	}

	const ViewportBounds edge{ epoch, 17, { { 3, cube } } };
	const ViewportBounds inside{ epoch, 17, { { 9, cube } } };
	const ViewportBounds diagonal{ epoch, 17, { { 10, cube } } };
	const ViewportBounds empty{ epoch, 17, {} };
	const ViewportBounds missing_pose{ epoch, 17, { { 3, cube }, { 99, cube } } };
	const ViewportBounds invalid_bounds{ epoch, 17, { { 3, cube }, { 7, { { 1, 0, 0 }, { -1, 1, 1 } } } } };
	const double nan = std::numeric_limits<double>::quiet_NaN();
	const double inf = std::numeric_limits<double>::infinity();
	const ViewportBounds behind{ epoch, 17, { { 8, cube } } };
	return check(single_hit(pick_viewport(*frame, edge, epoch, { { 1, 0, 0 }, forward.direction }), 3, 4) &&
					empty_result(pick_viewport(*frame, edge, epoch, { { 1.25, 0, 0 }, forward.direction }), PickStatus::Miss) &&
					empty_result(pick_viewport(*frame, behind, epoch, forward), PickStatus::Miss) &&
					empty_result(pick_viewport(*frame, empty, epoch, forward), PickStatus::Miss),
					"closed parallel slab includes the face and rejects outside, rear and empty candidates") &&
			check(single_hit(pick_viewport(*frame, inside, epoch, forward), 9, 0) &&
					single_hit(pick_viewport(*frame, diagonal, epoch, { {}, { 3, 0, -3 } }), 10, 3 * std::sqrt(2.0)),
					"inside starts at zero and a diagonal hit reports Euclidean metres") &&
			check(empty_result(pick_viewport(*frame, depth, epoch, { {}, {} }), PickStatus::InvalidRay) &&
					empty_result(pick_viewport(*frame, depth, epoch, { { nan, 0, 0 }, forward.direction }), PickStatus::InvalidRay) &&
					empty_result(pick_viewport(*frame, depth, epoch, { {}, { 0, 0, -inf } }), PickStatus::InvalidRay),
					"zero and nonfinite rays return InvalidRay without hits") &&
			check(empty_result(pick_viewport(*frame, missing_pose, epoch, forward), PickStatus::InvalidTransform) &&
					empty_result(pick_viewport(*frame, invalid_bounds, epoch, forward), PickStatus::InvalidBounds),
					"later invalid candidates discard the earlier hit");
}

inline bool check_hierarchy_and_epoch() {
	World world;
	if (!check(world.spawn_batch({ { 2, 10, { 1, 0, 0 } }, { 10, 0, { 1, 2, -5 } } }),
					"create a child under a nonuniformly scaled root")) {
		return false;
	}
	const Snapshot records = world.snapshot();
	const double root_two = std::sqrt(2.0);
	const double half_root_two = root_two / 2;
	const std::vector<LocalBasis> bases{ { 2, { 0, 0, root_two - 1, 1 } }, { 10, {}, { 2, 1, 0.5 } } };
	const auto old_epoch = world.epoch();
	const PresentationInput old_input{ records, bases, old_epoch, 8 };
	const auto old_frame = extract_presentation(old_input);
	if (!check(old_frame && old_frame->transforms.contains(2), "extract a real composed child pose")) {
		return false;
	}
	const WorldTransform &child = old_frame->transforms.at(2);
	if (!check(child.origin == Vec3{ 3, 2, -5 } && child.z == Vec3{ 0, 0, 0.5 } &&
					within_tolerance(child.x.x, root_two) && within_tolerance(child.x.y, half_root_two) &&
					within_tolerance(child.y.x, -root_two) && within_tolerance(child.y.y, half_root_two),
					"child geometry follows the independently derived scaled quarter-diagonal basis")) {
		return false;
	}

	const ViewportBounds old_bounds{ old_epoch, 23, { { 2, cube } } };
	const ViewportRay hit{ { 3, 2.5, 0 }, forward.direction };
	const ViewportRay envelope_only{ { 5.5, 2.75, 0 }, forward.direction };
	if (!check(single_hit(pick_viewport(*old_frame, old_bounds, old_epoch, hit), 2, 4.5) &&
					empty_result(pick_viewport(*old_frame, old_bounds, old_epoch, envelope_only), PickStatus::Miss),
					"sheared bounds hit at the front face and reject a ray inside only the world envelope") ||
			!check(world.restore(records) && world.epoch() != old_epoch, "restore identical records into a fresh epoch")) {
		return false;
	}
	const Snapshot restored = world.snapshot();
	const auto new_epoch = world.epoch();
	const auto new_frame = extract_presentation({ restored, bases, new_epoch, 0 }, &old_input);
	if (!check(new_frame && new_frame->delta.reset(), "extract a reset frame at tick zero")) {
		return false;
	}
	const ViewportBounds new_bounds{ new_epoch, 24, { { 2, cube } } };
	const auto stale_frame = pick_viewport(*old_frame, old_bounds, new_epoch, hit);
	const auto stale_bounds = pick_viewport(*new_frame, old_bounds, new_epoch, hit);
	const auto fresh = pick_viewport(*new_frame, new_bounds, new_epoch, hit);
	return check(empty_result(stale_frame, PickStatus::StaleEpoch) &&
					stale_frame.epoch == old_epoch && stale_frame.tick == 8 && stale_frame.revision == 23 &&
					empty_result(stale_bounds, PickStatus::StaleEpoch) &&
					stale_bounds.epoch == new_epoch && stale_bounds.tick == 0 && stale_bounds.revision == 23 &&
					empty_result(pick_viewport(*new_frame, new_bounds, 0, hit), PickStatus::StaleEpoch),
					"reject a stale frame, stale bounds and zero current epoch while retaining metadata") &&
			check(single_hit(fresh, 2, 4.5) && fresh.epoch == new_epoch && fresh.tick == 0 && fresh.revision == 24,
					"fresh frame and bounds regain the same geometric hit after reset");
}

} // namespace egp::native_world_test::viewport_cases

inline bool run_viewport_cases() {
	return egp::native_world_test::viewport_cases::check_depth_and_rejections() &&
			egp::native_world_test::viewport_cases::check_hierarchy_and_epoch();
}
