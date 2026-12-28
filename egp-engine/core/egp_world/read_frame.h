#pragma once

#include "component_store.h"
#include "fixed_step.h"
#include "scheduler.h"

#include <functional>
#include <map>
#include <memory>
#include <optional>
#include <vector>

namespace egp {

class CheckpointScene;
class WorldRuntime;

struct ReadOwner {
	StableId id;
	Handle handle;

	bool operator==(const ReadOwner &) const = default;
};

// Owned historical view. Capture between ticks with the scene's frozen schema.
// Only enabled rows are visible. A declared type with no enabled rows keeps
// its descriptor and yields an empty query. Later toggles do not change this
// frame or invalidate pointers into it while the frame is retained.
class ReadFrame {
public:
	using Ptr = std::shared_ptr<const ReadFrame>;

	// Requires the exact registry instance returned by scene.types().
	static Ptr capture(CheckpointScene &scene, const TypeRegistry &registry,
			const FixedStep &clock, const std::vector<TypeId> &reads);
	static Ptr capture(const WorldRuntime &runtime, const std::vector<TypeId> &reads);

	FixedStep::Count tick() const { return completed; }
	std::uint64_t epoch() const { return generation; }
	const TypeDescriptor *descriptor(TypeId type) const;
	const ComponentValue *find(ReadOwner owner, TypeId type) const;
	// Intersection in stable ID order. Invalid declarations return nullopt.
	std::optional<std::vector<ReadOwner>> query(const std::vector<TypeId> &required) const;

private:
	struct Column {
		TypeDescriptor type;
		std::vector<ComponentRow> rows;
	};

	ReadFrame(FixedStep::Count tick, std::uint64_t epoch) :
			completed(tick), generation(epoch) {}
	static Ptr collect(const World &world, const ComponentStore &store, const TypeRegistry &registry,
			const FixedStep &clock, const std::vector<TypeId> &reads);

	const FixedStep::Count completed;
	const std::uint64_t generation;
	std::map<TypeId, Column> columns;
};

struct ReadSystem {
	std::uint64_t producer;
	std::vector<TypeId> reads;
	std::vector<TypeId> writes;
	std::function<Commands(const ReadFrame &)> produce;
};

// One synchronous, dependency-free stage. Rebuild projections at each barrier.
// Reject foreign registries before dispatch, even for built-in reads.
// Producers may only read their frame and return ordinary scheduler commands.
[[nodiscard]] bool run_read_stage(CheckpointScene &scene, const TypeRegistry &registry,
		const FixedStep &clock, Scheduler &scheduler, Phase phase, std::vector<ReadSystem> systems);

} // namespace egp
