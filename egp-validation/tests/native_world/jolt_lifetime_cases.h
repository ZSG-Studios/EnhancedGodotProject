#pragma once

#include "jolt_step_cases.h"

#include <Jolt/Physics/PhysicsStepListener.h>

#include <array>
#include <optional>
#include <stop_token>

namespace egp::native_world_test::jolt_lifetime_cases {

// The smoke fixture uses JobSystemSingleThreaded. Inspect only after Update
// returns, never touch the World or lock a body from the listener.
class Steps final : public JPH::PhysicsStepListener {
	JoltStepOwner &physics;
	FixedStep::Count count = 0;
	bool valid = true;

public:
	explicit Steps(JoltStepOwner &system) : physics(system) {
		physics.AddStepListener(this);
	}
	~Steps() override { physics.RemoveStepListener(this); }
	Steps(const Steps &) = delete;
	Steps &operator=(const Steps &) = delete;

	void OnStep(const JPH::PhysicsStepListenerContext &context) override {
		++count;
		valid = valid && context.mPhysicsSystem == &physics.system() && context.mIsFirstStep &&
				context.mIsLastStep && context.mDeltaTime == 1.0f / 64;
	}

	bool matches(FixedStep::Count expected) const { return valid && count == expected; }
};

enum class Outcome { cancelled, failed, committed };

// Admission is the only cancellation point. After begin_tick the coordinator
// must finish the step or abandon this fixture without replaying the tick.
inline Outcome attempt(World &world, FixedStep &clock, JoltStep &step, Steps &steps,
		const JPH::PhysicsSystem &physics, JoltBinding current, const JoltBinding *retired,
		std::stop_token stop, JoltStep *rival = nullptr) {
	if (stop.stop_requested()) {
		return Outcome::cancelled;
	}
	const auto tick = clock.begin_tick();
	if (!tick || !steps.matches(tick - 1)) {
		return Outcome::failed;
	}
	const auto epoch = world.epoch();
	const auto events = world.events();
	const auto start = world.world_position(current.owner);
	if (!start || !physics.GetBodyInterface().IsActive(current.body)) {
		return Outcome::failed;
	}
	if (retired) {
		// Hold one identity valid at a time so neither guard masks the other.
		const std::array<JoltBinding, 1> old_owner{ { { retired->owner, current.body } } };
		const std::array<JoltBinding, 1> old_body{ { { current.owner, retired->body } } };
		if (step.run_and_commit(world, old_owner) || step.failed() ||
				step.run_and_commit(world, old_body) || step.failed() || !steps.matches(tick - 1) ||
				world.world_position(current.owner) != start || world.events() != events) {
			return Outcome::failed;
		}
	}

	const std::array<JoltBinding, 1> bindings{ current };
	if (rival) {
		// Valid bindings, open tick, original epoch and no step claimed yet.
		if (!rival->failed() || rival->run(bindings) || rival->run_and_commit(world, bindings) ||
				!rival->failed() || step.failed() || !steps.matches(tick - 1) ||
				world.world_position(current.owner) != start || world.events() != events) {
			return Outcome::failed;
		}
		const auto unchanged = jolt_step_cases::sample(physics, current.body);
		if (!unchanged || unchanged->position != *start || unchanged->velocity != Vec3{ 1, 0, 0 }) {
			return Outcome::failed;
		}
	}
	const auto frame = step.run_and_commit(world, bindings);
	const Vec3 expected{ start->x + 1.0 / 64, 1, 0 };
	if (!frame || step.failed() || !steps.matches(tick) || frame->epoch != epoch || frame->tick != tick ||
			frame->poses.size() != 1 || frame->poses.front().id != 7 ||
			frame->poses.front().position != expected || !jolt_step_cases::identity_rotation(frame->poses.front().rotation)) {
		return Outcome::failed;
	}
	// Probe a duplicate while the original tick is still open.
		if ((rival && (rival->run(bindings) || rival->run_and_commit(world, bindings) || !rival->failed())) ||
			step.run_and_commit(world, bindings) || step.failed() || !steps.matches(tick)) {
		return Outcome::failed;
	}
	const auto body = jolt_step_cases::sample(physics, current.body);
	if (!body || body->position != expected || body->velocity != Vec3{ 1, 0, 0 } ||
			world.world_position(current.owner) != expected || world.events() != events || world.epoch() != epoch ||
			clock.completed() != tick - 1 || !clock.complete_tick(tick) || clock.complete_tick(tick)) {
		return Outcome::failed;
	}
	return Outcome::committed;
}

// Negative case only. Discard this entire system after a deliberately
// unacknowledged real commit. Never transfer its bodies to the clean trace.
template <class Fixture>
bool abandoned_tick() {
	Fixture fixture;
	auto &physics = fixture.physics;
	physics.SetGravity(JPH::Vec3::sZero());
	Steps steps(physics);
	FixedStep clock(10, 1);
	World world;
	fixture.ids[0] = fixture.sphere(2, 1);
	const std::array<JoltBinding, 1> bindings{ { { world.create(7, { 2, 1, 0 }), fixture.ids[0] } } };
	if (!world.alive(bindings[0].owner) || bindings[0].body.IsInvalid()) {
		return false;
	}
	{
		JoltStep step(world, clock, 640, physics, fixture.scratch, fixture.jobs);
		if (step.failed() || !clock.advance(10) || clock.begin_tick() != 1 ||
				!step.run_and_commit(world, bindings) || !steps.matches(1) || clock.completed() != 0) {
			return false;
		}
	}
	// Match the retained claim with a completed clock so neither an open
	// tick nor a mismatched count can explain a rejected new admission.
	auto matched = FixedStep::from_completed(10, 1, 1);
	if (!matched) {
		return false;
	}
	{
		JoltStep refused(world, *matched, 640, physics, fixture.scratch, fixture.jobs);
		if (!refused.failed() || !matched->advance(10) || matched->begin_tick() != 2 ||
				refused.run(bindings) || refused.run_and_commit(world, bindings) || !refused.failed()) {
			return false;
		}
	}
	const auto body = jolt_step_cases::sample(physics.system(), bindings[0].body);
	return steps.matches(1) && body && body->position == Vec3{ 2 + 1.0 / 64, 1, 0 } &&
			world.world_position(bindings[0].owner) == body->position && fixture.clear();
}

} // namespace egp::native_world_test::jolt_lifetime_cases

