"""Portable source controls for the Session timer terminal fraction fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"


class SessionTimerTerminalCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = compact((NATIVE / "session_timer_terminal_cases.h").read_text(encoding="utf-8"))

    def reject_mutations(self, verify, *mutations, source=None):
        source = self.fixture if source is None else source
        verify(source)
        for before, after in mutations:
            with self.subTest(before=before, after=after):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_fraction_refusal_checks_unchanged_clock_and_pending_delivery(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool settled(const Standalone"), compact("""
                return session.running() && standalone_cases::tick_counts(session,tick,tick,0,0);
            """))
            self.assertEqual(body(source, "inline bool settled(const RestoredRuntime"), compact("""
                const auto &clock = session.clock();
                return session.running() && !clock.paused() && clock.scheduled() == tick && clock.begun() == tick &&
                    clock.completed() == tick && !clock.outstanding() && !clock.remainder();
            """))
            self.assertEqual(body(source, "inline bool unchanged("), compact("""
                const auto image = timers.capture(session);
                return image && settled(session,expected.world().tick) && image->world() == expected.world() &&
                    image->timers() == expected.timers() && timers.take_due() == Rows{};
            """))
            require_order(body(source, "inline std::optional<TimerCheckpoint> finish("), """
                if (!unchanged(session,timers,start) || session.advance(3) || !unchanged(session,timers,start)) {
                    return std::nullopt;
                }
                if (!session.advance(2) || !settled(session,2) || timers.capture(session) ||
                    timers.take_due() != Rows{{2,event}} || timers.take_due() != Rows{}) { return std::nullopt; }
            """, """
                const auto delivered = timers.capture(session);
                if (!delivered || delivered->world().tick != 2 ||
                    delivered->timers() != TimerSnapshot{2,2,event.id,{}} ||
                    !timers.change_step(session,1) || !settled(session,2) || !session.advance(1) ||
                    !settled(session,3) || timers.take_due() != Rows{}) { return std::nullopt; }
            """, """
                const auto end = timers.capture(session);
                if (!end || end->world().tick != 3 || end->timers() != TimerSnapshot{3,1,event.id,{}} ||
                    session.advance(1) || !unchanged(session,timers,*end)) { return std::nullopt; }
                return end;
            """)

        self.reject_mutations(verify,
                              ("|| session.advance(3) ||", "|| session.advance(2) ||"),
                              ("session.advance(3) || !unchanged(session,timers,start)", "session.advance(3)"),
                              ("&& !clock.remainder();", ";"),
                              ("image->timers() == expected.timers()", "true"),
                              ("|| timers.capture(session) ||", "||"),
                              ("Rows{{2,event}} || timers.take_due() != Rows{}", "Rows{{3,event}}"),
                              ("TimerSnapshot{3,1,event.id,{}}", "TimerSnapshot{3,1,0,{}}"))

    def test_same_tick_rate_history_replays_both_exhausted_images_after_shutdown(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool run_session_timer_terminal_cases()"), compact(
                "return egp::native_world_test::session_timer_terminal_cases::run();"
            ))
            require_order(body(source, "inline bool run()"), """
                config.duration = (std::numeric_limits<Count>::max)() - 3;
            """, """
                const auto timers = RuntimeTimers::attach_bounded(live,1);
                const TimerEvent event{1,*owner,*target,1,11};
                if (!timers || !live.advance(config.duration) || !settled(live,1) || !timers->change_step(live,1) ||
                    timers->schedule(*owner,*target,1,11,2) != event.id ||
                    !rate::pending(timers->capture(live),event,1,1,2) || !timers->change_step(live,2)) {
                    return false;
                }
                const auto start = timers->capture(live);
                if (!rate::pending(start,event,1,2,2)) { return false; }
                const auto live_end = finish(live,*timers,*start,event);
                live.stop();
                auto fork = rate::reopen(types,*start,1);
                if (!fork) { return false; }
                const auto restored_end = finish(*fork->runtime,fork->timers,*start,event);
                fork.reset();
                const bool live_clean = live_end && exhausted(types,*live_end,event);
                const bool restored_clean = restored_end && exhausted(types,*restored_end,event);
                return live_clean && restored_clean && live_end->world() == restored_end->world() &&
                    live_end->timers() == restored_end->timers();
            """)

        self.reject_mutations(verify,
                              ("(std::numeric_limits<Count>::max)() - 3", "(std::numeric_limits<Count>::max)() - 2"),
                              ("rate::pending(timers->capture(live),event,1,1,2)", "true"),
                              ("rate::pending(start,event,1,2,2)", "rate::pending(start,event,1,2,1)"),
                              ("live.stop();", ""),
                              ("finish(*fork->runtime,fork->timers,*start,event)", "live_end"),
                              ("fork.reset();", ""),
                              ("exhausted(types,*live_end,event)", "true"),
                              ("exhausted(types,*restored_end,event)", "true"),
                              ("live_end->timers() == restored_end->timers()", "true"))

    def test_exhausted_restore_accepts_zero_and_refuses_new_work(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool exhausted("), compact("""
                auto tail = rate::reopen(types,end,1);
                if (!tail) { return false; }
                auto &runtime = *tail->runtime;
                const auto &timers = tail->timers;
                return unchanged(runtime,timers,end) && !runtime.advance(1) && !timers.change_step(runtime,2) &&
                    !timers.schedule(event.owner,event.target,1,12,1) && runtime.advance(0) &&
                    unchanged(runtime,timers,end);
            """))

        self.reject_mutations(verify,
                              ("!runtime.advance(1)", "runtime.advance(1)"),
                              ("!timers.change_step(runtime,2) &&", ""),
                              ("!timers.schedule(event.owner,event.target,1,12,1) &&", ""),
                              ("runtime.advance(0) &&", ""),
                              ("runtime.advance(0) && unchanged(runtime,timers,end)", "runtime.advance(0)"))

    def test_rate_helpers_check_deadline_and_reopened_clock_identity(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool pending("), compact("""
                return image && image->world().tick == tick &&
                    image->timers() == TimerSnapshot{tick,step,event.id,{{event,remaining}}};
            """))
            require_order(body(source, "inline std::optional<TimedReceiver> reopen("), """
                auto clock = FixedStep::from_completed(image.timers().duration,1,image.world().tick);
                const auto *identity = clock.get();
                auto receiver = RuntimeTimers::restore_bounded(types,image,clock,workers,{},1);
                if (!receiver || !receiver->runtime || clock || &receiver->runtime->clock() != identity ||
                    receiver->timers.take_due() != Rows{}) { return std::nullopt; }
                const auto replay = receiver->timers.capture(*receiver->runtime);
                if (!replay || replay->world() != image.world() || replay->timers() != image.timers()) {
                    return std::nullopt;
                }
                return receiver;
            """)

        rate = compact((NATIVE / "session_timer_rate_cases.h").read_text(encoding="utf-8"))
        self.reject_mutations(verify,
                              ("{ event, remaining }", "{ event, 1 }"),
                              ("&receiver->runtime->clock() != identity", "false"),
                              ("replay->timers() != image.timers()", "false"),
                              source=rate)


if __name__ == "__main__":
    unittest.main()
