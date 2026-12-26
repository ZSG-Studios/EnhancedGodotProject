#pragma once

#include "core/egp_world/jolt_step.h"

#include <Jolt/Physics/Body/BodyLock.h>

#include <array>
#include <cmath>
#include <iostream>
#include <optional>

namespace egp::native_world_test::jolt_step_cases {

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world jolt_step: " << description << '\n';
	}
	return condition;
}

struct BodySample {
	Vec3 position;
	Vec3 velocity;
};

inline std::optional<BodySample> sample(const JPH::PhysicsSystem &physics, JPH::BodyID id) {
	JPH::BodyLockRead lock(physics.GetBodyLockInterface(), id);
	if (!lock.SucceededAndIsInBroadPhase()) {
		return std::nullopt;
	}
	const auto &body = lock.GetBody();
	if (!body.IsRigidBody() || !body.IsDynamic()) {
		return std::nullopt;
	}
	const auto position = body.GetPosition();
	const auto velocity = body.GetLinearVelocity();
	return BodySample{
		{ position.GetX(), position.GetY(), position.GetZ() },
		{ velocity.GetX(), velocity.GetY(), velocity.GetZ() },
	};
}

inline bool identity_rotation(const Quaternion &rotation) {
	return rotation.x == 0 && rotation.y == 0 && rotation.z == 0 && std::abs(rotation.w) == 1;
}

} // namespace egp::native_world_test::jolt_step_cases

// The caller provides a fresh isolated owner with zero gravity and two added
// noninteracting dynamic bodies at the positions and velocities below. The moving
// body must be active, both rotations must be identity, and angular velocity and
// damping must be zero. The caller owns all resources and cleanup.
inline bool run_jolt_step_cases(egp::JoltStepOwner &physics, JPH::TempAllocator &allocator,
		JPH::JobSystem &jobs, JPH::BodyID rest_body, JPH::BodyID moving_body) {
	using namespace egp::native_world_test::jolt_step_cases;
	using egp::Vec3;

	constexpr egp::StableId rest_id = 90;
	constexpr egp::StableId moving_id = 7;
	constexpr egp::StableId child_id = 15;
	constexpr Vec3 rest_start{ -2, 1, 0 };
	constexpr Vec3 moving_start{ 2, 1, 0 };
	constexpr Vec3 child_offset{ 0, 2, 0 };
	constexpr Vec3 moving_velocity{ 1, 0, 0 };
	constexpr egp::FixedStep::Count units_per_second = 64;

	if (!check(!rest_body.IsInvalid() && !moving_body.IsInvalid() && rest_body != moving_body,
				"provider must supply two distinct body IDs")) {
		return false;
	}
	const auto rest_before = sample(physics.system(), rest_body);
	const auto moving_before = sample(physics.system(), moving_body);
	const auto gravity = physics.GetGravity();
	if (!check(rest_before && moving_before && rest_before->position == rest_start &&
					   moving_before->position == moving_start && rest_before->velocity == Vec3{} &&
					   moving_before->velocity == moving_velocity &&
					   gravity.GetX() == 0 && gravity.GetY() == 0 && gravity.GetZ() == 0,
				"provider body state does not match the zero-gravity fixture")) {
		return false;
	}

	egp::World world;
	const auto rest_owner = world.create(rest_id, rest_start);
	const auto moving_owner = world.create(moving_id, moving_start);
	const auto child = world.create(child_id, child_offset, moving_owner);
	if (!check(world.id(rest_owner) == rest_id && world.id(moving_owner) == moving_id &&
					   world.id(child) == child_id && world.parent(child) == moving_owner,
				"World fixture creation failed")) {
		return false;
	}
	const auto epoch = world.epoch();
	const auto snapshot = world.snapshot();
	const auto events = world.events();

	egp::FixedStep clock(1, 1);
	// Admit before begin_tick. A failure after opening the tick retires this
	// isolated owner rather than acknowledging an incomplete simulation.
	egp::JoltStep step(world, clock, units_per_second, physics, allocator, jobs);
	if (!check(!step.failed() && clock.advance(1) && clock.begin_tick() == 1,
				"could not open the first fixed tick")) {
		return false;
	}

	const std::array<egp::JoltBinding, 2> duplicate_owner{ {
		{ rest_owner, rest_body },
		{ rest_owner, moving_body },
	} };
	if (!check(!step.run_and_commit(world, duplicate_owner) && !step.failed(),
				"two valid bodies bound to one owner must be refused without faulting")) {
		return false;
	}
	const auto rest_after_refusal = sample(physics.system(), rest_body);
	const auto moving_after_refusal = sample(physics.system(), moving_body);
	if (!check(rest_after_refusal && moving_after_refusal &&
					   rest_after_refusal->position == rest_start && rest_after_refusal->velocity == Vec3{} &&
					   moving_after_refusal->position == moving_start && moving_after_refusal->velocity == moving_velocity &&
					   world.snapshot() == snapshot && world.events() == events && world.epoch() == epoch &&
					   clock.begun() == 1 && clock.completed() == 0,
				"duplicate refusal changed body state, World state or the open tick")) {
		return false;
	}

	const std::array<egp::JoltBinding, 2> bindings{ {
		{ rest_owner, rest_body },
		{ moving_owner, moving_body },
	} };
	const auto frame = step.run_and_commit(world, bindings);
	if (!check(frame && !step.failed() && frame->epoch == epoch && frame->tick == 1 &&
					   frame->poses.size() == 2 && frame->poses[0].id == moving_id &&
					   frame->poses[1].id == rest_id,
				"step must publish the complete frame in ascending stable-ID order")) {
		return false;
	}

	const auto &moving_pose = frame->poses[0];
	const auto &rest_pose = frame->poses[1];
	const auto moving_after = sample(physics.system(), moving_body);
	const auto rest_after = sample(physics.system(), rest_body);
	const double expected_x = moving_start.x + moving_velocity.x / units_per_second;
	if (!check(moving_after && rest_after && moving_pose.position == moving_after->position &&
					   rest_pose.position == rest_after->position &&
					   std::abs(moving_pose.position.x - expected_x) <= 1e-6 &&
					   moving_pose.position.y == moving_start.y && moving_pose.position.z == moving_start.z &&
					   rest_pose.position == rest_start &&
					   identity_rotation(moving_pose.rotation) && identity_rotation(rest_pose.rotation),
				"published poses must match actual Jolt body origins and one tick of known motion")) {
		return false;
	}

	const Vec3 expected_child{ moving_pose.position.x, moving_pose.position.y + child_offset.y, moving_pose.position.z };
	if (!check(world.epoch() == epoch && world.size() == 3 && world.events() == events &&
					   world.find(rest_id) == rest_owner && world.find(moving_id) == moving_owner &&
					   world.find(child_id) == child && world.parent(child) == moving_owner &&
					   world.world_position(rest_owner) == rest_pose.position &&
					   world.world_position(moving_owner) == moving_pose.position &&
					   world.local_position(child) == child_offset && world.world_position(child) == expected_child,
				"publication must preserve handles, epoch and journal and propagate the child position")) {
		return false;
	}

	return check(clock.completed() == 0 && !step.run_and_commit(world, bindings) &&
						 !step.failed() && clock.complete_tick(1) && clock.completed() == 1,
			"the caller must acknowledge the tick and replay must be refused");
}
