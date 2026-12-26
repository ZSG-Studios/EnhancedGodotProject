#pragma once

#include "core/egp_world/component_store.h"
#include "core/egp_world/physics_pose.h"

#include <bit>
#include <cstdint>
#include <iostream>
#include <limits>
#include <vector>

namespace egp::native_world_test::physics_pose_cases {

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world physics pose: " << description << '\n';
	}
	return condition;
}

inline bool check_publication() {
	constexpr TypeId marker = 41;
	const ComponentValue payload{ StableId{ 77 } };
	const double maximum = (std::numeric_limits<double>::max)();
	TypeRegistry registry;
	World world;
	const Handle first = world.create(10, { 1, 0, 0 });
	const Handle retired = world.create(90);
	if (!check(world.alive(retired) && world.destroy(retired) &&
						registry.register_type({ marker, "test.pose_owner", 1, ValueKind::StableId }) ==
								RegistrationResult::Added &&
						registry.freeze(),
				"reserve a retired ID and freeze the component schema")) {
		return false;
	}
	const Handle second = world.create(20, { 0, 5, 0 });
	const Handle child = world.create(30, { 0, 3, 0 }, first);
	const Handle grandchild = world.create(40, { 0, 0, 4 }, child);
	const Handle far_child = world.create(60, { maximum, 0, 0 }, second);
	ComponentStore components(world, registry);
	if (!check(world.alive(first) && world.alive(second) && world.alive(child) && world.alive(grandchild) &&
						world.alive(far_child) && second.slot == retired.slot && second.generation != retired.generation &&
						components.insert(first, marker, payload),
				"seed two roots, descendants, a reused slot and a component")) {
		return false;
	}

	const auto epoch = world.epoch();
	const auto events = world.events();
	const auto component_rows = components.snapshot(marker);
	const auto preserved = [&] {
		return world.epoch() == epoch && world.events() == events &&
				world.retired_ids() == std::vector<StableId>{ 90 } && !world.alive(retired) &&
				world.find(10) == first && world.find(20) == second && world.find(30) == child &&
				world.find(40) == grandchild && world.find(60) == far_child &&
				world.alive(first) && world.alive(second) && world.alive(child) &&
				world.alive(grandchild) && world.alive(far_child) &&
				world.parent(child) == first && world.parent(grandchild) == child &&
				world.parent(far_child) == second &&
				components.find(first, marker) == payload && components.snapshot(marker) == component_rows;
	};

	const std::vector<PhysicsPoseOwner> owners{ { 10, first }, { 20, second } };
	const std::vector<PhysicsPoseOwner> reversed{ { 20, second }, { 10, first } };
	if (!check(replace_physics_frame(world, 1, owners, { epoch, 1, { { 20, { 0, 7, 0 }, {} }, { 10, { 2, 0, 0 }, {} } } }) &&
						preserved() && world.local_position(first) == Vec3{ 2, 0, 0 } &&
						world.world_position(first) == Vec3{ 2, 0, 0 } &&
						world.local_position(second) == Vec3{ 0, 7, 0 } &&
						world.world_position(second) == Vec3{ 0, 7, 0 } &&
						world.local_position(child) == Vec3{ 0, 3, 0 } &&
						world.local_position(grandchild) == Vec3{ 0, 0, 4 } &&
						world.local_position(far_child) == Vec3{ maximum, 0, 0 } &&
						world.world_position(child) == Vec3{ 2, 3, 0 } &&
						world.world_position(grandchild) == Vec3{ 2, 3, 4 } &&
						world.world_position(far_child) == Vec3{ maximum, 7, 0 },
				"publish reversed pose rows without replacing the World or descendant locals") ||
			!check(replace_physics_frame(world, 2, reversed, { epoch, 2, { { 10, { 3, 0, 0 }, {} }, { 20, { 0, 8, 0 }, {} } } }) &&
							preserved() && world.local_position(first) == Vec3{ 3, 0, 0 } &&
							world.world_position(grandchild) == Vec3{ 3, 3, 4 } &&
							world.local_position(second) == Vec3{ 0, 8, 0 } &&
							world.world_position(far_child) == Vec3{ maximum, 8, 0 },
					"reuse the original bindings in a second tick with owner order reversed")) {
		return false;
	}

	const auto before = world.snapshot();
	const auto hash = world.state_hash();
	const auto unchanged = [&] {
		return preserved() && world.snapshot() == before && world.state_hash() == hash &&
				world.world_position(first) == Vec3{ 3, 0, 0 } &&
				world.world_position(second) == Vec3{ 0, 8, 0 } &&
				world.world_position(child) == Vec3{ 3, 3, 0 } &&
				world.world_position(grandchild) == Vec3{ 3, 3, 4 } &&
				world.world_position(far_child) == Vec3{ maximum, 8, 0 };
	};
	const PhysicsPose early{ 10, { 9, 0, 0 }, {} };
	const PhysicsPose late{ 20, { 0, 12, 0 }, {} };
	const PhysicsPoseFrame next{ epoch, 3, { early, late } };
	const auto reject = [&](const std::vector<PhysicsPoseOwner> &bindings, const PhysicsPoseFrame &frame,
								const char *description) {
		return check(!replace_physics_frame(world, 3, bindings, frame) && unchanged(), description);
	};
	const Vec3 nonfinite{ (std::numeric_limits<double>::infinity)(), 0, 0 };
	if (!reject(owners, { epoch, 4, { early, late } }, "reject wrong tick") ||
			!reject(owners, { 0, 3, { early, late } }, "reject wrong epoch") ||
			!reject(owners, { epoch, 3, { early } }, "reject incomplete pose set") ||
			!reject(owners, { epoch, 3, { early, early } }, "reject duplicate pose target") ||
			!reject({ { 10, first }, { 10, first } }, next, "reject duplicate binding ID") ||
			!reject({ { 10, first }, { 20, retired } }, next, "reject reused slot with stale generation") ||
			!reject({ { 10, first }, { 20, child } }, next, "reject ID and handle mismatch") ||
			!reject({ { 10, first }, { 30, child } }, { epoch, 3, { early, { 30, { 0, 12, 0 }, {} } } },
					"reject parented target without changing an earlier root") ||
			!reject(owners, { epoch, 3, { early, { 20, late.position, { 1, 0, 0, 0 } } } },
					"reject a late nonidentity rotation") ||
			!reject(owners, { epoch, 3, { early, { 20, late.position, {}, { 1, 2, 1 } } } },
					"reject a late nonunit scale") ||
			!reject(owners, { epoch, 3, { early, { 20, nonfinite, {} } } },
					"reject a late nonfinite translation") ||
			!reject(owners, { epoch, 3, { early, { 20, { maximum, 0, 0 }, {} } } },
					"reject late descendant overflow after both finite roots have staged") ||
			!check(!world.apply_root_translations({ { 20, second, late.position }, { 10, first, early.position } }) &&
							unchanged(),
					"direct World publication rejects descending IDs atomically")) {
		return false;
	}

	const PhysicsPose still_first{ 10, { 3, -0.0, 0 }, { -0.0, 0, 0, -1 } };
	const PhysicsPose still_second{ 20, { -0.0, 8, 0 }, {} };
	return check(replace_physics_frame(world, 3, {}, { epoch, 3, {} }) && unchanged() &&
							replace_physics_frame(world, 4, owners, { epoch, 4, { still_first, still_second } }) &&
							unchanged() && std::bit_cast<std::uint64_t>(world.local_position(first)->y) == 0 &&
							std::bit_cast<std::uint64_t>(world.local_position(second)->x) == 0 &&
							!world.alive(world.create(90)) && unchanged(),
					"empty and equivalent signed-zero frames are no-ops and the retired ID stays reserved");
}

} // namespace egp::native_world_test::physics_pose_cases

inline bool run_physics_pose_cases() {
	return egp::native_world_test::physics_pose_cases::check_publication();
}
