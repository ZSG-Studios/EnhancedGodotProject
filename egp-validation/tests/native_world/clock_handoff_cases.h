#pragma once

#include "core/egp_world/level_transition.h"
#include "core/egp_world/runtime_restore.h"

#include <array>
#include <cstddef>
#include <iostream>
#include <memory>
#include <optional>
#include <vector>

namespace egp::native_world_test::clock_handoff_cases {

inline bool check(bool condition, const char *message) {
	if (!condition) {
		std::cerr << "native_world clock handoff: " << message << '\n';
	}
	return condition;
}

struct Call {
	FixedStep::Count tick;
	FixedStep::Count delta;
	Snapshot records;

	bool operator==(const Call &) const = default;
};

// Same-stage producers own separate vectors. Only inspect after the barrier.
using Trace = std::array<std::vector<Call>, 4>;

inline documents::Draft make_level(documents::Instance instance, Vec3 local) {
	using namespace documents;
	const Pin pin{ Doc{ 1 }, 1 };
	return Draft(Scene{ pin, instance, {
		{ pin, { { Object{ 1 }, {}, local, "root" } }, {} },
	} });
}

inline bool exercise(std::size_t workers, Trace &trace) {
	TypeRegistry registry;
	const TypeDescriptor tag{ 41, "clock.tag", 1, ValueKind::StableId };
	if (!check(registry.register_type(tag) == RegistrationResult::Added && registry.freeze(), "freeze schema")) {
		return false;
	}
	auto clock = std::make_unique<FixedStep>(10, 2);
	const auto *identity = clock.get();
	const ComponentSnapshot rows{ { tag, { { 1, StableId{ 17 } } } } };
	const Snapshot records{ { 1, 0, { 2, 0, 0 } }, { 2, 1, {} } };
	std::optional<WorldCheckpoint> saved;
	Handle source_root;
	{
		LevelTransition levels(registry, *clock);
		const auto source = make_level(documents::Instance{ 1 }, { 2, 0, 0 });
		const auto replacement = make_level(documents::Instance{ 2 }, { 8, 0, 0 });
		const documents::Cell cell{ 1 };
		const auto first = levels.prepare(source, { cell }, rows);
		if (!check(first && levels.publish(first) && levels.world(), "publish source")) {
			return false;
		}
		source_root = levels.world()->find(1);
		Scheduler pool(workers);
		if (!check(clock->advance(27) && clock->begin_tick() == 1 &&
							pool.run(*levels.world(), { { Phase::Prepare, 1, [](const Snapshot &) {
								return Commands{ Spawn{ { { 2, 1, {} } } } };
							} } }) && clock->complete_tick(1), "commit a source tick with debt and fraction")) {
			return false;
		}
		pool.stop();
		clock->pause();
		const auto before = levels.capture();
		const auto events = levels.world()->events();
		const auto cancelled = levels.prepare(replacement, { cell });
		if (!check(before && before->tick == 1 && before->records == records && before->components == rows &&
							cancelled && levels.cancel(cancelled), "cancel an overlapping-ID destination")) {
			return false;
		}
		const auto retry = levels.prepare(replacement, { cell });
		if (!check(retry && retry != cancelled && !levels.cancel(cancelled) && !levels.publish(cancelled) &&
							levels.cancel(retry) && !levels.publish(retry) && levels.instance() == documents::Instance{ 1 } &&
							levels.world()->find(1) == source_root && levels.world()->events() == events &&
							levels.cells()->active(cell) && levels.capture() == before,
					"stale cancellation cannot consume a new request or replace the source")) {
			return false;
		}
		saved = before;
	}

	// The cancelled destination never becomes the input to the resumed tick.
	auto runtime = RestoredRuntime::create(registry, *saved, clock, workers, {
		{ Phase::Prepare, 2, [&](const TickInput &input) {
			trace[1].push_back({ input.tick, input.delta, input.snapshot });
			return Commands{ Spawn{ { { 4, 1, {} } } } };
		}, {}, {}, {} },
		{ Phase::Prepare, 1, [&](const TickInput &input) {
			trace[0].push_back({ input.tick, input.delta, input.snapshot });
			return Commands{ Spawn{ { { 3, 1, {} } } } };
		}, {}, {}, {} },
		{ Phase::Simulate, 3, [&](const TickInput &input) {
			trace[2].push_back({ input.tick, input.delta, input.snapshot });
			return Commands{ Destroy{ 1 } }; // A parent with live children cannot be destroyed.
		}, {}, {}, { 1, 2 } },
		{ Phase::Publish, 4, [&](const TickInput &input) {
			trace[3].push_back({ input.tick, input.delta, input.snapshot });
			return Commands{};
		}, {}, {}, { 3 } },
	});
	if (!check(runtime && runtime->running() && !clock && &runtime->clock() == identity &&
						runtime->clock().paused() && runtime->clock().begun() == 1 && runtime->clock().completed() == 1 &&
						runtime->clock().scheduled() == 2 && runtime->clock().remainder() == 7 &&
						runtime->capture() == saved && runtime->world() && runtime->components() &&
						!runtime->world()->alive(source_root) && trace == Trace{},
				"transfer only the cancelled-transition source and its paused clock")) {
		return false;
	}
	const auto restored = runtime->world()->find(1);
	if (!check(runtime->components()->find(restored, tag.id) == ComponentValue{ StableId{ 17 } },
				"source tag binds to the new handle before dispatch")) {
		return false;
	}

	runtime->resume();
	Snapshot staged = records;
	staged.push_back({ 3, 1, {} });
	staged.push_back({ 4, 1, {} });
	Trace expected;
	expected[0].push_back({ 2, 10, records });
	expected[1].push_back({ 2, 10, records });
	expected[2].push_back({ 2, 10, staged });
	const auto closed = [&] {
		const auto &timer = runtime->clock();
		return !runtime->running() && !runtime->world() && !runtime->components() && !runtime->capture() &&
				&timer == identity && timer.begun() == 2 && timer.completed() == 1 && timer.scheduled() == 2 &&
				timer.outstanding() == 1 && timer.remainder() == 7 && trace == expected;
	};
	return check(!runtime->advance(0) && closed(), "failed first resumed tick hides partial state and skips Publish") &&
			check(!runtime->advance(10) && closed(), "terminal dispatch cannot consume time or retry the tick");
}

} // namespace egp::native_world_test::clock_handoff_cases

inline bool run_clock_handoff_cases() {
	using namespace egp::native_world_test::clock_handoff_cases;
	Trace serial, parallel;
	return exercise(1, serial) && exercise(2, parallel) &&
			check(serial == parallel, "one and two workers observe identical cancellation and failure traces");
}
