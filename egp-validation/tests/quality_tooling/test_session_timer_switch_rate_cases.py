"""Portable source controls for a restored timer switch after retiming."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "session_timer_switch_rate_cases.h"
EXERCISE = "inline bool exercise(std::size_t workers)"


class SessionTimerSwitchRateCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(mutation=original):
                original = compact(original)
                replacement = compact(replacement)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def test_restored_pending_event_retimes_to_tick_three_with_same_clock(self):
        def verify(source):
            require_order(
                body(source, EXERCISE),
                """const TypeDescriptor marker{ 41, "travel.marker", 1, ValueKind::StableId };
                   const TimerEvent event{ 1, *root, *child, 1, 7 };""",
                """const auto source = RuntimeTimers::attach_bounded(donor, 1);
                   if (!source || source->schedule(*root, *child, event.version, event.cause, 2) != event.id ||
                       !donor.advance(10) || !silent(*source)) { return false; }
                   const auto saved = source->capture(donor);
                   donor.stop();
                   const ComponentSnapshot initial{ { marker, { { *child, StableId{ 212 }, ComponentSwitch{ true } } } } };
                   if (!saved || saved->world().tick != 1 || saved->world().components != initial ||
                       saved->timers() != TimerSnapshot{ 1, 10, 1, { { event, 10 } } }) { return false; }""",
                """auto clock = FixedStep::from_completed(10, 1, 1);
                   auto receiver = RuntimeTimers::restore_bounded(types, *saved, clock, workers, {}, 1);
                   if (!receiver || !receiver->runtime || clock || !receiver->runtime->world()) { return false; }
                   auto &runtime = *receiver->runtime;
                   const auto &view = receiver->timers;
                   const auto alias = view;
                   const auto *original_clock = &runtime.clock();
                   const TimerSwitch request{ { 3, event }, runtime.world()->find(*root), runtime.world()->find(*child),
                       marker, 212, ComponentSwitch{ true }, false };
                   auto old_deadline = request;
                   old_deadline.expected.tick = 2;""",
                """if (!view.change_step(runtime, 5) || &runtime.clock() != original_clock ||
                       runtime.clock().duration() != 5 || !runtime.advance(5) || !silent(alias)) { return false; }
                   auto expected = saved->world();
                   expected.tick = 2;
                   const auto early = view.capture(runtime);
                   if (!early || early->world() != expected || early->timers() != TimerSnapshot{ 2, 5, 1, { { event, 5 } } } ||
                       !runtime.advance(5)) { return false; }
                   expected.tick = 3;""",
            )

        self.check_mutations(
            verify,
            ("TimerEvent event{ 1, *root, *child, 1, 7 };", "TimerEvent event{ 1, *root, *child, 1, 8 };"),
            ("source->schedule(*root, *child, event.version, event.cause, 2)", "source->schedule(*root, *child, event.version, event.cause, 1)"),
            ("donor.stop();", ""),
            ("TimerSnapshot{ 1, 10, 1, { { event, 10 } } }", "TimerSnapshot{ 1, 10, 1, { { event, 5 } } }"),
            ("*saved, clock, workers, {}, 1", "*saved, clock, workers, {}, 2"),
            ("clock || !receiver->runtime->world()", "!receiver->runtime->world()"),
            ("TimerSwitch request{ { 3, event }", "TimerSwitch request{ { 2, event }"),
            ("runtime.world()->find(*root), runtime.world()->find(*child)", "runtime.world()->find(*child), runtime.world()->find(*child)"),
            ("marker, 212, ComponentSwitch{ true }, false", "marker, 212, ComponentSwitch{ false }, false"),
            ("old_deadline.expected.tick = 2;", "old_deadline.expected.tick = 3;"),
            ("&runtime.clock() != original_clock ||", ""),
            ("|| !silent(alias)) { return false; } auto expected", ") { return false; } auto expected"),
            ("TimerSnapshot{ 2, 5, 1, { { event, 5 } } }", "TimerSnapshot{ 2, 5, 1, {} }"),
            ("|| !runtime.advance(5))", ")"),
        )

    def test_unread_event_survives_failed_rate_and_old_deadline_until_alias_consumes(self):
        def verify(source):
            require_order(
                body(source, EXERCISE),
                """expected.tick = 3;
                   const auto retained = [&] {
                       return runtime.clock().duration() == 5 && runtime.clock().completed() == 3 &&
                           runtime.capture() == expected && !alias.capture(runtime) && !alias.schedule(*root, *child, 1, 8, 1);
                   };
                   if (!retained() || view.change_step(runtime, 10) || !retained() ||
                       view.consume_switch(runtime, old_deadline) != SwitchResult::Rejected || !retained() ||
                       alias.consume_switch(runtime, request) != SwitchResult::Changed) { return false; }
                   expected.components.front().rows.front().activation = ComponentSwitch{ false };
                   const auto settled = view.capture(runtime);
                   if (!settled || settled->world() != expected || settled->timers() != TimerSnapshot{ 3, 5, 1, {} } ||
                       view.consume_switch(runtime, request) != SwitchResult::Rejected || runtime.capture() != expected ||
                       !silent(alias)) { return false; }""",
            )

        self.check_mutations(
            verify,
            ("runtime.clock().completed() == 3", "runtime.clock().completed() == 2"),
            ("runtime.capture() == expected &&", ""),
            ("&& !alias.capture(runtime)", ""),
            ("&& !alias.schedule(*root, *child, 1, 8, 1)", ""),
            ("view.change_step(runtime, 10) || !retained() ||", ""),
            ("SwitchResult::Rejected || !retained() ||", "SwitchResult::Rejected ||"),
            ("view.consume_switch(runtime, old_deadline)", "view.consume_switch(runtime, request)"),
            ("alias.consume_switch(runtime, request) != SwitchResult::Changed", "alias.consume_switch(runtime, request) != SwitchResult::Unchanged"),
            ("alias.consume_switch(runtime, request) != SwitchResult::Changed", "view.consume_switch(runtime, request) != SwitchResult::Changed"),
            ("const auto settled = view.capture(runtime);", "silent(alias); const auto settled = view.capture(runtime);"),
            ("expected.components.front().rows.front().activation = ComponentSwitch{ false };", ""),
            ("TimerSnapshot{ 3, 5, 1, {} }", "TimerSnapshot{ 3, 5, 0, {} }"),
            ("view.consume_switch(runtime, request) != SwitchResult::Rejected ||", ""),
        )

    def test_reopen_uses_fresh_duration_five_and_keeps_exact_switched_world(self):
        def verify(source):
            require_order(
                body(source, EXERCISE),
                """receiver.reset();
                   auto next = FixedStep::from_completed(5, 1, 3);
                   auto tail = RuntimeTimers::restore_bounded(types, *settled, next, workers, {}, 1);
                   if (!tail || !tail->runtime || next || !tail->runtime->world() || tail->runtime->world()->alive(request.target) ||
                       tail->runtime->capture() != expected || !silent(tail->timers) ||
                       !tail->runtime->advance(5) || !silent(tail->timers)) { return false; }
                   expected.tick = 4;
                   const auto after = tail->timers.capture(*tail->runtime);
                   return after && after->world() == expected && after->timers() == TimerSnapshot{ 4, 5, 1, {} };""",
            )

        self.check_mutations(
            verify,
            ("receiver.reset();", ""),
            ("FixedStep::from_completed(5, 1, 3)", "FixedStep::from_completed(10, 1, 3)"),
            ("*settled, next, workers", "*saved, next, workers"),
            ("|| tail->runtime->world()->alive(request.target)", ""),
            ("tail->runtime->capture() != expected ||", ""),
            ("!silent(tail->timers) ||", ""),
            ("|| !silent(tail->timers))", ")"),
            ("!tail->runtime->advance(5)", "!tail->runtime->advance(10)"),
            ("after->world() == expected &&", ""),
            ("TimerSnapshot{ 4, 5, 1, {} }", "TimerSnapshot{ 4, 5, 1, { { event, 5 } } }"),
        )

    def test_both_worker_counts_run_independently_and_are_required(self):
        def verify(source):
            self.assertEqual(
                body(source, "inline bool run_session_timer_switch_rate_cases()"),
                compact("""namespace cases = egp::native_world_test::session_timer_switch_rate_cases;
                           const bool serial = cases::exercise(1);
                           const bool parallel = cases::exercise(2);
                           return serial && parallel;"""),
            )

        self.check_mutations(
            verify,
            ("cases::exercise(2)", "cases::exercise(1)"),
            ("const bool parallel = cases::exercise", "const bool parallel = serial && cases::exercise"),
            ("return serial && parallel;", "return serial;"),
        )


if __name__ == "__main__":
    unittest.main()
