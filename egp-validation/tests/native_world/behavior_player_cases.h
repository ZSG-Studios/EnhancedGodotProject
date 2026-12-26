#pragma once

#include "core/egp_world/behavior_player.h"
#include "core/egp_world/scheduler.h"

#include <iostream>
#include <map>
#include <optional>
#include <utility>

namespace egp::native_world_test::behavior_player_cases {

using namespace documents;

inline constexpr Instance instance{ 7 };
inline constexpr Object object{ 1 };
inline const Key root{ instance, {}, object };
inline const Key left{ instance, { Placement{ 10 } }, object };
inline const Key right{ instance, { Placement{ 20 } }, object };

inline std::optional<CookedScene> cook(bool nonempty) {
	const Pin entry{ Doc{ 1 }, 1 }, prefab{ Doc{ 2 }, 1 };
	const SceneTreeId tree{ "shared" };
	const SceneSequenceId task{ "start" };
	SceneRoles roles{
		{
			{ right, "second", SceneNodeRole::behavior_player, tree },
			{ root, "scene", SceneNodeRole::scene_root, {} },
			{ left, "first", SceneNodeRole::behavior_player, tree },
		},
		{ { tree, task, {}, {} } },
		{ { task, {}, {} } },
	};
	if (nonempty) {
		roles.sequences.front().child_ids.push_back("leaf");
		roles.sequences.push_back({ SceneSequenceId{ "leaf" }, {}, {} });
	}
	Scene scene{ entry, instance, {
		{ entry, { { object, {}, {}, "Root" } }, {
			{ Placement{ 10 }, prefab, object, Cell{ 1 } },
			{ Placement{ 20 }, prefab, object, Cell{ 1 } },
		} },
		{ prefab, { { object, {}, { 0, 1, 0 }, "Actor" } }, {} },
	}, std::move(roles) };
	const std::map<Key, StableId> bindings{ { root, 40 }, { left, 70 }, { right, 20 } };
	auto draft = Draft::rehydrate(std::move(scene), bindings, {}, 70);
	if (!draft) {
		return {};
	}
	const History history(std::move(*draft));
	return cook_entry(history, CookSelection(history, history.revision(), entry, instance, root, 40, bindings));
}

inline bool independent_empty_sequences() {
	using Tick = BehaviorTick;
	const auto check = [](bool ok, const char *message) {
		if (!ok) {
			std::cerr << "native_world behavior player: " << message << '\n';
		}
		return ok;
	};
	World world;
	FixedStep clock(10, 2);
	Scheduler scheduler(1);
	auto product = cook(false);
	if (!check(product && product->get() && world.spawn_batch(product->get()->scene),
				"cook and activate the two placements")) {
		return false;
	}
	const auto a = world.find(70);
	const auto b = world.find(20);
	{
		const auto unsupported = cook(true);
		if (!check(unsupported && unsupported->get() && unsupported->get()->scene == world.snapshot() &&
							!BehaviorPlayer::bind(world, clock, *unsupported, a, left) &&
							!BehaviorPlayer::bind(world, clock, *product, a, right) &&
							!BehaviorPlayer::bind(world, clock, *product, world.find(40), root),
					"refuse a valid nonempty graph, a sibling key and the scene root")) {
			return false;
		}
	}
	auto first = BehaviorPlayer::bind(world, clock, *product, a, left);
	auto second = BehaviorPlayer::bind(world, clock, *product, b, right);
	product.reset();
	if (!check(first && second && a != b && first->actor() == a && second->actor() == b &&
						first->node().id == 70 && first->node().binding.identity == "first" &&
						second->node().id == 20 && second->node().binding.identity == "second" &&
						first->tree().identity.value == "shared" && second->tree().identity == first->tree().identity &&
						first->sequence().identity.value == "start" && second->sequence().identity == first->sequence().identity &&
						first->sequence().child_ids.empty() && second->sequence().child_ids.empty(),
				"players retain the shared definitions after caller release")) {
		return false;
	}

	if (!check(clock.advance(9) && clock.remainder() == 9 && !clock.scheduled() && !clock.begin_tick() &&
						first->tick() == Tick::Rejected && second->tick() == Tick::Rejected &&
						!first->last_tick() && !second->last_tick() && clock.advance(1) && clock.scheduled() == 1 &&
						first->tick() == Tick::Rejected && !first->last_tick(),
				"neither fractional time nor a scheduled but unopened tick executes a task")) {
		return false;
	}
	if (!check(clock.begin_tick() == 1 && first->tick() == Tick::Succeeded && first->last_tick() == 1 &&
						!second->last_tick() && first->tick() == Tick::Rejected && first->last_tick() == 1 &&
						second->tick() == Tick::Succeeded && second->last_tick() == 1 && second->tick() == Tick::Rejected &&
						clock.complete_tick(1) && first->tick() == Tick::Rejected && second->tick() == Tick::Rejected,
				"each actor consumes the first open tick exactly once")) {
		return false;
	}
	// One elapsed batch, two distinct open ticks. Reverse the actor order.
	if (!check(clock.advance(20) && clock.scheduled() == 3 && clock.begin_tick() == 2 &&
						second->tick() == Tick::Succeeded && second->last_tick() == 2 && first->last_tick() == 1 &&
						first->tick() == Tick::Succeeded && first->last_tick() == 2 && clock.complete_tick(2),
				"the second actor can advance without changing the first")) {
		return false;
	}
	if (!check(clock.begin_tick() == 3 && scheduler.run(world, {
						{ Phase::Simulate, 1, [](const Snapshot &) {
							return Commands{ Destroy{ 70 }, Spawn{ { { 71, 40, { 0, 1, 0 } } } } };
						} },
				}), "retire the first actor and reuse its slot before task dispatch")) {
		return false;
	}
	const auto replacement = world.find(71);
	if (!check(world.alive(replacement) && replacement.slot == a.slot && replacement.epoch == a.epoch &&
						replacement.generation != a.generation && !world.alive(a) && first->retired() &&
						first->tick() == Tick::Retired && first->last_tick() == 2 && !second->retired() &&
						world.find(20) == b && second->tick() == Tick::Succeeded && second->last_tick() == 3 &&
						clock.complete_tick(3) && !clock.outstanding(),
				"slot reuse cannot revive the old actor or stop the survivor")) {
		return false;
	}

	const auto rows = world.snapshot();
	return check(clock.advance(10) && clock.begin_tick() == 4 && world.restore(rows) &&
					world.epoch() != b.epoch && world.alive(world.find(20)) && !world.alive(b) &&
					second->retired() && second->tick() == Tick::Retired && second->last_tick() == 3 &&
					first->tick() == Tick::Retired && first->last_tick() == 2 && clock.complete_tick(4),
			"restoring identical rows cannot rebind a player from the old epoch");
}

} // namespace egp::native_world_test::behavior_player_cases

// Recovery reuses cook() above and can also be included first.
inline bool run_behavior_recovery_cases();
#include "behavior_recovery_cases.h"

inline bool run_behavior_player_cases() {
	const bool actors = egp::native_world_test::behavior_player_cases::independent_empty_sequences();
	const bool recovery = ::run_behavior_recovery_cases();
	return actors && recovery;
}
