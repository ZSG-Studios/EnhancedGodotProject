#pragma once

#include "character_arrival_horizon_setup.h"
#include "core/egp_world/character_arrival.h"

#include <cstddef>
#include <limits>

namespace egp::native_world_test::character_arrival_horizon_cases {

namespace setup = character_arrival_horizon_setup;
using setup::Path;

inline bool same_origin(const CharacterCheckpoint &a, const CharacterCheckpoint &b) {
	return a.record.key == b.record.key && a.record.value == b.record.value &&
			a.player == b.player && a.character == b.character &&
			a.timed.world() == b.timed.world() && a.timed.timers() == b.timed.timers();
}

inline bool exercise(std::size_t workers, Path path) {
	// Derive the expected clock independently of the setup's rate calculation.
	using Count = FixedStep::Count;
	constexpr Count high_bit = Count{ 1 } << 63;
	constexpr Count maximum = (std::numeric_limits<Count>::max)();
	const Count duration = path == Path::Insufficient ? high_bit : (path == Path::ExactFit ? high_bit - 1 : maximum);
	const Count published = path == Path::ExactFit ? 2 : 1;
	auto owner = setup::make(workers, path);
	if (!owner || !owner->trip) {
		return false;
	}
	auto &trip = owner->trip;
	const auto ticket = trip->ticket();
	const auto actor = trip->resolve(ticket);
	const auto image = trip->capture();
	const auto origin = trip->origin_checkpoint();
	const auto before = CharacterArrival::inspect(*trip);
	if (!ticket || !actor || !character_trip_cases::matches(*actor, ticket, true) ||
			!image || image->tick != published || trip->tick() != published || trip->duration() != duration ||
			origin.timed.world().tick != published || origin.timed.timers() != TimerSnapshot{ published, duration, 1, {} } ||
			before.scheduled != published || before.begun != published || before.completed != published ||
			before.duration != duration || before.outstanding || before.remainder || before.paused ||
			before.started != workers || before.joined || !before.completion_attached) {
		return false;
	}

	if (path == Path::Exhausted || path == Path::Insufficient) {
		const auto *original = trip.get();
		for (int attempt = 0; attempt < 2; ++attempt) {
			auto refused = CharacterArrival::continue_arrival(trip, ticket, owner->types);
			if (refused || !trip || trip.get() != original || trip->ticket() != ticket ||
					trip->tick() != published || trip->duration() != duration) {
				return false;
			}
			const auto after = CharacterArrival::inspect(*trip);
			const auto live = trip->resolve(ticket);
			if (!before.same_owners(after) || after != before || !live || live->handle != actor->handle ||
					!character_trip_cases::matches(*live, ticket, true) || trip->capture() != image ||
					!same_origin(trip->origin_checkpoint(), origin)) {
				return false;
			}
		}
		return true;
	}

	// Constant has no elapsed cap. ExactFit has exactly one interval left.
	auto arrival = CharacterArrival::continue_arrival(trip, ticket, owner->types);
	if (!arrival || trip) {
		return false;
	}
	auto expected = before;
	expected.completion_attached = false;
	const auto transferred = arrival->state();
	const auto fresh = arrival->actor();
	if (!before.same_owners(transferred) || transferred != expected || arrival->observation() ||
			arrival->capture() != image || !same_origin(arrival->origin_checkpoint(), origin) ||
			!fresh || fresh->handle.epoch == ticket || arrival->alive(actor->handle) ||
			!character_trip_cases::matches(*fresh, fresh->handle.epoch, true) ||
			arrival->find(actor->id) != fresh->handle || !arrival->alive(fresh->handle)) {
		return false;
	}

	auto advanced = *image;
	advanced.tick = published + 1;
	expected.scheduled = expected.begun = expected.completed = advanced.tick;
	const auto completed_once = [&]() {
		const auto observation = arrival->observation();
		const auto live = arrival->actor();
		return observation && observation->count == 1 && observation->tick == advanced.tick &&
				observation->delta == duration && observation->records == advanced.records &&
				arrival->state() == expected && arrival->capture() == advanced && live &&
				live->handle == fresh->handle && character_trip_cases::matches(*live, fresh->handle.epoch, true) &&
				same_origin(arrival->origin_checkpoint(), origin);
	};
	// A repeat checks one-shot behavior only. Elapsed room is private.
	return arrival->step_one() && completed_once() && !arrival->step_one() && completed_once();
}

} // namespace egp::native_world_test::character_arrival_horizon_cases

inline bool run_character_arrival_horizon_cases() {
	namespace cases = egp::native_world_test::character_arrival_horizon_cases;
	const bool exhausted_one = cases::exercise(1, cases::Path::Exhausted);
	const bool constant_one = cases::exercise(1, cases::Path::Constant);
	const bool insufficient_one = cases::exercise(1, cases::Path::Insufficient);
	const bool exact_fit_one = cases::exercise(1, cases::Path::ExactFit);
	const bool exhausted_two = cases::exercise(2, cases::Path::Exhausted);
	const bool constant_two = cases::exercise(2, cases::Path::Constant);
	const bool insufficient_two = cases::exercise(2, cases::Path::Insufficient);
	const bool exact_fit_two = cases::exercise(2, cases::Path::ExactFit);
	return exhausted_one && constant_one && insufficient_one && exact_fit_one &&
			exhausted_two && constant_two && insufficient_two && exact_fit_two;
}
