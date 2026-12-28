#include "jolt_participant.h"

#include <Jolt/Physics/Body/BodyLock.h>

#include <algorithm>
#include <utility>

namespace egp {

JoltParticipant::JoltParticipant(JoltStepOwner &p_owner, JPH::TempAllocator &p_allocator, JPH::JobSystem &p_jobs,
		FixedStep::Count units_per_second, std::vector<JoltRoot> expected, std::vector<JoltBinding> p_bindings) :
		owner(p_owner), allocator(p_allocator), jobs(p_jobs), units(units_per_second),
		roots(std::move(expected)), bindings(std::move(p_bindings)) {}

bool JoltParticipant::bind(const World &world, const FixedStep &clock) {
	if (attempted) {
		return false;
	}
	attempted = true;
	if (!clock.valid() || clock.begun() != clock.completed() || !units || roots.empty() ||
			roots.size() != bindings.size() || roots.size() > world.size() || roots.size() != owner.GetNumBodies()) {
		return false;
	}

	std::sort(roots.begin(), roots.end(), [](const JoltRoot &a, const JoltRoot &b) { return a.id < b.id; });
	std::sort(bindings.begin(), bindings.end(), [&](const JoltBinding &a, const JoltBinding &b) {
		return world.id(a.owner) < world.id(b.owner);
	});
	epoch = world.epoch();
	if (!verified(world, std::nullopt)) {
		return false;
	}
	step.emplace(world, clock, units, owner, allocator, jobs);
	if (step->failed()) {
		step.reset();
		return false;
	}
	bound = &world;
	timer = &clock;
	committed = clock.completed();
	return true;
}

bool JoltParticipant::verified(const World &world, std::optional<documents::Cell> removed) const {
	if (world.epoch() != epoch || roots.size() != bindings.size() || owner.GetNumBodies() != roots.size()) {
		return false;
	}
	StableId previous = 0;
	bool found = false;
	for (std::size_t i = 0; i < roots.size(); ++i) {
		const auto &root = roots[i];
		const auto &binding = bindings[i];
		if (root.id <= previous || binding.body.IsInvalid()) {
			return false;
		}
		previous = root.id;
		// Unique expected IDs and the body's own tag also exclude duplicate
		// BodyIDs. Count equality then rules out unlisted physical bodies.
		JPH::BodyLockRead lock(owner.GetBodyLockInterface(), binding.body);
		if (!lock.SucceededAndIsInBroadPhase()) {
			return false;
		}
		const auto &body = lock.GetBody();
		if (body.GetUserData() != root.id || !body.IsRigidBody() || !body.IsDynamic()) {
			return false;
		}
		if (removed && root.cell == *removed) {
			if (world.alive(binding.owner) || world.find(root.id) != Handle{}) {
				return false;
			}
			found = true;
			continue;
		}
		if (world.find(root.id) != binding.owner || world.id(binding.owner) != root.id || world.parent(binding.owner) != Handle{}) {
			return false;
		}
		const auto position = body.GetPosition();
		const auto rotation = body.GetRotation();
		if (world.local_position(binding.owner) != Vec3{ position.GetX(), position.GetY(), position.GetZ() } ||
				rotation.GetX() != 0 || rotation.GetY() != 0 || rotation.GetZ() != 0 ||
				(rotation.GetW() != 1 && rotation.GetW() != -1)) {
			return false;
		}
	}
	return !removed || found;
}

bool JoltParticipant::commit(World &world, FixedStep::Count tick) {
	frame.reset();
	if (!step || stopped) {
		return false;
	}
	stopped = true;
	if (&world != bound || timer->completed() != committed || tick != timer->begun() ||
			tick <= committed || tick - committed != 1 || !verified(world, std::nullopt)) {
		return false;
	}
	auto result = step->run_and_commit(world, bindings);
	if (!result || result->epoch != epoch || result->tick != tick || result->poses.size() != roots.size() ||
			!verified(world, std::nullopt)) {
		return false;
	}
	for (std::size_t i = 0; i < roots.size(); ++i) {
		const auto &pose = result->poses[i];
		if (pose.id != roots[i].id || world.local_position(bindings[i].owner) != pose.position) {
			return false;
		}
	}
	frame = std::move(result);
	committed = tick;
	stopped = false;
	return true;
}

bool JoltParticipant::barrier() const {
	return step && !step->failed() && timer->begun() == committed && timer->completed() == committed;
}

bool JoltParticipant::retire(std::optional<documents::Cell> cell) {
	if (!barrier() || !verified(*bound, cell)) {
		return false;
	}
	// All read locks are gone before any mutation. Keep the exclusive step
	// through the last count and stale-ID check, even during destruction.
	auto &bodies = owner.GetBodyInterface();
	std::size_t remaining = bindings.size();
	std::size_t kept = 0;
	for (std::size_t i = 0; i < bindings.size(); ++i) {
		if (cell && roots[i].cell != *cell) {
			roots[kept] = roots[i];
			bindings[kept++] = bindings[i];
			continue;
		}
		const auto id = bindings[i].body;
		bodies.RemoveBody(id);
		bodies.DestroyBody(id);
		--remaining;
		{
			JPH::BodyLockRead lock(owner.GetBodyLockInterface(), id);
			if (lock.Succeeded()) {
				return false;
			}
		}
		if (owner.GetNumBodies() != remaining) {
			return false;
		}
	}
	roots.resize(kept);
	bindings.resize(kept);
	return verified(*bound, std::nullopt);
}

bool JoltParticipant::retire_removed(documents::Cell cell) {
	frame.reset();
	if (!step || stopped) {
		return false;
	}
	stopped = true;
	if (!retire(cell)) {
		return false;
	}
	stopped = false;
	return true;
}

JoltParticipant::~JoltParticipant() {
	if (step && !stopped) {
		stopped = true;
		if (!retire(std::nullopt)) {
			// Do not guess which bodies can be destroyed. The coordinator
			// checks the owner count before reuse or terminal shutdown.
			return;
		}
	}
}

} // namespace egp
