"""Portable source controls for native Session timer lifetime coverage."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "session_timer_lifetime_cases.h"
CATCH_UP = "inline bool catch_up("
EXERCISE = "inline bool exercise(std::size_t workers)"


class SessionTimerLifetimeCasesTests(unittest.TestCase):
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

    def test_late_retirement_covers_each_endpoint_role_with_a_live_control(self):
        def verify(source):
            run = body(source, CATCH_UP)
            require_order(
                run,
                "if (pending.size() != 4) { return false; }",
                "const auto &early = pending[0].event;",
                "const auto &deadline = pending[1].event;",
                "const auto &reverse = pending[2].event;",
                "const auto &later = pending[3].event;",
                "const auto root = early.owner, child = early.target;",
                "const TickSystem retire{ Phase::Simulate, 1,",
                "if (input.tick != 3 || route == Route::Control) { return Commands{}; }",
                "return fail ? Commands{ Spawn{ { { root, 0, {} } } } } : Commands{ Destroy{ child } };",
                "auto clock = FixedStep::from_completed(10, 2, saved.world().tick);",
                "auto receiver = RuntimeTimers::restore(types, saved, clock, workers, { retire });",
                "const auto reader = view;",
                "const auto original = runtime.world()->find(child);",
                "const auto bound = view.capture(runtime);",
                """if (!runtime.world()->alive(original) || !bound || bound->world() != saved.world() ||
                    bound->timers() != saved.timers()) { return false; }""",
                """if (route == Route::RetireOwner && (!view.cancel(early.id) || !view.cancel(deadline.id))) {
                    return false;
                }""",
                "if (route == Route::RetireTarget && !view.cancel(reverse.id)) { return false; }",
                "const bool advanced = runtime.advance(20);",
                """if (!advanced || !runtime.world() || runtime.clock().begun() != 3 ||
                    runtime.clock().completed() != 3 || runtime.clock().outstanding() || runtime.clock().remainder() ||
                    !runtime.world()->alive(runtime.world()->find(root)) ||
                    runtime.world()->alive(original) != (route == Route::Control)) { return false; }""",
                "TimerSnapshot remaining{ 3, 10, 4, {} };",
                "if (route != Route::RetireOwner) { expected.push_back({ 2, early }); }",
                """if (route == Route::Control) {
                    expected.push_back({ 3, deadline });
                    expected.push_back({ 3, reverse });
                    remaining.pending.push_back({ later, 10 });
                }""",
                """if ((!expected.empty() && view.capture(runtime)) || view.cancel(early.id) ||
                    reader.take_due() != expected || view.take_due() != Deliveries{}) { return false; }""",
                """const auto after = view.capture(runtime);
                if (!after || after->world().tick != 3 || after->timers() != remaining ||
                    view.cancel(later.id) != (route == Route::Control)) { return false; }""",
                "receiver.reset(); return !reader.take_due() && !view.take_due() && closed(view, root, child);",
            )

        self.check_mutations(
            verify,
            ("const auto &reverse = pending[2].event;", "const auto &reverse = pending[1].event;"),
            ("input.tick != 3", "input.tick != 2"),
            ("Destroy{ child }", "Destroy{ root }"),
            ("workers, { retire }", "workers, {}"),
            ("bound->timers() != saved.timers()", "false"),
            ("(!view.cancel(early.id) || !view.cancel(deadline.id))", "!view.cancel(early.id)"),
            ("Route::RetireTarget && !view.cancel(reverse.id)", "Route::RetireTarget && !view.cancel(later.id)"),
            ("runtime.world()->alive(original) != (route == Route::Control)", "false"),
            ("route != Route::RetireOwner", "route == Route::Control"),
            ("expected.push_back({ 3, deadline });", "expected.push_back({ 3, reverse });"),
            ("TimerSnapshot remaining{ 3, 10, 4, {} };", "TimerSnapshot remaining{ 3, 10, 0, {} };"),
            ("|| view.cancel(early.id) || reader.take_due()", "|| reader.take_due()"),
            ("reader.take_due() != expected || view.take_due() != Deliveries{}", "reader.take_due() != expected"),
            ("after->timers() != remaining ||", ""),
            ("view.cancel(later.id) != (route == Route::Control)", "false"),
        )

    def test_failed_tick_preserves_only_prior_delivery_in_both_lifetimes(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool closed("), compact("""
                return !view.schedule(root, child, 5, 15, 1) && !view.cancel(4) && !view.cancel_owner(child);
            """))
            run = body(source, CATCH_UP)
            require_order(
                run,
                "const bool fail = route == Route::Fail || route == Route::FailThenDestroy;",
                "return fail ? Commands{ Spawn{ { { root, 0, {} } } } } : Commands{ Destroy{ child } };",
                "const auto view = receiver->timers;",
                "const auto reader = view;",
                "const bool advanced = runtime.advance(20);",
                "if (fail) {",
                "if (!advanced ||",
            )
            self.assertEqual(body(run, "if (fail)"), compact("""
                if (advanced || runtime.running() || runtime.clock().begun() != 3 || runtime.clock().completed() != 2 ||
                    runtime.world() || runtime.capture() || view.capture(runtime) || runtime.advance(0) ||
                    !closed(view, root, child)) {
                    return false;
                }
                if (route == Route::FailThenDestroy) {
                    receiver.reset();
                }
                const auto final = reader.take_due();
                return final == Deliveries{ { 2, early } } && !view.take_due() && !reader.take_due() &&
                    closed(reader, root, child);
            """))

        self.check_mutations(
            verify,
            ("|| route == Route::FailThenDestroy", ""),
            ("Spawn{ { { root, 0, {} } } }", "Spawn{ { { child + 1, 0, {} } } }"),
            ("const auto reader = view;", "const auto &reader = view;"),
            ("runtime.advance(20)", "runtime.advance(10)"),
            ("runtime.clock().completed() != 2", "runtime.clock().completed() != 3"),
            ("runtime.world() || runtime.capture() || view.capture(runtime) || runtime.advance(0) ||",
             "runtime.world() || runtime.capture() || runtime.advance(0) ||"),
            ("runtime.advance(0) ||", ""),
            ("&& !view.cancel_owner(child)", ""),
            ("if (route == Route::FailThenDestroy) { receiver.reset(); }", "receiver.reset();"),
            ("if (route == Route::FailThenDestroy) { receiver.reset(); }", ""),
            ("final == Deliveries{ { 2, early } }", "final == Deliveries{ { 2, early }, { 3, deadline } }"),
            ("&& !view.take_due() && !reader.take_due()", "&& view.take_due() == Deliveries{}"),
            ("&& !view.take_due() && !reader.take_due()", "&& !reader.take_due()"),
            ("&& !view.take_due() && !reader.take_due()", "&& !view.take_due()"),
            ("const auto final = reader.take_due();", "return true; const auto final = reader.take_due();"),
        )

    def test_fresh_routes_and_worker_counts_use_real_owners_without_extra_polling(self):
        def verify(source):
            run = body(source, EXERCISE)
            require_order(
                run,
                "Standalone donor;",
                "config.duration = 10; config.max_ticks_per_batch = 2; config.workers = workers;",
                "if (!donor.start(draft, standalone_cases::root_key, std::move(config))) { return false; }",
                "const auto timers = RuntimeTimers::attach(donor);",
                """if (!timers || timers->schedule(*root, *child, 1, 11, 2) != 1 ||
                    timers->schedule(*root, *child, 2, 12, 3) != 2 ||
                    timers->schedule(*child, *root, 3, 13, 3) != 3 ||
                    timers->schedule(*child, *root, 4, 14, 4) != 4 || !donor.advance(10) ||
                    timers->take_due() != Deliveries{}) { return false; }""",
                "const auto saved = timers->capture(donor); donor.stop();",
                """const TimerSnapshot expected{ 1, 10, 4, {
                    { { 1, *root, *child, 1, 11 }, 10 }, { { 2, *root, *child, 2, 12 }, 20 },
                    { { 3, *child, *root, 3, 13 }, 20 }, { { 4, *child, *root, 4, 14 }, 30 },
                } };""",
                """if (!saved || saved->world().tick != 1 || saved->timers() != expected || !types.freeze() ||
                    timers->take_due() || !closed(*timers, *root, *child)) { return false; }""",
            )
            routes = (
                ("control", "Control"),
                ("target", "RetireTarget"),
                ("owner", "RetireOwner"),
                ("failure", "Fail"),
                ("destroyed", "FailThenDestroy"),
            )
            tail = "".join(
                f"const bool {name} = catch_up(types, *saved, workers, Route::{route});"
                for name, route in routes
            )
            tail += "return control && target && owner && failure && destroyed && saved->timers() == expected;"
            self.assertTrue(run.endswith(compact(tail)))
            self.assertEqual(body(source, "inline bool run_session_timer_lifetime_cases()"), compact("""
                namespace cases = egp::native_world_test::session_timer_lifetime_cases;
                const bool serial = cases::exercise(1);
                const bool parallel = cases::exercise(2);
                return serial && parallel;
            """))
            self.assertNotIn("TimerQueue", source)
            self.assertNotRegex(source, r"(?:\.|->|::)poll\(")
            self.assertEqual(source.count("take_due()"), 9)
            for signature, expected in ((EXERCISE, 5), (CATCH_UP, 13)):
                returns = re.findall(r"return[^;]*;", body(source, signature))
                self.assertEqual(len(returns), expected)
                self.assertNotIn("returntrue;", returns)

        self.check_mutations(
            verify,
            ("config.workers = workers;", "config.workers = 1;"),
            ("timers->schedule(*child, *root, 4, 14, 4) != 4", "false"),
            ("{ { 4, *child, *root, 4, 14 }, 30 }", "{ { 4, *child, *root, 4, 14 }, 20 }"),
            ("donor.stop();", ""),
            ("|| !closed(*timers, *root, *child)", ""),
            ("const bool destroyed = catch_up(types, *saved, workers, Route::FailThenDestroy);",
             "const bool destroyed = failure;"),
            ("failure && destroyed && saved->timers() == expected", "failure && saved->timers() == expected"),
            ("cases::exercise(2)", "cases::exercise(1)"),
            ("return serial && parallel;", "return serial || parallel;"),
            ("const bool advanced = runtime.advance(20);",
             "fixture_queue.poll(); const bool advanced = runtime.advance(20);"),
            ("const bool advanced = runtime.advance(20);",
             "view.take_due(); const bool advanced = runtime.advance(20);"),
            ("const bool advanced = runtime.advance(20);", "return true; const bool advanced = runtime.advance(20);"),
        )


if __name__ == "__main__":
    unittest.main()
