#pragma once

#include "standalone_player_cases.h"

#include <map>
#include <utility>

namespace egp::native_world_test::standalone_player_failure_cases {

namespace support = standalone_player_cases;

inline bool unsupported_second_player() {
	using namespace documents;
	const Pin entry{ Doc{ 1 }, 1 };
	const Instance instance{ 7 };
	const Key root{ instance, {}, Object{ 1 } };
	const Key first{ instance, {}, Object{ 2 } };
	const Key second{ instance, {}, Object{ 3 } };
	const SceneTreeId ready{ "ready" }, composite{ "composite" };
	const SceneSequenceId leaf{ "leaf" }, branch{ "branch" };
	// Author the unsupported player first. Attachment visits stable IDs 20 then 70.
	SceneRoles roles{
		{
			{ second, "second", SceneNodeRole::behavior_player, composite },
			{ root, "root", SceneNodeRole::scene_root, {} },
			{ first, "first", SceneNodeRole::behavior_player, ready },
		},
		{ { ready, leaf, {}, {} }, { composite, branch, {}, {} } },
		{ { leaf, {}, {} }, { branch, { leaf.value }, {} } },
	};
	Scene scene{ entry, instance, {
		{ entry, {
			{ root.object, {}, {}, "Root" },
			{ first.object, root.object, {}, "First" },
			{ second.object, root.object, {}, "Second" },
		}, {} },
	}, std::move(roles) };
	const std::map<Key, StableId> ids{ { root, 40 }, { first, 20 }, { second, 70 } };
	auto draft = Draft::rehydrate(std::move(scene), ids, {}, 70);
	if (!draft) {
		return false;
	}
	const History history(std::move(*draft));
	const auto product = cook_entry(history, CookSelection(history, history.revision(), entry, instance, root, 40, ids));
	if (!product || !product->get()) {
		return false;
	}
	// Establish the mixed binding precondition independently of the launch refusal.
	{
		World world;
		FixedStep clock(10, 2);
		if (!world.spawn_batch(product->get()->scene) ||
				!BehaviorPlayer::bind(world, clock, *product, world.find(20), first) ||
				BehaviorPlayer::bind(world, clock, *product, world.find(70), second)) {
			return false;
		}
	}
	Standalone session;
	return !session.start_cooked_with_players(*product, support::settings(1)) &&
			support::closed(session) && !session.role(40) && !session.advance(10) && support::closed(session);
}

inline bool graph_failure_after_tick() {
	const auto product = behavior_player_cases::cook(false);
	auto config = support::settings(1);
	// The first commit creates 71. Repeating that spawn must fail before player dispatch.
	config.systems = {
		{ { Phase::Simulate, 1, [](const Snapshot &) {
			return Commands{ Spawn{ { { 71, 40, {} } } } };
		} }, {}, {}, {} },
	};
	Standalone session;
	if (!product || !session.start_cooked_with_players(*product, std::move(config)) ||
			!session.world() || session.world()->alive(session.world()->find(71))) {
		return false;
	}
	const auto first = session.world()->find(20);
	const auto second = session.world()->find(70);
	if (!session.advance(10) || !support::clock_matches(session, 1, 0, 0) ||
			!support::bound(session, 20, first, 1) || !support::bound(session, 70, second, 1) ||
			!session.world()->alive(session.world()->find(71))) {
		return false;
	}
	// Inspect immediately, without caller stop masking a failed automatic shutdown.
	return !session.advance(10) && support::closed(session) && !session.role(40) &&
			!session.advance(0) && support::closed(session);
}

} // namespace egp::native_world_test::standalone_player_failure_cases

inline bool run_standalone_player_failure_cases() {
	namespace cases = egp::native_world_test::standalone_player_failure_cases;
	const bool partial = cases::unsupported_second_player();
	const bool graph = cases::graph_failure_after_tick();
	return partial && graph;
}
