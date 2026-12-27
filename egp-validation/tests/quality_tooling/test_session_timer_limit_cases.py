"""Portable source controls for the native Session timer capacity fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "session_timer_limit_cases.h"


class SessionTimerLimitCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def reject_mutations(self, verify, *mutations):
        verify(self.source)
        for before, after in mutations:
            with self.subTest(before=before, after=after):
                needle = compact(before)
                self.assertEqual(self.source.count(needle), 1)
                mutant = self.source.replace(needle, compact(after), 1)
                self.assertNotEqual(mutant, self.source)
                with self.assertRaises(AssertionError):
                    verify(mutant)

    def test_live_and_restored_routes_check_exact_clock_and_saved_image(self):
        def verify(source):
            self.assertEqual(
                body(source, "inline bool run_session_timer_limit_cases()"),
                compact("return egp::native_world_test::session_timer_limit_cases::run();"),
            )
            require_order(
                body(source, "inline bool run()"),
                "|| RuntimeTimers::attach_bounded(source, 0)) { return false; }",
                """const auto timers = RuntimeTimers::attach_bounded(source, 2);
                if (!timers || timers->schedule(*owner, *target, 1, 11, 2) != 1 ||
                    timers->schedule(*owner, *target, 1, 12, 3) != 2 || !source.advance(10)) {
                    return false;
                }""",
                """const auto saved = timers->capture(source);
                const TimerSnapshot initial{ 1, 10, 2, {
                    { { 1, *owner, *target, 1, 11 }, 10 },
                    { { 2, *owner, *target, 1, 12 }, 20 },
                } };
                if (!saved || saved->world().tick != 1 || saved->timers() != initial) { return false; }""",
                """const auto image = saved->world();
                const bool live = exercise_limit(source, *timers, *owner, *target, registry);
                source.stop();""",
                """auto clock = FixedStep::from_completed(10, 1, 1);
                const auto *identity = clock.get();
                if (!clock || RuntimeTimers::restore_bounded(registry, *saved, clock, 1, {}, 1) ||
                    clock.get() != identity || !clock->valid() || clock->duration() != 10 || clock->paused() ||
                    clock->scheduled() != 1 || clock->begun() != 1 || clock->completed() != 1 ||
                    clock->outstanding() != 0 || clock->remainder() != 0 ||
                    saved->world() != image || saved->timers() != initial) { return false; }""",
                """auto receiver = RuntimeTimers::restore_bounded(registry, *saved, clock, 1, {}, 2);
                if (!receiver || !receiver->runtime || clock || &receiver->runtime->clock() != identity) {
                    return false;
                }
                const auto accepted = receiver->timers.capture(*receiver->runtime);
                if (!accepted || accepted->world() != image || accepted->timers() != initial) { return false; }""",
                """const bool recovered = exercise_limit(*receiver->runtime, receiver->timers, *owner, *target, registry);
                return live && recovered && saved->world() == image && saved->timers() == initial;""",
            )

        self.reject_mutations(
            verify,
            ("RuntimeTimers::attach_bounded(source, 0)", "false"),
            ("RuntimeTimers::attach_bounded(source, 2)", "RuntimeTimers::attach_bounded(source, 3)"),
            ("exercise_limit(source, *timers, *owner, *target, registry)", "true"),
            ("exercise_limit(*receiver->runtime, receiver->timers, *owner, *target, registry)", "true"),
            ("return live && recovered &&", "return live &&"),
            ("source.stop();", ""),
            ("RuntimeTimers::restore_bounded(registry, *saved, clock, 1, {}, 1)", "false"),
            ("clock.get() != identity ||", ""),
            ("clock->begun() != 1 ||", ""),
            ("clock->remainder() != 0 ||", ""),
            ("saved->world() != image || saved->timers() != initial", "false"),
            ("RuntimeTimers::restore_bounded(registry, *saved, clock, 1, {}, 2)",
             "RuntimeTimers::restore_bounded(registry, *saved, clock, 1, {}, 1)"),
            ("|| clock || &receiver->runtime->clock() != identity", ""),
            ("accepted->timers() != initial", "false"),
        )

    def test_capacity_charges_pending_and_unread_until_shared_drain(self):
        def verify(source):
            require_order(
                body(source, "inline bool exercise_limit("),
                """const auto shared = timers;
                if (timers.schedule(owner, target, 1, 13, 2) != 0 || !shared.cancel(2) || timers.cancel(2) ||
                    timers.schedule(owner, target, 1, 13, 2) != 3) { return false; }""",
                """const TimerEvent early{ 1, owner, target, 1, 11 };
                const TimerEvent late{ 3, owner, target, 1, 13 };
                const auto refilled = shared.capture(runtime);
                if (!refilled || refilled->timers() != TimerSnapshot{ 1, 10, 3, { { early, 10 }, { late, 20 } } }) {
                    return false;
                }""",
                """if (!runtime.advance(10) || shared.cancel(1) || timers.capture(runtime) ||
                    shared.schedule(owner, target, 1, 14, 1) != 0 ||
                    !runtime.advance(10) || timers.cancel(3) || shared.schedule(owner, target, 1, 14, 1) != 0 ||
                    !runtime.advance(10) || shared.capture(runtime) || timers.schedule(owner, target, 1, 14, 1) != 0) {
                    return false;
                }""",
                """const auto due = shared.take_due();
                if (!due || *due != std::vector<TimerDelivery>{ { 2, early }, { 3, late } } ||
                    timers.schedule(owner, target, 1, 14, 1) != 4 || shared.schedule(owner, target, 1, 15, 2) != 5) {
                    return false;
                }
                const auto drained = timers.take_due();
                if (!drained || !drained->empty() || shared.schedule(owner, target, 1, 16, 1) != 0 ||
                    !timers.cancel(4) || !shared.cancel(5)) { return false; }""",
            )

        self.reject_mutations(
            verify,
            ("!= 0 || !shared.cancel(2) || timers.cancel(2)", "!= 0 || timers.cancel(2)"),
            ("timers.schedule(owner, target, 1, 13, 2) != 3", "timers.schedule(owner, target, 1, 13, 2) != 4"),
            ("timers.capture(runtime) || shared.schedule", "false || shared.schedule"),
            ("!runtime.advance(10) || timers.cancel(3) || shared.schedule(owner, target, 1, 14, 1) != 0", "false"),
            ("!runtime.advance(10) || shared.capture(runtime) || timers.schedule(owner, target, 1, 14, 1) != 0", "false"),
            ("{ { 2, early }, { 3, late } }", "{ { 3, late }, { 2, early } }"),
            ("timers.schedule(owner, target, 1, 14, 1) != 4", "timers.schedule(owner, target, 1, 14, 1) != 5"),
            ("const auto drained = timers.take_due();", "const auto drained = shared.take_due();"),
            ("|| !drained->empty()", ""),
            ("shared.schedule(owner, target, 1, 16, 1) != 0", "false"),
        )

    def test_empty_checkpoint_keeps_high_watermark_on_narrow_restore(self):
        def verify(source):
            require_order(
                body(source, "inline bool exercise_limit("),
                """const auto empty = timers.capture(runtime);
                if (!empty || empty->world().tick != 4 || empty->timers() != TimerSnapshot{ 4, 10, 5, {} }) {
                    return false;
                }""",
                """auto clock = FixedStep::from_completed(10, 1, 4);
                auto narrow = RuntimeTimers::restore_bounded(registry, *empty, clock, 1, {}, 1);
                if (!narrow || !narrow->runtime || clock || narrow->timers.schedule(owner, target, 1, 16, 1) != 6 ||
                    narrow->timers.schedule(owner, target, 1, 17, 1) != 0 || !narrow->runtime->advance(10)) {
                    return false;
                }""",
                """const auto last = narrow->timers.take_due();
                return last && *last == std::vector<TimerDelivery>{ { 5, { 6, owner, target, 1, 16 } } } &&
                    empty->timers() == TimerSnapshot{ 4, 10, 5, {} };""",
            )

        self.reject_mutations(
            verify,
            ("empty->timers() != TimerSnapshot{ 4, 10, 5, {} }", "false"),
            ("RuntimeTimers::restore_bounded(registry, *empty, clock, 1, {}, 1)",
             "RuntimeTimers::restore_bounded(registry, *empty, clock, 1, {}, 2)"),
            ("narrow->timers.schedule(owner, target, 1, 16, 1) != 6",
             "narrow->timers.schedule(owner, target, 1, 16, 1) != 1"),
            ("narrow->timers.schedule(owner, target, 1, 17, 1) != 0", "false"),
            ("{ { 5, { 6, owner, target, 1, 16 } } }", "{ { 4, { 6, owner, target, 1, 16 } } }"),
            ("empty->timers() == TimerSnapshot{ 4, 10, 5, {} }", "true"),
        )


if __name__ == "__main__":
    unittest.main()
