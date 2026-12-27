"""Portable source controls for restored timer rate changes observed by TickInput."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "session_timer_tick_input_cases.h"
OBSERVE = "inline bool observe("
WRAPPER = "inline bool run_session_timer_tick_input_cases()"


class SessionTimerTickInputCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                original, replacement = compact(before), compact(after)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def test_callback_reads_actual_tick_input_and_keeps_the_transferred_clock(self):
        def verify(source):
            require_order(
                body(source, OBSERVE),
                """Count calls = 0, tick = 0, delta = 0;
                   const TickSystem probe{ Phase::Simulate, 1, [&](const TickInput &input) {
                       ++calls;
                       tick = input.tick;
                       delta = input.delta;
                       return Commands{};
                   }, {}, {}, {} };""",
                """auto clock = FixedStep::from_completed(100, 1, 20);
                   const auto *identity = clock.get();
                   auto receiver = RuntimeTimers::restore_bounded(types, saved, clock, workers, { probe }, 1);
                   if (!receiver || !receiver->runtime || clock || &receiver->runtime->clock() != identity) {
                       return false;
                   }
                   auto &runtime = *receiver->runtime;""",
            )

        self.check_mutations(
            verify,
            ("const TickInput &input", "const Snapshot &input"),
            ("++calls;", ""),
            ("tick = input.tick;", "tick = 21;"),
            ("delta = input.delta;", "delta = 250;"),
            ("delta = input.delta;", "delta = runtime.clock().duration();"),
            ("FixedStep::from_completed(100, 1, 20)", "FixedStep::from_completed(250, 1, 20)"),
            ("const auto *identity = clock.get();", "const FixedStep *identity = nullptr;"),
            ("clock, workers, { probe }, 1", "clock, 1, { probe }, 1"),
            ("clock, workers, { probe }, 1", "clock, workers, {}, 1"),
            ("clock || &receiver->runtime->clock() != identity", "&receiver->runtime->clock() != identity"),
            ("|| &receiver->runtime->clock() != identity", ""),
        )

    def test_clean_boundary_accepts_rate_change_and_fractional_refusal_keeps_old_work(self):
        def verify(source):
            require_order(
                body(source, OBSERVE),
                """const Count step = change ? 250 : 100;
                   const Count deadline = change ? 32 : 50;
                   if ((!change && !runtime.advance(99)) || timers.change_step(runtime, 250) != change ||
                       &runtime.clock() != identity || runtime.clock().duration() != step ||
                       (change && !runtime.advance(249)) || runtime.clock().remainder() != step - 1 ||
                       runtime.clock().completed() != 20 || calls || timers.take_due() != Rows{}) {
                       return false;
                   }""",
                """for (Count next = 21; next <= deadline; ++next) {
                       if (!runtime.advance(next == 21 ? 1 : step) || &runtime.clock() != identity ||
                           runtime.clock().completed() != next || calls != next - 20 || tick != next || delta != step) {
                           return false;
                       }""",
            )

        self.check_mutations(
            verify,
            ("const Count step = change ? 250 : 100;", "const Count step = 250;"),
            ("(!change && !runtime.advance(99)) ||", "(!change && !runtime.advance(100)) ||"),
            ("(!change && !runtime.advance(99)) ||", ""),
            ("timers.change_step(runtime, 250) != change", "timers.change_step(runtime, 250)"),
            ("&runtime.clock() != identity || runtime.clock().duration() != step", "runtime.clock().duration() != step"),
            ("runtime.clock().duration() != step ||", ""),
            ("(change && !runtime.advance(249))", "(change && !runtime.advance(250))"),
            ("runtime.clock().remainder() != step - 1 ||", ""),
            ("runtime.clock().completed() != 20 || calls ||", "runtime.clock().completed() != 20 ||"),
            ("next == 21 ? 1 : step", "step"),
            ("|| &runtime.clock() != identity || runtime.clock().completed() != next", "|| runtime.clock().completed() != next"),
            ("calls != next - 20 ||", ""),
            ("tick != next ||", ""),
            ("delta != step", "delta != runtime.clock().duration() && change"),
        )

    def test_same_five_second_deadline_has_distinct_delivery_ticks_and_no_replay(self):
        def verify(source):
            require_order(
                body(source, "inline bool exercise(std::size_t workers)"),
                """RuntimeConfig config;
                   config.duration = 100;
                   config.max_ticks_per_batch = 1;
                   config.workers = workers;
                   Standalone source;""",
                """const auto timers = RuntimeTimers::attach_bounded(source, 1);
                   const TimerEvent event{ 1, *root, *child, 1, 11 };
                   if (!timers || timers->schedule(*root, *child, 1, 11, 50) != event.id) { return false; }
                   for (Count i = 0; i < 20; ++i) {
                       if (!source.advance(100)) { return false; }
                   }
                   const auto saved = timers->capture(source);
                   source.stop();
                   return saved && saved->world().tick == 20 &&
                          saved->timers() == TimerSnapshot{ 20, 100, 1, { { event, 3000 } } } &&
                          observe(types, *saved, event, workers, true) && observe(types, *saved, event, workers, false);""",
            )
            require_order(
                body(source, OBSERVE),
                "const Count deadline = change ? 32 : 50;",
                "for (Count next = 21; next <= deadline; ++next)",
                """if (next == deadline) {
                       return timers.take_due() == Rows{ { deadline, event } } && timers.take_due() == Rows{};
                   }
                   if (timers.take_due() != Rows{}) { return false; }""",
            )

        self.check_mutations(
            verify,
            ("timers->schedule(*root, *child, 1, 11, 50)", "timers->schedule(*root, *child, 1, 11, 49)"),
            ("i < 20", "i < 19"),
            ("source.stop();", ""),
            ("{ { event, 3000 } }", "{ { event, 2750 } }"),
            ("observe(types, *saved, event, workers, true) &&", ""),
            ("observe(types, *saved, event, workers, false)", "observe(types, *saved, event, workers, true)"),
            ("const Count deadline = change ? 32 : 50;", "const Count deadline = 50;"),
            ("if (next == deadline)", "if (next == deadline - 1)"),
            ("Rows{ { deadline, event } }", "Rows{ { deadline - 1, event } }"),
            ("&& timers.take_due() == Rows{};", ";"),
            ("if (timers.take_due() != Rows{}) { return false; }", ""),
        )

    def test_global_wrapper_requires_both_worker_counts(self):
        def verify(source):
            self.assertEqual(source.count(compact(WRAPPER)), 1)
            namespace = "namespace egp::native_world_test::session_timer_tick_input_cases"
            self.assertNotIn(compact(WRAPPER), body(source, namespace))
            self.assertEqual(body(source, WRAPPER), compact("""
                namespace cases = egp::native_world_test::session_timer_tick_input_cases;
                const bool serial = cases::exercise(1);
                const bool parallel = cases::exercise(2);
                return serial && parallel;
            """))

        self.check_mutations(
            verify,
            ("cases::exercise(2)", "cases::exercise(1)"),
            ("const bool parallel = cases::exercise(2);", "const bool parallel = serial && cases::exercise(2);"),
            ("return serial && parallel;", "return serial;"),
        )


if __name__ == "__main__":
    unittest.main()
