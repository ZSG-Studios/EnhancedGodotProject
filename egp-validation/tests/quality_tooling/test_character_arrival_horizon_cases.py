"""Portable source controls for the native arrival horizon fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/character_arrival_horizon_cases.h"
EXERCISE = "inline bool exercise(std::size_t workers, Path path)"
SETUP = """
    using Count = FixedStep::Count;
    constexpr Count high_bit = Count{ 1 } << 63;
    constexpr Count maximum = (std::numeric_limits<Count>::max)();
    const Count duration = path == Path::Insufficient ? high_bit : (path == Path::ExactFit ? high_bit - 1 : maximum);
    const Count published = path == Path::ExactFit ? 2 : 1;
    auto owner = setup::make(workers, path);
    if (!owner || !owner->trip) { return false; }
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
"""
REFUSAL = """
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
"""
CONTINUATION = """
    auto arrival = CharacterArrival::continue_arrival(trip, ticket, owner->types);
    if (!arrival || trip) { return false; }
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
    return arrival->step_one() && completed_once() && !arrival->step_one() && completed_once();
"""


class CharacterArrivalHorizonCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(mutation=original):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def require_exercise(self, source):
        self.assertEqual(body(source, EXERCISE), compact(SETUP + REFUSAL + CONTINUATION))
        self.assertEqual(body(source, "inline bool same_origin("), compact("""
            return a.record.key == b.record.key && a.record.value == b.record.value &&
                    a.player == b.player && a.character == b.character &&
                    a.timed.world() == b.timed.world() && a.timed.timers() == b.timed.timers();
        """))

    def test_all_paths_start_from_real_live_trip_and_attached_clock(self):
        self.check_mutations(
            self.require_exercise,
            ("setup::make(workers, path)", "setup::make(workers, Path::Constant)"),
            ("!owner || !owner->trip", "!owner"),
            ("!ticket || !actor ||", "!ticket ||"),
            ("!image || image->tick != published", "image->tick != published"),
            ("const auto before = CharacterArrival::inspect(*trip);", "const auto before = ArrivalState{};"),
            ("before.begun != published", "before.begun != 1"),
            ("before.duration != duration", "false"),
            ("Count{ 1 } << 63", "Count{ 1 } << 62"),
            ("path == Path::Insufficient ? high_bit", "path == Path::Insufficient ? high_bit - 1"),
            ("path == Path::ExactFit ? high_bit - 1 : maximum", "path == Path::ExactFit ? high_bit : maximum"),
            ("const Count published = path == Path::ExactFit ? 2 : 1;", "const Count published = 1;"),
            ("origin.timed.world().tick != published ||", ""),
            ("TimerSnapshot{ published, duration, 1, {} }", "TimerSnapshot{ published, duration, 0, {} }"),
            ("before.remainder ||", ""),
            ("before.started != workers", "before.started != 1"),
            ("!before.completion_attached", "before.completion_attached"),
        )

    def test_twice_refused_trip_preserves_identity_and_full_state(self):
        self.check_mutations(
            self.require_exercise,
            ("path == Path::Exhausted || path == Path::Insufficient", "path == Path::Exhausted"),
            ("attempt < 2", "attempt < 1"),
            ("trip->ticket() != ticket ||", ""),
            ("auto refused = CharacterArrival::continue_arrival(trip, ticket, owner->types);", "auto refused = nullptr;"),
            ("if (refused || !trip ||", "if (!refused || !trip ||"),
            ("trip.get() != original ||", ""),
            ("!before.same_owners(after) ||", ""),
            ("after != before ||", ""),
            ("!live || live->handle != actor->handle ||", ""),
            ("trip->capture() != image ||", ""),
            ("!same_origin(trip->origin_checkpoint(), origin)", "false"),
            ("&& a.timed.timers() == b.timed.timers()", ""),
        )

    def test_successful_paths_transfer_owners_and_observe_the_next_tick_once(self):
        self.check_mutations(
            self.require_exercise,
            ("if (!arrival || trip)", "if (!arrival)"),
            ("expected.completion_attached = false;", "expected.completion_attached = true;"),
            ("!before.same_owners(transferred) ||", ""),
            ("arrival->observation() ||", ""),
            ("!fresh || fresh->handle.epoch == ticket ||", "false ||"),
            ("arrival->alive(actor->handle) ||", ""),
            ("advanced.tick = published + 1;", "advanced.tick = 2;"),
            ("expected.scheduled = expected.begun = expected.completed = advanced.tick;",
             "expected.scheduled = expected.begun = advanced.tick;"),
            ("observation && observation->count == 1", "observation && observation->count == 2"),
            ("observation->delta == duration &&", ""),
            ("observation->tick == advanced.tick &&", ""),
            ("auto arrival = CharacterArrival::continue_arrival(trip, ticket, owner->types);", "auto arrival = nullptr;"),
            ("observation->records == advanced.records &&", ""),
            ("arrival->state() == expected &&", ""),
            ("arrival->capture() == advanced &&", ""),
            ("&& !arrival->step_one() && completed_once()", ""),
        )

    def test_eight_worker_path_results_are_independent_and_required(self):
        attempts = [
            (f"{label}_{worker}", f"cases::exercise({count}, cases::Path::{kind})")
            for count, worker in ((1, "one"), (2, "two"))
            for label, kind in (
                ("exhausted", "Exhausted"), ("constant", "Constant"),
                ("insufficient", "Insufficient"), ("exact_fit", "ExactFit"),
            )
        ]
        bindings = [f"const bool {name} = {call};" for name, call in attempts]
        outcome = "return " + " && ".join(name for name, _ in attempts) + ";"

        def verify(source):
            self.assertIn(compact('#include "character_arrival_horizon_setup.h"'), source)
            self.assertIn(compact('#include "core/egp_world/character_arrival.h"'), source)
            self.assertEqual(
                body(source, "inline bool run_character_arrival_horizon_cases()"),
                compact("namespace cases = egp::native_world_test::character_arrival_horizon_cases;"
                        + "".join(bindings) + outcome),
            )

        mutations = [('#include "character_arrival_horizon_setup.h"', "")]
        for (name, call), binding in zip(attempts, bindings, strict=True):
            mutations.extend((
                (binding, ""),
                (call, "true"),
                (outcome, "return " + " && ".join(result for result, _ in attempts if result != name) + ";"),
            ))
        for previous, current in zip(bindings, bindings[1:]):
            mutations.append((previous + current, current + previous))
        mutations.extend((
            ("cases::exercise(2, cases::Path::Exhausted)", "cases::exercise(1, cases::Path::Exhausted)"),
            ("cases::exercise(2, cases::Path::Constant)", "exhausted_two && cases::exercise(2, cases::Path::Constant)"),
            ("cases::exercise(2, cases::Path::ExactFit)", "insufficient_two && cases::exercise(2, cases::Path::ExactFit)"),
        ))
        self.check_mutations(verify, *mutations)


if __name__ == "__main__":
    unittest.main()
