#include "tick_schedule.h"

#include <utility>

namespace egp {

bool start_tick_schedule(WorldRuntime &runtime, RuntimeConfig config, std::vector<TickSystem> systems) {
	if (config.systems.size() > SystemGraph::max_systems ||
			systems.size() > SystemGraph::max_systems - config.systems.size()) {
		return false;
	}

	config.systems.reserve(config.systems.size() + systems.size());
	for (TickSystem &system : systems) {
		if (!system.produce) {
			return false;
		}

		// Each graph node runs exactly once on every successful tick. A
		// failed tick closes the runtime, so no skipped node can fall behind
		// on a later dispatch. Keep the ordinal local to this persistent job:
		// workers never share a counter or borrow the coordinator's clock.
		auto produce = [callback = std::move(system.produce), delta = config.duration,
							   tick = FixedStep::Count{ 0 }](const Snapshot &view) mutable {
			return callback(TickInput{ ++tick, delta, view });
		};
		config.systems.push_back({
				{ system.phase, system.producer, std::move(produce) },
				std::move(system.reads),
				std::move(system.writes),
				std::move(system.after),
		});
	}
	return runtime.start(std::move(config));
}

} // namespace egp
