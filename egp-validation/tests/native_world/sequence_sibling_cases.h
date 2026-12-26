#pragma once

#include "core/egp_world/standalone_sequence.h"

#include <map>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::sequence_sibling_cases {

using namespace documents;
using Event = SequenceEvent;
using Status = SequenceStatus;
using Trace = std::vector<SequenceObservationEvent>;

enum class Route { Continue, StopMixed, Fail };

inline bool launch(Standalone &session, Route route, unsigned &calls) {
	const Pin entry{ Doc{ 101 }, 1 };
	const Instance host{ 7 };
	const Key root{ host, {}, Object{ 1 } }, follower{ host, {}, Object{ 2 } };
	const Key neighbor{ host, {}, Object{ 3 } }, target{ host, {}, Object{ 4 } };
	const SceneTreeId tree{ "shared" };
	const SceneSequenceId start{ "start" };
	SceneRoles roles{
		{ { neighbor, "neighbor", SceneNodeRole::behavior_player, tree },
			{ root, "scene", SceneNodeRole::scene_root, {} },
			{ follower, "follower", SceneNodeRole::behavior_player, tree } },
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
			{ target.object, root.object, { 3, 0, 0 }, "Target" },
		}, {} },
	}, std::move(roles) };
	const std::map<Key, StableId> assigned{ { root, 40 }, { follower, 20 }, { neighbor, 70 } };
	auto ids = assigned;
	ids.emplace(target, 90);
	auto draft = Draft::rehydrate(std::move(scene), ids, {}, 90);
	if (!draft) {
		return false;
	}
	const History history(std::move(*draft));
	const auto product = cook_entry(history, CookSelection(history, history.revision(), entry, host, root, 40, assigned));
	RuntimeConfig config;
	config.workers = 2;
	config.duration = 10;
	config.max_ticks_per_batch = 1;
	config.systems = {
		{ { Phase::Simulate, 1, [route, &calls](const Snapshot &rows) {
			++calls;
			if (rows.size() == 4) {
				return Commands{ Spawn{ { { 103, 40, {} } } } };
			}
			if (rows.size() == 5 && rows[3].id == 90) {
				return Commands{ Destroy{ 90 }, Spawn{ { { 91, 40, { 3, 0, 0 } } } } };
			}
			// Reusing the first tick's live marker fails the structural commit.
			const StableId marker = route == Route::Fail ? 103 : 104;
			return Commands{ Spawn{ { { marker, 40, {} } } } };
		} }, {}, {}, {} },
	};
	return product && session.start_cooked_with_sequences(*product, std::move(config), { { 70, 2 }, { 20, 1, 90 } }) &&
			session.world() && session.cooked_scene() == product->get() && !session.sequence(90);
}

inline bool closed(Standalone &session) {
	return !session.running() && !session.world() && !session.outcome() && !session.cooked_scene() &&
			!session.sequence(20) && !session.sequence(70) && !session.cancel_sequence(20) &&
			!session.cancel_sequence(70) && !session.advance(10);
}

inline bool exercise(Route route) {
	const Trace cancelled{ { 1, Event::Entered, "start", 0 }, { 2, Event::Cancelled, "start", 0 } };
	const Trace running{
		{ 1, Event::Entered, "start", 0 }, { 1, Event::Entered, "zeta", 1 },
		{ 2, Event::Entered, "leaf", 2 }, { 2, Event::Succeeded, "leaf", 2 },
		{ 2, Event::Succeeded, "zeta", 1 }, { 2, Event::Entered, "alpha", 1 },
	};
	std::optional<SequenceObservation> stopped, active;
	Handle follower, neighbor;
	const auto intact = [&] {
		return stopped && stopped->actor == follower && stopped->status == Status::Cancelled &&
				stopped->last_tick == 2 && stopped->trace == cancelled &&
				active && active->actor == neighbor && active->status == Status::Running &&
				active->last_tick == 2 && active->trace == running;
	};
	{
		unsigned calls = 0;
		Standalone session;
		if (!launch(session, route, calls) || calls != 0) {
			return false;
		}
		follower = session.world()->find(20);
		neighbor = session.world()->find(70);
		const auto target = session.world()->find(90);
		if (!session.world()->alive(target) || !session.advance(10) || !session.world() ||
				!session.world()->alive(target) || !session.world()->alive(session.world()->find(103)) ||
				!session.advance(10) || !session.world()) {
			return false;
		}
		const auto replacement = session.world()->find(91);
		const auto mixed = session.outcome();
		stopped = session.sequence(20);
		active = session.sequence(70);
		if (!mixed || calls != 2 || mixed->completed != 2 || mixed->outstanding || !intact() ||
				!session.world()->alive(follower) || !session.world()->alive(neighbor) ||
				session.world()->alive(target) || !session.world()->alive(replacement) ||
				replacement.slot != target.slot || replacement.epoch != target.epoch ||
				replacement.generation == target.generation || session.sequence(91) || session.cancel_sequence(20)) {
			return false;
		}

		if (route == Route::Continue) {
			if (!session.advance(10) || !session.world() || !session.world()->alive(session.world()->find(104))) {
				return false;
			}
			const auto outcome = session.outcome();
			const auto first = session.sequence(20);
			const auto second = session.sequence(70);
			Trace complete = running;
			complete.insert(complete.end(), {
				{ 3, Event::Entered, "leaf", 2 }, { 3, Event::Succeeded, "leaf", 2 },
				{ 3, Event::Succeeded, "alpha", 1 }, { 3, Event::Succeeded, "start", 0 },
			});
			if (!outcome || calls != 3 || outcome->completed != 3 || outcome->outstanding || !first || !second ||
					first->actor != follower || first->status != Status::Cancelled || first->last_tick != 2 ||
					first->trace != cancelled || second->actor != neighbor || second->status != Status::Succeeded ||
					second->last_tick != 3 || second->trace != complete) {
				return false;
			}
		} else if (route == Route::Fail) {
			// Require automatic shutdown before either explicit stop.
			if (session.advance(10) || calls != 3 || !closed(session) || !intact()) {
				return false;
			}
		}
		// StopMixed reaches this point with 70 still inside alpha.
		const unsigned expected_calls = route == Route::StopMixed ? 2u : 3u;
		session.stop();
		if (!closed(session) || calls != expected_calls || !intact()) {
			return false;
		}
		session.stop();
		if (!closed(session) || calls != expected_calls || !intact()) {
			return false;
		}
	}
	return intact();
}

} // namespace egp::native_world_test::sequence_sibling_cases

inline bool run_sequence_sibling_cases() {
	namespace cases = egp::native_world_test::sequence_sibling_cases;
	const bool continued = cases::exercise(cases::Route::Continue);
	const bool mixed = cases::exercise(cases::Route::StopMixed);
	const bool failed = cases::exercise(cases::Route::Fail);
	return continued && mixed && failed;
}
