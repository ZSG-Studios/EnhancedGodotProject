#pragma once

#include "core/egp_world/behavior_sequence.h"
#include "core/egp_world/scheduler.h"

#include <cstddef>
#include <map>
#include <span>
#include <optional>
#include <utility>

namespace egp::native_world_test::behavior_sequence_cases {

using namespace documents;

inline constexpr Instance host{ 7 };
inline const Key root{ host, {}, Object{ 1 } };
inline const Key left{ host, { Placement{ 10 } }, Object{ 3 } };
inline const Key right{ host, { Placement{ 20 } }, Object{ 3 } };

enum class Shape { Ordered, Override, Missing, Cycle };

inline std::optional<CookedScene> cook(Shape shape) {
	const Pin entry{ Doc{ 101 }, 1 }, prefab{ Doc{ 103 }, 1 };
	const SceneTreeId tree{ "shared" };
	const SceneSequenceId start{ "start" };
	// Neither definition order nor lexical sorting gives the authored walk.
	// Both branches must visit the same immutable leaf independently.
	SceneRoles roles{
		{
			{ right, "second", SceneNodeRole::behavior_player, tree },
			{ root, "scene", SceneNodeRole::scene_root, {} },
			{ left, "first", SceneNodeRole::behavior_player, tree },
		},
		{ { tree, start, {}, {} } },
		{
			{ SceneSequenceId{ "leaf" }, {}, {} },
			{ SceneSequenceId{ "alpha" }, { "leaf" }, {} },
			{ start, { "zeta", "alpha" }, {} },
			{ SceneSequenceId{ "zeta" }, { "leaf" }, {} },
		},
	};
	auto &leaf = roles.sequences.front();
	if (shape == Shape::Override) {
		leaf.override_names.push_back("unsupported");
	} else if (shape == Shape::Missing) {
		leaf.child_ids.push_back("missing");
	} else if (shape == Shape::Cycle) {
		leaf.child_ids.push_back("start");
	}
	Scene scene{ entry, host, {
		{ entry, { { Object{ 1 }, {}, {}, "Root" } }, {
			{ Placement{ 10 }, prefab, Object{ 1 }, Cell{ 1 } },
			{ Placement{ 20 }, prefab, Object{ 1 }, Cell{ 1 } },
		} },
		{ prefab, { { Object{ 3 }, {}, { 0, 1, 0 }, "Actor" } }, {} },
	}, std::move(roles) };
	const std::map<Key, StableId> ids{ { root, 40 }, { left, 70 }, { right, 20 } };
	auto draft = Draft::rehydrate(std::move(scene), ids, {}, 70);
	if (!draft) {
		return {};
	}
	const History history(std::move(*draft));
	return cook_entry(history, CookSelection(history, history.revision(), entry, host, root, 40, ids));
}

using Status = SequenceStatus;
using Event = SequenceEvent;

inline bool matches(const BehaviorSequence &player, Status state, FixedStep::Count tick,
		std::span<const SequenceTrace> expected) {
	const auto actual = player.trace();
	if (player.status() != state || player.last_tick() != tick || actual.size() != expected.size()) {
		return false;
	}
	for (std::size_t i = 0; i < actual.size(); ++i) {
		const auto &a = actual[i];
		const auto &b = expected[i];
		if (a.tick != b.tick || a.event != b.event || a.task != b.task || a.depth != b.depth) {
			return false;
		}
	}
	return true;
}

inline bool ordered() {
	World world;
	FixedStep clock(10, 2);
	auto product = cook(Shape::Ordered);
	if (!product || !product->get() || !world.spawn_batch(product->get()->scene) ||
			cook(Shape::Cycle) || cook(Shape::Missing)) {
		return false;
	}
	const Handle a = world.find(70), b = world.find(20);
	{
		const auto unsupported = cook(Shape::Override);
		if (!unsupported || !unsupported->get() || unsupported->get()->scene != world.snapshot() ||
				BehaviorSequence::bind(world, clock, *unsupported, a, left, 2) ||
				BehaviorSequence::bind(world, clock, *product, a, right, 2) ||
				BehaviorSequence::bind(world, clock, *product, a, left, 0) ||
				BehaviorSequence::bind(world, clock, *product, a, left, 4097)) {
			return false;
		}
	}
	auto fast = BehaviorSequence::bind(world, clock, *product, a, left, 2);
	auto slow = BehaviorSequence::bind(world, clock, *product, b, right, 1);
	product.reset();

	const SequenceTrace fast_path[]{
		{ 1, Event::Entered, "start", 0 }, { 1, Event::Entered, "zeta", 1 },
		{ 2, Event::Entered, "leaf", 2 }, { 2, Event::Succeeded, "leaf", 2 },
		{ 2, Event::Succeeded, "zeta", 1 }, { 2, Event::Entered, "alpha", 1 },
		{ 3, Event::Entered, "leaf", 2 }, { 3, Event::Succeeded, "leaf", 2 },
		{ 3, Event::Succeeded, "alpha", 1 }, { 3, Event::Succeeded, "start", 0 },
	};
	const SequenceTrace slow_path[]{
		{ 1, Event::Entered, "start", 0 }, { 2, Event::Entered, "zeta", 1 },
		{ 3, Event::Entered, "leaf", 2 }, { 3, Event::Succeeded, "leaf", 2 },
		{ 3, Event::Succeeded, "zeta", 1 }, { 4, Event::Entered, "alpha", 1 },
		{ 5, Event::Entered, "leaf", 2 }, { 5, Event::Succeeded, "leaf", 2 },
		{ 5, Event::Succeeded, "alpha", 1 }, { 5, Event::Succeeded, "start", 0 },
	};
	const std::span<const SequenceTrace> x = fast_path, y = slow_path;
	if (!fast || !slow || fast->actor() != a || slow->actor() != b || a == b ||
			!clock.advance(20) || fast->tick() != Status::Rejected || !matches(*fast, Status::Ready, 0, {}) ||
			clock.begin_tick() != 1 || fast->tick() != Status::Running || fast->tick() != Status::Rejected ||
			!matches(*fast, Status::Running, 1, x.first(2)) || !matches(*slow, Status::Ready, 0, {}) ||
			slow->tick() != Status::Running || !matches(*slow, Status::Running, 1, y.first(1)) ||
			!clock.complete_tick(1)) {
		return false;
	}
	// Reverse dispatch order on the second open tick of the same elapsed batch.
	if (clock.begin_tick() != 2 || slow->tick() != Status::Running ||
			!matches(*slow, Status::Running, 2, y.first(2)) || !matches(*fast, Status::Running, 1, x.first(2)) ||
			fast->tick() != Status::Running || !matches(*fast, Status::Running, 2, x.first(6)) ||
			!clock.complete_tick(2) || !clock.advance(20) || clock.begin_tick() != 3 ||
			fast->tick() != Status::Succeeded || !matches(*fast, Status::Succeeded, 3, x) ||
			slow->tick() != Status::Running || !matches(*slow, Status::Running, 3, y.first(5)) ||
			!clock.complete_tick(3)) {
		return false;
	}
	return clock.begin_tick() == 4 && fast->tick() == Status::Rejected && !fast->cancel() &&
			slow->tick() == Status::Running && matches(*slow, Status::Running, 4, y.first(6)) &&
			clock.complete_tick(4) && clock.advance(10) && clock.begin_tick() == 5 &&
			slow->tick() == Status::Succeeded && clock.complete_tick(5) && !clock.outstanding() &&
			!slow->cancel() && matches(*slow, Status::Succeeded, 5, y) && matches(*fast, Status::Succeeded, 3, x);
}

inline bool cancellation() {
	World world;
	FixedStep clock(10, 2);
	Scheduler scheduler(2);
	auto product = cook(Shape::Ordered);
	if (!product || !product->get() || !world.spawn_batch(product->get()->scene)) {
		return false;
	}
	const Handle a = world.find(70), b = world.find(20);
	{
		auto stopped = BehaviorSequence::bind(world, clock, *product, b, right, 1);
		const SequenceTrace before_entry[]{ { 0, Event::Cancelled, "start", 0 } };
		if (!stopped || !stopped->cancel() || stopped->cancel() || stopped->tick() != Status::Rejected ||
				!matches(*stopped, Status::Cancelled, 0, before_entry)) {
			return false;
		}
	}
	auto owner = BehaviorSequence::bind(world, clock, *product, a, left, 2);
	auto follower = BehaviorSequence::bind(world, clock, *product, b, right, 1, a);
	product.reset();
	if (!owner || !follower || !clock.advance(20) || clock.begin_tick() != 1 ||
			owner->tick() != Status::Running || follower->tick() != Status::Running ||
			!clock.complete_tick(1) || clock.begin_tick() != 2) {
		return false;
	}
	// Retire the first actor and the second actor's target in one structural
	// commit sequence. The new occupant has the same pose, slot and epoch.
	if (!scheduler.run(world, {
				{ Phase::Simulate, 1, [](const Snapshot &) {
					return Commands{ Destroy{ 70 }, Spawn{ { { 71, 40, { 0, 1, 0 } } } } };
				} },
			})) {
		return false;
	}
	const Handle replacement = world.find(71);
	if (world.alive(a) || !world.alive(replacement) || replacement.slot != a.slot ||
			replacement.epoch != a.epoch || replacement.generation == a.generation ||
			!world.alive(b) || world.find(20) != b || follower->tick() != Status::Cancelled ||
			owner->tick() != Status::Cancelled || !clock.complete_tick(2)) {
		return false;
	}
	const SequenceTrace lost_actor[]{
		{ 1, Event::Entered, "start", 0 }, { 1, Event::Entered, "zeta", 1 },
		{ 2, Event::Cancelled, "zeta", 1 },
	};
	const SequenceTrace lost_target[]{
		{ 1, Event::Entered, "start", 0 }, { 2, Event::Cancelled, "start", 0 },
	};
	const auto terminal = [&] {
		return matches(*owner, Status::Cancelled, 2, lost_actor) &&
				matches(*follower, Status::Cancelled, 2, lost_target);
	};
	return terminal() && !owner->cancel() && !follower->cancel() &&
			clock.advance(10) && clock.begin_tick() == 3 && owner->tick() == Status::Rejected &&
			follower->tick() == Status::Rejected && clock.complete_tick(3) && terminal();
}

} // namespace egp::native_world_test::behavior_sequence_cases

inline bool run_behavior_sequence_cases() {
	const bool traversal = egp::native_world_test::behavior_sequence_cases::ordered();
	const bool retirement = egp::native_world_test::behavior_sequence_cases::cancellation();
	return traversal && retirement;
}
