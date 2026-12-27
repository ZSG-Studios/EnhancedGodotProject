#pragma once

#include "core/egp_world/change_set.h"

#include <initializer_list>
#include <iostream>
#include <stdexcept>
#include <string_view>

namespace egp::native_world_test::delta_cases {

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world delta: " << description << '\n';
	}
	return condition;
}

inline bool same_pose(const std::optional<PresentationPose> &actual,
		const std::optional<PresentationPose> &expected) {
	if (actual.has_value() != expected.has_value()) {
		return false;
	}
	return !actual || (actual->record == expected->record && actual->world == expected->world);
}

inline bool matches(const ChangeSet &delta, std::initializer_list<RecordChange> expected) {
	if (delta.changes.size() != expected.size()) {
		return false;
	}
	std::size_t index = 0;
	for (const RecordChange &row : expected) {
		const RecordChange &actual = delta.changes[index++];
		if (actual.id != row.id || !same_pose(actual.before, row.before) || !same_pose(actual.after, row.after)) {
			return false;
		}
	}
	return true;
}

inline bool check_same_epoch() {
	World world;
	const Snapshot empty = world.snapshot();
	const auto epoch = world.epoch();
	const Snapshot seed{ { 40, 0, { 10, 0, 0 } }, { 50, 0, { 20, 0, 0 } }, { 10, 20, { 3, 0, 0 } },
		{ 20, 40, { 2, 0, 0 } }, { 30, 40, { 4, 0, 0 } } };
	if (!check(world.spawn_batch(seed), "create the initial forest")) {
		return false;
	}
	const Snapshot before = world.snapshot();

	const PresentationPose descendant_before{ { 10, 20, { 3, 0, 0 } }, { 15, 0, 0 } };
	const PresentationPose moved_before{ { 20, 40, { 2, 0, 0 } }, { 12, 0, 0 } };
	const PresentationPose removed{ { 30, 40, { 4, 0, 0 } }, { 14, 0, 0 } };
	const PresentationPose first_root{ { 40, 0, { 10, 0, 0 } }, { 10, 0, 0 } };
	const PresentationPose second_root{ { 50, 0, { 20, 0, 0 } }, { 20, 0, 0 } };
	const ChangeSet additions = diff_snapshots(empty, epoch, before, world.epoch());
	const ChangeSet removals = diff_snapshots(before, world.epoch(), empty, epoch);
	const ChangeSet unchanged = diff_snapshots(before, world.epoch(), seed, world.epoch());
	if (!check(!additions.reset() && additions.before_epoch == epoch && additions.after_epoch == epoch &&
					matches(additions, { { 10, {}, descendant_before }, { 20, {}, moved_before },
							{ 30, {}, removed }, { 40, {}, first_root }, { 50, {}, second_root } }),
					"empty comparison yields additions ordered by stable ID, even when the child precedes its parent") ||
			!check(!removals.reset() && matches(removals, { { 10, descendant_before, {} }, { 20, moved_before, {} },
					{ 30, removed, {} }, { 40, first_root, {} }, { 50, second_root, {} } }),
					"reverse comparison yields ordered removals") ||
			!check(!unchanged.reset() && unchanged.changes.empty(), "permuting the same records yields no changes")) {
		return false;
	}

	const Handle old_handle = world.find(30);
	if (!check(world.reparent(world.find(20), world.find(50), Preserve::Local) && world.destroy(old_handle),
					"move a branch and remove a leaf")) {
		return false;
	}
	const Handle new_handle = world.create(5, { 6, 0, 0 }, world.find(40));
	if (!check(world.alive(new_handle) && new_handle.slot == old_handle.slot && !world.alive(old_handle) &&
					world.epoch() == epoch, "reuse the slot with a new stable ID within the same epoch")) {
		return false;
	}
	const Snapshot after = world.snapshot();
	const auto after_epoch = world.epoch();
	const PresentationPose added{ { 5, 40, { 6, 0, 0 } }, { 16, 0, 0 } };
	const PresentationPose descendant_after{ { 10, 20, { 3, 0, 0 } }, { 25, 0, 0 } };
	const PresentationPose moved_after{ { 20, 50, { 2, 0, 0 } }, { 22, 0, 0 } };
	const std::initializer_list<RecordChange> expected{
		{ 5, {}, added }, { 10, descendant_before, descendant_after },
		{ 20, moved_before, moved_after }, { 30, removed, {} },
	};
	const ChangeSet mixed = diff_snapshots(before, epoch, after, after_epoch);
	if (!check(!mixed.reset() && matches(mixed, expected),
					"mixed rows separate reused IDs and include inherited motion for an unchanged descendant")) {
		return false;
	}

	bool inputs_unchanged = false;
	const ChangeSet owned = [&] {
		const Snapshot reversed_before(before.rbegin(), before.rend());
		const Snapshot reversed_after(after.rbegin(), after.rend());
		const ChangeSet result = diff_snapshots(reversed_before, epoch, reversed_after, after_epoch);
		inputs_unchanged = Snapshot(reversed_before.rbegin(), reversed_before.rend()) == before &&
				Snapshot(reversed_after.rbegin(), reversed_after.rend()) == after;
		return result;
	}();
	if (!check(inputs_unchanged && !owned.reset() && matches(owned, expected),
					"permuted inputs remain intact and their result owns its values after both inputs expire") ||
			!check(world.reparent(world.find(20), world.find(40), Preserve::World),
					"move the branch back while preserving its world pose")) {
		return false;
	}

	const Snapshot final_snapshot = world.snapshot();
	const ChangeSet preserved = diff_snapshots(after, after_epoch, final_snapshot, world.epoch());
	const PresentationPose preserved_pose{ { 20, 40, { 12, 0, 0 } }, { 22, 0, 0 } };
	return check(!preserved.reset() && matches(preserved, { { 20, moved_after, preserved_pose } }),
			"preserved world pose still publishes the new parent and local pose, with no descendant change");
}

