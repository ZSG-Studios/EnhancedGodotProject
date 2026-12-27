#pragma once

#include "core/egp_world/presentation.h"

#include <cmath>
#include <cstddef>
#include <initializer_list>
#include <iostream>
#include <limits>
#include <type_traits>
#include <utility>

namespace egp::native_world_test::presentation_cases {

using Frame = std::shared_ptr<const PresentationFrame>;
static_assert(std::is_same_v<decltype(extract_presentation(std::declval<const PresentationInput &>())), Frame>);

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world presentation: " << description << '\n';
	}
	return condition;
}

inline bool at(const Frame &frame, StableId id, Vec3 expected) {
	if (!frame) {
		return false;
	}
	const auto it = frame->transforms.find(id);
	if (it == frame->transforms.end()) {
		return false;
	}
	const Vec3 actual = it->second.origin;
	constexpr double tolerance = 1e-12;
	return std::abs(actual.x - expected.x) <= tolerance &&
			std::abs(actual.y - expected.y) <= tolerance &&
			std::abs(actual.z - expected.z) <= tolerance;
}

inline bool matches_membership_delta(const Frame &frame) {
	if (!frame || frame->delta.reset() || frame->delta.changes.size() != 4) {
		return false;
	}
	const auto &added = frame->delta.changes[0];
	const auto &moved = frame->delta.changes[1];
	const auto &removed = frame->delta.changes[2];
	const auto &retained = frame->delta.changes[3];
	return added.id == 1 && !added.before && added.after &&
			added.after->record == Record{ 1, 20, { 1, 0, 0 } } && added.after->world == Vec3{ 16, 0, 0 } &&
			moved.id == 2 && moved.before && moved.after &&
			moved.before->record == Record{ 2, 10, { 3, 0, 0 } } &&
			moved.after->record == Record{ 2, 20, { -7, 0, 0 } } &&
			moved.before->world == Vec3{ 8, 0, 0 } && moved.after->world == Vec3{ 8, 0, 0 } &&
			removed.id == 3 && removed.before && !removed.after &&
			removed.before->record == Record{ 3, 20, { 4, 0, 0 } } && removed.before->world == Vec3{ 19, 0, 0 } &&
			retained.id == 4 && retained.before && retained.after &&
			retained.before->record == Record{ 4, 20, { 2, 0, 0 } } && retained.before->world == Vec3{ 17, 0, 0 } &&
			retained.after->record == Record{ 4, 20, { 12, 0, 0 } } && retained.after->world == Vec3{ 27, 0, 0 };
}

