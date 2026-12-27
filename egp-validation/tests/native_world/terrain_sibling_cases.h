#pragma once

#include "behavior_sequence_cases.h"
#include "core/egp_world/restored_sequence.h"
#include "core/egp_world/sequence_capture.h"

#include <cstddef>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::terrain_sibling_cases {

namespace fixture = behavior_sequence_cases;

inline std::optional<SequenceCapture> siblings() {
	const auto product = fixture::cook(fixture::Shape::Ordered);
	RuntimeConfig config;
	config.duration = 10;
	config.max_ticks_per_batch = 1;
	config.workers = 1;
	config.systems = { { { Phase::Simulate, 1, [](const Snapshot &) { return Commands{}; } }, {}, {}, {} } };
	Standalone source;
	if (!product || !product->get() || !source.start_cooked_with_sequences(*product, std::move(config),
				{ { 70, 2 }, { 20, 1, 70 } }) || !source.advance(10)) {
		return {};
	}
	return source.capture_sequences();
}

struct Independent {
	BehaviorSequenceState state;
	Handle original;
};

inline std::optional<Independent> capture(CheckpointScene &scene, const SequenceCapture &batch,
		const WorldCheckpoint &expected) {
	auto &world = scene.world();
	if (!world.spawn_batch(batch.product().get()->scene)) {
		return {};
	}
	const auto actor = world.find(70);
	FixedStep clock(10, 1);
	Scheduler pool(1);
	auto player = BehaviorSequence::bind(world, clock, batch.product(), actor, fixture::left, 2);
	if (!player || !clock.advance(10) || clock.begin_tick() != 1 ||
			!pool.run(world, { { Phase::Simulate, 1, [](const Snapshot &) { return Commands{}; } } }) ||
			player->tick() != SequenceStatus::Running || !clock.complete_tick(1) ||
			scene.capture(clock.completed()) != expected) {
		return {};
	}
	const auto state = BehaviorSequenceState::capture(*player);
	const auto &second = batch.rows()[1].state;
	if (!state || state->tick() != 1 || state->next != second.next || state->open != second.open) {
		return {};
	}
	return Independent{ *state, actor };
}

inline bool clean(const FixedStep &clock) {
	return clock.valid() && !clock.paused() && clock.duration() == 10 && clock.begun() == 1 &&
			clock.scheduled() == 1 && clock.completed() == 1 && clock.remainder() == 0;
}

inline bool observe(TypeRegistry &types, const SequenceCapture &batch, const Independent *replacement,
		bool expect_refusal) {
	auto rows = batch.rows();
	// Actor 20 validates first in stable ID order. Only actor 70's saved invocation changes.
	if (replacement) {
		rows[1].state = replacement->state;
	}
	std::size_t jobs = 0;
	auto runtime = RestoredRuntime::from_checkpoint(types, batch.checkpoint(), 10, 1, 1,
			{ { Phase::Simulate, 1, [&jobs](const TickInput &) {
				++jobs;
				return Commands{};
			}, {}, {}, {} } });
	if (!runtime || !runtime->world() || !runtime->components() || runtime->capture() != batch.checkpoint() ||
			!clean(runtime->clock()) || jobs != 0) {
		return false;
	}
	const auto *world = runtime->world();
	const auto slow = world->find(20);
	const auto fast = world->find(70);
	if (!world->alive(slow) || !world->alive(fast) || world->generator() ||
			world->events() != std::vector<Event>{ { EventKind::Restored, 0, 0 } } ||
			(replacement && (world->epoch() <= replacement->original.epoch || world->alive(replacement->original)))) {
		return false;
	}
	const auto view = RestoredSequence::attach(*runtime, batch.product(), rows);
	if (jobs != 0 || !clean(runtime->clock())) {
		return false;
	}
	if (expect_refusal) {
		return !view && !runtime->running() && !runtime->world() && !runtime->components() && !runtime->capture();
	}
	if (!view || !runtime->running() || runtime->world() != world || runtime->capture() != batch.checkpoint()) {
		return false;
	}
	const auto first = view->sequence(20);
	const auto second = view->sequence(70);
	using Trace = std::vector<SequenceObservationEvent>;
	return first && second && first->actor == slow && second->actor == fast &&
			first->status == SequenceStatus::Running && second->status == SequenceStatus::Running &&
			first->last_tick == 1 && second->last_tick == 1 &&
			first->trace == Trace{ { 1, SequenceEvent::Entered, "start", 0 } } &&
			second->trace == Trace{ { 1, SequenceEvent::Entered, "start", 0 }, { 1, SequenceEvent::Entered, "zeta", 1 } };
}

inline bool exercise() {
	TypeRegistry types;
	const auto binding = terrain::GeneratorBinding::make(terrain::current_identity());
	const auto batch = siblings();
	if (!types.freeze() || !binding || !batch || batch->checkpoint().generator || batch->checkpoint().tick != 1 ||
			batch->duration() != 10 || batch->max_ticks_per_batch() != 1 || batch->rows().size() != 2) {
		return false;
	}
	const auto &rows = batch->rows();
	if (rows[0].actor != 20 || rows[0].target != 70 || rows[0].state.next != 1 ||
			rows[1].actor != 70 || rows[1].target || rows[1].state.next != 2) {
		return false;
	}
	std::optional<Independent> equal, foreign;
	{
		CheckpointScene plain(types), bound(types, *binding);
		auto expected = batch->checkpoint();
		expected.generator = terrain::current_identity();
		equal = capture(plain, *batch, batch->checkpoint());
		foreign = capture(bound, *batch, expected);
	}
	if (!equal || !foreign) {
		return false;
	}
	const bool shared = observe(types, *batch, nullptr, false);
	const bool independent = observe(types, *batch, &*equal, false);
	const bool mixed = observe(types, *batch, &*foreign, true);
	return shared && independent && mixed;
}

} // namespace egp::native_world_test::terrain_sibling_cases

inline bool run_terrain_sibling_cases() {
	return egp::native_world_test::terrain_sibling_cases::exercise();
}
