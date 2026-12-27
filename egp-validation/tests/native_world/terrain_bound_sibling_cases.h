#pragma once

#include "core/egp_world/restored_sequence.h"
#include "standalone_sequence_cases.h"

#include <cstddef>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::terrain_bound_sibling_cases {

namespace fixture = behavior_sequence_cases;
namespace live = standalone_sequence_cases;

struct Pair {
	WorldCheckpoint checkpoint;
	Handle slow;
	Handle fast;
	BehaviorSequenceState first;
	BehaviorSequenceState second;
};

inline std::optional<Pair> capture(CheckpointScene &scene, const documents::CookedScene &product) {
	auto &world = scene.world();
	if (!world.spawn_batch(product.get()->scene)) {
		return {};
	}
	const auto temporary = world.create(200);
	if (!world.alive(temporary) || !world.destroy(temporary)) {
		return {};
	}
	const auto slow = world.find(20);
	const auto fast = world.find(70);
	FixedStep clock(10, 2);
	Scheduler pool(1);
	auto first = BehaviorSequence::bind(world, clock, product, slow, fixture::right, 1, fast);
	auto second = BehaviorSequence::bind(world, clock, product, fast, fixture::left, 2);
	if (!first || !second || !clock.advance(10) || clock.begin_tick() != 1 ||
			!pool.run(world, { { Phase::Simulate, 1, [](const Snapshot &) { return Commands{}; } } }) ||
			first->tick() != SequenceStatus::Running || second->tick() != SequenceStatus::Running ||
			!clock.complete_tick(1)) {
		return {};
	}
	// Direct captures have separate image owners even when both players use the same World.
	const auto a = BehaviorSequenceState::capture(*first);
	const auto b = BehaviorSequenceState::capture(*second);
	const auto image = scene.capture(clock.completed());
	if (!a || !b || !image || image->records != product.get()->scene ||
			image->retired_ids != std::vector<StableId>{ 200 } || a->tick() != 1 || b->tick() != 1 ||
			a->next != 1 || a->open != std::vector<std::size_t>{ 0 } ||
			b->next != 2 || b->open != std::vector<std::size_t>{ 0, 1 }) {
		return {};
	}
	return Pair{ *image, slow, fast, *a, *b };
}

inline bool clean(const FixedStep &clock, FixedStep::Count tick) {
	return clock.valid() && !clock.paused() && clock.duration() == 10 && !clock.remainder() &&
			clock.scheduled() == tick && clock.begun() == tick && clock.completed() == tick;
}

inline bool observed(const RestoredSequence &view, Handle slow, Handle fast, FixedStep::Count tick) {
	const auto a = view.sequence(20);
	const auto b = view.sequence(70);
	return a && b && a->actor == slow && b->actor == fast && a->last_tick == tick && b->last_tick == tick &&
			a->status == SequenceStatus::Running && b->status == SequenceStatus::Running &&
			a->trace == live::Trace(live::slow.begin(), live::slow.begin() + (tick == 1 ? 1 : 2)) &&
			b->trace == live::Trace(live::fast.begin(), live::fast.begin() + (tick == 1 ? 2 : 6));
}

enum class Trial { Plain, Bound, Mixed };

inline bool attach(TypeRegistry &types, const documents::CookedScene &product, const Pair &plain,
		const Pair &bound, Trial trial) {
	const auto &source = trial == Trial::Plain ? plain : bound;
	const auto &image = source.checkpoint;
	const auto destination = terrain::GeneratorBinding::make(terrain::current_identity());
	auto clock = FixedStep::from_completed(10, 2, image.tick);
	if (!destination || !clock || !clean(*clock, 1)) {
		return false;
	}
	const auto *original = clock.get();
	std::size_t jobs = 0;
	std::vector<TickSystem> systems{
		{ Phase::Simulate, 1, [&jobs](const TickInput &) {
			++jobs;
			return Commands{};
		}, {}, {}, {} },
	};
	auto runtime = trial == Trial::Plain
			? RestoredRuntime::create(types, image, clock, 1, std::move(systems))
			: RestoredRuntime::create_bound(types, *destination, image, clock, 1, std::move(systems));
	if (!runtime || clock || &runtime->clock() != original || !clean(runtime->clock(), 1) || jobs ||
			!runtime->world() || !runtime->components() || runtime->capture() != image) {
		return false;
	}
	const auto &world = *runtime->world();
	const auto slow = world.find(20);
	const auto fast = world.find(70);
	if (world.generator() != image.generator || world.events() != std::vector<Event>{ { EventKind::Restored, 0, 0 } } ||
			!world.alive(slow) || !world.alive(fast) || world.epoch() <= plain.fast.epoch ||
			world.epoch() <= bound.fast.epoch || world.alive(plain.slow) || world.alive(plain.fast) ||
			world.alive(bound.slow) || world.alive(bound.fast)) {
		return false;
	}

	// The two checked trials differ only in the second invocation, after actor 20 matches.
	const auto &second = trial == Trial::Mixed ? plain.second : source.second;
	const auto view = RestoredSequence::attach(*runtime, product, {
			{ 20, fixture::right, source.first, 70 }, { 70, fixture::left, second } });
	if (jobs || &runtime->clock() != original || !clean(runtime->clock(), 1)) {
		return false;
	}
	if (trial == Trial::Mixed) {
		return !view && !runtime->running() && !runtime->world() && !runtime->components() && !runtime->tags() &&
				!runtime->capture() && !runtime->advance(10) && !jobs && clean(runtime->clock(), 1);
	}
	if (!view || !observed(*view, slow, fast, 1) || runtime->capture() != image || !runtime->advance(10)) {
		return false;
	}
	auto expected = image;
	expected.tick = 2;
	return jobs == 1 && clean(runtime->clock(), 2) && observed(*view, slow, fast, 2) && runtime->capture() == expected;
}

inline bool exercise() {
	TypeRegistry types;
	const auto product = fixture::cook(fixture::Shape::Ordered);
	const auto binding = terrain::GeneratorBinding::make(terrain::current_identity());
	if (!types.freeze() || !product || !product->get() || !binding) {
		return false;
	}
	std::optional<Pair> plain, bound;
	{
		CheckpointScene a(types), b(types, *binding);
		plain = capture(a, *product);
		bound = capture(b, *product);
	}
	if (!plain || !bound || plain->checkpoint.generator) {
		return false;
	}
	auto expected = plain->checkpoint;
	expected.generator = terrain::current_identity();
	if (bound->checkpoint != expected) {
		return false;
	}
	const bool control = attach(types, *product, *plain, *bound, Trial::Plain);
	const bool matched = attach(types, *product, *plain, *bound, Trial::Bound);
	const bool rejected = attach(types, *product, *plain, *bound, Trial::Mixed);
	return control && matched && rejected;
}

} // namespace egp::native_world_test::terrain_bound_sibling_cases

inline bool run_terrain_bound_sibling_cases() {
	return egp::native_world_test::terrain_bound_sibling_cases::exercise();
}
