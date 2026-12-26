#pragma once

#include "core/egp_world/level_transition.h"
#include "core/egp_world/runtime_restore.h"

#include <array>
#include <iostream>
#include <memory>
#include <vector>

namespace egp::native_world_test::level_handoff_cases {

inline bool check(bool condition, const char *message) {
	if (!condition) {
		std::cerr << "native_world level handoff: " << message << '\n';
	}
	return condition;
}

inline documents::Draft draft(documents::Instance instance, Vec3 position) {
	using namespace documents;
	const Pin pin{ Doc{ 1 }, 1 };
	return Draft(Scene{ pin, instance, {
		{ pin, { { Object{ 1 }, {}, position, "root" } }, {} },
	} });
}

inline bool paused_at_one(const FixedStep &clock) {
	return clock.paused() && clock.duration() == 10 && clock.begun() == 1 &&
			clock.completed() == 1 && clock.scheduled() == 2 && clock.outstanding() == 1 &&
			clock.remainder() == 5;
}

inline bool exercise(std::size_t workers) {
	TypeRegistry registry;
	const TypeDescriptor tag{ 10, "handoff.tag", 1, ValueKind::StableId };
	if (!check(registry.register_type(tag) == RegistrationResult::Added && registry.freeze(), "freeze schema")) {
		return false;
	}
	auto timer = std::make_unique<FixedStep>(10, 2);
	const FixedStep *identity = timer.get();
	const ComponentSnapshot source_rows{ { tag, { { 1, StableId{ 11 } } } } };
	const ComponentSnapshot target_rows{ { tag, { { 1, StableId{ 22 } } } } };
	const Snapshot target_records{ { 1, 0, { 7, 0, 0 } } };
	std::optional<WorldCheckpoint> saved;
	Handle old_root, published_root;
	std::size_t old_calls = 0;
	{
		LevelTransition levels(registry, *timer);
		const auto source = draft(documents::Instance{ 1 }, { 2, 0, 0 });
		const auto target = draft(documents::Instance{ 2 }, { 7, 0, 0 });
		const documents::Cell cell{ 1 };
		const auto first = levels.prepare(source, { cell }, source_rows);
		if (!check(first && levels.publish(first) && levels.world(), "publish source")) {
			return false;
		}
		old_root = levels.world()->find(1);
		Scheduler pool(workers);
		const std::vector<Job> jobs{
			{ Phase::Simulate, 1, [&](const Snapshot &) {
				++old_calls;
				return Commands{ Spawn{ { { 99, 1, {} } } } };
			} },
		};
		if (!check(timer->advance(25) && timer->begin_tick() == 1 &&
							pool.run(*levels.world(), jobs) && timer->complete_tick(1),
					"commit one scheduled tick on the actual source World")) {
			return false;
		}
		timer->pause();
		const auto before = levels.capture();
		const auto cancelled = levels.prepare(target, { cell }, target_rows);
		if (!check(before && before->tick == 1 && before->components == source_rows &&
							levels.world()->alive(old_root) && levels.world()->alive(levels.world()->find(99)) &&
							cancelled && levels.cancel(cancelled) && !levels.publish(cancelled) &&
							levels.capture() == before && levels.world()->find(1) == old_root &&
							paused_at_one(*timer) && old_calls == 1,
					"cancel preserves the committed source, handles and undrained clock")) {
			return false;
		}

		pool.stop();
		const auto next = levels.prepare(target, { cell }, target_rows);
		if (!check(pool.started() == workers && pool.joined() == workers && next && next != cancelled &&
							!levels.publish(cancelled) && levels.publish(next) && !levels.publish(next) &&
							levels.instance() == documents::Instance{ 2 } && levels.cells()->active(cell),
					"join source workers before publishing exactly one replacement")) {
			return false;
		}
		published_root = levels.world()->find(1);
		saved = levels.capture();
		if (!check(saved && *saved == WorldCheckpoint{ 1, target_records, target_rows } &&
							levels.world()->alive(published_root) && !levels.world()->alive(old_root) &&
							published_root.epoch != old_root.epoch && paused_at_one(*timer),
					"capture only destination rows in the published epoch")) {
			return false;
		}
	} // End every level and clock borrow before moving the clock into the runtime.

	auto invalid = *saved;
	invalid.components.front().rows.front().owner = 99;
	if (!check(!RestoredRuntime::create(registry, invalid, timer, workers, {}) &&
						timer.get() == identity && paused_at_one(*timer) && old_calls == 1,
				"bad owner rejects handoff without consuming the clock")) {
		return false;
	}

	// Each worker writes a separate trace. Submit producers in reverse order.
	using Call = std::array<FixedStep::Count, 2>;
	std::array<std::vector<Call>, 2> calls;
	std::vector<Snapshot> inputs;
	auto runtime = RestoredRuntime::create(registry, *saved, timer, workers, {
		{ Phase::Simulate, 2, [&](const TickInput &input) {
			calls[1].push_back({ input.tick, input.delta });
			return Commands{ Spawn{ { { input.tick * 10 + 2, 1, {} } } } };
		}, {}, {}, {} },
		{ Phase::Simulate, 1, [&](const TickInput &input) {
			calls[0].push_back({ input.tick, input.delta });
			inputs.push_back(input.snapshot);
			return Commands{ Spawn{ { { input.tick * 10 + 1, 1, {} } } } };
		}, {}, {}, {} },
	});
	if (!check(runtime && runtime->running() && !timer && &runtime->clock() == identity &&
						runtime->advance(100) && paused_at_one(runtime->clock()) &&
						runtime->capture() == saved && calls[0].empty() && calls[1].empty(),
				"transfer the exact paused clock without dispatch or accumulating elapsed time")) {
		return false;
	}
	const Handle restored = runtime->world()->find(1);
	if (!check(runtime->world()->alive(restored) && !runtime->world()->alive(old_root) &&
						!runtime->world()->alive(published_root) && restored.epoch != published_root.epoch &&
						restored.epoch != old_root.epoch &&
						runtime->components()->find(restored, tag.id) == ComponentValue{ StableId{ 22 } },
				"bind the target component to a fresh runtime handle")) {
		return false;
	}

	runtime->resume();
	WorldCheckpoint expected = *saved;
	std::vector<Event> events{ { EventKind::Restored, 0, 0 } };
	std::vector<Call> expected_calls;
	std::vector<Snapshot> expected_inputs;
	for (StableId tick : { 2, 3 }) {
		expected_inputs.push_back(expected.records);
		expected_calls.push_back({ tick, 10 });
		expected.tick = tick;
		for (StableId id : { tick * 10 + 1, tick * 10 + 2 }) {
			expected.records.push_back({ id, 1, {} });
			events.push_back({ EventKind::Created, id, 1 });
		}
		if (!check(runtime->advance(tick == 2 ? 0 : 5) && runtime->capture() == expected &&
							runtime->world()->events() == events && inputs == expected_inputs &&
							calls[0] == expected_calls && calls[1] == expected_calls && old_calls == 1 &&
							runtime->clock().outstanding() == 0 && runtime->clock().remainder() == (tick == 2 ? 5u : 0u),
					"dispatch debt then fractional carry once in producer order without an old tick")) {
			return false;
		}
	}
	return true;
}

} // namespace egp::native_world_test::level_handoff_cases

inline bool run_level_handoff_cases() {
	using namespace egp::native_world_test::level_handoff_cases;
	return exercise(1) && exercise(2);
}
