#pragma once

#include "core/egp_world/behavior_target.h"

#include <algorithm>
#include <map>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::behavior_target_cases {

using namespace documents;
using Event = SequenceEvent;
using Status = SequenceStatus;
using Trace = std::vector<SequenceObservationEvent>;

enum class Route { Original, Swapped, Disengaged };

inline std::optional<BehaviorLaunch> author(Route route) {
	const Pin entry{ Doc{ 101 }, 1 };
	const Instance host{ 7 };
	const Key root{ host, {}, Object{ 1 } }, follower{ host, {}, Object{ 2 } }, neighbor{ host, {}, Object{ 3 } };
	const Key other_root{ host, {}, Object{ 6 } }, outside{ host, {}, Object{ 7 } };
	const Key first{ host, {}, Object{ 4 } }, second{ host, {}, Object{ 5 } };
	const SceneTreeId tree{ "shared" };
	const SceneSequenceId start{ "start" };
	SceneRoles roles{
		{ { follower, "follower", SceneNodeRole::behavior_player, tree },
			{ root, "scene", SceneNodeRole::scene_root, {} },
			{ neighbor, "neighbor", SceneNodeRole::behavior_player, tree } },
		{ { tree, start, {}, {} } },
		{ { start, { "zeta", "alpha" }, {} },
			{ SceneSequenceId{ "zeta" }, { "leaf" }, {} },
			{ SceneSequenceId{ "alpha" }, { "leaf" }, {} },
			{ SceneSequenceId{ "leaf" }, {}, {} } },
	};
	Scene scene{ entry, host, {
		{ entry, {
			{ root.object, {}, {}, "Root" },
			{ follower.object, root.object, { 1, 0, 0 }, "Follower" },
			{ neighbor.object, root.object, { 2, 0, 0 }, "Neighbor" },
			{ first.object, root.object, { 3, 0, 0 }, "Target" },
			{ second.object, root.object, { 3, 0, 0 }, "Target" },
			{ other_root.object, {}, {}, "Other root" },
			{ outside.object, other_root.object, { 3, 0, 0 }, "Target" },
		}, {} },
	}, std::move(roles) };
	const std::map<Key, StableId> assigned{ { root, 40 }, { follower, 20 }, { neighbor, 70 } };
	auto ids = assigned;
	ids.emplace(first, 90);
	ids.emplace(second, 89);
	ids.emplace(other_root, 80);
	ids.emplace(outside, 81);
	auto draft = Draft::rehydrate(std::move(scene), ids, {}, 90);
	if (!draft) {
		return {};
	}
	History history(std::move(*draft));
	const CookSelection selection(history, history.revision(), entry, host, root, 40, assigned);
	BehaviorBinding a{ follower, 20, tree, 1, TargetField{ first, 90 } };
	BehaviorBinding b{ neighbor, 70, tree, 1, TargetField{ second, 89 } };
	const auto accepts = [&](const BehaviorBinding &candidate) {
		return cook_behavior(history, selection, { b, candidate }).has_value();
	};
	// Both unassigned targets resolve in this same cooked scene. Only 90 belongs to root 40.
	const auto cooked = cook_entry(history, selection);
	const auto inside_member = history.current().member(90);
	const auto outside_member = history.current().member(81);
	if (!cooked || !cooked->get() || cooked->get()->root != 40 ||
			history.current().id(first) != 90 || history.current().id(outside) != 81 ||
			!inside_member || !outside_member || inside_member->owner != host || outside_member->owner != host ||
			inside_member->placed_root != 40 || outside_member->placed_root != 80) {
		return {};
	}
	const auto &rows = cooked->get()->scene;
	const auto present = [&](Record expected) {
		return std::find(rows.begin(), rows.end(), expected) != rows.end();
	};
	if (!present({ 80, 0, {} }) || !present({ 81, 80, { 3, 0, 0 } }) || !present({ 90, 40, { 3, 0, 0 } }) ||
			!accepts(a) || accepts({ follower, 20, tree, 1, TargetField{ outside, 81 } })) {
		return {};
	}
	const History other(history.current());
	const CookSelection foreign(other, other.revision(), entry, host, root, 40, assigned);
	const BehaviorBinding unassigned{ first, 90, tree, 1, {} };
	if (cook_behavior(history, foreign, { b, a }) || cook_behavior(history, selection, { b }) || accepts(b) ||
			cook_behavior(history, selection, { b, a, a }) || cook_behavior(history, selection, { b, a, unassigned }) ||
			accepts(unassigned) || accepts({ follower, 70, tree, 1, a.target }) ||
			accepts({ follower, 20, SceneTreeId{ "other" }, 1, a.target }) ||
			accepts({ follower, 20, tree, 0, a.target }) ||
			accepts({ follower, 20, tree, BehaviorSequence::max_visits + 1, a.target }) ||
			accepts({ follower, 20, tree, 1, TargetField{ second, 90 } }) ||
			accepts({ follower, 20, tree, 1, TargetField{ first, 89 } }) ||
			accepts({ follower, 20, tree, 1, TargetField{ Key{ host, {}, Object{ 99 } }, 90 } }) ||
			accepts({ follower, 20, tree, 1, TargetField{ Key{ Instance{ 8 }, {}, first.object }, 90 } })) {
		return {};
	}
	if (route == Route::Swapped) {
		std::swap(a.target, b.target);
	} else if (route == Route::Disengaged) {
		a.target.reset();
	}
	auto launch = cook_behavior(history, selection, { b, a });
	if (!launch || !history.commit(history.revision(), { Rename{ entry, first.object, "Changed" } }) ||
			accepts(a) || !history.undo(history.revision()) || accepts(a)) {
		return {};
	}
	// Undo restores the same pin and fields, but the old selection stays stale.
	const CookSelection current(history, history.revision(), entry, host, root, 40, assigned);
	if (!cook_behavior(history, current, { b, a })) {
		return {};
	}
	return launch;
}