inline bool check_restore() {
	World world;
	if (!check(world.spawn_batch({ { 2, 10, { 0, 3, 0 } }, { 10, 0, { 2, 0, 0 } } }),
					"create the restore fixture")) {
		return false;
	}
	const auto old_epoch = world.epoch();
	const Snapshot before = world.snapshot();
	const Handle old_child = world.find(2);
	if (!check(world.alive(old_child) && world.restore(before) && !world.alive(old_child) &&
					world.alive(world.find(2)), "restore identical records with a fresh runtime handle")) {
		return false;
	}
	const auto restored_epoch = world.epoch();
	const Snapshot restored = world.snapshot();
	const PresentationPose child{ { 2, 10, { 0, 3, 0 } }, { 2, 3, 0 } };
	const PresentationPose parent{ { 10, 0, { 2, 0, 0 } }, { 2, 0, 0 } };
	const ChangeSet reset = diff_snapshots(before, old_epoch, restored, restored_epoch);
	if (!check(restored == before && reset.reset() && reset.before_epoch == old_epoch &&
					reset.after_epoch == restored_epoch &&
					matches(reset, { { 2, child, child }, { 10, parent, parent } }),
					"identical restore resets bindings and publishes both sides of every stable ID") ||
			!check(world.restore({}), "restore an empty World")) {
		return false;
	}

	const auto empty_epoch = world.epoch();
	const Snapshot empty = world.snapshot();
	const ChangeSet cleared = diff_snapshots(restored, restored_epoch, empty, empty_epoch);
	if (!check(empty.empty() && cleared.reset() && cleared.before_epoch == restored_epoch &&
					cleared.after_epoch == empty_epoch && matches(cleared, { { 2, child, {} }, { 10, parent, {} } }),
					"restore to empty resets bindings and publishes all removals") ||
			!check(world.restore({}), "restore empty over empty")) {
		return false;
	}

	const Snapshot still_empty = world.snapshot();
	const ChangeSet empty_reset = diff_snapshots(empty, empty_epoch, still_empty, world.epoch());
	return check(still_empty.empty() && empty_reset.reset() && empty_reset.before_epoch == empty_epoch &&
					empty_reset.after_epoch == world.epoch() && empty_reset.changes.empty(),
			"empty-to-empty restore still signals a reset");
}

