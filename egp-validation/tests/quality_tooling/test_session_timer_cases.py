"""Portable source controls for the positive native Session timer fixture."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "session_timer_cases.h"
EXERCISE = "inline bool exercise(std::size_t workers)"


class SessionTimerCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def check_mutations(self, verify, *mutations):
        verify(self.source)
        for original, replacement in mutations:
            with self.subTest(original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(self.source.count(needle), 1)
                mutant = self.source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(mutant, self.source)
                with self.assertRaises(AssertionError):
                    verify(mutant)

    def test_real_donor_control_cancels_neighbor_and_releases_world(self):
        def verify(source):
            require_order(
                source,
                "duration = 10;",
                "batch_limit = 1;",
                "due_tick = 3;",
            )
            self.assertEqual(body(source, "inline bool expected_delivery("), compact("""
                return rows.size() == 2 && rows[0].tick == due_tick && rows[0].event == first &&
                       rows[1].tick == due_tick && rows[1].event == last;
            """))
            require_order(
                body(source, EXERCISE),
                "Standalone donor;",
                "config.duration = duration;",
                "config.max_ticks_per_batch = batch_limit;",
                "config.workers = workers;",
                "!check(donor.start(draft, standalone_cases::root_key, config), workers,",
                "auto timers = RuntimeTimers::attach(donor);",
                "const TimerEvent first{ 1, *owner, *target, 1, 7 };",
                "const TimerEvent last{ 3, *owner, *target, 2, 9 };",
                """!check(donor.world()->alive(old_target) &&
                    timers->schedule(*owner, *target, first.version, first.cause, 3) == first.id &&
                    timers->schedule(*owner, *target, 1, 8, 2) == 2 &&
                    timers->schedule(*owner, *target, last.version, last.cause, 3) == last.id &&
                    timers->cancel(2) && !timers->cancel(2), workers,""",
                "!check(donor.advance(10) && tick_counts(donor, 1, 1, 0, 0) && silent(*timers),",
                "const auto pending = timers->capture(donor);",
                "const TimerSnapshot expected_pending{ 1, duration, 3, { { first, 20 }, { last, 20 } } };",
                """!check(pending && pending->world().tick == 1 && pending->timers() == expected_pending,
                    workers,""",
                """!check(donor.advance(10) && tick_counts(donor, 2, 2, 0, 0) && silent(*timers) &&
                    donor.advance(10) && tick_counts(donor, 3, 3, 0, 0), workers,""",
                "!check(!timers->capture(donor), workers,",
                "const auto control = timers->take_due();",
                "!check(control && expected_delivery(*control, first, last) && silent(*timers), workers,",
                "const auto control_world = donor.world()->snapshot();",
                "const auto control_hash = donor.world()->state_hash();",
                "donor.stop();",
                "!check(standalone_cases::closed(donor) && !timers->take_due(), workers,",
                "auto receiver = restore(registry, *pending, workers);",
            )

        self.check_mutations(
            verify,
            ("config.workers = workers;", "config.workers = 1;"),
            ("&& timers->cancel(2) && !timers->cancel(2)", ""),
            ("timers->schedule(*owner, *target, 1, 8, 2) == 2", "true"),
            ("{ last, 20 }", "{ last, 10 }"),
            ("rows[0].event == first", "rows[0].event == last"),
            ("rows[1].tick == due_tick &&", ""),
            ("!check(!timers->capture(donor), workers,", "!check(true, workers,"),
            ("expected_delivery(*control, first, last) && silent(*timers)", "expected_delivery(*control, first, last)"),
            ("donor.stop();", ""),
            ("standalone_cases::closed(donor) && !timers->take_due()", "standalone_cases::closed(donor)"),
        )

    def test_restored_pause_debt_delivery_and_fresh_tail_are_observed(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool at("), compact("""
                const auto &clock = runtime.clock();
                return clock.duration() == duration && clock.completed() == completed && clock.begun() == completed &&
                       clock.scheduled() == scheduled && clock.outstanding() == scheduled - completed &&
                       clock.remainder() == remainder;
            """))
            self.assertEqual(body(source, "inline std::optional<TimedReceiver> restore("), compact("""
                auto clock = FixedStep::from_completed(duration, batch_limit, saved.world().tick);
                const auto *identity = clock.get();
                auto receiver = RuntimeTimers::restore(registry, saved, clock, workers, {}, std::nullopt);
                if (!receiver || !receiver->runtime || clock || &receiver->runtime->clock() != identity) {
                    return std::nullopt;
                }
                return receiver;
            """))
            case = body(source, EXERCISE)
            require_order(
                case,
                "auto receiver = restore(registry, *pending, workers);",
                "auto &runtime = *receiver->runtime;",
                "auto &view = receiver->timers;",
                "const auto fresh_target = runtime.world()->find(*target);",
                """!check(fresh_target.epoch != old_target.epoch && runtime.world()->alive(fresh_target) &&
                    !runtime.world()->alive(old_target) && at(runtime, 1, 1, 0) && silent(view), workers,""",
                "runtime.pause();",
                "!check(runtime.advance(100) && runtime.clock().paused() && at(runtime, 1, 1, 0) && silent(view),",
                "runtime.resume();",
                "!check(runtime.advance(25) && at(runtime, 2, 3, 5) && silent(view), workers,",
                "!check(runtime.advance(0) && at(runtime, 3, 3, 5), workers,",
                "const auto reader = view;",
                "const auto delivered = reader.take_due();",
                """!check(delivered && expected_delivery(*delivered, first, last) && silent(view) &&
                    runtime.world()->snapshot() == control_world && runtime.world()->state_hash() == control_hash,
                    workers,""",
                """!check(runtime.advance(0) && at(runtime, 3, 3, 5) && silent(view) &&
                    runtime.advance(5) && at(runtime, 4, 4, 0) && silent(view), workers,""",
                "const auto settled = view.capture(runtime);",
                """!check(settled && settled->world().tick == 4 &&
                    settled->timers() == TimerSnapshot{ 4, duration, 3, {} }, workers,""",
                "receiver.reset();",
                "auto tail = restore(registry, *settled, workers);",
                """return check(tail && tail->runtime->world() && !tail->runtime->world()->alive(fresh_target) &&
                    tail->runtime->world()->alive(tail->runtime->world()->find(*target)) &&
                    at(*tail->runtime, 4, 4, 0) && silent(tail->timers) &&
                    tail->runtime->advance(0) && at(*tail->runtime, 4, 4, 0) && silent(tail->timers) &&
                    tail->runtime->advance(10) && at(*tail->runtime, 5, 5, 0) && silent(tail->timers), workers,""",
            )

        self.check_mutations(
            verify,
            ("|| clock || &receiver->runtime->clock() != identity", ""),
            ("fresh_target.epoch != old_target.epoch &&", ""),
            ("runtime.pause();", ""),
            ("runtime.advance(100) && runtime.clock().paused()", "runtime.clock().paused()"),
            ("runtime.resume();", ""),
            ("at(runtime, 2, 3, 5)", "at(runtime, 2, 2, 5)"),
            ("&& clock.outstanding() == scheduled - completed", ""),
            ("runtime.advance(0) && at(runtime, 3, 3, 5),", "at(runtime, 3, 3, 5),"),
            ("const auto reader = view;", "const auto &reader = view;"),
            ("expected_delivery(*delivered, first, last) && silent(view)", "expected_delivery(*delivered, first, last)"),
            ("&& runtime.world()->state_hash() == control_hash", ""),
            ("TimerSnapshot{ 4, duration, 3, {} }", "TimerSnapshot{ 4, duration, 0, {} }"),
            ("receiver.reset();", ""),
            ("!tail->runtime->world()->alive(fresh_target) &&", ""),
            ("at(*tail->runtime, 5, 5, 0) && silent(tail->timers)", "at(*tail->runtime, 5, 5, 0)"),
        )

    def test_no_parallel_queue_or_drain_bypass_and_both_worker_counts_run(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool silent("), compact("""
                const auto due = timers.take_due();
                return due && due->empty();
            """))
            self.assertNotIn("TimerQueue", source)
            self.assertNotRegex(source, r"(?:\.|->|::)poll\(")
            self.assertEqual(source.count("take_due()"), 4)
            self.assertEqual(source.count("FixedStep::from_completed("), 1)
            case = body(source, EXERCISE)
            returns = re.findall(r"return(?:false;|check\(|[^;]+;)", case)
            self.assertEqual(returns, ["returnfalse;"] * 16 + ["returncheck("])
            self.assertEqual(body(source, "inline bool run_session_timer_cases()"), compact("""
                const bool serial = egp::native_world_test::session_timer_cases::exercise(1);
                const bool parallel = egp::native_world_test::session_timer_cases::exercise(2);
                return serial && parallel;
            """))

        self.check_mutations(
            verify,
            ("runtime.pause();", "TimerQueue queue(*runtime.world(), runtime.clock()); runtime.pause();"),
            ("runtime.pause();", "fixture_queue.poll(); runtime.pause();"),
            ("const auto delivered = reader.take_due();", "const auto delivered = reader.take_due(); view.take_due();"),
            ("return due && due->empty();", "return due.has_value();"),
            ("runtime.pause();", "auto extra = FixedStep::from_completed(duration, batch_limit, 1); runtime.pause();"),
            ("runtime.pause();", "return true; runtime.pause();"),
            ("session_timer_cases::exercise(2)", "session_timer_cases::exercise(1)"),
            ("return serial && parallel;", "return serial || parallel;"),
        )


if __name__ == "__main__":
    unittest.main()
