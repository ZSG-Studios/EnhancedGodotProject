// Standalone process only. This fixture owns Jolt registration for its lifetime.
#include "jolt_step_cases.h"
#include "jolt_lifetime_cases.h"
#include "jolt_restored_cases.h"
#include "jolt_live_cases.h"

#include <Jolt/Core/Factory.h>
#include <Jolt/Core/JobSystemSingleThreaded.h>
#include <Jolt/Core/TempAllocator.h>
#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include <Jolt/Physics/Collision/ContactListener.h>
#include <Jolt/Physics/Collision/Shape/BoxShape.h>
#include <Jolt/Physics/Collision/Shape/SphereShape.h>
#include <Jolt/RegisterTypes.h>

#include <array>
#include <cmath>
#include <iostream>

namespace {

struct Registration {
	JPH::Factory factory;

	Registration() {
		JPH::Factory::sInstance = &factory;
		JPH::RegisterTypes();
	}
	~Registration() {
		JPH::UnregisterTypes();
		JPH::Factory::sInstance = nullptr;
	}
	Registration(const Registration &) = delete;
	Registration &operator=(const Registration &) = delete;
};

struct Layers final : JPH::BroadPhaseLayerInterface {
	JPH::uint GetNumBroadPhaseLayers() const override { return 1; }
	JPH::BroadPhaseLayer GetBroadPhaseLayer(JPH::ObjectLayer) const override { return JPH::BroadPhaseLayer(0); }
#if defined(JPH_EXTERNAL_PROFILE) || defined(JPH_PROFILE_ENABLED)
	const char *GetBroadPhaseLayerName(JPH::BroadPhaseLayer) const override { return "fixture"; }
#endif
};

struct Contacts final : JPH::ContactListener {
	JPH::BodyID floor;
	JPH::BodyID sphere;
	bool touched = false;

	void OnContactAdded(const JPH::Body &a, const JPH::Body &b, const JPH::ContactManifold &,
			JPH::ContactSettings &) override {
		if ((a.GetID() == floor && b.GetID() == sphere) || (b.GetID() == floor && a.GetID() == sphere)) {
			touched = true;
		}
	}
};

// Single-threaded jobs. Filters and listener outlive the system on all exits.
struct Fixture {
	Layers layers;
	JPH::ObjectVsBroadPhaseLayerFilter broad_filter;
	JPH::ObjectLayerPairFilter pair_filter;
	JPH::TempAllocatorImpl scratch{ 10 * 1024 * 1024 };
	JPH::JobSystemSingleThreaded jobs{ JPH::cMaxPhysicsJobs };
	Contacts contacts;
	egp::JoltStepOwner physics{ 16, 0, 64, 32, layers, broad_filter, pair_filter };
	std::array<JPH::BodyID, 2> ids{};

	Fixture() {
		physics.SetContactListener(&contacts);
	}

	bool clear() {
		auto &bodies = physics.GetBodyInterface();
		bool clean = true;
		for (auto it = ids.rbegin(); it != ids.rend(); ++it) {
			if (it->IsInvalid()) {
				continue;
			}
			if (bodies.IsAdded(*it)) {
				bodies.RemoveBody(*it);
			} else {
				clean = false;
			}
			bodies.DestroyBody(*it);
			{
				JPH::BodyLockRead lock(physics.GetBodyLockInterface(), *it);
				if (lock.Succeeded()) {
					clean = false;
				}
			}
			*it = JPH::BodyID{};
		}
		return clean && physics.GetNumBodies() == 0;
	}

	~Fixture() {
		physics.SetContactListener(nullptr);
		clear();
	}