inline bool check_delta_validation() {
	const Snapshot before{ { 10, 0, { 2, 0, 0 } }, { 2, 10, { 0, 3, 0 } } };
	const Snapshot after{ { 2, 10, { 0, 3, 0 } }, { 10, 0, { 7, 0, 0 } } };
	const PresentationPose child_before{ { 2, 10, { 0, 3, 0 } }, { 2, 3, 0 } };
	const PresentationPose child_after{ { 2, 10, { 0, 3, 0 } }, { 7, 3, 0 } };
	const PresentationPose root_before{ { 10, 0, { 2, 0, 0 } }, { 2, 0, 0 } };
	const PresentationPose root_after{ { 10, 0, { 7, 0, 0 } }, { 7, 0, 0 } };

	const auto retry = [&] {
		const auto delta = try_diff_snapshots(before, 4, after, 4);
		return delta && delta->before_epoch == 4 && delta->after_epoch == 4 && !delta->reset() &&
				matches(*delta, { { 2, child_before, child_after }, { 10, root_before, root_after } });
	};
	const auto refused = [&](const Snapshot &left, const Snapshot &right, std::string_view diagnostic) {
		for (const auto epoch : { 4u, 5u }) {
			if (try_diff_snapshots(left, 4, right, epoch) || !retry()) {
				return false;
			}
			try {
				(void)diff_snapshots(left, 4, right, epoch);
				return false;
			} catch (const std::invalid_argument &error) {
				if (diagnostic != error.what() || !retry()) {
					return false;
				}
			}
		}
		return true;
	};
	const auto either_end = [&](const Snapshot &bad, std::string_view diagnostic) {
		return refused(bad, after, diagnostic) && refused(before, bad, diagnostic);
	};
	constexpr std::string_view invalid_id = "Invalid World snapshot ID";
	constexpr std::string_view invalid_tree = "Incomplete or cyclic World snapshot";
	const Snapshot zero{ { 0, 0, {} } };
	const Snapshot duplicate{ { 3, 0, {} }, { 1, 0, {} }, { 3, 0, { 1, 0, 0 } } };
	const Snapshot mixed{ { 1, 9, {} }, { 2, 0, {} }, { 2, 0, {} } };
	const Snapshot missing{ { 2, 10, {} } };
	const Snapshot self{ { 2, 2, {} } };
	const Snapshot cycle{ { 3, 1, {} }, { 1, 2, {} }, { 2, 3, {} } };
	if (!check(either_end(zero, invalid_id), "reject zero ID at either endpoint") ||
			!check(either_end(duplicate, invalid_id), "reject duplicate ID at either endpoint") ||
			!check(either_end(mixed, invalid_id), "validate all IDs before resolving parents within one snapshot") ||
			!check(either_end(missing, invalid_tree), "reject missing parent at either endpoint") ||
			!check(either_end(self, invalid_tree), "reject self-parent at either endpoint") ||
			!check(either_end(cycle, invalid_tree), "reject three-node cycle at either endpoint") ||
			!check(refused(cycle, zero, invalid_tree) && refused(duplicate, missing, invalid_id),
					"diagnose the before snapshot first regardless of error category")) {
		return false;
	}

	const auto initial = try_diff_snapshots({}, 0, before, 4);
	const auto unchanged = try_diff_snapshots(before, 4, before, 4);
	const auto reset = try_diff_snapshots(before, 4, before, 5);
	const auto empty = try_diff_snapshots({}, 4, {}, 5);
	return check(initial && initial->before_epoch == 0 && initial->after_epoch == 4 && initial->reset() &&
					matches(*initial, { { 2, {}, child_before }, { 10, {}, root_before } }),
					"first frame accepts epoch zero and orders additions") &&
			check(unchanged && unchanged->before_epoch == 4 && unchanged->after_epoch == 4 &&
					!unchanged->reset() && unchanged->changes.empty(), "valid no-op returns an engaged delta") &&
			check(reset && reset->before_epoch == 4 && reset->after_epoch == 5 && reset->reset() &&
					matches(*reset, { { 2, child_before, child_before }, { 10, root_before, root_before } }),
					"epoch change republishes identical rows") &&
			check(empty && empty->before_epoch == 4 && empty->after_epoch == 5 && empty->reset() &&
					empty->changes.empty(), "empty reset remains distinct from refusal and no-op");
}

} // namespace egp::native_world_test::delta_cases

inline bool run_delta_cases() {
	return egp::native_world_test::delta_cases::check_same_epoch() &&
			egp::native_world_test::delta_cases::check_restore() &&
			egp::native_world_test::delta_cases::check_delta_validation();
}