inline bool check_membership_and_ownership() {
	Frame owned;
	{
		World world;
		const Snapshot initial{
			{ 2, 10, { 3, 0, 0 } }, { 3, 20, { 4, 0, 0 } }, { 4, 20, { 2, 0, 0 } },
			{ 10, 0, { 5, 0, 0 } }, { 20, 0, { 15, 0, 0 } },
		};
		if (!check(world.spawn_batch(initial), "create the previous World snapshot")) {
			return false;
		}
		const Snapshot before = world.snapshot();
		const auto epoch = world.epoch();
		if (!check(world.reparent(world.find(2), world.find(20), Preserve::World) &&
						world.destroy(world.find(3)) && world.alive(world.create(1, { 1, 0, 0 }, world.find(20))) &&
						world.reparent(world.find(4), world.find(10), Preserve::World) &&
						world.reparent(world.find(4), world.find(20), Preserve::Local) && world.epoch() == epoch,
						"commit membership and local transform changes without an epoch change")) {
			return false;
		}

		const Snapshot committed = world.snapshot();
		const Snapshot shuffled(committed.rbegin(), committed.rend());
		const auto hash = world.state_hash();
		const auto events = world.events();
		const std::vector<LocalBasis> old_bases;
		const std::vector<LocalBasis> new_bases{ { 20, {}, { 3, 1, 1 } } };
		const PresentationInput previous{ before, old_bases, epoch, 10 };
		const PresentationInput current{ shuffled, new_bases, epoch, 11 };
		const PresentationInput gap{ committed, new_bases, epoch, 13 };

		const Frame start = extract_presentation(current, &previous, 0);
		owned = extract_presentation(current, &previous, 0.5);
		const Frame end = extract_presentation(current, &previous, 1);
		const Frame skipped = extract_presentation(gap, &previous, 0.25);
		if (!check(at(start, 1, { 16, 0, 0 }) && at(start, 2, { 8, 0, 0 }) && at(start, 4, { 17, 0, 0 }) &&
						at(owned, 1, { 17, 0, 0 }) && at(owned, 2, { 1, 0, 0 }) && at(owned, 4, { 29, 0, 0 }) &&
						at(end, 1, { 18, 0, 0 }) && at(end, 2, { -6, 0, 0 }) && at(end, 4, { 51, 0, 0 }),
						"new and reparented locals snap, retained locals blend and all children inherit the sampled parent scale") ||
				!check(start->alpha == 0 && owned->alpha == 0.5 && end->alpha == 1 &&
						start->transforms.size() == 5 && owned->transforms.size() == 5 && end->transforms.size() == 5 &&
						!start->transforms.contains(3) && !owned->transforms.contains(3) && !end->transforms.contains(3),
						"current membership applies at both endpoints and the midpoint") ||
				!check(at(skipped, 4, { 51, 0, 0 }) && skipped->alpha == 1 && skipped->tick == 13,
						"a same-epoch tick gap snaps to the current pose") ||
				!check(matches_membership_delta(start) && matches_membership_delta(owned) &&
						matches_membership_delta(end) && matches_membership_delta(skipped),
						"delta uses committed records and is independent of sampled affine poses") ||
				!check(world.snapshot() == committed && world.epoch() == epoch && world.state_hash() == hash &&
						world.events() == events && before == initial &&
						Snapshot(shuffled.rbegin(), shuffled.rend()) == committed &&
						old_bases.empty() && new_bases.size() == 1 && new_bases.front().id == 20 &&
						new_bases.front().rotation.w == 1 && new_bases.front().scale == Vec3{ 3, 1, 1 },
						"extraction leaves World, snapshot records and basis inputs unchanged")) {
			return false;
		}
	}
	return check(at(owned, 4, { 29, 0, 0 }) && owned->tick == 11 && owned->epoch != 0 &&
					owned->delta.before_epoch == owned->epoch && owned->delta.after_epoch == owned->epoch &&
					matches_membership_delta(owned), "immutable frame owns its affine poses and delta after every input is destroyed");
}

inline bool check_rotation_and_invalid_boundaries() {
	World world;
	if (!check(world.spawn_batch({ { 1, 10, { 1, 0, 0 } }, { 10, 0, {} } }), "create the rotation fixture")) {
		return false;
	}
	const Snapshot records = world.snapshot();
	const auto epoch = world.epoch();
	const std::vector<LocalBasis> identity;
	const std::vector<LocalBasis> half_turn{ { 10, { 0, 0, 1, 0 } } };
	const std::vector<LocalBasis> opposite_sign{ { 10, { 0, 0, -1, 0 } } };
	const PresentationInput previous{ records, identity, epoch, 9 };
	const PresentationInput current{ records, half_turn, epoch, 10 };
	const PresentationInput opposite{ records, opposite_sign, epoch, 10 };
	const Frame start = extract_presentation(current, &previous, 0);
	const Frame middle = extract_presentation(current, &previous, 0.5);
	const Frame end = extract_presentation(current, &previous, 1);
	const Frame opposite_middle = extract_presentation(opposite, &previous, 0.5);
	const auto nan = std::numeric_limits<double>::quiet_NaN();
	const auto infinity = std::numeric_limits<double>::infinity();
	const PresentationInput zero_epoch{ records, identity, 0, 10 };
	return check(at(start, 1, { 1, 0, 0 }) && at(middle, 1, { 0, 1, 0 }) && at(end, 1, { -1, 0, 0 }) &&
					at(opposite_middle, 1, { 0, 1, 0 }) && !middle->delta.reset() && middle->delta.changes.empty(),
					"basis-only rotation moves the child at sample boundaries without a record delta or quaternion sign ambiguity") &&
			check(!extract_presentation(current, &current) && !extract_presentation(previous, &current) &&
					!extract_presentation(zero_epoch) && !extract_presentation(current, &zero_epoch) &&
					!extract_presentation(current, &previous, -0.25) && !extract_presentation(current, &previous, 1.25) &&
					!extract_presentation(current, &previous, nan) && !extract_presentation(current, &previous, infinity),
					"invalid epochs, same-epoch tick order and fractions return no frame");
}

