#pragma once

#include "transform.h"

#include <cstdint>
#include <vector>

namespace egp {

// Capture the approved dynamic roots before stepping. Never look up a new
// handle by stable ID to make an old result fit a newer World.
struct PhysicsPoseOwner {
	StableId id;
	Handle owner;
};

struct PhysicsPose {
	StableId id;
	Vec3 position;
	Quaternion rotation;
	Vec3 scale{ 1, 1, 1 };
};

struct PhysicsPoseFrame {
	std::uint64_t epoch;
	std::uint64_t tick;
	std::vector<PhysicsPose> poses;
};

// Exclusive completed-step barrier. The producer validates physics body
// identities. The coordinator owns tick sequencing. Empty matched lists
// are a no-op. Success preserves the epoch, handles and structural journal.
[[nodiscard]] bool replace_physics_frame(World &world, std::uint64_t expected_tick,
		const std::vector<PhysicsPoseOwner> &owners, const PhysicsPoseFrame &frame);

} // namespace egp
