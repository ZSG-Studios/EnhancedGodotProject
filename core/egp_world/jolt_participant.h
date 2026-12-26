#pragma once

#include "documents.h"
#include "jolt_step.h"
#include "runtime_restore.h"

namespace egp {

// Coordinator-supplied active cell membership. Only listed roots have bodies.
struct JoltRoot {
	documents::Cell cell;
	StableId id;
};

// Opt-in, serialized and non-reentrant. The physical owner, jobs and allocator
// outlive all activations. Each binding names an added dynamic rigid body with
// user data equal to its stable ID. Bind takes ownership only on success.
// On abandoned ticks or unverified teardown the coordinator must discard the
// system and clean up remaining bodies under exclusive shutdown.
class JoltParticipant final : public PhysicsParticipant {
public:
	JoltParticipant(JoltStepOwner &owner, JPH::TempAllocator &allocator, JPH::JobSystem &jobs,
			FixedStep::Count units_per_second, std::vector<JoltRoot> expected, std::vector<JoltBinding> bindings);
	~JoltParticipant() override;
	JoltParticipant(const JoltParticipant &) = delete;
	JoltParticipant &operator=(const JoltParticipant &) = delete;

	[[nodiscard]] bool bind(const World &world, const FixedStep &clock) override;
	[[nodiscard]] bool commit(World &world, FixedStep::Count tick) override;
	// Only after successful unload at a completed barrier. A failure is terminal.
	[[nodiscard]] bool retire_removed(documents::Cell cell);
	// Borrow until the next commit, retirement or destruction.
	[[nodiscard]] const JoltFrame *last_frame() const { return frame ? &*frame : nullptr; }

private:
	bool barrier() const;
	bool verified(const World &world, std::optional<documents::Cell> removed) const;
	bool retire(std::optional<documents::Cell> cell);

	JoltStepOwner &owner;
	JPH::TempAllocator &allocator;
	JPH::JobSystem &jobs;
	const FixedStep::Count units;
	std::vector<JoltRoot> roots;
	std::vector<JoltBinding> bindings;
	const World *bound = nullptr;
	const FixedStep *timer = nullptr;
	std::uint64_t epoch = 0;
	FixedStep::Count committed = 0;
	bool attempted = false;
	bool stopped = false;
	std::optional<JoltFrame> frame;
	std::optional<JoltStep> step;
};

} // namespace egp
