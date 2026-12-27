"""Portable source controls for the live Standalone timer-rate fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "session_timer_live_rate_cases.h"
EXERCISE = "inline bool exercise(std::size_t workers)"
WRAPPER = "inline bool run_session_timer_live_rate_cases()"


class SessionTimerLiveRateCasesTests(unittest.TestCase):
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

    def test_matching_clocks_refuse_foreign_and_expired_views_then_accept_live_owner(self):
        def verify(source):
            require_order(
                body(source, EXERCISE),
                """config.workers = workers; config.duration = 100; config.max_ticks_per_batch = 1;
                   Standalone live, peer;
                   if (!root || !child || *root == *child || !live.start(draft, standalone_cases::root_key, config) ||
                       !peer.start(draft, standalone_cases::root_key, config)) { return false; }""",
                """const auto timers = RuntimeTimers::attach_bounded(live, 1);
                   const auto other = RuntimeTimers::attach_bounded(peer, 1);
                   const TimerEvent event{ 1, *root, *child, 1, 11 };
                   if (!timers || !other || timers->schedule(*root, *child, 1, 11, 50) != 1 ||
                       other->schedule(*root, *child, 1, 11, 50) != 1) { return false; }""",
                """const auto pending = [&](Count tick, Count step, Count remaining) {
                       const auto image = timers->capture(live);
                       return image && image->world().tick == tick && tick_counts(live, tick, tick, 0, 0) &&
                              image->timers() == TimerSnapshot{ tick, step, 1, { { event, remaining } } };
                   };""",
                """for (Count tick = 1; tick <= 20; ++tick) {
                       if (!live.advance(100) || !peer.advance(100)) { return false; }
                   }
                   const auto before = other->capture(peer);
                   if (!before || before->timers() != TimerSnapshot{ 20, 100, 1, { { event, 3000 } } } ||
                       other->change_step(live, 250) || !pending(20, 100, 3000)) { return false; }
                   const auto after = other->capture(peer);
                   if (!after || after->timers() != before->timers() || !tick_counts(peer, 20, 20, 0, 0)) { return false; }
                   peer.stop();
                   if (other->change_step(live, 250) || !pending(20, 100, 3000) ||
                       !timers->change_step(live, 250) || !pending(20, 250, 3000)) { return false; }""",
            )

        self.check_mutations(
            verify,
            ("config.duration = 100;", "config.duration = 250;"),
            ("config.max_ticks_per_batch = 1;", "config.max_ticks_per_batch = 2;"),
            ("RuntimeTimers::attach_bounded(live, 1)", "RuntimeTimers::attach_bounded(live, 2)"),
            ("timers->schedule(*root, *child, 1, 11, 50)", "timers->schedule(*root, *child, 1, 11, 49)"),
            ("tick <= 20", "tick < 20"),
            ("|| !peer.advance(100)", ""),
            ("other->change_step(live, 250) || !pending(20, 100, 3000))", "!pending(20, 100, 3000))"),
            ("after->timers() != before->timers() ||", ""),
            ("peer.stop();", ""),
            ("peer.stop(); if (other->change_step(live, 250) ||", "peer.stop(); if ("),
            ("!timers->change_step(live, 250) ||", ""),
            ("!pending(20, 250, 3000)", "!pending(20, 250, 2750)"),
        )

    def test_fractional_and_whole_tick_debt_refuse_rate_change_without_retiming(self):
        def verify(source):
            require_order(
                body(source, EXERCISE),
                """if (!live.advance(249) || !tick_counts(live, 20, 20, 0, 249) || timers->change_step(live, 100) ||
                       !tick_counts(live, 20, 20, 0, 249) || timers->take_due() != Rows{} ||
                       !live.advance(1) || !pending(21, 250, 2750)) { return false; }""",
                """if (!live.advance(500) || !tick_counts(live, 23, 22, 1, 0) || timers->change_step(live, 100) ||
                       !tick_counts(live, 23, 22, 1, 0) || !live.advance(0) || !pending(23, 250, 2250)) { return false; }""",
                """for (Count tick = 24; tick <= 31; ++tick) {
                       if (!live.advance(250) || timers->take_due() != Rows{}) { return false; }
                   }""",
                """if (!pending(31, 250, 250) || !live.advance(249) || !tick_counts(live, 31, 31, 0, 249) ||
                       timers->take_due() != Rows{} || !live.advance(1) || !tick_counts(live, 32, 32, 0, 0)) {
                       return false;
                   }""",
            )

        self.check_mutations(
            verify,
            ("!tick_counts(live, 20, 20, 0, 249) || timers->change_step(live, 100) ||",
             "!tick_counts(live, 20, 20, 0, 249) ||"),
            ("timers->change_step(live, 100) || !tick_counts(live, 20, 20, 0, 249) ||",
             "timers->change_step(live, 100) ||"),
            ("!pending(21, 250, 2750)", "!pending(21, 100, 2750)"),
            ("!live.advance(500)", "!live.advance(250)"),
            ("!tick_counts(live, 23, 22, 1, 0) || timers->change_step(live, 100) ||",
             "!tick_counts(live, 23, 22, 1, 0) ||"),
            ("timers->change_step(live, 100) || !tick_counts(live, 23, 22, 1, 0) ||",
             "timers->change_step(live, 100) ||"),
            ("!live.advance(0) || !pending(23, 250, 2250)", "!live.advance(250) || !pending(23, 250, 2250)"),
            ("tick <= 31", "tick < 31"),
            ("!pending(31, 250, 250)", "!pending(31, 250, 0)"),
            ("!tick_counts(live, 31, 31, 0, 249) || timers->take_due() != Rows{} ||",
             "!tick_counts(live, 31, 31, 0, 249) ||"),
            ("!live.advance(1) || !tick_counts(live, 32, 32, 0, 0)", "!live.advance(0) || !tick_counts(live, 32, 32, 0, 0)"),
        )

    def test_unread_delivery_occupies_capacity_until_one_reader_drains_it(self):
        def verify(source):
            self.assertTrue(body(source, EXERCISE).endswith(compact("""
                const auto reader = *timers;
                if (timers->capture(live) || timers->change_step(live, 100) || !tick_counts(live, 32, 32, 0, 0) ||
                    timers->schedule(*root, *child, 1, 12, 1) || !live.advance(250) ||
                    !tick_counts(live, 33, 33, 0, 0) || reader.schedule(*root, *child, 1, 12, 1) ||
                    reader.take_due() != Rows{ { 32, event } } || timers->take_due() != Rows{} ||
                    timers->schedule(*root, *child, 1, 12, 1) != 2 || !reader.cancel(2)) { return false; }
                return timers->change_step(live, 100) && live.advance(100) && tick_counts(live, 34, 34, 0, 0) &&
                       reader.take_due() == Rows{};
            """)))

        self.check_mutations(
            verify,
            ("timers->capture(live) ||", ""),
            ("timers->change_step(live, 100) || !tick_counts(live, 32, 32, 0, 0) ||", ""),
            ("timers->schedule(*root, *child, 1, 12, 1) ||", ""),
            ("|| !live.advance(250) || !tick_counts(live, 33, 33, 0, 0)", ""),
            ("reader.schedule(*root, *child, 1, 12, 1) ||", ""),
            ("reader.take_due() != Rows{ { 32, event } }", "reader.take_due() != Rows{ { 33, event } }"),
            ("reader.take_due() != Rows{ { 32, event } } || timers->take_due() != Rows{} ||",
             "reader.take_due() != Rows{ { 32, event } } ||"),
            ("timers->schedule(*root, *child, 1, 12, 1) != 2", "timers->schedule(*root, *child, 1, 12, 1) != 3"),
            ("|| !reader.cancel(2)", ""),
            ("return timers->change_step(live, 100) &&", "return"),
            ("reader.take_due() == Rows{}", "true"),
        )

    def test_global_wrapper_requires_both_worker_counts(self):
        def verify(source):
            self.assertEqual(source.count(compact(WRAPPER)), 1)
            namespace = "namespace egp::native_world_test::session_timer_live_rate_cases"
            self.assertNotIn(compact(WRAPPER), body(source, namespace))
            self.assertEqual(body(source, WRAPPER), compact("""
                namespace cases = egp::native_world_test::session_timer_live_rate_cases;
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