inline bool check_endpoint_retries() {
	const Snapshot before{ { 1, 0, { 2, 0, 0 } }, { 2, 1, { 1, 0, 0 } } };
	const Snapshot after{ { 1, 0, { 6, 0, 0 } }, { 2, 1, { 1, 0, 0 } } };
	const std::vector<LocalBasis> identity;
	const PresentationInput previous{ before, identity, 7, 10 };
	const PresentationInput adjacent{ after, identity, 7, 11 };
	const PresentationInput restored{ after, identity, 8, 0 };

	// Sampling moves both poses. The delta must still describe the committed
	// parent and the inherited motion of the unchanged child.
	const auto matches = [&](const Frame &frame, const PresentationInput &current) {
		const bool reset = current.epoch != previous.epoch;
		const double parent = reset ? 6.0 : 3.0;
		if (!frame || frame->epoch != current.epoch || frame->tick != current.tick ||
				frame->alpha != (reset ? 1.0 : 0.25) || frame->transforms.size() != 2 ||
				!at(frame, 1, { parent, 0, 0 }) || !at(frame, 2, { parent + 1, 0, 0 }) ||
				frame->delta.before_epoch != previous.epoch || frame->delta.after_epoch != current.epoch ||
				frame->delta.reset() != reset || frame->delta.changes.size() != 2) {
			return false;
		}
		for (std::size_t i = 0; i < 2; ++i) {
			const auto &row = frame->delta.changes[i];
			if (row.id != before[i].id || !row.before || !row.after ||
					row.before->record != before[i] || row.after->record != after[i] ||
					row.before->world != Vec3{ i ? 3.0 : 2.0, 0, 0 } ||
					row.after->world != Vec3{ i ? 7.0 : 6.0, 0, 0 }) {
				return false;
			}
		}
		return true;
	};

	const Frame retained = extract_presentation(adjacent, &previous, 0.25);
	if (!check(matches(retained, adjacent), "retain the valid interpolated frame before endpoint refusals")) {
		return false;
	}
	const auto reject = [&](const Snapshot &records, const std::vector<LocalBasis> &bases) {
		for (const auto *current : { &adjacent, &restored }) {
			const PresentationInput bad_current{ records, bases, current->epoch, current->tick };
			const PresentationInput bad_previous{ records, bases, previous.epoch, previous.tick };
			const auto retry = [&] {
				if (!matches(retained, adjacent)) {
					return false;
				}
				const Frame fresh = extract_presentation(*current, &previous, 0.25);
				return matches(fresh, *current) && matches(retained, adjacent);
			};
			if (extract_presentation(bad_current, &previous, 0.25) || !retry() ||
					extract_presentation(*current, &bad_previous, 0.25) || !retry()) {
				return false;
			}
		}
		return true;
	};
	// A reset skips interpolation but must still validate the previous basis,
	// which is invisible to the record-only delta.
	const std::vector<LocalBasis> invalid_rotation{ { 2, { 0, 0, 0, 0 } } };
	return check(reject({ { 1, 0, {} }, { 0, 1, {} } }, identity), "reject zero ID on either endpoint and retry") &&
			check(reject({ { 1, 0, {} }, { 1, 0, {} } }, identity), "reject duplicate ID on either endpoint and retry") &&
			check(reject({ { 1, 0, {} }, { 2, 3, {} } }, identity), "reject missing parent on either endpoint and retry") &&
			check(reject({ { 1, 0, {} }, { 2, 2, {} } }, identity), "reject self-cycle on either endpoint and retry") &&
			check(reject({ { 1, 2, {} }, { 2, 1, {} } }, identity), "reject two-node cycle on either endpoint and retry") &&
			check(reject(before, invalid_rotation), "reject zero quaternion even on the previous side of a reset");
}

