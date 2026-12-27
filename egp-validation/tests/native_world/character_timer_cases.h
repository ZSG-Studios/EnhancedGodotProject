#pragma once

#include "timer_cases.h"

#include <optional>
#include <vector>

namespace egp::native_world_test::character_timer_cases {

using Events = std::vector<TimerEvent>;
using Count = FixedStep::Count;

// Row 2 represents the surviving player. Row 3 is the retiring character.
inline constexpr TimerEvent player_due{ 1, 1, 2, 1, 71 };
inline constexpr TimerEvent character_target{ 2, 1, 3, 1, 72 };
inline constexpr TimerEvent character_owner{ 3, 3, 2, 1, 73 };
inline constexpr TimerEvent companion{ 4, 1, 2, 1, 74 };
inline constexpr TimerEvent early{ 5, 1, 3, 1, 75 };

struct Saved {
	Snapshot rows;
	std::vector<StableId> retired;
	TimerSnapshot timers;
};

inline bool silent_ticks(FixedStep &clock, TimerQueue &queue, Count first, Count last) {
	for (Count tick = first; tick <= last; ++tick) {
		if (!timer_cases::complete(clock, 100, tick, 1) || queue.poll() != Events{}) {
			return false;
		}
	}
	return true;
}

inline std::optional<Saved> two_seconds(Handle &old_player, Handle &old_character) {
	World world;
	FixedStep clock(100, 1);
	TimerQueue queue(world, clock);
	if (!timer_cases::bindings(world) || queue.schedule(1, 2, 1, 71, 50) != 1 ||
			queue.schedule(1, 3, 1, 72, 50) != 2 || queue.schedule(3, 2, 1, 73, 50) != 3 ||
			queue.schedule(1, 2, 1, 74, 50) != 4 || queue.schedule(1, 3, 1, 75, 21) != 5 ||
			!silent_ticks(clock, queue, 1, 20)) {
		return std::nullopt;
	}
	const auto image = queue.capture();
	if (!image || *image != TimerSnapshot{ 20, 100, 5, {
			{ early, 100 }, { player_due, 3000 }, { character_target, 3000 },
			{ character_owner, 3000 }, { companion, 3000 } } }) {
		return std::nullopt;
	}
	// Keep stale handles outside the checkpoint solely as negative controls.
	old_player = world.find(2);
	old_character = world.find(3);
	return Saved{ world.snapshot(), world.retired_ids(), *image };
}

inline std::optional<Saved> five_seconds(const Saved &saved, Handle old_player, Handle old_character) {
	World world;
	auto clock = FixedStep::from_completed(100, 1, 20);
	if (!clock || !world.restore_checkpoint(saved.rows, saved.retired) ||
			world.epoch() == old_player.epoch || world.alive(old_player) || world.alive(old_character)) {
		return std::nullopt;
	}
	const auto player = world.find(2);
	const auto character = world.find(3);
	auto queue = TimerQueue::restore(world, *clock, saved.timers);
	if (!queue || !world.alive(player) || !world.alive(character) || queue->capture() != saved.timers ||
			queue->poll() != Events{} || !timer_cases::complete(*clock, 100, 21, 1)) {
		return std::nullopt;
	}
	const auto observed_tick = clock->completed();
	const auto observed = queue->poll();
	if (observed != Events{ early } || !world.destroy(character)) {
		return std::nullopt;
	}
	// Reuse the slot before polling, so a slot-only liveness check would keep both stale timers.
	const auto replacement = world.create(4);
	if (replacement.epoch != character.epoch || replacement.slot != character.slot ||
			replacement.generation == character.generation || world.id(replacement) != 4 ||
			world.alive(character) || world.find(3) != Handle{} || world.find(2) != player ||
			world.retired_ids() != std::vector<StableId>{ 3 } || queue->poll() != Events{} ||
			queue->cancel(2) || queue->cancel(3) ||
			queue->capture() != TimerSnapshot{ 21, 100, 5, { { player_due, 2900 }, { companion, 2900 } } }) {
		return std::nullopt;
	}
	if (!silent_ticks(*clock, *queue, 22, 49) || !clock->advance(99) || clock->begin_tick() != 0 ||
			clock->completed() != 49 || clock->remainder() != 99 || queue->poll() != Events{} ||
			!timer_cases::complete(*clock, 1, 50, 1) || queue->poll() != Events{ player_due, companion } ||
			queue->poll() != Events{} || observed_tick != 21 || observed != Events{ early } ||
			world.find(2) != player || world.find(4) != replacement) {
		return std::nullopt;
	}
	const auto settled = queue->capture();
	if (!settled || *settled != TimerSnapshot{ 50, 100, 5, {} }) {
		return std::nullopt;
	}
	return Saved{ world.snapshot(), world.retired_ids(), *settled };
}

inline bool run() {
	Handle old_player, old_character;
	const auto saved = two_seconds(old_player, old_character);
	if (!saved) {
		return false;
	}
	const auto settled = five_seconds(*saved, old_player, old_character);
	World world;
	auto clock = FixedStep::from_completed(100, 1, 50);
	if (!settled || !clock || !world.restore_checkpoint(settled->rows, settled->retired) ||
			world.retired_ids() != std::vector<StableId>{ 3 } || world.create(3) != Handle{} ||
			!world.alive(world.find(4))) {
		return false;
	}
	auto queue = TimerQueue::restore(world, *clock, settled->timers);
	return queue && queue->capture() == settled->timers && queue->poll() == Events{} &&
			silent_ticks(*clock, *queue, 51, 51) && queue->schedule(1, 2, 1, 76, 1) == 6;
}

} // namespace egp::native_world_test::character_timer_cases

inline bool run_character_timer_cases() {
	return egp::native_world_test::character_timer_cases::run();
}
