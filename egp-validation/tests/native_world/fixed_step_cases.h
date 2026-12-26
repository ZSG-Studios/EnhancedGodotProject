#pragma once

#include "core/egp_world/fixed_step.h"
#include "core/egp_world/scheduler.h"

#include <array>
#include <cstddef>
#include <initializer_list>
#include <iostream>
#include <limits>
#include <vector>

namespace egp::fixed_step_test_detail {

using Count = FixedStep::Count;

inline bool expect(bool condition, const char *message) {
	if (!condition) {
		std::cerr << "native_world fixed step: " << message << '\n';
	}
	return condition;
}

inline bool at(const FixedStep &clock, Count scheduled, Count begun, Count completed,
		Count outstanding, Count remainder) {
	return clock.scheduled() == scheduled && clock.begun() == begun &&
			clock.completed() == completed && clock.outstanding() == outstanding &&
			clock.remainder() == remainder;
}

inline bool drain(FixedStep &clock, std::initializer_list<Count> ticks) {
	for (Count tick : ticks) {
		if (clock.begin_tick() != tick || !clock.complete_tick(tick)) {
			return false;
		}
	}
	return clock.begin_tick() == 0;
}

inline bool exact_ticks(std::size_t workers) {
	constexpr Count step = 15'625'000;
	FixedStep clock(step, 2);
	World world;
	Scheduler scheduler(workers);
	if (!expect(clock.valid() && clock.duration() == step && at(clock, 0, 0, 0, 0, 0),
				"1/64 second clock starts empty") ||
			!expect(scheduler.started() == workers, "start the requested scheduler pool") ||
			!expect(clock.advance(7'812'500) && clock.begin_tick() == 0 &&
							at(clock, 0, 0, 0, 0, 7'812'500) && world.size() == 0,
					"the first half-step schedules no tick")) {
		return false;
	}

	const std::array<Phase, 6> expected_phases{
		Phase::Collect, Phase::Prepare, Phase::Decide, Phase::Simulate, Phase::Finish, Phase::Publish,
	};
	for (Count tick : { Count{ 1 }, Count{ 2 } }) {
		if (!expect(clock.advance(tick == 1 ? 7'812'500 : 15'625'000) &&
							at(clock, tick, tick - 1, tick - 1, 1, 0) &&
							clock.begin_tick() == tick && at(clock, tick, tick, tick - 1, 1, 0),
					"elapsed input makes exactly one next tick eligible")) {
			return false;
		}

		std::vector<Phase> phases;
		std::vector<Job> jobs;
		bool publish_saw_commit = false;
		for (auto it = expected_phases.rbegin(); it != expected_phases.rend(); ++it) {
			const Phase phase = *it;
			jobs.push_back({ phase, 1, [&, phase](const Snapshot &view) {
				// Each phase has one job and the scheduler waits at each phase barrier.
				phases.push_back(phase);
				if (phase == Phase::Simulate) {
					return Commands{ Spawn{ { { tick, 0, {} } } } };
				}
				if (phase == Phase::Publish) {
					publish_saw_commit = view.size() == tick && view.back().id == tick;
				}
				return Commands{};
			} });
		}
		if (!expect(scheduler.run(world, jobs) && publish_saw_commit && world.alive(world.find(tick)) &&
							phases == std::vector<Phase>(expected_phases.begin(), expected_phases.end()),
					"each begun tick performs one Simulate commit followed by Publish") ||
				!expect(clock.complete_tick(tick) && clock.begin_tick() == 0 &&
								at(clock, tick, tick, tick, 0, 0),
						"acknowledge one real scheduler pass per tick")) {
			return false;
		}
	}

	scheduler.stop();
	return expect(scheduler.joined() == workers, "join scheduler workers after the exact-tick trace");
}

inline bool partition_and_catch_up() {
	FixedStep burst(10, 2);
	if (!expect(burst.advance(57) && drain(burst, { 1, 2 }) && at(burst, 5, 2, 2, 3, 7),
				"57 units accrue five ticks and a remainder while the first batch drains two") ||
			!expect(burst.advance(0) && drain(burst, { 3, 4 }) && at(burst, 5, 4, 4, 1, 7),
					"zero elapsed opens the next bounded catch-up batch") ||
			!expect(burst.advance(0) && drain(burst, { 5 }) && at(burst, 5, 5, 5, 0, 7),
					"catch-up preserves the fractional remainder") ||
			!expect(burst.advance(3) && drain(burst, { 6 }) && burst.advance(0) &&
							drain(burst, {}) && at(burst, 6, 6, 6, 0, 0),
					"the final three units finish tick six and zero elapsed creates no phantom tick")) {
		return false;
	}

	FixedStep partitioned(10, 2);
	for (Count tick = 1; tick <= 6; ++tick) {
		for (Count partial = 1; partial < 10; ++partial) {
			if (!expect(partitioned.advance(1) && drain(partitioned, {}) &&
								at(partitioned, tick - 1, tick - 1, tick - 1, 0, partial),
						"unit slices preserve the remainder until the tick boundary")) {
				return false;
			}
		}
		if (!expect(partitioned.advance(1) && drain(partitioned, { tick }) &&
							at(partitioned, tick, tick, tick, 0, 0),
					"unit slices yield the same ordered IDs and final counters as catch-up")) {
			return false;
		}
	}
	return true;
}

inline bool pause_and_resume() {
	FixedStep clock(10, 2);
	if (!expect(clock.advance(25) && clock.begin_tick() == 1 &&
						at(clock, 2, 1, 0, 2, 5) && clock.begin_tick() == 0 &&
						!clock.advance(10) && !clock.complete_tick(0) && !clock.complete_tick(2) &&
						at(clock, 2, 1, 0, 2, 5),
				"an in-flight tick blocks new work and rejects invalid acknowledgments without mutation")) {
		return false;
	}
	clock.pause();
	clock.pause();
	if (!expect(clock.paused() && !clock.advance(100) && clock.complete_tick(1) &&
						!clock.complete_tick(1) && clock.advance(100) && clock.begin_tick() == 0 &&
						at(clock, 2, 1, 1, 1, 5),
				"pause permits an in-flight commit and ignores elapsed input once idle")) {
		return false;
	}
	clock.resume();
	clock.resume();
	return expect(!clock.paused() && drain(clock, { 2 }) && at(clock, 2, 2, 2, 0, 5),
				  "resume uses the preserved budget to run tick two without a fresh advance") &&
			expect(clock.advance(5) && drain(clock, { 3 }) && at(clock, 3, 3, 3, 0, 0),
					"the preserved fractional time yields tick three at the original boundary");
}

inline bool limits() {
	FixedStep zero_duration(0, 1);
	FixedStep zero_batch(10, 0);
	if (!expect(!zero_duration.valid() && !zero_duration.advance(10) && drain(zero_duration, {}) &&
						!zero_batch.valid() && !zero_batch.advance(10) && drain(zero_batch, {}) &&
						at(zero_duration, 0, 0, 0, 0, 0) && at(zero_batch, 0, 0, 0, 0, 0),
				"zero duration and zero batch limit reject elapsed input without work")) {
		return false;
	}

	constexpr Count maximum = (std::numeric_limits<Count>::max)();
	FixedStep large_duration(maximum, 1);
	if (!expect(large_duration.advance(maximum - 1) && drain(large_duration, {}) &&
						at(large_duration, 0, 0, 0, 0, maximum - 1) &&
						large_duration.advance(maximum - 1) && drain(large_duration, { 1 }) &&
						at(large_duration, 1, 1, 1, 0, maximum - 2),
				"a remainder carry near the maximum duration neither overflows nor loses time")) {
		return false;
	}

	FixedStep full(1, 1);
	if (!expect(full.advance(maximum) && !full.advance(1) && at(full, maximum, 0, 0, maximum, 0) &&
						drain(full, { 1 }) && at(full, maximum, 1, 1, maximum - 1, 0) &&
						!full.advance(1) && drain(full, {}) && at(full, maximum, 1, 1, maximum - 1, 0),
				"whole-tick overflow preserves debt and cannot reset an exhausted batch")) {
		return false;
	}

	FixedStep carry_at_limit(2, 1);
	return expect(carry_at_limit.advance(maximum) && carry_at_limit.advance(maximum) &&
				  carry_at_limit.advance(1) && !carry_at_limit.advance(1) &&
				  at(carry_at_limit, maximum, 0, 0, maximum, 1) &&
				  drain(carry_at_limit, { 1 }) && at(carry_at_limit, maximum, 1, 1, maximum - 1, 1),
			"carry overflow preserves the saturated tick count, remainder and available batch budget");
}

} // namespace egp::fixed_step_test_detail

inline bool run_fixed_step_cases() {
	using namespace egp::fixed_step_test_detail;
	return exact_ticks(1) && exact_ticks(2) && partition_and_catch_up() && pause_and_resume() && limits();
}
