#pragma once

#include "core/egp_world/behavior_sequence_state.h"
#include "core/egp_world/scheduler.h"

#include <algorithm>
#include <map>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::sequence_resume_cases {

using namespace documents;
using Status = SequenceStatus;
using Event = SequenceEvent;

inline constexpr Instance instance{ 7 };
inline const Key root{ instance, {}, Object{ 1 } };
inline const Key actor{ instance, { Placement{ 10 } }, Object{ 3 } };

// Two supported definitions with identical bindings and activation rows.
// Only the order of the root sequence's edges changes.
inline std::optional<CookedScene> cook(bool reversed) {
	const Pin entry{ Doc{ 101 }, 1 }, prefab{ Doc{ 103 }, 1 };
	const SceneTreeId tree{ "behavior" };
	const SceneSequenceId start{ "start" };
	SceneRoles roles{
		{ { actor, "actor", SceneNodeRole::behavior_player, tree },
			{ root, "scene", SceneNodeRole::scene_root, {} } },
		{ { tree, start, {}, {} } },
		{ { SceneSequenceId{ "leaf" }, {}, {} },
			{ SceneSequenceId{ "alpha" }, { "leaf" }, {} },
			{ start, { "zeta", "alpha" }, {} },
			{ SceneSequenceId{ "zeta" }, { "leaf" }, {} } },
	};
	if (reversed) {
		auto &edges = roles.sequences[2].child_ids;
		std::swap(edges[0], edges[1]);
	}
	const Key target{ instance, {}, Object{ 2 } };
	Scene scene{ entry, instance, {
		{ entry, { { root.object, {}, {}, "Root" }, { target.object, root.object, { 1, 0, 0 }, "Target" } },
			{ { Placement{ 10 }, prefab, root.object, Cell{ 1 } } } },
		{ prefab, { { actor.object, {}, { 0, 1, 0 }, "Actor" } }, {} },
	}, std::move(roles) };
	auto draft = Draft::rehydrate(std::move(scene), { { root, 40 }, { actor, 70 }, { target, 20 } }, {}, 70);
	if (!draft) {
		return {};
	}
	const History history(std::move(*draft));
	return cook_entry(history, CookSelection(history, history.revision(), entry, instance, root, 40,
			{ { root, 40 }, { actor, 70 } }));
}

inline bool step(World &world, FixedStep &clock, Scheduler &scheduler, BehaviorSequence &player,
		FixedStep::Count tick, Status expected, bool retire_target = false) {
	return clock.advance(10) && clock.begin_tick() == tick &&
			scheduler.run(world, {
				{ Phase::Simulate, 1, [retire_target](const Snapshot &) {
					return retire_target ? Commands{ Destroy{ 20 } } : Commands{};
				} },
			}) && player.tick() == expected && player.last_tick() == tick && clock.complete_tick(tick);
}

inline bool same_progress(const BehaviorSequence &original, const BehaviorSequence &resumed) {
	return original.status() == resumed.status() && original.last_tick() == resumed.last_tick() &&
			std::equal(original.trace().begin(), original.trace().end(), resumed.trace().begin(), resumed.trace().end());
}

