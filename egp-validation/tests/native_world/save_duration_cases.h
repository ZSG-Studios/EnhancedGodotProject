#pragma once

#include "save_reconstruct_cases.h"

namespace egp::native_world_test::save_duration_cases {

using namespace cell_cases;
namespace replay = save_reconstruct_cases;
using replay::Stage;
using Count = FixedStep::Count;

inline bool receiver(const replay::Cut &cut, const Draft &base, Stage stage, Count required, Count other) {
	const auto clean = FixedStep::from_completed(required, 2, 7);
	const auto crossed = FixedStep::from_completed(other, 2, 7);
	const auto partial = FixedStep::from_completed(required, 2, 7);
	if (!clean || !crossed || !partial || !partial->advance(1) || cut.value.duration() != required ||
			!cut.image.expired() || !cut.value.matches(cut.selected)) {
		return false;
	}

	// Hold this donor, witness and authored catalog fixed throughout.
	const auto attempt = [&](Count expected, const FixedStep &clock) {
		return replay::reconstruct_with(cut, cut.selected, &base, stage, expected, clock);
	};
	if (attempt(other, *clean) || attempt(required, *crossed) || attempt(other, *crossed) ||
			!replay::at_cut(*clean, required, 7) || !replay::at_cut(*crossed, other, 7) ||
			!attempt(required, *clean)) {
		return false;
	}

	// A fraction cannot be reset in place. Retry with the same clean receiver
	// used above, without replacing the selection or advancing either clock.
	return !replay::at_cut(*partial, required, 7) && !attempt(required, *partial) &&
			partial->valid() && !partial->paused() && partial->duration() == required &&
			partial->scheduled() == 7 && partial->begun() == 7 && partial->completed() == 7 &&
			partial->outstanding() == 0 && partial->remainder() == 1 &&
			attempt(required, *clean) && replay::at_cut(*clean, required, 7) &&
			cut.value.matches(cut.selected) && cut.value.duration() == required;
}

inline bool clock_refusals(const replay::Cut &cut, const Draft &base, Stage stage, Count required) {
	const auto selected = cut.selected;
	const auto &value = cut.value;
	const auto identity = value.identity();
	const auto generation = value.generation();
	const auto tail = value.tail();
	const auto checkpoint = value.checkpoint();
	const auto draft = value.draft();
	const auto cells = value.active_cells();
	const auto outcomes = value.outcomes();
	const auto types = value.types();
	const auto policy = value.tag_policy();
	const auto retained = [&] {
		return cut.image.expired() && cut.selected == selected && value.matches(selected) &&
				value.identity() == identity && value.generation() == generation && value.tail() == tail &&
				value.duration() == required && value.checkpoint() == checkpoint && value.outcomes() == outcomes &&
				value.active_cells() == cells && value.types() == types && policy && value.tag_policy() &&
				value.tag_policy()->capacity == policy->capacity && value.tag_policy()->declarations == policy->declarations &&
				replay::same_authored_dependencies(value.draft(), draft, true) && replay::keys(value.draft(), stage);
	};
	const auto attempt = [&](const FixedStep &clock) {
		return replay::reconstruct_with(cut, selected, &base, stage, required, clock);
	};
	const auto unchanged = [&](const FixedStep &clock, bool paused, Count debt) {
		return clock.valid() && clock.paused() == paused && clock.duration() == required &&
				clock.scheduled() == 7 + debt && clock.begun() == 7 && clock.completed() == 7 &&
				clock.outstanding() == debt && clock.remainder() == 0;
	};

	const auto paused_case = [&] {
		const auto clock = FixedStep::from_completed(required, 2, 7);
		if (!clock || !retained()) {
			return false;
		}
		clock->pause();
		if (!unchanged(*clock, true, 0) || attempt(*clock) || !unchanged(*clock, true, 0) ||
				replay::at_cut(*clock, required, 7) || !retained()) {
			return false;
		}
		clock->resume();
		return unchanged(*clock, false, 0) && attempt(*clock) && unchanged(*clock, false, 0) && retained();
	};

	const auto debt_case = [&] {
		const auto clean = FixedStep::from_completed(required, 2, 7);
		const auto pending = FixedStep::from_completed(required, 2, 7);
		if (!clean || !pending || !retained() || !attempt(*clean) || !unchanged(*clean, false, 0) ||
				!retained() || !pending->advance(required) || !unchanged(*pending, false, 1)) {
			return false;
		}
		// Leave tick 8 scheduled. A clean retry must never discard another receiver's debt.
		if (attempt(*pending) || !unchanged(*pending, false, 1) || replay::at_cut(*pending, required, 7) ||
				!unchanged(*clean, false, 0) || !retained()) {
			return false;
		}
		return attempt(*clean) && unchanged(*clean, false, 0) && unchanged(*pending, false, 1) && retained();
	};

	const bool paused = paused_case();
	const bool indebted = debt_case();
	return paused && indebted;
}

inline bool pair(Stage stage) {
	const auto scene = fixture_scene();
	const Draft base(scene, west_root);
	const auto ten = replay::capture_from(stage, scene, 10);
	const auto eleven = replay::capture_from(stage, scene, 11);
	if (!ten || !eleven || ten->value.checkpoint() != eleven->value.checkpoint() ||
			ten->value.outcomes() != eleven->value.outcomes() ||
			ten->value.active_cells() != eleven->value.active_cells() ||
			!replay::same_authored_dependencies(ten->value.draft(), eleven->value.draft(), true)) {
		return false;
	}
	const bool first = receiver(*ten, base, stage, 10, 11);
	const bool second = receiver(*eleven, base, stage, 11, 10);
	const bool ten_clocks = clock_refusals(*ten, base, stage, 10);
	const bool eleven_clocks = clock_refusals(*eleven, base, stage, 11);
	return first && second && ten_clocks && eleven_clocks;
}

inline bool elapsed() {
	const auto ten = FixedStep::from_completed(10, 2, 7);
	const auto eleven = FixedStep::from_completed(11, 2, 7);
	return ten && eleven && ten->advance(10) && eleven->advance(10) &&
			ten->scheduled() == 8 && !ten->remainder() && ten->begin_tick() == 8 &&
			eleven->scheduled() == 7 && eleven->remainder() == 10 && !eleven->begin_tick() &&
			ten->completed() == 7 && eleven->completed() == 7;
}

} // namespace egp::native_world_test::save_duration_cases

inline bool run_save_duration_cases() {
	namespace duration_cases = egp::native_world_test::save_duration_cases;
	const bool elapsed = duration_cases::elapsed();
	const bool s = duration_cases::pair(duration_cases::Stage::S);
	const bool t = duration_cases::pair(duration_cases::Stage::T);
	return elapsed && s && t;
}
