#pragma once

#include "jolt_lifetime_cases.h"
#include "restored_transfer_cases.h"

#include "core/egp_world/jolt_participant.h"

#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include <Jolt/Physics/Collision/Shape/SphereShape.h>

#include <array>
#include <memory>
#include <utility>

namespace egp::native_world_test::jolt_restored_cases {

using restored_transfer_cases::draft;
using restored_transfer_cases::east;
using restored_transfer_cases::paused;
using restored_transfer_cases::west;

inline bool exists(const JoltStepOwner &owner, JPH::BodyID id) {
	return !id.IsInvalid() && JPH::BodyLockRead(owner.GetBodyLockInterface(), id).Succeeded();
}

// Keep only an ID for emergency shutdown. A bound participant owns normal
// retirement. Reclaim a surviving body only after every borrower is gone.
template <class Fixture>
struct Shutdown {
	Fixture &fixture;
	JPH::BodyID id{};

	~Shutdown() {
		if (exists(fixture.physics, id)) {
			fixture.ids[0] = id;
		}
	}
};

inline JPH::BodyID add_root(JoltStepOwner &owner) {
	// Only west is physical. The east placement shares its authored origin.
	JPH::BodyCreationSettings body(new JPH::SphereShape(0.5f), JPH::RVec3(2, 0, 0),
			JPH::Quat::sIdentity(), JPH::EMotionType::Dynamic, 0);
	body.mUserData = 10;
	body.mAllowedDOFs = JPH::EAllowedDOFs::TranslationX | JPH::EAllowedDOFs::TranslationY | JPH::EAllowedDOFs::TranslationZ;
	body.mLinearVelocity = JPH::Vec3(1, 0, 0);
	body.mLinearDamping = body.mAngularDamping = 0;
	body.mAllowSleeping = false;
	body.mOverrideMassProperties = JPH::EOverrideMassProperties::CalculateInertia;
	body.mMassPropertiesOverride.mMass = 1;
	return owner.GetBodyInterface().CreateAndAddBody(body, JPH::EActivation::Activate);
}

inline bool moved(const World &world, const JoltStepOwner &owner, JPH::BodyID id, const JoltFrame *frame,
		FixedStep::Count tick) {
	const auto body = jolt_step_cases::sample(owner.system(), id);
	const Vec3 expected{ 2 + 1.0 / 64, 0, 0 };
	return frame && frame->epoch == world.epoch() && frame->tick == tick && frame->poses.size() == 1 &&
			frame->poses.front().id == 10 && frame->poses.front().position == expected &&
			body && body->position == expected && body->velocity == Vec3{ 1, 0, 0 } &&
			world.world_position(world.find(10)) == expected && world.local_position(world.find(11)) == Vec3{ 0, 3, 0 } &&
			world.world_position(world.find(11)) == Vec3{ expected.x, 3, 0 };
}

template <class Fixture>
bool exercise(std::size_t workers, bool remove_root) {
	TypeRegistry registry;
	const TypeDescriptor tag{ 10, "transfer.tag", 1, ValueKind::StableId };
	if (registry.register_type(tag) != RegistrationResult::Added || !registry.freeze()) {
		return false;
	}
	Fixture fixture;
	auto &owner = fixture.physics;
	owner.SetGravity(JPH::Vec3::sZero());
	jolt_lifetime_cases::Steps steps(owner);
	Shutdown<Fixture> shutdown{ fixture };
	auto clock = std::make_unique<FixedStep>(10, 1);
	const FixedStep *identity = clock.get();
	const Snapshot east_only{ { 12, 0, { 2, 0, 0 } }, { 13, 12, { 0, 3, 0 } } };
	const Snapshot both{ { 10, 0, { 2, 0, 0 } }, { 11, 10, { 0, 3, 0 } }, east_only[0], east_only[1] };
	const std::vector<JoltRoot> roots{ { west, 10 } };
	JoltBinding retired{};
	Handle published;
	std::optional<WorldCheckpoint> target;
	{
		LevelTransition levels(registry, *clock);
		const auto first = levels.prepare(draft(documents::Instance{ 7 }), { east });
		if (!first || !levels.publish(first) || !levels.cells() || !levels.world() || !levels.components()) {
			return false;
		}
		std::optional<WorldCheckpoint> saved;
		{
			auto &cells = *levels.cells();
			auto &world = *levels.world();
			const auto cancelled = cells.prepare(west);
			if (!cancelled || !cells.cancel(cancelled) || cells.activate(cancelled) || cells.active(west) ||
					world.snapshot() != east_only || owner.GetNumBodies() || !steps.matches(0)) {
				return false;
			}
			const auto fresh = cells.prepare(west);
			if (!fresh || fresh == cancelled || cells.activate(cancelled) || !cells.activate(fresh)) {
				return false;
			}
			const auto member = cells.member(10);
			if (!member || member->cell != west || member->placed_root != 10 || world.snapshot() != both ||
					!levels.components()->insert(world.find(12), tag.id, StableId{ 71 })) {
				return false;
			}
			shutdown.id = add_root(owner);
			retired = { world.find(10), shutdown.id };
			JoltParticipant source(owner, fixture.scratch, fixture.jobs, 640, roots, { retired });
			if (retired.body.IsInvalid() || !source.bind(world, *clock) || source.last_frame()) {
				return false;
			}
			Snapshot input;
			Scheduler pool(workers);
			const Job read{ Phase::Simulate, 1, [&](const Snapshot &view) {
				input = view;
				return Commands{};
			} };
			if (!clock->advance(25) || clock->begin_tick() != 1 || !pool.run(world, { read }) ||
					input != both || !source.commit(world, 1) || !steps.matches(1) ||
					!moved(world, owner, retired.body, source.last_frame(), 1) || !clock->complete_tick(1)) {
				return false;
			}
			clock->pause();
			pool.stop();
			if (pool.started() != workers || pool.joined() != workers || !paused(*clock) ||
					!cells.deactivate(west) || cells.active(west) || world.alive(retired.owner) ||
					!exists(owner, retired.body) || !source.retire_removed(west) || source.last_frame() ||
					exists(owner, retired.body) || owner.GetNumBodies() || !steps.matches(1)) {
				return false;
			}
			saved = levels.capture();
			if (saved != WorldCheckpoint{ 1, east_only, { { tag, { { 12, StableId{ 71 } } } } }, { 10, 11 } } ||
					world.events() != std::vector<Event>{ { EventKind::Created, 12, 0 }, { EventKind::Created, 13, 12 },
							{ EventKind::Created, 10, 0 }, { EventKind::Created, 11, 10 },
							{ EventKind::Destroyed, 11, 10 }, { EventKind::Destroyed, 10, 0 } }) {
				return false;
			}
		}
		CheckpointScene donor(registry);
		if (!donor.restore(*saved, clock->completed()) || donor.capture(1) != saved ||
				donor.world().create(10) != Handle{} || !donor.components().insert(donor.world().find(13), tag.id, StableId{ 73 })) {
			return false;
		}
		const auto live = donor.capture(1);
		auto expected = *saved;
		expected.components.front().rows.push_back({ 13, StableId{ 73 } });
		if (live != expected) {
			return false;
		}
		const auto next = draft(documents::Instance{ 8 });
		const auto cancelled = levels.prepare(next, { east, west }, live->components);
		if (!cancelled || !levels.cancel(cancelled) || levels.publish(cancelled) || levels.capture() != saved ||
				owner.GetNumBodies() || !steps.matches(1)) {
			return false;
		}
		const auto ticket = levels.prepare(next, { east, west }, live->components);
		if (!ticket || ticket == cancelled || levels.publish(cancelled) || !levels.publish(ticket) ||
				!levels.world() || !levels.cells() || !levels.cells()->active(west) || !paused(*clock)) {
			return false;
		}
		target = levels.capture();
		published = levels.world()->find(10);
		const auto member = levels.cells()->member(10);
		if (!member || member->cell != west || !levels.world()->alive(published) || levels.world()->alive(retired.owner) ||
				target != WorldCheckpoint{ 1, both, live->components } || !steps.matches(1) || owner.GetNumBodies()) {
			return false;
		}
	}

	std::array<std::vector<Snapshot>, 2> inputs;
	std::vector<Snapshot> after;
	const auto producer = [&](std::size_t index) {
		return TickSystem{ Phase::Simulate, index, [&, index](const TickInput &input) {
			inputs[index - 1].push_back(input.snapshot);
			if (remove_root) {
				return index == 1 ? Commands{ Destroy{ 11 }, Destroy{ 10 } } : Commands{};
			}
			return Commands{ Spawn{ { { 20 + index, 12, {} } } } };
		}, {}, {}, {} };
	};
	auto runtime = RestoredRuntime::create(registry, *target, clock, workers, {
		producer(2), producer(1),
		{ Phase::Publish, 3, [&](const TickInput &input) {
			after.push_back(input.snapshot);
			return Commands{};
		}, {}, {}, {} },
	});
	if (!runtime || clock || &runtime->clock() != identity || !runtime->world() || !paused(runtime->clock())) {
		return false;
	}
	const World &world = *runtime->world();
	const Handle current = world.find(10);
	if (!world.alive(current) || world.alive(published) || world.alive(retired.owner) ||
			current.epoch == published.epoch || current.epoch == retired.owner.epoch) {
		return false;
	}
	shutdown.id = add_root(owner);
	const auto body = shutdown.id;
	if (body.IsInvalid() || body == retired.body || exists(owner, retired.body)) {
		return false;
	}
	for (const JoltBinding stale : { JoltBinding{ retired.owner, body }, JoltBinding{ current, retired.body } }) {
		JoltParticipant rejected(owner, fixture.scratch, fixture.jobs, 640, roots, { stale });
		if (rejected.bind(world, runtime->clock()) || rejected.last_frame() || !steps.matches(1)) {
			return false;
		}
	}
	auto participant = std::make_unique<JoltParticipant>(owner, fixture.scratch, fixture.jobs, 640,
			roots, std::vector<JoltBinding>{ { current, body } });
	const auto *active = participant.get();
	if (!runtime->attach_physics(std::move(participant)) || !runtime->advance(100) || !paused(runtime->clock()) ||
			active->last_frame() || runtime->capture() != target || !inputs[0].empty() || !inputs[1].empty() ||
			!after.empty() || owner.GetNumBodies() != 1 || !steps.matches(1)) {
		return false;
	}
	runtime->resume();
	const bool advanced = runtime->advance(0);
	auto expected = *target;
	expected.records.push_back({ 21, 12, {} });
	expected.records.push_back({ 22, 12, {} });
	if (inputs[0] != std::vector<Snapshot>{ both } || inputs[1] != inputs[0] ||
			after != std::vector<Snapshot>{ remove_root ? east_only : expected.records }) {
		return false;
	}
	if (remove_root) {
		// Failure destroyed the participant. Do not access active or world.
		const auto unchanged = jolt_step_cases::sample(owner.system(), body);
		if (advanced || runtime->running() || runtime->capture() || runtime->world() || runtime->advance(0) ||
				runtime->clock().begun() != 2 || runtime->clock().completed() != 1 || !steps.matches(1) ||
				!unchanged || unchanged->position != Vec3{ 2, 0, 0 }) {
			return false;
		}
		runtime.reset();
		// The abandoned tick leaves exactly the restored body for terminal
		// shutdown. Recheck its identity after the last runtime borrow ends.
		if (owner.GetNumBodies() != 1 || exists(owner, retired.body)) {
			return false;
		}
		{
			JPH::BodyLockRead survivor(owner.GetBodyLockInterface(), body);
			if (!survivor.SucceededAndIsInBroadPhase() || survivor.GetBody().GetUserData() != 10) {
				return false;
			}
		}
		fixture.ids[0] = body;
		return fixture.clear() && !exists(owner, body) && !exists(owner, retired.body) && steps.matches(1);
	}
	expected.tick = 2;
	expected.records.front().local.x += 1.0 / 64;
	if (!advanced || !runtime->running() || !steps.matches(2) || !moved(world, owner, body, active->last_frame(), 2) ||
			!runtime->advance(0) || !steps.matches(2) ||
			runtime->capture() != expected || runtime->clock().completed() != 2 || runtime->clock().outstanding() ||
			runtime->clock().remainder() != 5 || world.events() != std::vector<Event>{
					{ EventKind::Restored, 0, 0 }, { EventKind::Created, 21, 12 }, { EventKind::Created, 22, 12 } }) {
		return false;
	}
	runtime.reset();
	return !exists(owner, body) && !owner.GetNumBodies() && steps.matches(2);
}

} // namespace egp::native_world_test::jolt_restored_cases

template <class Fixture>
bool run_jolt_restored_cases() {
	using egp::native_world_test::jolt_restored_cases::exercise;
	using egp::native_world_test::jolt_step_cases::check;
	const bool serial = check(exercise<Fixture>(1, false), "restored Jolt handoff with one worker");
	const bool parallel = check(exercise<Fixture>(2, false), "restored Jolt handoff with two workers");
	const bool removed = check(exercise<Fixture>(2, true), "removed root must stop before the restored step");
	return serial && parallel && removed;
}