inline bool fork_and_resume() {
	World original;
	FixedStep clock(10, 1);
	Scheduler scheduler(2);
	auto product = cook(false);
	if (!product || !product->get() || !original.spawn_batch(product->get()->scene)) {
		return false;
	}
	const auto old_actor = original.find(70);
	const auto old_target = original.find(20);
	auto player = BehaviorSequence::bind(original, clock, *product, old_actor, actor, 2, old_target);
	if (!player || !step(original, clock, scheduler, *player, 1, Status::Running)) {
		return false;
	}
	const auto saved = BehaviorSequenceState::capture(*player);
	if (!saved || saved->tick() != 1 || saved->next != 2 || saved->open != std::vector<std::size_t>{ 0, 1 } ||
			saved->resume(original, clock, *product, old_actor, actor, old_target)) {
		return false;
	}

	const auto rows = original.snapshot();
	const auto retired = original.retired_ids();
	World restored;
	const auto epoch = restored.epoch();
	auto resumed_clock = FixedStep::from_completed(10, 1, saved->tick());
	auto fresh = cook(false);
	const auto reordered = cook(true);
	if (!resumed_clock || !fresh || !reordered || !fresh->get() || !reordered->get() ||
			fresh->get() == product->get() || fresh->get()->scene != rows || reordered->get()->scene != rows ||
			!restored.spawn_batch(rows) || restored.snapshot() != rows ||
			saved->resume(restored, *resumed_clock, *fresh, restored.find(70), actor, restored.find(20)) ||
			!restored.restore_checkpoint(rows, retired) || restored.epoch() == epoch ||
			restored.epoch() == original.epoch() || restored.alive(old_actor) || restored.alive(old_target)) {
		return false;
	}
	const auto owner = restored.find(70);
	const auto target = restored.find(20);
	if (!restored.alive(owner) || !restored.alive(target) || restored.id(owner) != 70 || restored.id(target) != 20 ||
			saved->resume(restored, *resumed_clock, *fresh, owner, root, target) ||
			saved->resume(restored, *resumed_clock, *fresh, old_actor, actor, target) ||
			saved->resume(restored, *resumed_clock, *fresh, owner, actor, old_target) ||
			saved->resume(restored, *resumed_clock, *fresh, owner, actor) ||
			saved->resume(restored, *resumed_clock, *fresh, owner, actor, restored.find(40)) ||
			saved->resume(restored, *resumed_clock, *reordered, owner, actor, target)) {
		return false;
	}

	// The other branch's stack is inconsistent at cursor two. Even an
	// internally consistent tick-two cursor cannot skip the saved first tick.
	auto wrong_path = *saved;
	wrong_path.open = { 0, 3 };
	auto skipped = wrong_path;
	skipped.next = 4;
	auto past_end = *saved;
	past_end.next = 6;
	if (wrong_path.resume(restored, *resumed_clock, *fresh, owner, actor, target) ||
			skipped.resume(restored, *resumed_clock, *fresh, owner, actor, target) ||
			past_end.resume(restored, *resumed_clock, *fresh, owner, actor, target) ||
			restored.snapshot() != rows || resumed_clock->begun() != 1 || resumed_clock->completed() != 1) {
		return false;
	}
	auto resumed = saved->resume(restored, *resumed_clock, *fresh, owner, actor, target);
	if (!resumed || resumed->actor() != owner || !same_progress(*player, *resumed)) {
		return false;
	}

	// A second restore loses its target at the next real structural barrier.
	World lost;
	auto loss_clock = FixedStep::from_completed(10, 1, saved->tick());
	if (!loss_clock || !lost.restore_checkpoint(rows, retired)) {
		return false;
	}
	const auto doomed = lost.find(20);
	auto interrupted = saved->resume(lost, *loss_clock, *fresh, lost.find(70), actor, doomed);
	if (!interrupted || !step(lost, *loss_clock, scheduler, *interrupted, 2, Status::Cancelled, true) ||
			lost.alive(doomed) || !lost.alive(interrupted->actor()) || interrupted->trace().size() != 3 ||
			interrupted->trace().back() != SequenceTrace{ 2, Event::Cancelled, "zeta", 1 } ||
			interrupted->cancel() || BehaviorSequenceState::capture(*interrupted)) {
		return false;
	}

	World missing;
	if (!missing.restore_checkpoint(lost.snapshot(), lost.retired_ids()) || !missing.alive(missing.find(70)) ||
			missing.alive(missing.find(20)) ||
			saved->resume(missing, *resumed_clock, *fresh, missing.find(70), actor, missing.find(20))) {
		return false;
	}

	product.reset();
	fresh.reset();
	if (!step(original, clock, scheduler, *player, 2, Status::Running) ||
			!step(restored, *resumed_clock, scheduler, *resumed, 2, Status::Running) ||
			!same_progress(*player, *resumed) || resumed->trace().size() != 6 ||
			resumed->trace()[2] != SequenceTrace{ 2, Event::Entered, "leaf", 2 }) {
		return false;
	}
	const auto second = BehaviorSequenceState::capture(*resumed);
	return second && second->tick() == 2 && second->next == 4 && second->open == std::vector<std::size_t>{ 0, 3 } &&
			step(original, clock, scheduler, *player, 3, Status::Succeeded) &&
			step(restored, *resumed_clock, scheduler, *resumed, 3, Status::Succeeded) &&
			same_progress(*player, *resumed) && resumed->trace().size() == 10 &&
			resumed->trace().back() == SequenceTrace{ 3, Event::Succeeded, "start", 0 } &&
			!BehaviorSequenceState::capture(*resumed) && original.snapshot() == restored.snapshot() &&
			restored.alive(target) && !clock.outstanding() && !resumed_clock->outstanding();
}

} // namespace egp::native_world_test::sequence_resume_cases

inline bool run_sequence_resume_cases() {
	return egp::native_world_test::sequence_resume_cases::fork_and_resume();
}
