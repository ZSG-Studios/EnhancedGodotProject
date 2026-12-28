#pragma once

#include "world_runtime.h"

#include <functional>

namespace egp {

// Borrowed for one producer invocation. Copy records needed after the stage.
struct TickInput {
	const FixedStep::Count tick; // One-based index of the begun tick.
	const FixedStep::Count delta; // Integer units of RuntimeConfig::duration.
	const Snapshot &snapshot;
};

struct TickSystem {
	Phase phase;
	std::uint64_t producer;
	std::function<Commands(const TickInput &)> produce;
	std::vector<TypeId> reads;
	std::vector<TypeId> writes;
	std::vector<std::uint64_t> after;
};

// Append typed producers to the runtime's existing declarations and start it.
// Only WorldRuntime may drive these jobs: one dispatch per begun tick, no retry.
[[nodiscard]] bool start_tick_schedule(WorldRuntime &runtime, RuntimeConfig config, std::vector<TickSystem> systems);

} // namespace egp
