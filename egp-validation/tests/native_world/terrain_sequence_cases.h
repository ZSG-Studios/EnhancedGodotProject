#pragma once

#include "sequence_resume_cases.h"
#include "core/egp_world/checkpoint.h"

#include <cstddef>
#include <initializer_list>
#include <optional>
#include <vector>

namespace egp::native_world_test::terrain_sequence_cases {

namespace base = sequence_resume_cases;

struct Donor {
	WorldCheckpoint checkpoint;
	BehaviorSequenceState continuation;
	Handle actor;
	Handle target;
};

inline std::optional<Donor> capture(CheckpointScene &scene, const documents::CookedScene &product, Scheduler &pool) {
	FixedStep clock(10, 1);
	auto &world = scene.world();
	if (!product.get() || !world.spawn_batch(product.get()->scene)) {
		return {};
	}
	const auto actor = world.find(70);
	const auto target = world.find(20);
	const auto temporary = world.create(91);
	if (!world.alive(temporary) || !world.destroy(temporary)) {
		return {};
	}
	auto player = BehaviorSequence::bind(world, clock, product, actor, base::actor, 2, target);
	if (!player || !base::step(world, clock, pool, *player, 1, SequenceStatus::Running)) {
		return {};
	}
	const auto state = BehaviorSequenceState::capture(*player);
	const auto image = scene.capture(clock.completed());
	if (!state || !image || state->tick() != 1 || state->next != 2 || state->open != std::vector<std::size_t>{ 0, 1 } ||
			image->tick != state->tick() || image->records != product.get()->scene ||
			image->retired_ids != std::vector<StableId>{ 91 }) {
		return {};
	}
	return Donor{ *image, *state, actor, target };
}

enum class CrossResume { InvalidControl, Accepted, Refused };

inline CrossResume observe(CheckpointScene &receiver, const Donor &matching, const Donor &other,
		const documents::CookedScene &product, Scheduler &pool) {
	auto clock = FixedStep::from_completed(10, 1, 1);
	if (!clock || !receiver.restore(matching.checkpoint, clock->completed()) || receiver.restored_tick() != 1 ||
			receiver.capture(1) != matching.checkpoint) {
		return CrossResume::InvalidControl;
	}
	auto &world = receiver.world();
	const auto actor = world.find(70);
	const auto target = world.find(20);
	if (!world.alive(actor) || !world.alive(target) || world.generator() != matching.checkpoint.generator ||
			world.events() != std::vector<Event>{ { EventKind::Restored, 0, 0 } }) {
		return CrossResume::InvalidControl;
	}
	for (const auto *donor : { &matching, &other }) {
		if (world.epoch() <= donor->actor.epoch || world.alive(donor->actor) || world.alive(donor->target)) {
			return CrossResume::InvalidControl;
		}
	}

	// Keep the receiver, handles, clock and cook fixed. Only swap the detached continuation.
	const bool accepted = other.continuation.resume(world, *clock, product, actor, base::actor, target) != nullptr;
	auto player = matching.continuation.resume(world, *clock, product, actor, base::actor, target);
	if (!player || player->actor() != actor || player->status() != SequenceStatus::Running ||
			player->last_tick() != 1 || player->trace().size() != 2 || receiver.capture(1) != matching.checkpoint ||
			!base::step(world, *clock, pool, *player, 2, SequenceStatus::Running) || player->trace().size() != 6 ||
			player->trace()[2] != SequenceTrace{ 2, SequenceEvent::Entered, "leaf", 2 } ||
			!base::step(world, *clock, pool, *player, 3, SequenceStatus::Succeeded) || player->trace().size() != 10 ||
			player->trace().back() != SequenceTrace{ 3, SequenceEvent::Succeeded, "start", 0 }) {
		return CrossResume::InvalidControl;
	}
	return accepted ? CrossResume::Accepted : CrossResume::Refused;
}

struct Observations {
	CrossResume bound_to_plain = CrossResume::InvalidControl;
	CrossResume plain_to_bound = CrossResume::InvalidControl;
};

inline Observations exercise() {
	TypeRegistry types;
	const auto product = base::cook(false);
	const auto binding = terrain::GeneratorBinding::make(terrain::current_identity());
	if (!types.freeze() || !product || !product->get() || !binding) {
		return {};
	}
	Scheduler pool(2);
	std::optional<Donor> plain, bound;
	{
		CheckpointScene first(types), second(types, *binding);
		plain = capture(first, *product, pool);
		bound = capture(second, *product, pool);
	}
	if (!plain || !bound || plain->checkpoint.generator) {
		return {};
	}
	auto expected = plain->checkpoint;
	expected.generator = terrain::current_identity();
	const auto selected = terrain::GeneratorBinding::make(terrain::current_identity());
	if (bound->checkpoint != expected || !selected) {
		return {};
	}
	CheckpointScene ordinary(types), checked(types, *selected);
	return { observe(ordinary, *plain, *bound, *product, pool),
		observe(checked, *bound, *plain, *product, pool) };
}

} // namespace egp::native_world_test::terrain_sequence_cases

inline bool run_terrain_sequence_cases() {
	using egp::native_world_test::terrain_sequence_cases::CrossResume;
	const auto result = egp::native_world_test::terrain_sequence_cases::exercise();
	return result.bound_to_plain == CrossResume::Refused && result.plain_to_bound == CrossResume::Refused;
}
