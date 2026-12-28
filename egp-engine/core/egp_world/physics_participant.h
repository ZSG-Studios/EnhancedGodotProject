#pragma once

#include "fixed_step.h"

namespace egp {

class World;

// Synchronous coordinator callbacks. Do not reenter the runtime. The bound
// read-only references live through destruction. Mutable access is scoped to
// commit for pose publication only. Never retain it or advance the clock.
class PhysicsParticipant {
public:
	virtual ~PhysicsParticipant() = default;
	virtual bool bind(const World &world, const FixedStep &clock) = 0;
	virtual bool commit(World &world, FixedStep::Count tick) = 0;
};

} // namespace egp
