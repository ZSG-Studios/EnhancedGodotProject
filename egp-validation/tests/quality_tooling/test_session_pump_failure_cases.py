"""Source controls for the independent SessionPump failure fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/session_pump_failure_cases.h"
OVERFLOW = """
    return !pump.pump(2, limit) && check(2, first, 1, 1) && !pump.pump(2, 0) && check(2, first, 1, 1) &&
            pump.pump(3, 0) && pump.latest() != first && check(3, pump.latest(), 3, 2);
"""
STOP_OR_FAIL = """
    if (requested.load()) { pump.stop(); pump.stop(); }
    else if (pump.pump(8, 0)) { return false; }
    const Count last = request_stop ? 7 : 8;
    if (!closed(pump, last) || pump.pump(8, 0) || pump.pump(9, 10) ||
            pump.start(scene.draft, scene.key, {}) || !closed(pump, last)) { return false; }
"""
RETAINED = """
    return calls.load() == (request_stop ? 1u : 2u) && held->epoch && held->update_id == 7 &&
            held->records == expected && held->events == journal && held->outcome.scheduled == 2 &&
            held->outcome.completed == 1 && held->outcome.outstanding == 1 && held->outcome.remainder == 5;
"""


class SessionPumpFailureCasesTests(unittest.TestCase):
    def check(self, verify, *changes):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in changes:
            with self.subTest(original=original, replacement=replacement):
                start = compact(original)
                self.assertEqual(source.count(start), 1)
                changed = source.replace(start, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_all_five_results_are_evaluated_and_mandatory(self):
        def verify(source):
            self.assertEqual(body(source, "bool run_session_pump_failure_cases()"), compact("""
                namespace cases = egp::native_world_test::session_pump_failure_cases;
                const cases::Scene scene;
                const bool launch = cases::launches(scene);
                const bool overflow = cases::boundaries(scene, false);
                const bool exhausted = cases::boundaries(scene, true);
                const bool failure = cases::shutdown(scene, false);
                const bool stop = cases::shutdown(scene, true);
                return launch && overflow && exhausted && failure && stop;
            """))

        self.check(verify,
                   ("cases::boundaries(scene, false)", "cases::boundaries(scene, true)"),
                   ("cases::shutdown(scene, false)", "cases::shutdown(scene, true)"),
                   ("&& failure && stop;", "&& stop;"),
                   ("const bool launch =", "return true; const bool launch ="))

    def test_failed_launch_is_terminal_and_live_duplicate_preserves_progress(self):
        refusal = """
            return !pump.start(scene.draft, key, std::move(config)) && closed(pump, 0) &&
                    !pump.start(scene.draft, scene.key, {}) && !pump.pump(1, 1) && closed(pump, 0);
        """
        duplicate = """
            if (!check(first_id, first, first_id, 1) || pump.start(scene.draft, scene.key, {}) ||
                    !check(first_id, first, first_id, 1)) { return false; }
        """

        def verify(source):
            self.assertEqual(body(source, "bool closed("), compact(
                "return !pump.running() && !pump.latest() && !pump.outcome() && pump.last_update() == last;"
            ))
            launches = body(source, "bool launches(")
            require_order(launches,
                          "config.duration = duration; config.max_ticks_per_batch = capacity; config.workers = workers;",
                          refusal, "stopped.stop();",
                          "return refused(1, 0, 1, scene.key) && refused(1, 2, 1, scene.key) && refused(0, 1, 1, scene.key) &&"
                          "refused(1, 1, 0, scene.key) && refused(1, 1, 1, scene.leaf) &&"
                          "refused(1, 1, 1, missing) && !stopped.start(scene.draft, scene.key, {}) && closed(stopped, 0);")
            self.assertEqual(launches.count("return"), 2)
            require_order(body(source, "bool boundaries("), "const auto first = pump.latest();", duplicate, "if (!exhaust)")

        self.check(verify,
                   ("!pump.outcome() && pump.last_update() == last", "pump.last_update() == last"),
                   ("!pump.start(scene.draft, scene.key, {}) && !pump.pump(1, 1)", "!pump.pump(1, 1)"),
                   ("refused(1, 1, 1, scene.leaf)", "refused(1, 1, 1, missing)"),
                   ("stopped.stop();", ""),
                   (duplicate, duplicate.replace("pump.start(scene.draft, scene.key, {}) ||", "")))

    def test_overflow_consumes_id_and_ordinal_wrap_cannot_drain_debt(self):
        def verify(source):
            self.assertEqual(body(source, "bool matches("), compact("""
                return value.scheduled == scheduled && value.completed == completed && value.outstanding == scheduled - completed &&
                        value.remainder == remainder && value.state_hash == hash;
            """))
            bounds = body(source, "bool boundaries(")
            require_order(bounds,
                          "constexpr Count limit = (std::numeric_limits<Count>::max)();",
                          "config.duration = exhaust ? 10 : 1;",
                          "[&calls](const Snapshot &) { ++calls; return Commands{}; }",
                          "if (!initial || pump.pump(0, 10) || pump.last_update() || pump.latest() || calls.load() != 0) { return false; }",
                          "const auto hash = initial->state_hash; const Count scheduled = exhaust ? 3 : 2;"
                          " const Count first_id = exhaust ? limit - 1 : 1;",
                          "return pump.running() && pump.last_update() == last && saved && pump.latest() == saved &&"
                          "saved->update_id == id && calls.load() == tick && current &&"
                          "matches(*current, scheduled, tick, 0, hash) && matches(saved->outcome, scheduled, tick, 0, hash);",
                          "if (!pump.pump(first_id, exhaust ? 30 : 2)) { return false; }",
                          "if (!exhaust) {" + OVERFLOW + "}",
                          "if (!pump.pump(limit, 0)) { return false; } const auto last = pump.latest();",
                          "if (last == first || !check(limit, last, limit, 2)) { return false; }",
                          "for (Count id : { limit, limit - 1, Count{ 0 }, Count{ 1 } }) {"
                          "if (pump.pump(id, 0) || !check(limit, last, limit, 2)) { return false; } } return true;")
            self.assertEqual(bounds.count("returntrue;"), 1)

        self.check(verify,
                   ("numeric_limits<Count>::max", "numeric_limits<unsigned>::max"),
                   ("value.outstanding == scheduled - completed &&", ""),
                   ("!pump.pump(2, limit)", "!pump.pump(0, limit)"),
                   ("!pump.pump(2, limit)", "!pump.pump(2, 0)"),
                   (OVERFLOW, OVERFLOW.replace("check(2, first, 1, 1)", "check(1, first, 1, 1)", 1)),
                   ("&& !pump.pump(2, 0) &&", "&&"),
                   ("pump.pump(3, 0)", "pump.pump(3, 1)"),
                   ("limit, limit - 1, Count{ 0 }, Count{ 1 }", "limit, limit - 1, Count{ 0 }"),
                   ("if (pump.pump(id, 0) || !check(limit, last, limit, 2))", "if (pump.pump(id, 0))"),
                   ("if (pump.pump(id, 0)", "return true; if (pump.pump(id, 0)"))

    def test_worker_signals_only_and_coordinator_checks_retained_sample_after_shutdown(self):
        def verify(source):
            self.assertIn(compact("using Sample = std::shared_ptr<const SessionSample>;"), source)
            shutdown = body(source, "bool shutdown(")
            require_order(shutdown,
                          "std::atomic<bool> requested{ false }; std::atomic<unsigned> calls{ 0 };",
                          "[id = *child, request_stop, &requested, &calls](const Snapshot &) {"
                          "++calls; if (request_stop) { requested.store(true); } return Commands{ Destroy{ id } }; }",
                          "const Snapshot expected{ { *root, 0, { 2, 0, 0 } } };",
                          "const std::vector<Event> journal{ { EventKind::Created, *root, 0 },"
                          "{ EventKind::Created, *child, *root }, { EventKind::Destroyed, *child, *root } };",
                          "Sample held; { SessionPump pump;",
                          "!pump.start(scene.draft, scene.key, std::move(config)) || !pump.pump(7, 25)",
                          "held = pump.latest(); const auto current = pump.outcome();",
                          "if (!held || !current || !pump.running() || pump.last_update() != 7 || calls.load() != 1 ||"
                          "held->records != expected || held->events != journal || !matches(*current, 2, 1, 5, held->outcome.state_hash) ||"
                          "requested.load() != request_stop) { return false; }",
                          STOP_OR_FAIL + "}" + RETAINED)
            self.assertNotIn("returntrue;", shutdown)
            self.assertEqual(shutdown.count("pump.stop();"), 2)

        self.check(verify,
                   ("std::shared_ptr<const SessionSample>", "std::shared_ptr<SessionSample>"),
                   ("[id = *child, request_stop, &requested, &calls]", "[&, id = *child]"),
                   ("requested.store(true);", "pump.stop(); requested.store(true);"),
                   ("return Commands{ Destroy{ id } };", "return Commands{};"),
                   ("else if (pump.pump(8, 0))", "else if (!pump.pump(8, 0))"),
                   ("request_stop ? 7 : 8", "7"),
                   ("pump.stop(); pump.stop();", "pump.stop();"),
                   ("|| pump.pump(9, 10)", ""),
                   ("calls.load() == (request_stop ? 1u : 2u)", "calls.load() >= 1"),
                   ("&& held->events == journal", ""),
                   ("&& held->outcome.outstanding == 1", ""),
                   ("}\n" + RETAINED, RETAINED + "}"))


    def test_duplicate_graph_registration_refuses_without_dispatch_and_has_a_valid_control(self):
        gate = "if (!exhaust && !graph_registration(scene)) { return false; }"
        duplicate = "duplicate.systems[1].job.producer = duplicate.systems[0].job.producer;"
        silent = "first.load() != 0 || second.load() != 0"
        refusal = """
            if (rejected.start(scene.draft, scene.key, std::move(duplicate)) || !closed(rejected, 0) ||
                    rejected.start(scene.draft, scene.key, valid) || rejected.pump(1, 1) || !closed(rejected, 0)) {
                return false;
            }
        """

        def verify(source):
            boundaries = body(source, "bool boundaries(")
            self.assertTrue(boundaries.startswith(compact(gate)))
            self.assertEqual(boundaries.count("graph_registration("), 1)
            graph = body(source, "bool graph_registration(")
            self.assertEqual(graph, compact(f"""
                std::atomic<unsigned> first{{ 0 }}, second{{ 0 }};
                RuntimeConfig valid;
                valid.systems = {{
                    {{ {{ Phase::Simulate, 1, [&first](const Snapshot &) {{ ++first; return Commands{{}}; }} }}, {{}}, {{}}, {{}} }},
                    {{ {{ Phase::Simulate, 2, [&second](const Snapshot &) {{ ++second; return Commands{{}}; }} }}, {{}}, {{}}, {{}} }},
                }};
                auto duplicate = valid;
                {duplicate}
                {{ SessionPump rejected; {refusal} }}
                if ({silent}) {{ return false; }}
                SessionPump accepted;
                if (!accepted.start(scene.draft, scene.key, std::move(valid)) || {silent} || !accepted.pump(1, 1)) {{
                    return false;
                }}
                const auto published = accepted.latest();
                accepted.stop();
                return published && published->outcome.completed == 1 && first.load() == 1 && second.load() == 1 && closed(accepted, 1);
            """))

        self.check(verify,
                   (gate, ""),
                   (gate, gate.replace("!exhaust", "exhaust")),
                   (duplicate, ""),
                   (duplicate, duplicate.replace("systems[0]", "systems[1]")),
                   ("rejected.start(scene.draft, scene.key, valid) ||", ""),
                   ("if (" + silent + ") { return false; }", ""),
                   ("|| " + silent + " || !accepted.pump", "|| !accepted.pump"),
                   ("!accepted.pump(1, 1)", "!accepted.pump(1, 0)"),
                   ("&& second.load() == 1", ""))

    def test_retained_epoch_and_hash_match_preclose_values_after_both_owners_expire(self):
        capture = "retained = held; epoch = held->epoch; hash = current->state_hash;"
        compare = "return run() && retained && retained->epoch == epoch && retained->outcome.state_hash == hash;"

        def verify(source):
            shutdown = body(source, "bool shutdown(")
            require_order(shutdown,
                          "Sample retained; std::uint64_t epoch = 0, hash = 0; const auto run = [&] { Sample held; { SessionPump pump;",
                          "held = pump.latest(); const auto current = pump.outcome();",
                          "!matches(*current, 2, 1, 5, held->outcome.state_hash) || requested.load() != request_stop) { return false; }",
                          capture + STOP_OR_FAIL + "}" + RETAINED + "};" + compare)
            self.assertTrue(shutdown.endswith(compact(compare)))

        self.check(verify,
                   ("retained = held;", ""),
                   ("epoch = held->epoch;", "epoch = 1;"),
                   ("hash = current->state_hash;", "hash = 0;"),
                   (capture + "if (requested.load())", "if (requested.load()) { " + capture + " } if (requested.load())"),
                   ("&& retained->epoch == epoch", "&& retained->epoch"),
                   ("&& retained->outcome.state_hash == hash", "&& retained->outcome.state_hash"),
                   ("&& retained->outcome.state_hash == hash", ""),
                   (compare, compare.replace("run() && retained", "retained && run()")))


if __name__ == "__main__":
    unittest.main()
