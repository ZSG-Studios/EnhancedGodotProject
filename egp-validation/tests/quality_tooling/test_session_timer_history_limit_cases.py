"""Portable source controls for Session timer rate-history limits."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "session_timer_history_limit_cases.h"


class SessionTimerHistoryLimitCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_all_four_limits_and_the_ordinary_option_are_required(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool run_session_timer_history_limit_cases()"), compact("""
                namespace cases = egp::native_world_test::session_timer_history_limit_cases;
                const bool zero = cases::exercise(0);
                const bool one = cases::exercise(1);
                const bool two = cases::exercise(2);
                const bool three = cases::exercise(3);
                const bool ordinary = cases::exercise(std::nullopt);
                return zero && one && two && three && ordinary;
            """))

        self.check_mutations(
            verify,
            ("cases::exercise(0)", "cases::exercise(std::nullopt)"),
            ("const bool one = cases::exercise(1);", "const bool one = true;"),
            ("const bool two = cases::exercise(2);", "const bool two = true;"),
            ("cases::exercise(3)", "cases::exercise(2)"),
            ("const bool ordinary = cases::exercise(std::nullopt);", "const bool ordinary = three;"),
            ("return zero && one && two && three && ordinary;", "return zero && one && two && ordinary;"),
        )

    def test_live_history_fills_at_one_tick_and_legacy_admits_four_changes(self):
        def verify(source):
            require_order(
                body(source, "inline bool exercise("),
                """const auto timers = limit ? RuntimeTimers::attach_bounded_with_history(live, 1, *limit) :
                        RuntimeTimers::attach_bounded(live, 1);
                const TimerEvent event{ 1, *owner, *target, 1, 11 };
                if (!timers || !live.advance(100) || timers->schedule(*owner, *target, 1, 11, 5) != event.id) {
                    return false;
                }
                Count step = 100;
                for (std::size_t i = 0; i < limit.value_or(4); ++i) {
                    step = step == 100 ? 250 : 100;
                    if (!timers->change_step(live, step) || !rate::pending(timers->capture(live), event, 1, step, 500)) {
                        return false;
                    }
                }
                if (limit && !full(live, *timers, event, step)) { return false; }""",
                """const auto saved = timers->capture(live);
                if (!rate::pending(saved, event, 1, step, 500) || !deliver(live, *timers, event, step)) { return false; }
                live.stop();
                if (limit != 2) { return true; }
                TypeRegistry types;
                return types.freeze() && recover(types, *saved, event);""",
            )

        self.check_mutations(
            verify,
            ("attach_bounded_with_history(live, 1, *limit)", "attach_bounded_with_history(live, 1, 3)"),
            ("RuntimeTimers::attach_bounded(live, 1)", "RuntimeTimers::attach_bounded_with_history(live, 1, 4)"),
            ("timers->schedule(*owner, *target, 1, 11, 5)", "timers->schedule(*owner, *target, 1, 11, 4)"),
            ("i < limit.value_or(4)", "i < limit.value_or(3)"),
            ("step = step == 100 ? 250 : 100;", "step = 250;"),
            ("step = step == 100 ? 250 : 100;", "step = step == 100 ? 250 : 100; live.advance(step);"),
            ("!rate::pending(timers->capture(live), event, 1, step, 500)", "false"),
            ("if (limit && !full(live, *timers, event, step))", "if (limit && *limit && !full(live, *timers, event, step))"),
            ("live.stop();", ""),
            ("if (limit != 2)", "if (limit != 3)"),
        )

    def test_restore_refuses_one_then_transfers_same_clock_at_two(self):
        def verify(source):
            recover = body(source, "inline bool recover(")
            self.assertNotIn("returntrue;", recover)
            require_order(
                recover,
                """const rejection::Baseline baseline{ saved.world(), saved.timers() };
                auto clock = FixedStep::from_completed(100, 1, 1);
                if (!clock) { return false; }
                const auto original = rejection::observe_clock(*clock);
                if (RuntimeTimers::restore_bounded_with_history(types, saved, clock, 1, {}, 1, 1) ||
                    !clock || rejection::observe_clock(*clock) != original || !baseline.matches(saved)) { return false; }
                auto exact = RuntimeTimers::restore_bounded_with_history(types, saved, clock, 1, {}, 1, 2);
                if (!exact || !exact->runtime || clock || rejection::observe_clock(exact->runtime->clock()) != original ||
                    !full(*exact->runtime, exact->timers, event, 100) || !deliver(*exact->runtime, exact->timers, event, 100)) {
                    return false;
                }
                exact.reset();""",
                """auto other = FixedStep::from_completed(100, 1, 1);
                const auto *identity = other.get();
                auto extra = RuntimeTimers::restore_bounded_with_history(types, saved, other, 1, {}, 1, 3);
                if (!extra || !extra->runtime || other || &extra->runtime->clock() != identity ||
                    !extra->timers.change_step(*extra->runtime, 250) || !full(*extra->runtime, extra->timers, event, 250) ||
                    !deliver(*extra->runtime, extra->timers, event, 250)) { return false; }
                extra.reset();""",
                """auto ordinary = rate::reopen(types, saved, 1);
                return ordinary && ordinary->timers.change_step(*ordinary->runtime, 250) &&
                    ordinary->timers.change_step(*ordinary->runtime, 100) &&
                    deliver(*ordinary->runtime, ordinary->timers, event, 100) && baseline.matches(saved);""",
            )
            helper = compact(FIXTURE.with_name("session_timer_rejection_cases.h").read_text(encoding="utf-8"))
            require_order(
                body(helper, "ClockImage observe_clock("),
                """return { &clock, clock.duration(), clock.scheduled(), clock.begun(), clock.completed(),
                    clock.outstanding(), clock.remainder(), clock.valid(), clock.paused() };""",
            )
            rate = compact(FIXTURE.with_name("session_timer_rate_cases.h").read_text(encoding="utf-8"))
            require_order(
                body(rate, "inline std::optional<TimedReceiver> reopen("),
                "RuntimeTimers::restore_bounded(types, image, clock, workers, {}, 1)",
                "&receiver->runtime->clock() != identity",
            )

        self.check_mutations(
            verify,
            ("restore_bounded_with_history(types, saved, clock, 1, {}, 1, 1)", "false"),
            ("!clock || rejection::observe_clock(*clock) != original || !baseline.matches(saved)",
             "!clock || !baseline.matches(saved)"),
            ("|| !baseline.matches(saved)", ""),
            ("restore_bounded_with_history(types, saved, clock, 1, {}, 1, 2)",
             "restore_bounded_with_history(types, saved, clock, 1, {}, 1, 3)"),
            ("|| clock || rejection::observe_clock(exact->runtime->clock()) != original", "|| clock"),
            ("restore_bounded_with_history(types, saved, other, 1, {}, 1, 3)",
             "restore_bounded_with_history(types, saved, other, 1, {}, 1, 2)"),
            ("|| &extra->runtime->clock() != identity", ""),
            ("|| !full(*extra->runtime, extra->timers, event, 250)", ""),
            ("ordinary->timers.change_step(*ordinary->runtime, 100) &&", ""),
        )

    def test_refusal_preserves_image_and_delivery_releases_exactly_one_credit(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool full("), compact("""
                const auto before = timers.capture(runtime);
                if (!rate::pending(before, event, 1, step, 500) || timers.change_step(runtime, step == 100 ? 250 : 100) ||
                    timers.schedule(event.owner, event.target, 1, 12, 1) || timers.take_due() != Rows{}) { return false; }
                const auto after = timers.capture(runtime);
                return after && after->world() == before->world() && after->timers() == before->timers();
            """))
            self.assertEqual(body(source, "inline bool deliver("), compact("""
                const Count ticks = 500 / step;
                if (!rate::quiet(runtime, timers, step, ticks - 1) || !runtime.advance(step) ||
                    timers.schedule(event.owner, event.target, 1, 12, 1) ||
                    timers.take_due() != Rows{ { 1 + ticks, event } } || timers.take_due() != Rows{} ||
                    timers.schedule(event.owner, event.target, 1, 12, 1) != 2 || !timers.cancel(2)) { return false; }
                const auto image = timers.capture(runtime);
                return image && image->world().tick == 1 + ticks &&
                    image->timers() == TimerSnapshot{ 1 + ticks, step, 2, {} };
            """))

        self.check_mutations(
            verify,
            ("|| timers.change_step(runtime, step == 100 ? 250 : 100)", ""),
            ("&& after->timers() == before->timers()", ""),
            ("rate::quiet(runtime, timers, step, ticks - 1)", "rate::quiet(runtime, timers, step, ticks)"),
            ("!runtime.advance(step) || timers.schedule(event.owner, event.target, 1, 12, 1) ||",
             "!runtime.advance(step) ||"),
            ("Rows{ { 1 + ticks, event } } || timers.take_due() != Rows{}", "Rows{ { 1 + ticks, event } }"),
            ("Rows{ { 1 + ticks, event } }", "Rows{ { ticks, event } }"),
            ("timers.schedule(event.owner, event.target, 1, 12, 1) != 2", "timers.schedule(event.owner, event.target, 1, 12, 1) != 3"),
            ("|| !timers.cancel(2)", ""),
        )

    def test_terminal_reopen_refuses_short_history_and_preserves_exhaustion(self):
        def verify(source):
            self.assertEqual(body(source, "inline std::optional<TimedReceiver> reopen_horizon("), compact("""
                const rejection::Baseline snapshot{ image.world(), image.timers() };
                auto timer = FixedStep::from_completed(2, 1, image.world().tick);
                if (!timer) { return std::nullopt; }
                const auto before = rejection::observe_clock(*timer);
                if (RuntimeTimers::restore_bounded_with_history(types, image, timer, 1, {}, 1, 1) ||
                    !timer || rejection::observe_clock(*timer) != before || !snapshot.matches(image)) {
                    return std::nullopt;
                }
                auto fork = RuntimeTimers::restore_bounded_with_history(types, image, timer, 1, {}, 1, limit);
                if (!fork || !fork->runtime || timer || rejection::observe_clock(fork->runtime->clock()) != before ||
                    fork->timers.take_due() != Rows{}) { return std::nullopt; }
                const auto replay = fork->timers.capture(*fork->runtime);
                if (!replay || !snapshot.matches(*replay)) { return std::nullopt; }
                return fork;
            """))
            self.assertEqual(body(source, "inline bool exhausted("), compact("""
                auto fork = reopen_horizon(types, end, limit);
                if (!fork) { return false; }
                auto &runtime = *fork->runtime;
                const auto &timers = fork->timers;
                const auto before = rejection::observe_clock(runtime.clock());
                if (timers.schedule(event.owner, event.target, 1, 13, 1) || timers.change_step(runtime, 1) ||
                    runtime.advance(1) || !runtime.advance(0) || timers.take_due() != Rows{} ||
                    rejection::observe_clock(runtime.clock()) != before) { return false; }
                const auto clean = timers.capture(runtime);
                return clean && clean->world() == end.world() && clean->timers() == end.timers();
            """))

        self.check_mutations(
            verify,
            ("restore_bounded_with_history(types, image, timer, 1, {}, 1, 1)", "false"),
            ("restore_bounded_with_history(types, image, timer, 1, {}, 1, 1)",
             "restore_bounded_with_history(types, image, timer, 1, {}, 1, limit)"),
            ("rejection::observe_clock(*timer) != before || !snapshot.matches(image)", "!snapshot.matches(image)"),
            ("|| !snapshot.matches(image)", ""),
            ("restore_bounded_with_history(types, image, timer, 1, {}, 1, limit)",
             "restore_bounded_with_history(types, image, timer, 1, {}, 1, 1)"),
            ("|| timer || rejection::observe_clock(fork->runtime->clock()) != before", "|| timer"),
            ("|| !snapshot.matches(*replay)", ""),
            ("timers.schedule(event.owner, event.target, 1, 13, 1) ||", ""),
            ("|| timers.change_step(runtime, 1) || runtime.advance(1)", "|| runtime.advance(1)"),
            ("runtime.advance(1) || !runtime.advance(0)", "!runtime.advance(0)"),
            ("|| !runtime.advance(0) || timers.take_due() != Rows{}", "|| timers.take_due() != Rows{}"),
            ("|| timers.take_due() != Rows{} || rejection::observe_clock(runtime.clock()) != before",
             "|| rejection::observe_clock(runtime.clock()) != before"),
            ("&& clean->timers() == end.timers()", ""),
        )

    def test_four_units_left_distinguish_history_capacity_from_terminal_exhaustion(self):
        def verify(source):
            require_order(
                body(source, "inline bool recover("),
                "extra.reset(); if (!terminal_history(types)) { return false; }",
                "auto ordinary = rate::reopen(types, saved, 1);",
            )
            terminal = body(source, "inline bool terminal_history(")
            self.assertNotIn("returntrue;", terminal)
            require_order(
                terminal,
                """config.duration = (std::numeric_limits<Count>::max)() - 4;
                config.max_ticks_per_batch = 1;
                config.workers = 1;""",
                """const auto view = RuntimeTimers::attach_bounded_with_history(source, 1, 2);
                const TimerEvent event{ 1, *root, *child, 1, 12 };
                if (!view || !source.advance(config.duration) || !view->change_step(source, 4) ||
                    view->schedule(*root, *child, 1, 12, 1) != event.id ||
                    !rate::pending(view->capture(source), event, 1, 4, 4) || !view->change_step(source, 2)) {
                    return false;
                }
                const auto start = view->capture(source);
                source.stop();
                if (!rate::pending(start, event, 1, 2, 4)) { return false; }""",
                """auto spare = reopen_horizon(types, *start, 3);
                if (!spare || !spare->timers.change_step(*spare->runtime, 1) ||
                    !rate::pending(spare->timers.capture(*spare->runtime), event, 1, 1, 4)) { return false; }
                spare.reset();
                auto fork = reopen_horizon(types, *start, 2);
                if (!fork) { return false; }""",
                """if (timers.change_step(runtime, 1) || runtime.advance(5) ||
                    !rate::pending(timers.capture(runtime), event, 1, 2, 4) ||
                    !runtime.advance(2) || timers.take_due() != Rows{} ||
                    !rate::pending(timers.capture(runtime), event, 2, 2, 2) ||
                    !runtime.advance(2) || timers.take_due() != Rows{ { 3, event } } || timers.take_due() != Rows{}) {
                    return false;
                }
                const auto end = timers.capture(runtime);
                fork.reset();
                if (!end || end->world().tick != 3 || end->timers() != TimerSnapshot{ 3, 2, event.id, {} }) {
                    return false;
                }""",
            )
            self.assertTrue(terminal.endswith(compact("""
                const bool capped = exhausted(types, *end, event, 2);
                const bool uncapped_change = exhausted(types, *end, event, 3);
                return capped && uncapped_change;
            """)))

        self.check_mutations(
            verify,
            ("if (!terminal_history(types)) { return false; }", ""),
            ("(std::numeric_limits<Count>::max)() - 4", "(std::numeric_limits<Count>::max)() - 5"),
            ("!view->change_step(source, 4)", "!view->change_step(source, 2)"),
            ("|| !view->change_step(source, 2)", ""),
            ("source.stop();", ""),
            ("auto spare = reopen_horizon(types, *start, 3);", "auto spare = reopen_horizon(types, *start, 2);"),
            ("|| !spare->timers.change_step(*spare->runtime, 1)", ""),
            ("auto fork = reopen_horizon(types, *start, 2);", "auto fork = reopen_horizon(types, *start, 3);"),
            ("|| runtime.advance(5)", ""),
            ("event, 2, 2, 2)", "event, 2, 2, 4)"),
            ("Rows{ { 3, event } } || timers.take_due() != Rows{}", "Rows{ { 3, event } }"),
            ("TimerSnapshot{ 3, 2, event.id, {} }", "TimerSnapshot{ 3, 2, 0, {} }"),
            ("const auto end = timers.capture(runtime); fork.reset();", "const auto end = timers.capture(runtime);"),
            ("exhausted(types, *end, event, 3)", "exhausted(types, *end, event, 2)"),
            ("return capped && uncapped_change;", "return capped;"),
        )


if __name__ == "__main__":
    unittest.main()