inline bool check_epoch_reset() {
	World world;
	if (!check(world.alive(world.create(1, { 4, 0, 0 })), "seed the restore fixture")) {
		return false;
	}
	const Snapshot before = world.snapshot();
	const auto old_epoch = world.epoch();
	const std::vector<LocalBasis> old_bases{ { 1, {}, { 3, 1, 1 } } };
	const std::vector<LocalBasis> identity;
	const PresentationInput previous{ before, old_bases, old_epoch, 50 };
	const Frame first = extract_presentation(previous, nullptr, 0.25);
	if (!check(at(first, 1, { 4, 0, 0 }) && first->alpha == 1 && first->delta.reset() &&
					first->delta.before_epoch == 0 && first->delta.after_epoch == old_epoch &&
					first->delta.changes.size() == 1 && first->delta.changes[0].id == 1 &&
					!first->delta.changes[0].before && first->delta.changes[0].after,
					"first extraction snaps and publishes additions from epoch zero") ||
			!check(world.restore(before), "restore the same World records")) {
		return false;
	}
	const Snapshot restored = world.snapshot();
	const auto restored_epoch = world.epoch();
	const PresentationInput current{ restored, identity, restored_epoch, 0 };
	const Frame reset = extract_presentation(current, &previous, 0.25);
	if (!check(at(reset, 1, { 4, 0, 0 }) && reset->epoch == restored_epoch && reset->tick == 0 &&
					reset->alpha == 1 && reset->transforms.at(1).x == Vec3{ 1, 0, 0 } &&
					reset->delta.reset() && reset->delta.before_epoch == old_epoch &&
					reset->delta.after_epoch == restored_epoch && reset->delta.changes.size() == 1,
					"restore accepts a restarted tick and snaps without blending the old basis")) {
		return false;
	}
	const RecordChange &row = reset->delta.changes.front();
	if (!check(row.id == 1 && row.before && row.after && row.before->record == before.front() &&
					row.after->record == before.front() && row.before->world == row.after->world,
					"identical records still appear on both sides of a reset") ||
			!check(world.restore({}), "restore an empty World")) {
		return false;
	}
	const Snapshot empty = world.snapshot();
	const PresentationInput empty_input{ empty, identity, world.epoch(), 0 };
	const Frame cleared = extract_presentation(empty_input, &current, 0);
	if (!check(cleared && cleared->alpha == 1 && cleared->delta.reset() && cleared->transforms.empty() &&
					cleared->delta.changes.size() == 1 && cleared->delta.changes[0].id == 1 &&
					cleared->delta.changes[0].before && !cleared->delta.changes[0].after,
					"empty restore clears every transform and publishes the removal") ||
			!check(world.restore({}), "restore empty over empty")) {
		return false;
	}
	const Snapshot still_empty = world.snapshot();
	const PresentationInput still_empty_input{ still_empty, identity, world.epoch(), 0 };
	const Frame empty_reset = extract_presentation(still_empty_input, &empty_input, 0);
	return check(empty_reset && empty_reset->alpha == 1 && empty_reset->delta.reset() &&
					empty_reset->transforms.empty() && empty_reset->delta.changes.empty(),
			"empty-to-empty restore still publishes the epoch reset");
}

} // namespace egp::native_world_test::presentation_cases

inline bool run_presentation_cases() {
	using namespace egp::native_world_test::presentation_cases;
	return check_membership_and_ownership() && check_rotation_and_invalid_boundaries() && check_epoch_reset() && check_endpoint_retries();
}
