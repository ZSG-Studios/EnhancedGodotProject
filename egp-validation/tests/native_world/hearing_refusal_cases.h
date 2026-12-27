#pragma once

#include "core/egp_world/hearing.h"

#include <array>
#include <cstddef>
#include <limits>
#include <vector>

namespace egp::native_world_test::hearing_refusal_cases {

inline bool registration() {
	World world;
	World other;
	FixedStep clock(1, 1);
	std::vector<HearingListener> listeners;
	for (StableId id = 1; id <= 257; ++id) {
		listeners.push_back({ id, world.create(id), 1, 1.0, 1 });
	}
	const auto foreign = other.create(1);
	if (foreign == Handle{} || Hearing::max_listeners != 256 || Hearing::bind(world, clock, {}, 1) ||
			Hearing::bind(world, clock, listeners, 257)) {
		return false;
	}
	listeners.pop_back();
	if (!Hearing::bind(world, clock, listeners, 256) || Hearing::bind(world, clock, listeners, 0)) {
		return false;
	}
	const auto first = listeners.front();
	const auto second = listeners[1];
	const auto rejects = [&](HearingListener a, HearingListener b) {
		return !Hearing::bind(world, clock, std::array{ a, b }, 2);
	};
	return rejects(second, first) && rejects(first, first) && rejects({ 1, foreign, 1, 1.0, 1 }, second) &&
			rejects({ 1, second.owner, 1, 1.0, 1 }, second) && rejects(first, { 2, second.owner, 0, 1.0, 1 }) &&
			rejects(first, { 2, second.owner, 1, -1.0, 1 }) && rejects(first, { 2, second.owner, 1, 1.0, 0 }) &&
			rejects(first, { 2, second.owner, 1, std::numeric_limits<double>::quiet_NaN(), 1 }) &&
			clock.advance(1) && clock.begin_tick() == 1 && rejects(first, second);
}

inline bool retry_and_retain() {
	World world;
	World other;
	FixedStep clock(1, 1);
	const auto owner = world.create(1);
	const auto emitter = world.create(2);
	const auto foreign = other.create(2);
	const std::array listeners{ HearingListener{ 1, owner, 1, 2.0, 1 } };
	auto hearing = Hearing::bind(world, clock, listeners, 2);
	if (!hearing || emitter == Handle{} || foreign == Handle{} || hearing->completed() || hearing->observe({}) ||
			!clock.advance(1) || clock.begin_tick() != 1) {
		return false;
	}
	// A valid first hit must not escape when a later pulse is malformed.
	const HearingPulse hit{ 1, 2, 2, emitter, 1 };
	const auto rejects = [&](HearingPulse tail) {
		return !hearing->observe(std::array{ hit, tail }) && !hearing->completed() &&
				clock.begun() == 1 && clock.completed() == 0;
	};
	if (!rejects({ 2, 3, 2, emitter, 1 }) || !rejects({ 1, 3, 2, foreign, 1 }) ||
			!rejects({ 1, 3, 1, emitter, 1 }) || !rejects({ 1, 3, 2, emitter, 0 }) ||
			!rejects(hit) || !rejects({ 1, 1, 2, emitter, 1 }) ||
			hearing->observe(std::array{ HearingPulse{ 1, 0, 2, emitter, 1 } })) {
		return false;
	}
	if (!hearing->observe(std::array{ hit }) || hearing->observe({}) || hearing->completed() ||
			!clock.complete_tick(1) || hearing->observe({})) {
		return false;
	}
	const auto retained = hearing->completed();
	if (!retained || retained->size() != 1 || !world.destroy(emitter) || !clock.advance(1) ||
			clock.begin_tick() != 2 || hearing->observe(std::array{ hit }) || hearing->completed() != retained ||
			!hearing->observe({}) || hearing->completed() || !clock.complete_tick(2)) {
		return false;
	}
	const auto empty = hearing->completed();
	hearing.reset();
	const auto &old = retained->front();
	return empty && empty->size() == 1 && empty->front().tick == 2 && empty->front().status == HearingStatus::Miss &&
			empty->front().examined == 0 && !empty->front().hit && old.tick == 1 && old.listener == 1 &&
			old.owner == owner && old.status == HearingStatus::Hit && old.examined == 1 && old.hit &&
			old.hit->tick == 1 && old.hit->ordinal == 2 && old.hit->source == 2 &&
			old.hit->emitter == emitter && old.hit->category == 1 && !world.alive(old.hit->emitter);
}

inline bool replaced_world() {
	World world;
	FixedStep clock(1, 1);
	const auto owner = world.create(1);
	const std::array listeners{ HearingListener{ 1, owner, 1, 1.0, 1 } };
	auto hearing = Hearing::bind(world, clock, listeners, 1);
	const auto rows = world.snapshot();
	return hearing && world.restore(rows) && world.snapshot() == rows && world.epoch() != owner.epoch &&
			clock.advance(1) && clock.begin_tick() == 1 && !hearing->observe({}) && !hearing->completed();
}

inline bool cutoff(std::size_t individual, std::size_t shared) {
	World world;
	FixedStep clock(1, 1);
	const auto owner = world.create(1);
	const auto emitter = world.create(2);
	const std::array listeners{ HearingListener{ 1, owner, 1, 2.0, individual } };
	auto hearing = Hearing::bind(world, clock, listeners, shared);
	if (!hearing || Hearing::max_pulses != 1024 || !world.alive(emitter) ||
			!clock.advance(1) || clock.begin_tick() != 1) {
		return false;
	}
	std::vector<HearingPulse> pulses;
	for (std::size_t i = 1; i <= 1025; ++i) {
		pulses.push_back({ 1, i, 1, owner, 1 });
	}
	pulses[1023] = { 1, 1024, 2, emitter, 1 };
	if (hearing->observe(pulses) || hearing->completed()) {
		return false;
	}
	pulses.pop_back();
	if (!hearing->observe(pulses) || !clock.complete_tick(1)) {
		return false;
	}
	const auto result = hearing->completed();
	if (!result || result->size() != 1) {
		return false;
	}
	const auto &row = result->front();
	if (individual == 1 || shared == 1) {
		return row.status == HearingStatus::Truncated && row.examined == 1 && !row.hit;
	}
	return row.status == HearingStatus::Hit && row.examined == 1024 && row.hit &&
			row.hit->ordinal == 1024 && row.hit->emitter == emitter;
}

} // namespace egp::native_world_test::hearing_refusal_cases

inline bool run_hearing_refusal_cases() {
	namespace cases = egp::native_world_test::hearing_refusal_cases;
	const bool registration = cases::registration();
	const bool retry = cases::retry_and_retain();
	const bool replaced = cases::replaced_world();
	const bool individual = cases::cutoff(1, 1024);
	const bool shared = cases::cutoff(1024, 1);
	const bool full = cases::cutoff(1024, 1024);
	return registration && retry && replaced && individual && shared && full;
}