	JPH::BodyID sphere(float x, float velocity) {
		JPH::BodyCreationSettings body(new JPH::SphereShape(0.5f), JPH::RVec3(x, 1, 0),
				JPH::Quat::sIdentity(), JPH::EMotionType::Dynamic, 0);
		body.mAllowedDOFs = JPH::EAllowedDOFs::TranslationX | JPH::EAllowedDOFs::TranslationY | JPH::EAllowedDOFs::TranslationZ;
		body.mLinearVelocity = JPH::Vec3(velocity, 0, 0);
		body.mLinearDamping = body.mAngularDamping = 0;
		body.mAllowSleeping = false;
		body.mOverrideMassProperties = JPH::EOverrideMassProperties::CalculateInertia;
		body.mMassPropertiesOverride.mMass = 1;
		return physics.GetBodyInterface().CreateAndAddBody(body, JPH::EActivation::Activate);
	}
};

bool free_motion() {
	Fixture fixture;
	fixture.physics.SetGravity(JPH::Vec3::sZero());
	fixture.ids[0] = fixture.sphere(-2, 0);
	fixture.ids[1] = fixture.sphere(2, 1);
	return run_jolt_step_cases(fixture.physics, fixture.scratch, fixture.jobs, fixture.ids[0], fixture.ids[1]) &&
			fixture.clear();
}

bool fall(Fixture &fixture) {
	auto &physics = fixture.physics;
	physics.SetGravity(JPH::Vec3(0, -9.8f, 0));
	auto &bodies = physics.GetBodyInterface();
	JPH::BodyCreationSettings floor(new JPH::BoxShape(JPH::Vec3(10, 0.5f, 10)), JPH::RVec3(0, -0.5f, 0),
			JPH::Quat::sIdentity(), JPH::EMotionType::Static, 0);
	fixture.ids[0] = bodies.CreateAndAddBody(floor, JPH::EActivation::DontActivate);
	fixture.ids[1] = fixture.sphere(0, 0);
	if (fixture.ids[0].IsInvalid() || fixture.ids[1].IsInvalid()) {
		return false;
	}
	fixture.contacts.floor = fixture.ids[0];
	fixture.contacts.sphere = fixture.ids[1];

	egp::World world;
	const auto owner = world.create(7, { 0, 1, 0 });
	const auto epoch = world.epoch();
	const auto &read_bodies = physics.system().GetBodyInterface();
	const std::array<egp::JoltBinding, 1> mapping{ { { owner, fixture.ids[1] } } };
	egp::FixedStep clock(1, 1);
	egp::JoltStep step(world, clock, 60, physics, fixture.scratch, fixture.jobs);
	for (egp::FixedStep::Count tick = 1; tick <= 120; ++tick) {
		if (!clock.advance(1) || clock.begin_tick() != tick) {
			return false;
		}
		const auto frame = step.run_and_commit(world, mapping);
		if (!frame || frame->tick != tick || frame->epoch != epoch || frame->poses.size() != 1 ||
				frame->poses.front().id != 7 || world.world_position(owner) != frame->poses.front().position) {
			return false;
		}
		const auto y = frame->poses.front().position.y;
		const auto vy = read_bodies.GetLinearVelocity(fixture.ids[1]).GetY();
		if (!std::isfinite(y) || !std::isfinite(vy) || read_bodies.GetPosition(fixture.ids[1]).GetY() != y) {
			return false;
		}
		if (tick == 10 && (std::abs(y - 0.850278) > 0.001 || std::abs(vy + 1.633333) > 0.001 ||
				step.run_and_commit(world, mapping) || step.failed() || read_bodies.GetPosition(fixture.ids[1]).GetY() != y ||
				read_bodies.GetLinearVelocity(fixture.ids[1]).GetY() != vy)) {
			return false;
		}
		if ((tick == 60 && !fixture.contacts.touched) ||
				(tick == 120 && (std::abs(y - 0.5) > 0.05 || std::abs(vy) > 0.05)) ||
				!clock.complete_tick(tick)) {
			return false;
		}
	}
	return true;
}

} // namespace

int main() {
	if (!JPH::VerifyJoltVersionID() || JPH::Factory::sInstance != nullptr) {
		std::cerr << "jolt_smoke registration precondition failed\n";
		return 1;
	}
	JPH::RegisterDefaultAllocator();
	{
		Registration registration;
		const bool free_motion_passed = free_motion();
		if (!free_motion_passed) {
			std::cerr << "jolt_smoke free motion failed\n";
		}
		bool collision_passed;
		{
			Fixture collision;
			collision_passed = fall(collision) && collision.clear();
			if (!collision_passed) {
				std::cerr << "jolt_smoke floor collision or cleanup failed\n";
			}
		}
		const bool lifetime_passed = run_jolt_lifetime_cases<Fixture>();
		if (!lifetime_passed) {
			std::cerr << "jolt_smoke lifetime failed\n";
		}
		const bool restored_passed = run_jolt_restored_cases<Fixture>();
		if (restored_passed) {
			std::cout << "jolt_smoke restored passed\n";
		} else {
			std::cerr << "jolt_smoke restored failed\n";
		}
		const bool live_passed = run_jolt_live_cases<Fixture>();
		if (live_passed) {
			std::cout << "jolt_smoke live passed\n";
		} else {
			std::cerr << "jolt_smoke live failed\n";
		}
		if (!free_motion_passed || !collision_passed || !lifetime_passed || !restored_passed || !live_passed) {
			return 1;
		}
	}
	std::cout << "jolt_smoke passed\n";
	return 0;
}
