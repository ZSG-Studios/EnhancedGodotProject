#pragma once

#include "component_snapshot.h"
#include "tag_snapshot.h"
#include "world.h"

#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>
#include <vector>

namespace egp {

class WorldRuntime;

struct WorldCheckpoint {
	std::uint64_t tick = 0;
	Snapshot records;
	ComponentSnapshot components;
	// Reserved stable IDs only. Cell ownership and reload tickets are separate.
	std::vector<StableId> retired_ids{};
	// Absent only for scenes without a tag declaration policy.
	std::optional<TagSnapshot> tags{};
	// Absent for a plain World. Restore requires the receiver's own selection.
	std::optional<terrain::GeneratorIdentity> generator{};

	bool operator==(const WorldCheckpoint &) const = default;
};

// Coordinator only, between completed ticks. The registry must outlive this
// owner. Reacquire all borrowed references and handles after a successful swap.
class CheckpointScene {
public:
	explicit CheckpointScene(TypeRegistry &registry, std::uint32_t generation_limit = UINT32_MAX);
	explicit CheckpointScene(TypeRegistry &registry, terrain::GeneratorBinding binding, std::uint32_t generation_limit = UINT32_MAX);
	CheckpointScene(const CheckpointScene &) = delete;
	CheckpointScene &operator=(const CheckpointScene &) = delete;

	// The same registry governs every replacement state.
	const TypeRegistry &types() const noexcept { return registry; }
	World &world() { return active->world; }
	ComponentStore &components() { return active->components.store(); }

	// One successful configuration per scene. Restore uses this same policy.
	[[nodiscard]] bool configure_tags(const std::vector<TagId> &ids, std::size_t capacity);
	SparseTags *tags() { return active->tags ? &active->tags->store() : nullptr; }
	const SparseTags *tags() const { return active->tags ? &active->tags->store() : nullptr; }

	// The caller supplies the committed tick, including zero for initial state.
	std::optional<WorldCheckpoint> capture(std::uint64_t completed_tick) const;
	[[nodiscard]] bool restore(const WorldCheckpoint &saved, std::uint64_t expected_tick);
	// Historical identity only. This does not advance a clock.
	std::optional<std::uint64_t> restored_tick() const { return active->tick; }

private:
	struct State {
		World world;
		ComponentState components;
		std::unique_ptr<TagState> tags; // Release the declaration before its World.
		std::optional<std::uint64_t> tick;

		State(TypeRegistry &types, std::uint32_t limit) :
				world(limit), components(world, types) {}
		State(TypeRegistry &types, terrain::GeneratorBinding binding, std::uint32_t limit) :
				world(binding, limit), components(world, types) {}
	};

	TypeRegistry &registry;
	const std::uint32_t generation_limit;
	std::unique_ptr<State> active;
};

// Borrow only between runtime calls. The result owns its records.
std::optional<WorldCheckpoint> capture_runtime_checkpoint(const WorldRuntime &runtime);

} // namespace egp
