"""Portable source controls for the Session timer rate-limit fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/session_timer_rate_limits_cases.h"
EXERCISE = "inline bool exercise(Runtime &session, const RuntimeTimers &timers, const TimerEvent &event)"


class SessionTimerRateLimitsCasesTests(unittest.TestCase):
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

    def test_live_and_restored_paths_share_the_exact_horizon_case(self):
        def verify(source):
            require_order(source, "using Count = FixedStep::Count;",
                          "inline constexpr Count maximum = (std::numeric_limits<Count>::max)();")
            self.assertEqual(body(source, "inline bool run()"), compact("""
                const auto draft = standalone_cases::make_draft();
                const auto owner = draft.id(standalone_cases::root_key);
                const auto target = draft.id(standalone_cases::child_key);
                TypeRegistry types;
                RuntimeConfig config;
                config.duration = maximum - 12;
                config.max_ticks_per_batch = 1;
                config.workers = 1;
                Standalone live;
                if (!owner || !target || *owner == *target || !types.freeze() ||
                        !live.start(draft, standalone_cases::root_key, config)) {
                    return false;
                }
                const auto timers = RuntimeTimers::attach_bounded(live, 2);
                const TimerEvent event{ 1, *owner, *target, 1, 11 };
                if (!timers || !live.advance(maximum - 12) || !timers->change_step(live, 4) ||
                        timers->change_step(live, 13) || !counts(live, 1, 1, 0) ||
                        timers->schedule(*owner, *target, 1, 11, 3) != 1) {
                    return false;
                }
                const auto saved = timers->capture(live);
                if (!saved || !exercise(live, *timers, event)) { return false; }
                live.stop();
                auto clock = FixedStep::from_completed(4, 1, 1);
                const auto *identity = clock.get();
                auto receiver = RuntimeTimers::restore_bounded(types, *saved, clock, 1, {}, 2);
                return receiver && receiver->runtime && !clock && &receiver->runtime->clock() == identity &&
                        exercise(*receiver->runtime, receiver->timers, event);
            """))
            self.assertEqual(body(source, "inline bool run_session_timer_rate_limits_cases()"),
                             compact("return egp::native_world_test::session_timer_rate_limits_cases::run();"))

        fixed_step = FIXTURE.parents[3] / "egp-engine/core/egp_world/fixed_step.h"
        self.assertIn(compact("using Count = std::uint64_t;"), compact(fixed_step.read_text(encoding="utf-8")))
        self.check_mutations(
            verify,
            ("(std::numeric_limits<Count>::max)()", "(std::numeric_limits<std::uint32_t>::max)()"),
            ("config.duration = maximum - 12;", "config.duration = maximum - 13;"),
            ("config.max_ticks_per_batch = 1;", "config.max_ticks_per_batch = 2;"),
            ("RuntimeTimers::attach_bounded(live, 2)", "RuntimeTimers::attach_bounded(live, 1)"),
            ("!live.advance(maximum - 12)", "!live.advance(12)"),
            ("!timers->change_step(live, 4)", "false"),
            ("timers->change_step(live, 13) ||", ""),
            ("timers->schedule(*owner, *target, 1, 11, 3) != 1", "timers->schedule(*owner, *target, 1, 11, 2) != 1"),
            ("!saved || !exercise(live, *timers, event)", "!saved"),
            ("live.stop();", ""),
            ("FixedStep::from_completed(4, 1, 1)", "FixedStep::from_completed(4, 1, 0)"),
            ("RuntimeTimers::restore_bounded(types, *saved, clock, 1, {}, 2)",
             "RuntimeTimers::restore_bounded(types, *saved, clock, 1, {}, 1)"),
            ("&& !clock && &receiver->runtime->clock() == identity", ""),
            ("exercise(*receiver->runtime, receiver->timers, event)", "true"),
        )

    def test_preflight_refusals_keep_world_clock_queue_and_watermark(self):
        def verify(source):
            case = body(source, EXERCISE)
            self.assertTrue(case.startswith(compact("""
                const auto original = timers.capture(session);
                if (!original || original->world().tick != 1 ||
                        original->timers() != TimerSnapshot{ 1, 4, 1, { { event, 12 } } }) { return false; }
                const auto unchanged = [&]() {
                    const auto image = timers.capture(session);
                    return counts(session, 1, 1, 0) && image && image->world() == original->world() &&
                            image->timers() == original->timers();
                };
                if (timers.schedule(event.owner, event.target, 1, 12, maximum / 4 + 2) || !unchanged() ||
                        timers.schedule(event.owner, event.target, 1, 12, 4) || !unchanged()) { return false; }
                if (timers.change_step(session, 5) || !unchanged() || session.advance(13) || !unchanged() ||
                        timers.schedule(event.owner, event.target, 1, 12, 1) != 2 || !timers.cancel(2)) { return false; }
            """)))

        self.check_mutations(
            verify,
            ("TimerSnapshot{ 1, 4, 1, { { event, 12 } } }", "TimerSnapshot{ 1, 4, 0, { { event, 12 } } }"),
            ("&& image->world() == original->world()", ""),
            ("image->timers() == original->timers()", "true"),
            ("maximum / 4 + 2", "maximum / 4"),
            ("maximum / 4 + 2) || !unchanged()", "maximum / 4 + 2)"),
            ("timers.schedule(event.owner, event.target, 1, 12, 4) || !unchanged()",
             "timers.schedule(event.owner, event.target, 1, 12, 4)"),
            ("timers.change_step(session, 5) || !unchanged()", "timers.change_step(session, 5)"),
            ("session.advance(13) || !unchanged()", "session.advance(13)"),
            ("session.advance(13)", "session.advance(12)"),
            ("timers.schedule(event.owner, event.target, 1, 12, 1) != 2",
             "timers.schedule(event.owner, event.target, 1, 12, 1) == 0"),
            ("|| !timers.cancel(2)", ""),
        )

    def test_debt_and_residue_stop_at_the_horizon_without_internal_writes(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool counts(const Standalone &session,"), compact("""
                return standalone_cases::tick_counts(session, scheduled, completed, scheduled - completed, remainder);
            """))
            self.assertEqual(body(source, "inline bool counts(const RestoredRuntime &session,"), compact("""
                const auto &clock = session.clock();
                return session.running() && clock.duration() == 4 && clock.scheduled() == scheduled &&
                        clock.begun() == completed && clock.completed() == completed &&
                        clock.outstanding() == scheduled - completed && clock.remainder() == remainder;
            """))
            case = body(source, EXERCISE)
            # Join the preflight boundary to the exact tail so injected work cannot sit between them.
            tail = compact("""
                !timers.cancel(2)) { return false; }
                if (!session.advance(11) || !counts(session, 3, 2, 3) || timers.take_due() != Rows{} ||
                        session.advance(2) || !counts(session, 3, 2, 3) || timers.take_due() != Rows{} ||
                        !session.advance(0) || !counts(session, 3, 3, 3) || timers.take_due() != Rows{} ||
                        !session.advance(1) || !counts(session, 4, 4, 0) ||
                        timers.take_due() != Rows{ { 4, event } } || timers.take_due() != Rows{}) {
                    return false;
                }
                if (session.advance(1) || timers.change_step(session, 1) ||
                        timers.schedule(event.owner, event.target, 1, 13, 1) || !counts(session, 4, 4, 0)) {
                    return false;
                }
                const auto end = timers.capture(session);
                return end && end->world().tick == 4 && end->timers() == TimerSnapshot{ 4, 4, 2, {} };
            """)
            self.assertTrue(case.endswith(tail))
            self.assertNotRegex(source, r"(?:for|while)\(|do\{")
            self.assertNotIn("TimerQueue", source)
            self.assertNotRegex(source, r"(?:\.|->|::)poll\(")

        self.check_mutations(
            verify,
            ("scheduled - completed, remainder", "0, remainder"),
            ("&& clock.duration() == 4", ""),
            ("&& clock.outstanding() == scheduled - completed", ""),
            ("!session.advance(11)", "!session.advance(12)"),
            ("session.advance(2) || !counts(session, 3, 2, 3)", "session.advance(2)"),
            ("!session.advance(0) || !counts(session, 3, 3, 3)", "!counts(session, 3, 3, 3)"),
            ("!session.advance(1) || !counts(session, 4, 4, 0)", "!counts(session, 4, 4, 0)"),
            ("Rows{ { 4, event } }", "Rows{ { 3, event } }"),
            ("Rows{ { 4, event } } || timers.take_due() != Rows{}", "Rows{ { 4, event } }"),
            ("session.advance(1) || timers.change_step(session, 1)", "timers.change_step(session, 1)"),
            ("|| timers.change_step(session, 1)", ""),
            ("timers.schedule(event.owner, event.target, 1, 13, 1) ||", ""),
            ("TimerSnapshot{ 4, 4, 2, {} }", "TimerSnapshot{ 4, 4, 1, {} }"),
            ("const auto end = timers.capture(session);",
             "for (Count i = 0; i < maximum; ++i) { session.advance(1); } const auto end = timers.capture(session);"),
            ("const auto end = timers.capture(session);",
             "session.clock().completed_ticks = 4; const auto end = timers.capture(session);"),
        )


if __name__ == "__main__":
    unittest.main()
