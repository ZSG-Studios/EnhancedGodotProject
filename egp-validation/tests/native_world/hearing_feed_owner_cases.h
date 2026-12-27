#pragma once

#include "cell_cases.h"
#include "core/egp_world/hearing_feed.h"

#include <array>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::hearing_feed_owner_cases {

inline std::optional<HearingFeedOwner> bind_listener(const World &world, const FixedStep &clock) {
	const std::array listeners{ HearingListener{ 1, world.find(1), 7, 2.0, 1 } };
	return HearingFeedOwner::bind(world, clock, listeners, 1);
}

inline std::vector<HearingObservation> expected(Handle listener, FixedStep::Count tick,
		std::optional<HearingPulse> pulse = std::nullopt) {
	return { { tick, 1, listener, pulse ? HearingStatus::Hit : HearingStatus::Miss,
			pulse ? std::size_t{ 1 } : std::size_t{ 0 }, pulse } };
}

inline bool providers() {
	World world;
	World other;
	FixedStep clock(10, 1);
	FixedStep twin(10, 1);
	const auto listener = world.create(1);
	const auto emitter = world.create(2, { 2, 0, 0 });
	const auto rows = world.snapshot();
	if (!other.restore(rows) || other.snapshot() != rows || other.epoch() == world.epoch()) {
		return false;
	}
	auto source = bind_listener(world, clock);
	if (!source) {
		return false;
	}
	const auto feed = source->feed();
	const auto copy = feed;
	const HearingPulse pulse{ 1, 9, 2, emitter, 7 };
	if (!feed.stage(std::array{ pulse }) || copy.stage({})) {
		return false;
	}
	HearingFeedOwner owner(std::move(*source));
	// Both providers have two scheduled ticks, the same open tick and the same debt.
	if (source->feed().stage({}) || copy.stage({}) || !clock.advance(20) || !twin.advance(20) ||
			clock.begin_tick() != 1 || twin.begin_tick() != 1 || source->tick(world, clock) ||
			owner.tick(world, twin) || owner.tick(other, clock) || feed.completed() ||
			!owner.tick(world, clock) || owner.tick(world, clock) || copy.completed() || feed.stage({}) ||
			!clock.complete_tick(1) || copy.completed() != expected(listener, 1, pulse)) {
		return false;
	}
	// A successful dispatch consumes the slot once. Drain the remaining tick without staging.
	return clock.outstanding() == 1 && !clock.begin_tick() && clock.advance(0) && clock.begin_tick() == 2 &&
			!feed.completed() && owner.tick(world, clock) && !copy.completed() && clock.complete_tick(2) &&
			feed.completed() == expected(listener, 2) && !owner.tick(world, clock);
}

inline bool replacement() {
	World world;
	FixedStep clock(1, 1);
	const auto listener = world.create(1);
	const auto emitter = world.create(2);
	auto slot = bind_listener(world, clock);
	if (!slot) {
		return false;
	}
	const auto old = slot->feed();
	const auto alias = old;
	const HearingPulse first{ 1, 1, 2, emitter, 7 };
	if (!old.stage(std::array{ first }) || !clock.advance(1) || clock.begin_tick() != 1 ||
			!slot->tick(world, clock) || !clock.complete_tick(1)) {
		return false;
	}
	const auto retained = alias.completed();
	auto incoming = bind_listener(world, clock);
	if (retained != expected(listener, 1, first) || !incoming) {
		return false;
	}
	const auto next = incoming->feed();
	const HearingPulse second{ 2, 2, 2, emitter, 7 };
	// Same live providers. Only the replaced owner loses its weak views.
	if (!next.stage({}) || incoming->feed().stage(std::array{ second })) {
		return false;
	}
	*slot = std::move(*incoming);
	if (old.completed() || alias.completed() || old.stage(std::array{ second }) || alias.stage({}) ||
			incoming->feed().stage({}) || next.stage(std::array{ second }) || slot->feed().completed() ||
			!clock.advance(1) || clock.begin_tick() != 2 || incoming->tick(world, clock) ||
			!slot->tick(world, clock) || next.completed() || !clock.complete_tick(2) ||
			next.completed() != expected(listener, 2)) {
		return false;
	}
	const auto surviving = slot->feed();
	slot.reset();
	return !next.completed() && !surviving.completed() && !next.stage({}) && !surviving.stage({}) &&
			retained == expected(listener, 1, first);
}

