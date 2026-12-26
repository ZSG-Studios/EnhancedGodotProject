#include "jolt_step.h"

#include "physics_pose.h"

#include <Jolt/Physics/Body/BodyLock.h>
#include <Jolt/Physics/EPhysicsUpdateError.h>

#include <bit>
#include <map>
#include <set>

namespace egp {
namespace {

// Inspect IEEE magnitude bits so finite-math optimizations cannot erase checks.
std::uint64_t magnitude(double value) {
	return std::bit_cast<std::uint64_t>(value) & UINT64_C(0x7fffffffffffffff);
}

bool finite_scalar(double value) {
	return magnitude(value) < UINT64_C(0x7ff0000000000000);
}

bool identity_rotation(const Quaternion &q) {
	return !magnitude(q.x) && !magnitude(q.y) && !magnitude(q.z) && magnitude(q.w) == magnitude(1.0);
}

bool read_pose(const JPH::PhysicsSystem &physics, JPH::BodyID id, JoltPose &pose) {
	JPH::BodyLockRead lock(physics.GetBodyLockInterface(), id);
	if (!lock.SucceededAndIsInBroadPhase()) {
		return false;
	}
	const auto &body = lock.GetBody();
	if (!body.IsRigidBody() || !body.IsDynamic()) {
		return false;
	}
	const auto q = body.GetRotation();
	if (!finite_scalar(q.GetX()) || !finite_scalar(q.GetY()) || !finite_scalar(q.GetZ()) ||
			!finite_scalar(q.GetW()) || !q.IsNormalized()) {
		return false;
	}
	const auto p = body.GetPosition();
	if (!finite_scalar(p.GetX()) || !finite_scalar(p.GetY()) || !finite_scalar(p.GetZ())) {
		return false;
	}
	pose.position = { p.GetX(), p.GetY(), p.GetZ() };
	pose.rotation = { q.GetX(), q.GetY(), q.GetZ(), q.GetW() };
	return true;
}

} // namespace

JoltStepOwner::JoltStepOwner(JPH::uint max_bodies, JPH::uint body_mutexes, JPH::uint max_pairs, JPH::uint max_contacts,
		JPH::BroadPhaseLayerInterface &layers, JPH::ObjectVsBroadPhaseLayerFilter &broad_filter,
		JPH::ObjectLayerPairFilter &pair_filter) {
	physics.Init(max_bodies, body_mutexes, max_pairs, max_contacts, layers, broad_filter, pair_filter);
}

JoltStep::JoltStep(const World &p_world, const FixedStep &p_clock, FixedStep::Count units_per_second,
		JoltStepOwner &p_owner, JPH::TempAllocator &p_allocator, JPH::JobSystem &p_jobs) :
		world(p_world), clock(p_clock), owner(p_owner), allocator(p_allocator), jobs(p_jobs),
		epoch(world.epoch()),
		seconds(units_per_second ? static_cast<float>(static_cast<double>(clock.duration()) / static_cast<double>(units_per_second)) : 0.0f) {
	if (!epoch || !clock.valid() || !(seconds > 0.0f) || !finite_scalar(seconds) ||
			owner.active.test_and_set(std::memory_order_acquire)) {
		return;
	}
	const auto completed = clock.completed();
	if (owner.faulted || clock.begun() != completed || (owner.claimed_tick && *owner.claimed_tick != completed)) {
		owner.active.clear(std::memory_order_release);
		return;
	}
	owner.claimed_tick = completed;
	admitted = true;
}

JoltStep::~JoltStep() {
	if (!admitted) {
		return;
	}
	if (clock.begun() != clock.completed() || clock.completed() != *owner.claimed_tick) {
		owner.faulted = true;
	}
	owner.active.clear(std::memory_order_release);
}

std::optional<JoltFrame> JoltStep::run(std::span<const JoltBinding> bindings) {
	return step(bindings, nullptr);
}

std::optional<JoltFrame> JoltStep::run_and_commit(World &target, std::span<const JoltBinding> bindings) {
	if (&target != &world) {
		return std::nullopt;
	}
	return step(bindings, &target);
}

std::optional<JoltFrame> JoltStep::step(std::span<const JoltBinding> bindings, World *target) {
	if (failed()) {
		return std::nullopt;
	}
	const auto last_tick = *owner.claimed_tick;
	const auto tick = clock.begun();
	if (world.epoch() != epoch || clock.paused() || clock.completed() != last_tick ||
			tick <= last_tick || tick - last_tick != 1 || bindings.size() > world.size()) {
		return std::nullopt;
	}

	std::map<StableId, JPH::BodyID> ordered;
	std::set<JPH::uint32> bodies;
	std::vector<PhysicsPoseOwner> owners;
	PhysicsPoseFrame projection{ epoch, tick, {} };
	if (target) {
		owners.reserve(bindings.size());
		projection.poses.reserve(bindings.size());
	}
	for (const auto &binding : bindings) {
		const StableId id = world.id(binding.owner);
		if (!id || (target && world.parent(binding.owner) != Handle{}) || binding.body.IsInvalid() ||
				!bodies.insert(binding.body.GetIndexAndSequenceNumber()).second ||
				!ordered.emplace(id, binding.body).second) {
			return std::nullopt;
		}
		if (target) {
			owners.push_back({ id, binding.owner });
		}
	}

	// Allocate and validate the entire projection before crossing the update boundary.
	JoltFrame frame{ epoch, tick, {} };
	frame.poses.reserve(ordered.size());
	for (const auto &[id, body] : ordered) {
		frame.poses.push_back({ id, {}, {} });
		if (!read_pose(owner.physics, body, frame.poses.back()) ||
				(target && !identity_rotation(frame.poses.back().rotation))) {
			return std::nullopt;
		}
	}

	// Update can advance even on error. Never retry or publish a partial frame.
	owner.claimed_tick = tick;
	owner.faulted = true;
	if (owner.physics.Update(seconds, 1, &allocator, &jobs) != JPH::EPhysicsUpdateError::None) {
		return std::nullopt;
	}
	std::size_t index = 0;
	for (const auto &entry : ordered) {
		if (!read_pose(owner.physics, entry.second, frame.poses[index++])) {
			return std::nullopt;
		}
	}
	// Keep the fault latch set across publication, including allocation failure.
	// Never recover an owner by looking up a stable ID after the simulation.
	if (target) {
		for (const auto &pose : frame.poses) {
			projection.poses.push_back({ pose.id, pose.position, pose.rotation });
		}
		if (!replace_physics_frame(*target, tick, owners, projection)) {
			return std::nullopt;
		}
	}
	owner.faulted = false;
	return frame;
}

} // namespace egp
