"""Portable source controls for the opt-in Session timer rate fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "session_timer_rate_cases.h"
EXERCISE = "inline bool exercise(std::size_t workers)"


class SessionTimerRateCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def reject_mutations(self, signature, verify, *mutations):
        source = body(self.source, signature)
        verify(source)
        for before, after in mutations:
            with self.subTest(before=before, after=after):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                mutant = source.replace(needle, compact(after), 1)
                self.assertNotEqual(mutant, source)
                with self.assertRaises(AssertionError):
                    verify(mutant)

    def test_worker_modes_are_required_and_independent(self):
        def verify(source):
            self.assertEqual(source, compact("""
                namespace cases = egp::native_world_test::session_timer_rate_cases;
                const bool serial = cases::exercise(1);
                const bool parallel = cases::exercise(2);
                return serial && parallel;
            """))

        self.reject_mutations(
            "inline bool run_session_timer_rate_cases()", verify,
            ("cases::exercise(2)", "cases::exercise(1)"),
            ("const bool parallel = cases::exercise(2);", ""),
            ("= cases::exercise(2)", "= serial && cases::exercise(2)"),
            ("return serial && parallel;", "return parallel;"),
            ("return serial && parallel;", "return serial;"),
        )

    def test_boundary_refusals_preserve_debt_remainder_and_remaining_units(self):
        def verify(source):
            require_order(
                source,
                "config.duration = 100;",
                "config.max_ticks_per_batch = 1;",
                "config.workers = workers;",
                """const auto timers = RuntimeTimers::attach_bounded(source, 1);
                const TimerEvent event{ 1, *root, *child, 1, 11 };
                if (!timers || timers->schedule(*root, *child, 1, 11, 50) != event.id) { return false; }""",
                """if (!source.advance(200) || !tick_counts(source, 2, 1, 1, 0) || timers->change_step(source, 250) ||
                    !tick_counts(source, 2, 1, 1, 0) || !source.advance(0) ||
                    !pending(timers->capture(source), event, 2, 100, 4800) ||
                    !source.advance(50) || !tick_counts(source, 2, 2, 0, 50) || timers->change_step(source, 250) ||
                    !tick_counts(source, 2, 2, 0, 50) || !source.advance(50) ||
                    !pending(timers->capture(source), event, 3, 100, 4700) || !quiet(source, *timers, 100, 17)) {
                    return false;
                }""",
            )

        self.reject_mutations(
            EXERCISE, verify,
            ("timers->schedule(*root, *child, 1, 11, 50)", "timers->schedule(*root, *child, 1, 11, 49)"),
            ("!tick_counts(source, 2, 1, 1, 0) || timers->change_step(source, 250)",
             "!tick_counts(source, 2, 1, 1, 0)"),
            ("!tick_counts(source, 2, 1, 1, 0) || !source.advance(0)", "!source.advance(0)"),
            ("!source.advance(0)", "!source.advance(100)"),
            ("!tick_counts(source, 2, 2, 0, 50) || timers->change_step(source, 250)",
             "!tick_counts(source, 2, 2, 0, 50)"),
            ("!tick_counts(source, 2, 2, 0, 50) || !source.advance(50)", "!source.advance(50)"),
            ("event, 2, 100, 4800", "event, 2, 100, 4900"),
            ("event, 3, 100, 4700", "event, 3, 100, 4800"),
        )

    def test_live_retime_control_and_two_rate_receiver_match_deadline(self):
        def verify(source):
            require_order(
                source,
                """const auto saved = timers->capture(source);
                if (!pending(saved, event, 20, 100, 3000) || timers->change_step(source, 0) ||
                    timers->change_step(source, 100) || !timers->change_step(source, 250) ||
                    !pending(timers->capture(source), event, 20, 250, 3000) ||
                    timers->schedule(*root, *child, 1, 12, 1) || !quiet(source, *timers, 250, 11)) {
                    return false;
                }""",
                """const auto fast_forward = timers->capture(source);
                source.stop();
                if (!pending(fast_forward, event, 31, 250, 250) ||
                    !finish(types, *fast_forward, event, 32, 250, workers)) { return false; }""",
                """auto control = reopen(types, *saved, workers);
                if (!control || !quiet(*control->runtime, control->timers, 100, 29) ||
                    !control->runtime->advance(100) || control->timers.take_due() != Rows{ { 50, event } }) {
                    return false;
                }
                control.reset();""",
                """auto fork = reopen(types, *saved, workers);
                if (!fork) { return false; }
                const auto *identity = &fork->runtime->clock();
                if (timers->change_step(*fork->runtime, 400) || !fork->timers.change_step(*fork->runtime, 400) ||
                    &fork->runtime->clock() != identity || identity->duration() != 400 ||
                    !quiet(*fork->runtime, fork->timers, 400, 7) ||
                    !pending(fork->timers.capture(*fork->runtime), event, 27, 400, 200) ||
                    !fork->timers.change_step(*fork->runtime, 100) || &fork->runtime->clock() != identity ||
                    identity->duration() != 100 || !pending(fork->timers.capture(*fork->runtime), event, 27, 100, 200) ||
                    !quiet(*fork->runtime, fork->timers, 100, 1)) { return false; }""",
                """const auto last = fork->timers.capture(*fork->runtime);
                fork.reset();
                return pending(last, event, 28, 100, 100) && finish(types, *last, event, 29, 100, workers) &&
                    pending(saved, event, 20, 100, 3000);""",
            )

        self.reject_mutations(
            EXERCISE, verify,
            ("timers->change_step(source, 0)", "false"),
            ("timers->change_step(source, 100)", "false"),
            ("!timers->change_step(source, 250)", "false"),
            ("timers->schedule(*root, *child, 1, 12, 1)", "false"),
            ("quiet(source, *timers, 250, 11)", "quiet(source, *timers, 250, 12)"),
            ("finish(types, *fast_forward, event, 32, 250, workers)", "true"),
            ("Rows{ { 50, event } }", "Rows{ { 49, event } }"),
            ("timers->change_step(*fork->runtime, 400)", "false"),
            ("!fork->timers.change_step(*fork->runtime, 400)", "false"),
            ("!fork->timers.change_step(*fork->runtime, 100)", "false"),
            ("&fork->runtime->clock() != identity || identity->duration() != 400", "false"),
            ("event, 27, 400, 200", "event, 27, 400, 400"),
            ("event, 27, 100, 200", "event, 27, 100, 100"),
            ("fork.reset();", ""),
            ("finish(types, *last, event, 29, 100, workers)", "true"),
            ("&& pending(saved, event, 20, 100, 3000)", ""),
        )

    def test_pending_witness_requires_exact_tick_step_event_and_units(self):
        def verify(source):
            self.assertEqual(source, compact("""
                return image && image->world().tick == tick &&
                    image->timers() == TimerSnapshot{ tick, step, event.id, { { event, remaining } } };
            """))

        self.reject_mutations(
            "inline bool pending(", verify,
            ("image->world().tick == tick", "true"),
            ("TimerSnapshot{ tick, step, event.id, { { event, remaining } } }",
             "TimerSnapshot{ tick, step, event.id, {} }"),
            ("{ { event, remaining } }", "{ { event, 0 } }"),
        )

    def test_last_millisecond_requires_one_delivery_and_no_replay(self):
        def verify(source):
            require_order(
                source,
                """auto receiver = reopen(types, image, workers);
                if (!receiver || !receiver->runtime->advance(step - 1) || receiver->timers.take_due() != Rows{} ||
                    !receiver->runtime->advance(1) || receiver->timers.capture(*receiver->runtime) ||
                    receiver->timers.take_due() != Rows{ { tick, event } } || receiver->timers.take_due() != Rows{}) {
                    return false;
                }""",
                """const auto settled = receiver->timers.capture(*receiver->runtime);
                receiver.reset();
                if (!settled || settled->world().tick != tick ||
                    settled->timers() != TimerSnapshot{ tick, step, event.id, {} }) { return false; }
                auto tail = reopen(types, *settled, workers);
                return tail && quiet(*tail->runtime, tail->timers, step, 2);""",
            )

        self.reject_mutations(
            "inline bool finish(", verify,
            ("advance(step - 1)", "advance(step)"),
            ("advance(step - 1) || receiver->timers.take_due() != Rows{}", "advance(step - 1)"),
            ("!receiver->runtime->advance(1)", "false"),
            ("|| receiver->timers.capture(*receiver->runtime) ||", "||"),
            ("receiver->timers.take_due() != Rows{ { tick, event } }", "false"),
            ("|| receiver->timers.take_due() != Rows{})", ")"),
            ("TimerSnapshot{ tick, step, event.id, {} }", "TimerSnapshot{ tick, step, 0, {} }"),
            ("return tail && quiet(*tail->runtime, tail->timers, step, 2);", "return bool(tail);"),
        )

        require_order(
            body(self.source, "inline bool quiet("),
            """for (Count i = 0; i < ticks; ++i) {
                if (!runtime.advance(step) || timers.take_due() != Rows{}) { return false; }
            }
            return true;""",
        )
        require_order(
            body(self.source, "inline std::optional<TimedReceiver> reopen("),
            "auto clock = FixedStep::from_completed(image.timers().duration, 1, image.world().tick);",
            """const auto *identity = clock.get();
            auto receiver = RuntimeTimers::restore_bounded(types, image, clock, workers, {}, 1);
            if (!receiver || !receiver->runtime || clock || &receiver->runtime->clock() != identity ||
                receiver->timers.take_due() != Rows{}) { return std::nullopt; }""",
            "if (!replay || replay->world() != image.world() || replay->timers() != image.timers()) { return std::nullopt; }",
        )


if __name__ == "__main__":
    unittest.main()
