"""Portable controls for StepTimeline's last reachable observation barrier."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


VALIDATION = Path(__file__).resolve().parents[1]
PROVIDER = VALIDATION.parents[1] / "egp-engine/core/egp_world/step_timeline.cpp"
FIXTURE = VALIDATION / "native_world/timeline_cases.h"


class TimelineHorizonTests(unittest.TestCase):
    def check(self, path, verify, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(path=path.name, mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(source, changed)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_rate_horizon_refuses_even_when_queue_is_empty(self):
        def verify(source):
            require_order(body(source, "StepTimeline::change_step("), """
                if (!duration || !drained() || duration == step->duration()) { return false; }
                const Count now = simulated();
                if (duration > maximum - now) { return false; }
                auto saved = timers->capture();
            """,
                "for (const auto &item : saved->pending)",
                "history.push_back({ step->completed(), now, step->duration(), duration });",
                "timers = std::move(queue);", "step = std::move(next);",
            )

        self.check(PROVIDER, verify,
                   ("if (duration > maximum - now) { return false; }", ""),
                   ("if (duration > maximum - now) { return false; }",
                    "if (duration >= maximum - now) { return false; }"),
                   ("if (duration > maximum - now) { return false; } auto saved = timers->capture();",
                    "auto saved = timers->capture(); if (duration > maximum - now) { return false; }"))

    def test_advance_reserves_whole_barriers_before_mutating_clock(self):
        def verify(source):
            self.assertEqual(body(source, "StepTimeline::advance("), compact("""
                if (!valid()) { return false; }
                if (!step->paused()) {
                    const Count duration = step->duration();
                    const Count room = maximum - simulated() - step->outstanding() * duration;
                    const Count whole_room = room - room % duration;
                    if (step->remainder() > whole_room || elapsed > whole_room - step->remainder()) {
                        return false;
                    }
                }
                return step->advance(elapsed);
            """))

        self.check(PROVIDER, verify,
                   (" - step->outstanding() * duration", ""),
                   ("room - room % duration", "room"),
                   ("step->remainder() > whole_room || ", ""),
                   ("elapsed > whole_room - step->remainder()", "elapsed > whole_room"),
                   ("if (step->remainder() > whole_room || elapsed > whole_room - step->remainder())",
                    "if (!step->advance(elapsed) || step->remainder() > whole_room)"))

    def test_empty_queue_case_preserves_state_and_allows_exact_fit(self):
        def verify(source):
            require_order(body(source, "bool check_empty_queue_horizon("), """
                StepTimeline timeline(world, maximum - 1, 1);
                const TimelineSnapshot before{ { 1, maximum - 1, 0, {} }, maximum - 1, false, {} };
            """, "complete(timeline, maximum - 1, 1, 1) && timeline.poll() == no_events && timeline.capture() == before",
                "!timeline.change_step(2) && timeline.capture() == before && timeline.changes().empty()", """
                const TimelineSnapshot retried{ { 1, 1, 0, {} }, maximum - 1, false,
                    { { 1, maximum - 1, maximum - 1, 1 } } };
                const TimelineSnapshot exhausted{ { 2, 1, 0, {} }, maximum, false, retried.changes };
            """, """
                timeline.change_step(1) && timeline.capture() == retried &&
                complete(timeline, 1, 2, 1) && timeline.poll() == no_events &&
                timeline.valid() && timeline.capture() == exhausted
            """)

        self.check(FIXTURE, verify,
                   ("!timeline.change_step(2) && timeline.capture() == before", "timeline.capture() == before"),
                   ("timeline.capture() == before && timeline.changes().empty()", "timeline.changes().empty()"),
                   ("timeline.change_step(1) && timeline.capture() == retried", "timeline.capture() == retried"))

    def test_fraction_case_requires_both_refusals_and_exhausted_reopen(self):
        def verify(source):
            require_order(body(source, "bool check_final_fraction_rejection("),
                "complete(timeline, maximum - 3, 1, 1) && timeline.poll() == no_events && timeline.change_step(2)",
                "!timeline.advance(3) && timeline.capture() == before && timeline.poll() == no_events", """
                timeline.advance(1) && timeline.begin_tick() == 0 && timeline.clock().remainder() == 1 &&
                !timeline.advance(2) && timeline.clock().remainder() == 1 &&
                timeline.clock().completed() == 1 && timeline.clock().outstanding() == 0 &&
                timeline.clock().duration() == 2 && timeline.simulated() == maximum - 3 &&
                timeline.changes() == before.changes && !timeline.capture() && timeline.poll() == no_events
            """, """
                const TimelineSnapshot settled{ { 2, 2, 0, {} }, maximum - 1, false, before.changes };
                const TimelineSnapshot exhausted{ { 3, 1, 0, {} }, maximum, false,
                    { { 1, maximum - 3, maximum - 3, 2 }, { 2, maximum - 1, 2, 1 } } };
            """,
                "complete(timeline, 1, 2, 1) && timeline.poll() == no_events && timeline.capture() == settled",
                "timeline.change_step(1) && complete(timeline, 1, 3, 1) && timeline.poll() == no_events",
                "timeline.valid() && timeline.capture() == exhausted",
                "auto reopened = StepTimeline::restore(world, 1, exhausted);", """
                reopened && reopened->valid() && reopened->capture() == exhausted &&
                !reopened->advance(1) && !reopened->change_step(2) && reopened->begin_tick() == 0 &&
                reopened->poll() == no_events && reopened->capture() == exhausted
            """)

        self.check(FIXTURE, verify,
                   ("!timeline.advance(3) && ", ""),
                   ("!timeline.advance(2) && timeline.clock().remainder() == 1", "timeline.clock().remainder() == 1"),
                   ("timeline.changes() == before.changes && !timeline.capture()", "!timeline.capture()"),
                   ("auto reopened = StepTimeline::restore(world, 1, exhausted);",
                    "auto reopened = StepTimeline::restore(world, 1, settled);"),
                   ("!reopened->advance(1) && ", ""))

    def test_wrapper_keeps_all_legacy_cases_and_requires_both_horizon_cases(self):
        def verify(source):
            self.assertEqual(body(source, "bool run_timeline_cases()"), compact("""
                using namespace egp::native_world_test::timeline_cases;
                const bool original = check_five_seconds() && check_pending_rate_rejection() && check_overflow();
                const bool empty_queue = check_empty_queue_horizon();
                const bool final_fraction = check_final_fraction_rejection();
                return original && empty_queue && final_fraction;
            """))

        self.check(FIXTURE, verify,
                   ("&& check_pending_rate_rejection()", ""),
                   ("return original && empty_queue && final_fraction;", "return original && final_fraction;"),
                   ("return original && empty_queue && final_fraction;", "return original && empty_queue;"))


if __name__ == "__main__":
    unittest.main()
