#pragma once

#include "fixed_step.h"
#include "transform.h"

#include <Jolt/Jolt.h>
#include <Jolt/Physics/Body/BodyID.h>
#include <Jolt/Physics/PhysicsSystem.h>

#include <atomic>
#include <optional>
#include <span>
#include <vector>

namespace egp {

struct JoltBinding {
	Handle owner;
	JPH::BodyID body;
};

struct JoltPose {
	StableId id;
	Vec3 position;
	Quaternion rotation;
};

struct JoltFrame {
	std::uint64_t epoch;
	FixedStep::Count tick;
	std::vector<JoltPose> poses;
};

// One physical system and one persistent tick claim. The layer interfaces must
// outlive this owner. Only the coordinator may change bodies or listeners, at
// a quiescent barrier. The read-only system view cannot call Update.
class JoltStepOwner final {
	friend class JoltStep;

	JPH::PhysicsSystem physics;
	std::atomic_flag active = ATOMIC_FLAG_INIT;
	std::optional<FixedStep::Count> claimed_tick;
	bool faulted = false;

public:
	JoltStepOwner(JPH::uint max_bodies, JPH::uint body_mutexes, JPH::uint max_pairs, JPH::uint max_contacts,
			JPH::BroadPhaseLayerInterface &layers, JPH::ObjectVsBroadPhaseLayerFilter &broad_filter,
			JPH::ObjectLayerPairFilter &pair_filter);
	JoltStepOwner(const JoltStepOwner &) = delete;
	JoltStepOwner &operator=(const JoltStepOwner &) = delete;

	[[nodiscard]] const JPH::PhysicsSystem &system() const & { return physics; }
	const JPH::PhysicsSystem &system() const && = delete;
	JPH::BodyInterface &GetBodyInterface() { return physics.GetBodyInterface(); }
	const JPH::BodyInterface &GetBodyInterface() const { return physics.GetBodyInterface(); }
	const auto &GetBodyLockInterface() const { return physics.GetBodyLockInterface(); }
	JPH::uint GetNumBodies() const { return physics.GetNumBodies(); }
	JPH::Vec3 GetGravity() const { return physics.GetGravity(); }
	void SetGravity(JPH::Vec3Arg gravity) { physics.SetGravity(gravity); }
	void SetContactListener(JPH::ContactListener *listener) { physics.SetContactListener(listener); }
	void AddStepListener(JPH::PhysicsStepListener *listener) { physics.AddStepListener(listener); }
	void RemoveStepListener(JPH::PhysicsStepListener *listener) { physics.RemoveStepListener(listener); }
};

// Borrow at a completed barrier. All references must outlive the activation.
// Release after acknowledgement. Abandoning an open tick faults the owner.
class JoltStep {
public:
	JoltStep(const World &world, const FixedStep &clock, FixedStep::Count units_per_second,
			JoltStepOwner &owner, JPH::TempAllocator &allocator, JPH::JobSystem &jobs);
	// Borrowed references must never bind to temporary owners.
	JoltStep(const World &&, const FixedStep &, FixedStep::Count,
			JoltStepOwner &, JPH::TempAllocator &, JPH::JobSystem &) = delete;
	JoltStep(const World &, const FixedStep &&, FixedStep::Count,
			JoltStepOwner &, JPH::TempAllocator &, JPH::JobSystem &) = delete;
	~JoltStep();
	JoltStep(const JoltStep &) = delete;
	JoltStep &operator=(const JoltStep &) = delete;

	// After begin_tick and worker join, before complete_tick. No outstanding
	// locks, concurrent access or callback reentry. Jobs must progress independently.
	// Output is absolute body origin and rotation, regardless of World parentage.
	[[nodiscard]] std::optional<JoltFrame> run(std::span<const JoltBinding> bindings);
	// Alternative to run for translation-only roots. Commit to the bound World
	// before returning a frame. The caller still owns complete_tick().
	[[nodiscard]] std::optional<JoltFrame> run_and_commit(World &target, std::span<const JoltBinding> bindings);
	// A failed Update, post-step read or in-place commit requires resynchronization.
	[[nodiscard]] bool failed() const { return !admitted || owner.faulted; }

private:
	[[nodiscard]] std::optional<JoltFrame> step(std::span<const JoltBinding> bindings, World *target);

	const World &world;
	const FixedStep &clock;
	JoltStepOwner &owner;
	JPH::TempAllocator &allocator;
	JPH::JobSystem &jobs;
	const std::uint64_t epoch;
	const float seconds;
	bool admitted = false;
};

} // namespace egp