inline bool exercise(Route route) {
	Standalone session;
	{
		// History, selection and field rows are gone before startup.
		const auto launch = author(route);
		if (!launch || launch->limits().size() != 2) {
			return false;
		}
		const auto &a = launch->limits()[0];
		const auto &b = launch->limits()[1];
		const std::optional<StableId> expected = route == Route::Disengaged ? std::nullopt :
				std::optional<StableId>{ route == Route::Swapped ? 89u : 90u };
		if (a.actor != 20 || b.actor != 70 || a.budget != 1 || b.budget != 1 ||
				a.target != expected || b.target != (route == Route::Swapped ? 90u : 89u)) {
			return false;
		}
		RuntimeConfig config;
		config.workers = 2;
		config.duration = 10;
		config.max_ticks_per_batch = 1;
		config.systems = {
			{ { Phase::Simulate, 1, [](const Snapshot &rows) {
				const auto live = [&](StableId id) {
					return std::any_of(rows.begin(), rows.end(), [id](const Record &row) { return row.id == id; });
				};
				if (!live(103)) {
					return Commands{ Spawn{ { { 103, 40, {} } } } };
				}
				return live(90) ? Commands{ Destroy{ 90 }, Spawn{ { { 91, 40, { 3, 0, 0 } } } } } : Commands{};
			} }, {}, {}, {} },
		};
		if (!launch->start(session, std::move(config)) || session.cooked_scene() != launch->product().get()) {
			return false;
		}
	}

	const auto *world = session.world();
	if (!world || session.sequence(89) || session.sequence(90)) {
		return false;
	}
	const auto actor = world->find(20), other = world->find(70);
	const auto doomed = world->find(90), survivor = world->find(89);
	const Trace success{
		{ 1, Event::Entered, "start", 0 }, { 2, Event::Entered, "zeta", 1 },
		{ 3, Event::Entered, "leaf", 2 }, { 3, Event::Succeeded, "leaf", 2 },
		{ 3, Event::Succeeded, "zeta", 1 }, { 4, Event::Entered, "alpha", 1 },
		{ 5, Event::Entered, "leaf", 2 }, { 5, Event::Succeeded, "leaf", 2 },
		{ 5, Event::Succeeded, "alpha", 1 }, { 5, Event::Succeeded, "start", 0 },
	};
	const Trace cancelled{ success.front(), { 2, Event::Cancelled, "start", 0 } };
	const auto matches = [&](const std::optional<SequenceObservation> &row, Handle owner, bool loses, FixedStep::Count tick) {
		if (!row || row->actor != owner) {
			return false;
		}
		if (loses && tick >= 2) {
			return row->status == Status::Cancelled && row->last_tick == 2 && row->trace == cancelled;
		}
		const auto end = std::find_if(success.begin(), success.end(), [tick](const auto &event) { return event.tick > tick; });
		return row->status == (tick >= 5 ? Status::Succeeded : Status::Running) &&
				row->last_tick == (tick >= 5 ? 5 : tick) && row->trace == Trace(success.begin(), end);
	};
	std::optional<SequenceObservation> a, b;
	for (FixedStep::Count tick = 1; tick <= 6; ++tick) {
		if (!session.advance(10) || session.world() != world || !world->alive(actor) || !world->alive(other) ||
				!world->alive(survivor) || world->alive(doomed) != (tick == 1) ||
				world->alive(world->find(91)) != (tick >= 2)) {
			return false;
		}
		a = session.sequence(20);
		b = session.sequence(70);
		if (!matches(a, actor, route == Route::Original, tick) || !matches(b, other, route == Route::Swapped, tick)) {
			return false;
		}
	}
	session.stop();
	return !session.world() && !session.sequence(20) && !session.sequence(70) &&
			matches(a, actor, route == Route::Original, 6) && matches(b, other, route == Route::Swapped, 6);
}

} // namespace egp::native_world_test::behavior_target_cases

inline bool run_behavior_target_cases() {
	namespace cases = egp::native_world_test::behavior_target_cases;
	return cases::exercise(cases::Route::Original) && cases::exercise(cases::Route::Swapped) &&
			cases::exercise(cases::Route::Disengaged);
}
