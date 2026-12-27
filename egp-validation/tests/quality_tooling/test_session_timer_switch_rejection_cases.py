"""Portable source controls for the Session timer switch rejection fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/session_timer_switch_rejection_cases.h"


class SessionTimerSwitchRejectionCasesTests(unittest.TestCase):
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

    def test_distinct_input_rejections_preserve_both_siblings_before_alias_retry(self):
        edits = (
            ("[&]", "r.owner = sibling.owner;"),
            ("[&]", "r.target = sibling.target;"),
            ("[]", "++r.expected.tick;"),
            ("[]", "++r.expected.event.id;"),
            ("[]", "r.expected.event.owner = r.expected.event.target;"),
            ("[]", "r.expected.event.target = r.expected.event.owner;"),
            ("[]", "++r.expected.event.version;"),
            ("[]", "++r.expected.event.cause;"),
            ("[]", "++r.type.version;"),
            ("[]", 'r.type.name = "travel.other";'),
            ("[]", "r.type.kind = ValueKind::Vec3;"),
            ("[]", "r.type = absent;"),
            ("[]", "++r.scalar;"),
            ("[]", "r.before = ComponentSwitch{ false };"),
            ("[]", "r.before = ComponentSwitch{ false }; r.enabled = true;"),
        )
        invalid = [f"!wrong({capture}(auto &r) {{ {edit} }})" for capture, edit in edits]

        def verify(source):
            self.assertEqual(body(source, "inline TimerSwitch bind_request("), compact("""
                return { { 2, event }, world.find(event.owner), world.find(event.target), marker, 212, ComponentSwitch{}, false };
            """))
            self.assertEqual(body(source, "inline bool retained("), compact("""
                return fork.runtime->capture() == before && !fork.timers.capture(*fork.runtime) &&
                       !fork.timers.schedule(root, root, 1, 19, 1);
            """))
            case = body(source, "inline bool inputs(")
            self.assertNotIn("returntrue;", case)
            require_order(
                case,
                "auto a = reopen(types, saved, workers); auto b = reopen(types, saved, workers);",
                "const auto &event = donor.expected.event;",
                "const auto request = bind_request(*runtime.world(), event);",
                "const auto sibling = bind_request(*b->runtime->world(), event);",
                """auto before = saved.world(); before.tick = 2;
                if (request.owner == donor.owner || request.target == donor.target || request.owner == sibling.owner ||
                    request.target == sibling.target || !runtime.advance(10) || !b->runtime->advance(10)) { return false; }""",
                """const auto reject = [&](const RuntimeTimers &view, const TimerSwitch &bad) {
                    return view.consume_switch(runtime, bad) == SwitchResult::Rejected &&
                           retained(*a, before, event.owner) && retained(*b, before, event.owner);
                };""",
                """if (!reject(b->timers, request) || !reject(b->timers, sibling) || !reject(a->timers, donor)) {
                    return false;
                }""",
                """const auto wrong = [&](auto edit) {
                    auto bad = request;
                    edit(bad);
                    return reject(a->timers, bad);
                };""",
                "if (" + " || ".join(invalid) + ") { return false; }",
                "runtime.pause(); if (!runtime.clock().paused() || !reject(a->timers, request)) { return false; } runtime.resume();",
                """const auto alias = a->timers;
                return alias.consume_switch(runtime, request) == SwitchResult::Changed &&
                       a->timers.take_due() == Rows{} && a->timers.schedule(event.owner, event.target, 1, 19, 1) == 2 &&
                       retained(*b, before, event.owner) && b->timers.take_due() == Rows{ sibling.expected } &&
                       b->timers.schedule(event.owner, event.target, 1, 19, 1) == 2;""",
            )

        self.check_mutations(
            verify,
            *((expression, "false") for expression in invalid),
            ("world.find(event.owner), world.find(event.target)", "world.find(event.target), world.find(event.owner)"),
            ("!fork.timers.capture(*fork.runtime) &&", ""),
            ("fork.runtime->capture() == before &&", ""),
            ("!fork.timers.schedule(root, root, 1, 19, 1)", "true"),
            ("!b->runtime->advance(10)", "false"),
            ("!reject(b->timers, request) ||", ""),
            ("!reject(b->timers, sibling) ||", ""),
            ("|| !reject(a->timers, donor)", ""),
            ("retained(*a, before, event.owner) &&", ""),
            ("retained(*a, before, event.owner) && retained(*b, before, event.owner)",
             "retained(*a, before, event.owner)"),
            ("edit(bad);", "edit(bad); bad = request;"),
            ("runtime.pause();", "return true; runtime.pause();"),
            ("!runtime.clock().paused() || !reject(a->timers, request)", "!runtime.clock().paused()"),
            ("const auto alias = a->timers;", "const auto &alias = a->timers;"),
            ("alias.consume_switch(runtime, request)", "a->timers.consume_switch(runtime, request)"),
            ("Rows{ sibling.expected }", "Rows{}"),
        )

    def test_blocked_routes_preserve_historical_output_or_prove_suppression(self):
        def verify(source):
            case = body(source, "inline bool blocked(")
            self.assertNotIn("returntrue;", case)
            require_order(
                case,
                """const TickSystem job{ Phase::Simulate, 1, [route, event](const TickInput &input) {
                    if ((route == Route::Suppressed && input.tick == 2) || (route == Route::Retired && input.tick == 3)) {
                        return Commands{ Destroy{ event.target } };
                    }
                    if (route == Route::Failed && input.tick == 3) {
                        return Commands{ Spawn{ { { event.owner, 0, {} } } } };
                    }
                    return Commands{};
                }, {}, {}, {} };""",
                "auto fork = reopen(types, saved, workers, route == Route::Pair ? 2 : 1, { job });",
                "auto &runtime = *fork->runtime; const auto &view = fork->timers;",
                "const auto request = bind_request(*runtime.world(), event);",
                "Rows expected{ request.expected };",
                """if (route == Route::Pair) {
                    if (view.schedule(event.owner, event.target, 2, 12, 1) != 2) { return false; }
                    expected.push_back({ 2, { 2, event.owner, event.target, 2, 12 } });
                }""",
                """if (!runtime.advance(route == Route::Debt ? 20 : route == Route::Fraction ? 11 : 10) ||
                    runtime.clock().completed() != 2 || runtime.clock().outstanding() != (route == Route::Debt ? 1u : 0u) ||
                    runtime.clock().remainder() != (route == Route::Fraction ? 1u : 0u)) { return false; }""",
                """if (route == Route::Failed) {
                    return !runtime.advance(10) && !runtime.running() && !runtime.world() &&
                           view.consume_switch(runtime, request) == SwitchResult::Rejected && !view.capture(runtime) &&
                           !view.schedule(event.owner, event.owner, 1, 19, 1) && view.take_due() == expected && !view.take_due();
                }""",
                "if ((route == Route::Historical || route == Route::Retired) && !runtime.advance(10)) { return false; }",
                """const bool gone = route == Route::Suppressed || route == Route::Retired;
                const auto before = runtime.capture();
                const ComponentSnapshot survivor{ { marker, { { event.owner, StableId{ 313 } } } } };
                if (!before || before->tick != (route == Route::Historical || route == Route::Retired ? 3u : 2u) ||
                    !runtime.world()->alive(request.owner) || runtime.world()->alive(request.target) == gone ||
                    before->components != (gone ? survivor : saved.world().components)) { return false; }""",
                """if (route == Route::Suppressed) {
                    const auto clean = view.capture(runtime);
                    return clean && clean->world() == *before && clean->timers() == TimerSnapshot{ 2, 10, 1, {} } &&
                           view.consume_switch(runtime, request) == SwitchResult::Rejected && runtime.capture() == before &&
                           view.take_due() == Rows{} && view.schedule(event.owner, event.owner, 1, 19, 1) == 2;
                }""",
                """const auto debt = runtime.clock().outstanding();
                const auto fraction = runtime.clock().remainder();
                return view.consume_switch(runtime, request) == SwitchResult::Rejected &&
                       runtime.clock().outstanding() == debt && runtime.clock().remainder() == fraction &&
                       retained(*fork, *before, event.owner) && view.take_due() == expected && view.take_due() == Rows{} &&
                       view.schedule(event.owner, event.owner, 1, 19, 1) == expected.size() + 1;""",
            )

        self.check_mutations(
            verify,
            ("route == Route::Suppressed && input.tick == 2", "route == Route::Suppressed && input.tick == 3"),
            ("route == Route::Retired && input.tick == 3", "route == Route::Retired && input.tick == 2"),
            ("route == Route::Failed && input.tick == 3", "route == Route::Failed && input.tick == 2"),
            ("Destroy{ event.target }", "Destroy{ event.owner }"),
            ("expected.push_back({ 2, { 2, event.owner, event.target, 2, 12 } });",
             "expected.insert(expected.begin(), { 2, { 2, event.owner, event.target, 2, 12 } });"),
            ("Route::Debt ? 20 : route == Route::Fraction", "Route::Debt ? 10 : route == Route::Fraction"),
            ("Route::Fraction ? 11 : 10", "Route::Fraction ? 10 : 11"),
            ("&& !runtime.running() && !runtime.world()", ""),
            ("&& !view.capture(runtime) &&", "&&"),
            ("view.take_due() == expected && !view.take_due()", "view.take_due() == Rows{}"),
            ("(route == Route::Historical || route == Route::Retired) && !runtime.advance(10)",
             "(route == Route::Retired) && !runtime.advance(10)"),
            ("|| runtime.world()->alive(request.target) == gone", ""),
            ("const auto clean = view.capture(runtime);", "view.take_due(); const auto clean = view.capture(runtime);"),
            ("TimerSnapshot{ 2, 10, 1, {} }", "TimerSnapshot{ 2, 10, 0, {} }"),
            ("&& runtime.capture() == before &&", "&&"),
            ("runtime.clock().outstanding() == debt && runtime.clock().remainder() == fraction &&", ""),
            ("retained(*fork, *before, event.owner) &&", ""),
            ("view.take_due() == expected && view.take_due() == Rows{}", "view.take_due() == expected"),
            ("== expected.size() + 1", "== 2"),
            ("Rows expected{ request.expected };", "return true; Rows expected{ request.expected };"),
        )

    def test_real_donor_input_and_every_route_run_with_both_worker_counts(self):
        def verify(source):
            require_order(
                source,
                'inline const TypeDescriptor marker{ 41, "travel.marker", 1, ValueKind::StableId };',
                'inline const TypeDescriptor absent{ 42, "travel.absent", 1, ValueKind::StableId };',
            )
            reopen = ("inline std::optional<TimedReceiver> reopen(TypeRegistry &types, const TimerCheckpoint &saved, "
                      "std::size_t workers, std::size_t capacity = 1, std::vector<TickSystem> systems = {})")
            self.assertEqual(body(source, reopen), compact("""
                auto clock = FixedStep::from_completed(10, 1, 1);
                auto fork = RuntimeTimers::restore_bounded(types, saved, clock, workers, std::move(systems), capacity);
                if (!fork || clock || !fork->runtime || fork->runtime->capture() != saved.world()) {
                    return std::nullopt;
                }
                return fork;
            """))
            require_order(
                body(source, "inline bool exercise(std::size_t workers)"),
                "types.register_type(marker) != RegistrationResult::Added || "
                "types.register_type(absent) != RegistrationResult::Added || !types.freeze()",
                "config.workers = workers; config.duration = 10; config.types = { marker, absent };",
                "config.components = { { *root, marker.id, StableId{ 313 } }, { *child, marker.id, StableId{ 212 } } };",
                "Standalone source; if (!source.start(draft, standalone_cases::root_key, std::move(config))) { return false; }",
                "const auto timers = RuntimeTimers::attach_bounded(source, 1);",
                "const TimerEvent event{ 1, *root, *child, 1, 11 };",
                "if (!timers || timers->schedule(*root, *child, 1, 11, 2) != 1 || !source.advance(10)) { return false; }",
                """const auto saved = timers->capture(source);
                const auto donor = bind_request(*source.world(), event);
                if (!saved || saved->timers() != TimerSnapshot{ 1, 10, 1, { { event, 10 } } } ||
                    !source.advance(10)) { return false; }
                source.stop();
                if (timers->consume_switch(source, donor) != SwitchResult::Rejected || timers->capture(source) ||
                    timers->take_due() != Rows{ donor.expected } || timers->take_due() ||
                    !inputs(types, *saved, donor, workers)) { return false; }""",
                """bool passed = true;
                for (auto route : { Route::Pair, Route::Debt, Route::Fraction, Route::Historical,
                                    Route::Suppressed, Route::Retired, Route::Failed }) {
                    passed &= blocked(types, *saved, event, workers, route);
                }
                return passed;""",
            )
            self.assertEqual(body(source, "inline bool run_session_timer_switch_rejection_cases()"), compact("""
                namespace cases = egp::native_world_test::session_timer_switch_rejection_cases;
                const bool serial = cases::exercise(1);
                const bool parallel = cases::exercise(2);
                return serial && parallel;
            """))

        self.check_mutations(
            verify,
            ("types.register_type(absent) != RegistrationResult::Added ||", ""),
            ("*child, marker.id, StableId{ 212 }", "*child, absent.id, StableId{ 212 }"),
            ("types, saved, clock, workers, std::move(systems), capacity", "types, saved, clock, workers, {}, capacity"),
            ("fork->runtime->capture() != saved.world()", "false"),
            ("source.stop();", ""),
            ("|| timers->capture(source)", ""),
            ("timers->take_due() != Rows{ donor.expected } || timers->take_due()", "timers->take_due() != Rows{ donor.expected }"),
            ("|| !inputs(types, *saved, donor, workers)", ""),
            ("Route::Fraction, Route::Historical, Route::Suppressed", "Route::Fraction, Route::Suppressed"),
            ("passed &= blocked(types, *saved, event, workers, route);", "passed = passed && blocked(types, *saved, event, workers, route);"),
            ("cases::exercise(2)", "cases::exercise(1)"),
            ("return serial && parallel;", "return serial || parallel;"),
        )


if __name__ == "__main__":
    unittest.main()
