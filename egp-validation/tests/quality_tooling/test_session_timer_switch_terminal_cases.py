"""Portable source controls for the timer switch elapsed and paired ordinal boundaries."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/session_timer_switch_terminal_cases.h"
REQUEST = """
    const TimerSwitch request{ { 2, event }, source.world()->find(*root), source.world()->find(*child),
        marker, 212, ComponentSwitch{ true }, false };
"""
ALIVE = "!source.world()->alive(request.owner) || !source.world()->alive(request.target)"
ADVANCE = "source.advance(2)"
DELIVERY_GUARD = f"""
    if ({ALIVE} || !{ADVANCE} || !standalone_cases::tick_counts(source, 2, 2, 0, 0) ||
        timers->capture(source)) {{ return false; }}
"""


class SessionTimerSwitchTerminalCasesTests(unittest.TestCase):
    def check_mutations(self, signature, verify, *mutations):
        source = body(compact(FIXTURE.read_text(encoding="utf-8")), signature)
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(source, changed)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_real_advance_reaches_elapsed_limit_at_tick_two_with_full_history(self):
        def verify(source):
            require_order(source, """
                const TypeDescriptor marker{ 41, "travel.marker", 1, ValueKind::StableId };
                const TimerEvent event{ 1, *root, *child, 1, 7 };
                RuntimeConfig config;
                config.duration = (std::numeric_limits<FixedStep::Count>::max)() - 2;
                config.max_ticks_per_batch = 1;
                config.workers = workers;
                config.types = { marker };
                config.components = { { *child, marker.id, StableId{ 212 }, ComponentSwitch{ true } } };
                Standalone source;
                if (!source.start(draft, standalone_cases::root_key, config)) { return false; }
                const auto timers = RuntimeTimers::attach_bounded_with_history(source, 1, 1);
                if (!timers || !source.advance(config.duration) || !timers->change_step(source, 2) ||
                    timers->change_step(source, 1) || timers->schedule(*root, *child, 1, 7, 1) != event.id) { return false; }
            """, """
                const auto pending = timers->capture(source);
                const ComponentSnapshot initial{ { marker, { { *child, StableId{ 212 }, ComponentSwitch{ true } } } } };
                if (!pending || pending->world().tick != 1 || pending->world().components != initial ||
                    pending->timers() != TimerSnapshot{ 1, 2, 1, { { event, 2 } } } || !source.world()) {
                    return false;
                }
            """ + REQUEST + DELIVERY_GUARD)
            self.assertEqual(source.count(compact(ADVANCE)), 1)
            _, advance, after_delivery = source.partition(compact(ADVANCE))
            self.assertTrue(advance)
            self.assertNotRegex(after_delivery, r"(?:->|\.|::)(?:find|lookup)\(")
            self.assertNotIn("FixedStep::from_completed", source)

        self.check_mutations(
            "bool elapsed_limit(", verify,
            ("max)() - 2", "max)() - 3"),
            ("RuntimeTimers::attach_bounded_with_history(source, 1, 1)", "RuntimeTimers::attach_bounded_with_history(source, 1, 2)"),
            ("!source.advance(config.duration) || ", ""),
            ("!timers->change_step(source, 2)", "!timers->change_step(source, 1)"),
            (" || timers->change_step(source, 1) || timers->schedule", " || timers->schedule"),
            ("timers->schedule(*root, *child, 1, 7, 1)", "timers->schedule(*root, *child, 1, 7, 2)"),
            ("TimerSnapshot{ 1, 2, 1, { { event, 2 } } }", "TimerSnapshot{ 1, 2, 1, {} }"),
            ("!standalone_cases::tick_counts(source, 2, 2, 0, 0)", "false"),
            ("|| timers->capture(source))", ")"),
            ("const TimerSwitch request{ { 2, event }", "const TimerSwitch request{ { 1, event }"),
            ("|| !source.world())", ")"),
            ("!source.world()->alive(request.owner) || ", ""),
            ("!source.world()->alive(request.target) || ", ""),
            ("source.world()->find(*root), source.world()->find(*child)",
             "source.world()->find(*child), source.world()->find(*root)"),
            (REQUEST + DELIVERY_GUARD, """
                if (!source.advance(2) || !standalone_cases::tick_counts(source, 2, 2, 0, 0) ||
                    timers->capture(source)) { return false; }
            """ + REQUEST + f"if ({ALIVE}) {{ return false; }}"),
            ("auto expected = pending->world();",
             "const auto late_target = source.world()->find(*child); auto expected = pending->world();"),
        )

    def test_one_effect_settles_paired_state_before_draining_and_refuses_replay(self):
        def verify(source):
            require_order(source, REQUEST + DELIVERY_GUARD + """
                const auto alias = *timers;
                if (alias.consume_switch(source, request) != SwitchResult::Changed) { return false; }
                auto expected = pending->world();
                expected.tick = 2;
                expected.components.front().rows.front().activation = ComponentSwitch{ false };
                const auto settled = timers->capture(source);
                const TimerSwitch reverse{ request.expected, request.owner, request.target, marker, 212, ComponentSwitch{ false }, true };
                if (!settled || settled->world() != expected || settled->timers() != TimerSnapshot{ 2, 2, event.id, {} } ||
                    timers->consume_switch(source, request) != SwitchResult::Rejected ||
                    timers->consume_switch(source, reverse) != SwitchResult::Rejected || !silent(alias) ||
                    timers->schedule(*root, *child, 1, 8, 1) || timers->change_step(source, 1) ||
                    source.advance(1) || !source.advance(0) || !silent(*timers)) { return false; }
                const auto final = alias.capture(source);
                if (!final || final->world() != expected || final->timers() != settled->timers()) { return false; }
                source.stop();
            """)

        self.check_mutations(
            "bool elapsed_limit(", verify,
            ("alias.consume_switch(source, request) != SwitchResult::Changed", "false"),
            ("alias.consume_switch(source, request) != SwitchResult::Changed",
             "alias.consume_switch(source, TimerSwitch{ { 2, event }, request.owner, request.target, "
             "marker, 212, ComponentSwitch{ true }, false }) != SwitchResult::Changed"),
            ("expected.components.front().rows.front().activation = ComponentSwitch{ false };",
             "expected.components.front().rows.front().value = StableId{ 0 };"),
            ("const auto settled = timers->capture(source);", "const auto drained = alias.take_due(); const auto settled = timers->capture(source);"),
            ("TimerSnapshot{ 2, 2, event.id, {} }", "TimerSnapshot{ 2, 2, 0, {} }"),
            ("timers->consume_switch(source, request) != SwitchResult::Rejected || ", ""),
            ("marker, 212, ComponentSwitch{ false }, true", "marker, 212, ComponentSwitch{ true }, true"),
            ("timers->consume_switch(source, reverse) != SwitchResult::Rejected || ", ""),
            ("timers->schedule(*root, *child, 1, 8, 1) || ", ""),
            ("timers->change_step(source, 1) ||\n source.advance(1)", "source.advance(1)"),
            ("source.advance(1) || !source.advance(0)", "!source.advance(0)"),
            ("final->timers() != settled->timers()", "false"),
        )

    def test_paired_reopen_retains_history_and_refuses_on_fresh_handles(self):
        def verify(source):
            self.assertEqual(source, compact("""
                auto clock = FixedStep::from_completed(2, 1, 2);
                const auto *identity = clock.get();
                if (!clock || RuntimeTimers::restore_bounded_with_history(types, saved, clock, workers, {}, 1, 0) ||
                    clock.get() != identity) { return false; }
                auto fork = RuntimeTimers::restore_bounded_with_history(types, saved, clock, workers, {}, 1, max_changes);
                if (!fork || !fork->runtime || clock || &fork->runtime->clock() != identity) { return false; }
                auto &runtime = *fork->runtime;
                const auto &timers = fork->timers;
                const auto *world = runtime.world();
                const auto *store = runtime.components();
                const auto &event = request.expected.event;
                if (!world || !store || world->alive(request.target)) { return false; }
                const auto target = world->find(event.target);
                const auto owner = world->find(event.owner);
                if (!world->alive(target) || !world->alive(owner) ||
                    store->activation(target, request.type.id) != ComponentSwitch{ false } ||
                    store->find(target, request.type.id) != ComponentValue{ request.scalar }) { return false; }
                const TimerSwitch reverse{ request.expected, owner, target, request.type, request.scalar, ComponentSwitch{ false }, true };
                if (!runtime.advance(0) || timers.consume_switch(runtime, reverse) != SwitchResult::Rejected ||
                    timers.schedule(event.owner, event.target, 1, 8, 1) || timers.change_step(runtime, 1) ||
                    runtime.advance(1) || !silent(timers)) { return false; }
                const auto after = timers.capture(runtime);
                return after && after->world() == saved.world() && after->timers() == saved.timers();
            """))

        self.check_mutations(
            "bool reopen(", verify,
            ("FixedStep::from_completed(2, 1, 2)", "FixedStep::from_completed(2, 1, (std::numeric_limits<FixedStep::Count>::max)())"),
            ("RuntimeTimers::restore_bounded_with_history(types, saved, clock, workers, {}, 1, 0)", "false"),
            (" || clock.get() != identity", ""),
            (" || &fork->runtime->clock() != identity", ""),
            (" || world->alive(request.target)", ""),
            (" ||\n store->find(target, request.type.id) != ComponentValue{ request.scalar }", ""),
            ("request.expected, owner, target", "request.expected, request.owner, request.target"),
            ("timers.consume_switch(runtime, reverse) != SwitchResult::Rejected || ", ""),
            ("timers.schedule(event.owner, event.target, 1, 8, 1) || ", ""),
            ("timers.change_step(runtime, 1) || ", ""),
            ("runtime.advance(1) || ", ""),
            (" && after->timers() == saved.timers()", ""),
        )

    def test_full_and_spare_history_reopen_are_both_required_for_each_worker_mode(self):
        def verify(source):
            self.assertTrue(source.endswith(compact("""
                const bool full = reopen(types, *settled, request, workers, 1);
                const bool spare = reopen(types, *settled, request, workers, 2);
                return full && spare;
            """)))
            self.assertNotIn("returntrue;", source)

        self.check_mutations(
            "bool elapsed_limit(", verify,
            ("reopen(types, *settled, request, workers, 2)", "reopen(types, *settled, request, workers, 1)"),
            ("reopen(types, *settled, request, workers, 2)", "full && reopen(types, *settled, request, workers, 2)"),
            ("return full && spare;", "return full;"),
        )

        def wrapper(source):
            self.assertEqual(source, compact("""
                namespace cases = egp::native_world_test::session_timer_switch_terminal_cases;
                const bool serial = cases::exercise(1);
                const bool parallel = cases::exercise(2);
                return serial && parallel;
            """))

        self.check_mutations(
            "bool run_session_timer_switch_terminal_cases()", wrapper,
            ("cases::exercise(2)", "cases::exercise(1)"),
            ("const bool parallel = cases::exercise(2);", "const bool parallel = serial && cases::exercise(2);"),
            ("return serial && parallel;", "return parallel;"),
        )


    def test_both_count_views_include_outstanding_ticks_and_fraction(self):
        def standalone(source):
            self.assertEqual(source, compact("""
                return runtime.running() &&
                    standalone_cases::tick_counts(runtime, scheduled, completed, scheduled - completed, remainder);
            """))

        def restored(source):
            self.assertEqual(source, compact("""
                if (!runtime.running()) { return false; }
                const auto &clock = runtime.clock();
                return clock.duration() == 2 && clock.scheduled() == scheduled && clock.begun() == completed &&
                       clock.completed() == completed && clock.outstanding() == scheduled - completed &&
                       clock.remainder() == remainder;
            """))

        self.check_mutations(
            "bool counts(const Standalone &runtime,", standalone,
            ("runtime.running() &&", ""),
            ("scheduled - completed, remainder", "0, remainder"),
            ("scheduled - completed, remainder", "scheduled - completed, 0"),
        )
        self.check_mutations(
            "bool counts(const RestoredRuntime &runtime,", restored,
            ("if (!runtime.running()) { return false; }", ""),
            ("clock.duration() == 2 &&", ""),
            ("clock.scheduled() == scheduled &&", ""),
            ("clock.begun() == completed &&", ""),
            ("clock.completed() == completed &&", ""),
            ("clock.outstanding() == scheduled - completed &&", ""),
            ("clock.remainder() == remainder", "true"),
        )

    def test_ordinal_refusal_keeps_delivery_then_exact_fill_and_zero_drain(self):
        def verify(source):
            self.assertEqual(source, compact("""
                constexpr Count maximum = (std::numeric_limits<Count>::max)();
                if (!runtime.advance(maximum) || !counts(runtime, maximum / 2, 1, 1) || !silent(timers) ||
                        !runtime.advance(maximum - 1) || !counts(runtime, maximum - 1, 2, 1)) { return false; }
                if (runtime.advance(2) || !counts(runtime, maximum - 1, 2, 1)) { return false; }
                const auto due = timers.take_due();
                if (!due || due->size() != 1 || due->front() != TimerDelivery{ 2, event } || !silent(timers)) {
                    return false;
                }
                return runtime.advance(1) && counts(runtime, maximum, 3, 0) && silent(timers) &&
                       !runtime.advance(1) && counts(runtime, maximum, 3, 0) &&
                       runtime.advance(0) && counts(runtime, maximum, 4, 0) && silent(timers);
            """))

        self.check_mutations(
            "bool ordinal_trace(", verify,
            ("!runtime.advance(maximum)", "!runtime.advance(maximum - 1)"),
            ("maximum / 2, 1, 1", "maximum / 2, 1, 0"),
            ("!counts(runtime, maximum / 2, 1, 1) || !silent(timers)", "!counts(runtime, maximum / 2, 1, 1)"),
            ("!runtime.advance(maximum - 1)", "!runtime.advance(maximum - 2)"),
            ("!runtime.advance(maximum - 1) || !counts(runtime, maximum - 1, 2, 1)",
             "!runtime.advance(maximum - 1) || !counts(runtime, maximum, 2, 1)"),
            ("runtime.advance(2) || !counts(runtime, maximum - 1, 2, 1)", "runtime.advance(2)"),
            ("runtime.advance(2) || !counts(runtime, maximum - 1, 2, 1)",
             "runtime.advance(1) || !counts(runtime, maximum - 1, 2, 1)"),
            ("const auto due = timers.take_due();", "const auto due = timers.take_due(); timers.take_due();"),
            ("due->size() != 1 ||", ""),
            ("TimerDelivery{ 2, event }", "TimerDelivery{ 3, event }"),
            ("due->front() != TimerDelivery{ 2, event } || !silent(timers)", "due->front() != TimerDelivery{ 2, event }"),
            ("return runtime.advance(1) && counts(runtime, maximum, 3, 0)",
             "return runtime.advance(2) && counts(runtime, maximum, 3, 0)"),
            ("!runtime.advance(1) && counts(runtime, maximum, 3, 0) &&", ""),
            ("runtime.advance(0) && counts(runtime, maximum, 4, 0)", "runtime.advance(1) && counts(runtime, maximum, 4, 0)"),
            ("counts(runtime, maximum, 4, 0) && silent(timers)", "counts(runtime, maximum, 4, 0)"),
        )

    def test_both_ordinal_arms_use_the_same_owned_tick_zero_pair_and_run_independently(self):
        def verify(source):
            self.assertEqual(source, compact("""
                const auto draft = standalone_cases::make_draft();
                const auto root = draft.id(standalone_cases::root_key);
                const auto child = draft.id(standalone_cases::child_key);
                if (!root || !child || *root == *child) { return false; }

                RuntimeConfig config;
                config.duration = 2;
                config.max_ticks_per_batch = 1;
                config.workers = workers;
                Standalone source;
                if (!source.start(draft, standalone_cases::root_key, config) || !source.world()) { return false; }

                const auto timers = RuntimeTimers::attach_bounded(source, 1);
                const TimerEvent event{ 1, *root, *child, 1, 7 };
                if (!timers || timers->schedule(*root, *child, event.version, event.cause, 2) != event.id) { return false; }

                const auto saved = timers->capture(source);
                const auto owner = source.world()->find(*root);
                const auto target = source.world()->find(*child);
                if (!saved || saved->world().tick != 0 || saved->timers() != TimerSnapshot{ 0, 2, 1, { { event, 4 } } } ||
                        !source.world()->alive(owner) || !source.world()->alive(target)) { return false; }

                const bool live = ordinal_trace(source, *timers, event);
                source.stop();

                TypeRegistry types;
                if (!types.freeze()) { return false; }
                auto clock = FixedStep::from_completed(2, 1, 0);
                const auto *identity = clock.get();
                auto fork = RuntimeTimers::restore_bounded(types, *saved, clock, workers, {}, 1);
                if (!fork || !fork->runtime || clock || &fork->runtime->clock() != identity) { return false; }

                const auto *world = fork->runtime->world();
                if (!world || world->alive(owner) || world->alive(target) ||
                        !world->alive(world->find(*root)) || !world->alive(world->find(*child))) { return false; }
                const bool restored = ordinal_trace(*fork->runtime, fork->timers, event);
                return live && restored;
            """))

        self.check_mutations(
            "bool ordinal_limit(", verify,
            ("config.duration = 2;", "config.duration = 1;"),
            ("config.max_ticks_per_batch = 1;", "config.max_ticks_per_batch = 2;"),
            ("config.workers = workers;", "config.workers = 1;"),
            ("RuntimeTimers::attach_bounded(source, 1)", "RuntimeTimers::attach_bounded(source, 2)"),
            ("event.version, event.cause, 2", "event.version, event.cause, 1"),
            ("TimerSnapshot{ 0, 2, 1, { { event, 4 } } }", "TimerSnapshot{ 0, 2, 1, { { event, 2 } } }"),
            ("|| !source.world()->alive(target)", ""),
            ("const bool live = ordinal_trace(source, *timers, event);", "const bool live = true;"),
            ("source.stop();", ""),
            ("if (!types.freeze()) { return false; }", ""),
            ("FixedStep::from_completed(2, 1, 0)", "FixedStep::from_completed(2, 1, 1)"),
            ("RuntimeTimers::restore_bounded(types, *saved, clock, workers, {}, 1)",
             "RuntimeTimers::restore_bounded(types, *saved, clock, 1, {}, 1)"),
            ("|| clock || &fork->runtime->clock() != identity", ""),
            ("|| world->alive(owner)", ""),
            ("|| world->alive(target)", ""),
            ("|| !world->alive(world->find(*root))", ""),
            ("|| !world->alive(world->find(*child))", ""),
            ("const bool restored = ordinal_trace(*fork->runtime, fork->timers, event);", "const bool restored = true;"),
            ("const bool restored = ordinal_trace(*fork->runtime, fork->timers, event);",
             "const bool restored = live && ordinal_trace(*fork->runtime, fork->timers, event);"),
            ("return live && restored;", "return live || restored;"),
        )

    def test_elapsed_and_ordinal_are_independent_mandatory_attempts(self):
        def verify(source):
            self.assertEqual(source, compact("""
                const bool elapsed = elapsed_limit(workers);
                const bool ordinal = ordinal_limit(workers);
                return elapsed && ordinal;
            """))

        self.check_mutations(
            "bool exercise(", verify,
            ("const bool elapsed = elapsed_limit(workers);", "const bool elapsed = true;"),
            ("const bool ordinal = ordinal_limit(workers);", "const bool ordinal = true;"),
            ("const bool ordinal = ordinal_limit(workers);", "const bool ordinal = elapsed && ordinal_limit(workers);"),
            ("const bool elapsed = elapsed_limit(workers); const bool ordinal = ordinal_limit(workers);",
             "const bool ordinal = ordinal_limit(workers); const bool elapsed = ordinal && elapsed_limit(workers);"),
            ("ordinal_limit(workers)", "ordinal_limit(1)"),
            ("return elapsed && ordinal;", "return elapsed || ordinal;"),
        )


if __name__ == "__main__":
    unittest.main()
