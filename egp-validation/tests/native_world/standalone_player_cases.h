#pragma once

#include "behavior_player_cases.h"
#include "core/egp_world/standalone.h"

#include <utility>

namespace egp::native_world_test::standalone_player_cases {

using Count = FixedStep::Count;

inline RuntimeConfig settings(std::size_t workers) {
	RuntimeConfig config;
	config.workers = workers;
	config.duration = 10;
	config.max_ticks_per_batch = 2;
	return config;
}

inline bool closed(const Standalone &session) {
	return !session.running() && !session.world() && !session.outcome() && !session.cooked_scene() &&
			!session.role(20) && !session.role(70) && !session.player(20) && !session.player(70) && !session.player(71);
}

inline bool clock_matches(const Standalone &session, Count completed, Count debt, Count remainder) {
	const auto result = session.outcome();
	return result && result->scheduled == completed + debt && result->completed == completed &&
			result->outstanding == debt && result->remainder == remainder;
}

inline bool bound(const Standalone &session, StableId id, Handle actor, Count tick) {
	const auto player = session.player(id);
	return player && player->actor == actor && player->last_tick == tick && session.role(id) &&
			session.world() && session.world()->alive(actor) && session.world()->find(id) == actor;
}

inline bool trace(std::size_t workers, Snapshot &final_rows) {
	Standalone live;
	{
		const auto product = behavior_player_cases::cook(false);
		auto config = settings(workers);
		// One marker per committed graph pass. Both producers read the same
		// snapshot, with no caller counter or access to the live session.
		config.systems = {
			{ { Phase::Simulate, 1, [](const Snapshot &rows) {
				if (rows.size() == 6) {
					return Commands{ Destroy{ 20 }, Spawn{ { { 71, 40, { 0, 1, 0 } } } } };
				}
				return Commands{};
			} }, {}, {}, {} },
			{ { Phase::Simulate, 2, [](const Snapshot &rows) {
				return Commands{ Spawn{ { { 100 + rows.size(), 40, {} } } } };
			} }, {}, {}, {} },
		};
		if (!product || !live.start_cooked_with_players(*product, std::move(config)) ||
				live.cooked_scene() != product->get()) {
			return false;
		}
	}
	if (!live.world() || !live.cooked_scene() || !live.role(40) || live.player(40) || live.player(71)) {
		return false;
	}
	const auto first = live.world()->find(20);
	const auto second = live.world()->find(70);
	const auto both = [&](Count tick, Count debt, Count remainder) {
		return clock_matches(live, tick, debt, remainder) && bound(live, 20, first, tick) &&
				bound(live, 70, second, tick) && live.world()->size() == 3 + tick;
	};
	if (first == second || !both(0, 0, 0) || !live.advance(5) || !both(0, 0, 5) ||
			!live.advance(30) || !both(2, 1, 5) || !live.advance(0) || !both(3, 0, 5)) {
		return false;
	}
	// The lower ID retires during tick four. Its sibling must still consume that tick.
	if (!live.advance(5) || !clock_matches(live, 4, 0, 0) || !bound(live, 70, second, 4)) {
		return false;
	}
	const auto replacement = live.world()->find(71);
	const auto retired = [&] {
		return live.world() && live.world()->alive(replacement) && !live.world()->alive(first) &&
				!live.player(20) && !live.role(20) && !live.player(71) && !live.role(71);
	};
	if (replacement.epoch != first.epoch || replacement.slot != first.slot || replacement.generation == first.generation ||
			!retired() || !live.advance(10) || !clock_matches(live, 5, 0, 0) ||
			!bound(live, 70, second, 5) || !retired() || live.world()->size() != 8) {
		return false;
	}
	final_rows = live.world()->snapshot();
	live.stop();
	return closed(live) && !live.advance(10) && closed(live);
}

inline bool startup_modes() {
	const auto unsupported = behavior_player_cases::cook(true);
	Standalone metadata;
	Standalone required;
	if (!unsupported || !metadata.start_cooked(*unsupported, settings(1)) ||
			!metadata.advance(10) || !clock_matches(metadata, 1, 0, 0) ||
			!metadata.role(20) || !metadata.role(70) || metadata.player(20) || metadata.player(70) ||
			required.start_cooked_with_players(*unsupported, settings(1)) || !closed(required) || required.advance(10)) {
		return false;
	}
	metadata.stop();
	const auto supported = behavior_player_cases::cook(false);
	Standalone decorative;
	if (!closed(metadata) || !supported || !decorative.start_cooked(*supported, settings(1)) ||
			!decorative.role(20) || !decorative.role(70) || decorative.player(20) || decorative.player(70) ||
			!decorative.advance(10) || decorative.player(20) || decorative.player(70)) {
		return false;
	}
	decorative.stop();

	Standalone failed;
	auto config = settings(2);
	config.systems = {
		{ { Phase::Prepare, 1, [](const Snapshot &) { return Commands{ Destroy{ 999 } }; } }, {}, {}, {} },
	};
	return closed(decorative) && failed.start_cooked_with_players(*supported, std::move(config)) &&
			failed.player(20) && failed.player(70) && !failed.advance(10) && closed(failed) && !failed.advance(0);
}

} // namespace egp::native_world_test::standalone_player_cases

// The failure fixture uses the support functions above and may also be included first.
inline bool run_standalone_player_failure_cases();
#include "standalone_player_failure_cases.h"

inline bool run_standalone_player_cases() {
	namespace cases = egp::native_world_test::standalone_player_cases;
	egp::Snapshot serial, parallel;
	const bool one = cases::trace(1, serial);
	const bool two = cases::trace(2, parallel);
	const bool modes = cases::startup_modes();
	const bool failures = ::run_standalone_player_failure_cases();
	return one && two && modes && failures && serial == parallel;
}
