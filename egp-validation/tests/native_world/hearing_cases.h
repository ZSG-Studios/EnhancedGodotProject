#pragma once

#include "core/egp_world/hearing.h"
#include "core/egp_world/physics_participant.h"
#include "core/egp_world/world_runtime.h"

#include <algorithm>
#include <memory>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::hearing_cases {

using Count = FixedStep::Count;
using Status = HearingStatus;
using Result = std::optional<std::vector<HearingObservation>>;
enum class Route { Boundary, Shared, Miss, Failed };

struct Trace {
	const Hearing *live = nullptr;
	Count calls = 0;
};

// The behavior slot is private to Standalone. Borrow the public post-graph
// callback for this fixture only. No solver, pose writes or clock changes.
class Batch final : public PhysicsParticipant {
	Trace &trace;
	Route route;
	std::unique_ptr<Hearing> query;
	std::vector<HearingPulse> initial;
	std::vector<HearingPulse> staged;

public:
	Batch(Trace &state, Route scenario) : trace(state), route(scenario) {}
	~Batch() override { trace.live = nullptr; }

	bool bind(const World &world, const FixedStep &clock) override {
		const std::vector<HearingListener> listeners{
			{ 20, world.find(20), 7, 5.0, 1 },
			{ 70, world.find(70), 7, 5.0, 2 },
		};
		query = Hearing::bind(world, clock, listeners, route == Route::Shared ? 2 : 3);
		if (!query || query->completed()) {
			return false;
		}
		trace.live = query.get();
		const auto emitter = world.find(90);
		initial.push_back({ 1, 4, 90, emitter, 6 });
		if (route != Route::Miss) {
			initial.push_back({ 1, 9, 90, emitter, 7 });
		}
		// Stage before the graph retires this generation and reuses its slot.
		staged.push_back({ 2, 1, 90, emitter, 7 });
		return true;
	}

	bool commit(World &world, Count tick) override {
		if (++trace.calls != tick) {
			return false;
		}
		if (tick == 1) {
			if (!world.alive(world.find(103)) || !query->observe(initial)) {
				return false;
			}
		} else if (tick == 2) {
			const auto old = staged.front().emitter;
			const auto next = world.find(91);
			if (world.alive(old) || !world.alive(next) || next.slot != old.slot || next.epoch != old.epoch ||
					next.generation == old.generation || !query->observe(staged)) {
				return false;
			}
		} else if (tick == 3) {
			// 89 is locally at the origin but outside the radius in world space.
			const std::vector<HearingPulse> pulses{
				{ tick, 2, 89, world.find(89), 7 },
				{ tick, 3, 91, world.find(91), 7 },
			};
			if (!query->observe(pulses)) {
				return false;
			}
		} else {
			return false;
		}
		return !query->completed();
	}
};

inline RuntimeConfig settings(Route route) {
	RuntimeConfig config;
	config.workers = 2;
	config.duration = 10;
	config.max_ticks_per_batch = 2;
	config.scene = {
		{ 20, 0, {} }, { 40, 0, { 12, 0, 0 } }, { 70, 0, {} },
		{ 89, 40, {} }, { 90, 40, { -9, 4, 0 } },
	};
	config.systems = {
		{ { Phase::Simulate, 1, [route](const Snapshot &rows) {
			if (route == Route::Failed) {
				return Commands{ Destroy{ 999 } };
			}
			const auto present = [&](StableId id) {
				return std::any_of(rows.begin(), rows.end(), [id](const Record &row) { return row.id == id; });
			};
			if (!present(103)) {
				return Commands{ Spawn{ { { 103, 0, {} } } } };
			}
			return present(90) ? Commands{ Destroy{ 90 }, Spawn{ { { 91, 40, { -9, 4, 0 } } } } } : Commands{};
		} }, {}, {}, {} },
	};
	return config;
}

inline bool pair(const Result &rows, Count tick, Handle a, Handle b, Status first, Status second,
		std::size_t examined, std::optional<HearingPulse> hit = {}) {
	return rows && *rows == std::vector<HearingObservation>{
		{ tick, 20, a, first, 1, std::nullopt },
		{ tick, 70, b, second, examined, hit },
	};
}

inline bool exercise(Route route, bool batched = false) {
	Trace trace;
	WorldRuntime runtime;
	if (!runtime.start(settings(route)) || !runtime.attach_physics(std::make_unique<Batch>(trace, route)) ||
			!trace.live || !runtime.world() || !runtime.clock()) {
		return false;
	}
	if (route == Route::Failed) {
		return !runtime.advance(10) && trace.calls == 0 && !trace.live && !runtime.running() &&
				!runtime.world() && !runtime.clock() && !runtime.advance(10);
	}
	const auto &world = *runtime.world();
	const auto a = world.find(20), b = world.find(70), old = world.find(90);
	if (world.world_position(old) != Vec3{ 3, 4, 0 } || world.world_position(world.find(89)) != Vec3{ 12, 0, 0 }) {
		return false;
	}
	Result first;
	const HearingPulse hit{ 1, 9, 90, old, 7 };
	if (!batched) {
		if (!runtime.advance(10) || trace.calls != 1 || runtime.clock()->completed() != 1) {
			return false;
		}
		first = trace.live->completed();
		if (route == Route::Shared) {
			return pair(first, 1, a, b, Status::Truncated, Status::Truncated, 1);
		}
		if (route == Route::Miss) {
			return pair(first, 1, a, b, Status::Miss, Status::Miss, 1);
		}
		if (!pair(first, 1, a, b, Status::Truncated, Status::Hit, 2, hit)) {
			return false;
		}
	}
	if (!runtime.advance(batched ? 20 : 10) || trace.calls != 2 || runtime.clock()->completed() != 2 ||
			!pair(trace.live->completed(), 2, a, b, Status::Miss, Status::Miss, 1)) {
		return false;
	}
	const auto replacement = world.find(91);
	if (world.world_position(replacement) != Vec3{ 3, 4, 0 } || !runtime.advance(10) ||
			trace.calls != 3 || runtime.clock()->completed() != 3) {
		return false;
	}
	const auto third = trace.live->completed();
	runtime.stop();
	return !trace.live && !runtime.world() && (batched || pair(first, 1, a, b, Status::Truncated, Status::Hit, 2, hit)) &&
			pair(third, 3, a, b, Status::Truncated, Status::Hit, 2, HearingPulse{ 3, 3, 91, replacement, 7 });
}

} // namespace egp::native_world_test::hearing_cases

inline bool run_hearing_cases() {
	namespace cases = egp::native_world_test::hearing_cases;
	return cases::exercise(cases::Route::Boundary) && cases::exercise(cases::Route::Shared) &&
			cases::exercise(cases::Route::Miss) && cases::exercise(cases::Route::Boundary, true) &&
			cases::exercise(cases::Route::Failed);
}