// A cell reload preserves both the World epoch and the listener ID.
inline bool reloaded_listener() {
	using namespace cell_cases;
	World world;
	FixedStep clock(1, 1);
	const documents::Draft draft(fixture_scene(), west_root);
	CellLifecycle cells(world, draft);
	const auto west_ticket = cells.prepare(west);
	const auto east_ticket = cells.prepare(east);
	if (!west_ticket || !east_ticket || !cells.activate(west_ticket) || !cells.activate(east_ticket)) {
		return false;
	}
	const auto original = world.find(west_root);
	const auto survivor = world.find(east_root);
	const auto emitter = world.find(east_child);
	const std::array listeners{
		HearingListener{ west_root, original, 7, 3, 1 },
		HearingListener{ east_root, survivor, 7, 3, 1 },
	};
	auto owner = HearingFeedOwner::bind(world, clock, listeners, 1);
	if (!owner) {
		return false;
	}
	const auto feed = owner->feed();
	const HearingPulse first{ 1, 1, east_child, emitter, 7 };
	if (!feed.stage(std::array{ first }) || !clock.advance(1) || clock.begin_tick() != 1 || !cells.deactivate(west)) {
		return false;
	}
	const auto reload = cells.prepare(west);
	if (!reload || !cells.activate(reload)) {
		return false;
	}
	const auto current = world.find(west_root);
	if (!world.alive(current) || world.alive(original) || current.epoch != original.epoch ||
			current.slot != original.slot || current.generation == original.generation ||
			world.find(east_root) != survivor || world.find(east_child) != emitter ||
			!owner->tick(world, clock) || feed.completed() || !clock.complete_tick(1)) {
		return false;
	}
	const auto observed = [&](HearingPulse pulse) {
		return std::vector<HearingObservation>{
			{ pulse.tick, west_root, original, HearingStatus::Lost, 0, std::nullopt },
			{ pulse.tick, east_root, survivor, HearingStatus::Hit, 1, pulse },
		};
	};
	const auto retained = feed.completed();
	if (retained != observed(first) || HearingFeedOwner::bind(world, clock, listeners, 1)) {
		return false;
	}
	// The new incarnation is audible only through an explicit new binding.
	const std::array fresh_listener{ HearingListener{ west_root, current, 7, 3, 1 } };
	auto fresh = HearingFeedOwner::bind(world, clock, fresh_listener, 1);
	const HearingPulse second{ 2, 1, east_child, emitter, 7 };
	return fresh && feed.stage(std::array{ second }) && fresh->feed().stage(std::array{ second }) &&
			clock.advance(1) && clock.begin_tick() == 2 && owner->tick(world, clock) && fresh->tick(world, clock) &&
			!feed.completed() && !fresh->feed().completed() && clock.complete_tick(2) &&
			feed.completed() == observed(second) && retained == observed(first) &&
			fresh->feed().completed() == std::vector<HearingObservation>{
				{ 2, west_root, current, HearingStatus::Hit, 1, second }
			};
}

inline bool epoch_change() {
	if (!reloaded_listener()) {
		return false;
	}
	World world;
	FixedStep clock(1, 1);
	const auto original = world.create(1);
	auto owner = bind_listener(world, clock);
	if (!owner) {
		return false;
	}
	const auto stale = owner->feed();
	if (!clock.advance(1) || clock.begin_tick() != 1 || !owner->tick(world, clock) ||
			!clock.complete_tick(1) || stale.completed() != expected(original, 1)) {
		return false;
	}
	const auto rows = world.snapshot();
	if (!world.restore(rows) || world.snapshot() != rows || world.epoch() == original.epoch ||
			stale.completed() || stale.stage({})) {
		return false;
	}
	auto fresh = bind_listener(world, clock);
	return fresh && fresh->feed().stage({}) && clock.advance(1) && clock.begin_tick() == 2 &&
			!owner->tick(world, clock) && fresh->tick(world, clock) && clock.complete_tick(2) &&
			fresh->feed().completed() == expected(world.find(1), 2) && !stale.completed() && !stale.stage({});
}

} // namespace egp::native_world_test::hearing_feed_owner_cases

inline bool run_hearing_feed_owner_cases() {
	namespace cases = egp::native_world_test::hearing_feed_owner_cases;
	const bool providers = cases::providers();
	const bool replacement = cases::replacement();
	const bool epoch_change = cases::epoch_change();
	return providers && replacement && epoch_change;
}