// Instantiate with jolt_smoke.cpp's Fixture inside its existing registration.
// No World scheduler, document graph or second Jolt registration is needed.
template <class Fixture>
bool run_jolt_lifetime_cases() {
	using namespace egp;
	using namespace egp::native_world_test::jolt_lifetime_cases;
	using egp::native_world_test::jolt_step_cases::check;
	using egp::native_world_test::jolt_step_cases::sample;

	if (!check(abandoned_tick<Fixture>(), "unacknowledged release must permanently fault its owner")) {
		return false;
	}

	Fixture fixture;
	auto &physics = fixture.physics;
	physics.SetGravity(JPH::Vec3::sZero());
	Steps steps(physics);
	FixedStep clock(10, 1);
	World world;
	fixture.ids[0] = fixture.sphere(2, 1);
	std::optional<JoltStep> rival;
	const JoltBinding first{ world.create(7, { 2, 1, 0 }), fixture.ids[0] };
	if (!check(world.alive(first.owner) && !first.body.IsInvalid() && physics.GetNumBodies() == 1 &&
					physics.GetBodyInterface().IsActive(first.body), "missing lifetime source body")) {
		return false;
	}
	{
		JoltStep step(world, clock, 640, physics, fixture.scratch, fixture.jobs);
		{
			JoltStep refused(world, clock, 640, physics, fixture.scratch, fixture.jobs);
			if (!check(!step.failed() && refused.failed(), "only one admission at the source barrier")) {
				return false;
			}
		}
		rival.emplace(world, clock, 640, physics, fixture.scratch, fixture.jobs);
		if (!check(rival->failed() && !step.failed(), "refused destructor released the active claim")) {
			return false;
		}
		const auto before = world.snapshot();
		const auto events = world.events();
		std::stop_source cancelled;
		if (!check(!step.failed() && clock.advance(25) && cancelled.request_stop() &&
						attempt(world, clock, step, steps, physics.system(), first, nullptr, cancelled.get_token()) == Outcome::cancelled,
					"cancel pending admission before consuming a tick")) {
			return false;
		}
		const auto unchanged = sample(physics.system(), first.body);
		if (!check(steps.matches(0) && unchanged && unchanged->position == Vec3{ 2, 1, 0 } &&
						unchanged->velocity == Vec3{ 1, 0, 0 } && world.snapshot() == before && world.events() == events &&
						clock.begun() == 0 && clock.completed() == 0 && clock.outstanding() == 2 && clock.remainder() == 5,
					"cancelled admission advanced state") ||
				!check(attempt(world, clock, step, steps, physics.system(), first, nullptr, {}, &*rival) == Outcome::committed &&
								clock.completed() == 1 && clock.begun() == 1 && clock.outstanding() == 1 && steps.matches(1),
						"source tick must step exactly once")) {
			return false;
		}
	}

	{
		const std::array<JoltBinding, 1> bindings{ first };
		FixedStep rewound(10, 1);
		JoltStep stale(world, rewound, 640, physics, fixture.scratch, fixture.jobs);
		if (!check(stale.failed() && rival->failed() && !rival->run(bindings) &&
						!rival->run_and_commit(world, bindings) && rival->failed() && steps.matches(1),
					"release revived a refusal or admitted a rewound clock")) {
			return false;
		}
	}
	rival.reset();
	clock.pause();
	if (!check(fixture.clear() && !sample(physics.system(), first.body) && world.restore({ { 7, 0, { -2, 1, 0 } } }) &&
					!world.alive(first.owner) && world.epoch() != first.owner.epoch && steps.matches(1),
				"replace the completed World after releasing its body")) {
		return false;
	}
	fixture.ids[0] = fixture.sphere(-2, 1);
	const JoltBinding second{ world.find(7), fixture.ids[0] };
	if (!check(world.alive(second.owner) && !second.body.IsInvalid() && second.body != first.body &&
					physics.GetNumBodies() == 1 && !sample(physics.system(), first.body),
				"replacement must own a fresh body and handle")) {
		return false;
	}
	{
		JoltStep step(world, clock, 640, physics, fixture.scratch, fixture.jobs);
		const std::array<JoltBinding, 1> bindings{ second };
		if (!check(!step.failed() && clock.advance(100) && !clock.begin_tick() &&
						!step.run_and_commit(world, bindings) && !step.failed() && steps.matches(1) &&
						clock.completed() == 1 && clock.outstanding() == 1 && clock.remainder() == 5,
					"paused replacement consumed debt or advanced physics")) {
			return false;
		}
		clock.resume();
		if (!check(clock.advance(0) &&
						attempt(world, clock, step, steps, physics.system(), second, &first, {}) == Outcome::committed,
					"reject each stale binding before stepping the replacement once")) {
			return false;
		}
	}
	return check(fixture.clear() && steps.matches(2) && clock.completed() == 2 && clock.begun() == 2 &&
					clock.scheduled() == 2 && !clock.outstanding() && clock.remainder() == 5,
			"two committed ticks, two real steps and no live bodies");
}
