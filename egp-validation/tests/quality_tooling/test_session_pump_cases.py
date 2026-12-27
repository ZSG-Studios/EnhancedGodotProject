"""Portable source controls for the standalone session pump comparison."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


CASES = Path(__file__).resolve().parents[1] / "native_world/session_pump_cases.h"
EXERCISE = "bool exercise(std::size_t workers, bool present, Trace &trace)"
COUNTS = "simulated.size() != i + 1 || published.size() != i + 1"
STATE = (
    "simulated.back() != (i ? trace.samples[i - 1]->records : initial) ||"
    " published.back() != sample->records"
)
JOURNAL = "journal.push_back({ EventKind::Reparented, *child, target });"
CLOCK = "const StandaloneOutcome expected{ i ? 3u : 1u, i + 1, i == 1 ? 1u : 0u, i ? 5u : 0u, sample->outcome.state_hash };"
REFUSALS = """
    if (i == 1 && (pump.pump(3, 25) || !unchanged(id, expected, sample) ||
                   pump.pump(3, 0) || !unchanged(id, expected, sample) ||
                   pump.pump(2, 5) || !unchanged(id, expected, sample))) { return false; }
"""
COMPARE = (
    "left.update_id != right.update_id || !equal(left.outcome, right.outcome) ||"
    " left.records != right.records || left.events != right.events"
)


class SessionPumpCasesTests(unittest.TestCase):
    def check(self, verify, *mutations):
        source = compact(CASES.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_real_phase_entries_precede_their_state_and_journal_checks(self):
        def verify(source):
            exercise = body(source, EXERCISE)
            require_order(exercise,
                          "{ Phase::Simulate, 3, [&](const Snapshot &rows) { simulated.push_back(rows);"
                          " const StableId parent = simulated.size() == 2 ? *root : 0;"
                          " return Commands{ Reparent{ *child, parent, Preserve::Local } };",
                          "{ Phase::Publish, 4, [&](const Snapshot &rows) { published.push_back(rows);"
                          " return Commands{};",
                          "if (!sample || sample->update_id != id || " + COUNTS + " || " + STATE + " ||",
                          "const StableId target = i == 1 ? *root : 0;", JOURNAL,
                          "if (sample->events != journal || sample->records != Snapshot{"
                          " { *root, 0, { 2, 0, 0 } }, { *child, target, { 0, 3, 0 } } }) { return false; }")
            self.assertNotIn("returntrue;", exercise)
            require_order(exercise,
                          "threads[0] = std::this_thread::get_id();",
                          "threads[1] = std::this_thread::get_id();",
                          "(threads[0] == threads[1]) != (workers == 1)) { return false; }")
            self.assertEqual(exercise.count("simulated.push_back("), 1)
            self.assertEqual(exercise.count("published.push_back("), 1)
            self.assertTrue(exercise.endswith(compact(
                "return simulated.size() == 3 && published.size() == 3 && retained(trace, *root, *child, present);"
            )))

        self.check(verify,
                   ("simulated.push_back(rows);", ""),
                   ("published.push_back(rows);", "if (published.empty() || published.back() != rows) published.push_back(rows);"),
                   ("published.push_back(rows);", "published.push_back(rows); published.push_back(rows);"),
                   (COUNTS, "simulated.size() != published.size()"),
                   ("trace.initial_hash = start->state_hash;", "trace.initial_hash = start->state_hash; return true;"),
                   ("(threads[0] == threads[1]) != (workers == 1)", "false"),
                   (STATE, "published.back() != sample->records"),
                   (JOURNAL, "journal.insert(journal.begin(), { EventKind::Reparented, *child, target });"),
                   ("sample->events != journal || sample->records", "sample->records"),
                   ("simulated.size() == 3 && published.size() == 3 && retained", "retained"))

    def test_equal_slices_and_debt_require_distinct_update_ids(self):
        def verify(source):
            exercise = body(source, EXERCISE)
            require_order(exercise,
                          "config.workers = workers; config.duration = 10; config.max_ticks_per_batch = 1;",
                          "if (!pump.start(draft, key, std::move(config))",
                          "pump.last_update() == id && now && equal(*now, expected) && pump.latest() == sample &&"
                          " simulated.size() == expected.completed && published.size() == expected.completed;",
                          "if (!pump.pump(1, 5) || !unchanged(1, { 0, 0, 0, 5, trace.initial_hash }, {})) { return false; }",
                          "const std::array<FixedStep::Count, 3> elapsed{ 5, 25, 0 };",
                          "const auto id = i + 2; if (!pump.pump(id, elapsed[i])) { return false; }",
                          CLOCK, "if (!equal(sample->outcome, expected) || !unchanged(id, expected, sample)) { return false; }",
                          REFUSALS, "pump.stop(); pump.stop();",
                          "if (pump.pump(5, 10) || pump.running() || pump.latest() || pump.outcome()) { return false; }")
            self.assertEqual(exercise.count("pump.pump("), 6)

        self.check(verify,
                   ("elapsed{ 5, 25, 0 }", "elapsed{ 5, 25, 5 }"),
                   ("config.max_ticks_per_batch = 1;", "config.max_ticks_per_batch = 2;"),
                   (CLOCK, CLOCK.replace("i == 1 ? 1u : 0u", "0u")),
                   ("if (!pump.pump(id, elapsed[i])) { return false; }",
                    "if (!pump.pump(id, elapsed[i])) { return false; } pump.pump(id, elapsed[i]);"),
                   ("pump.pump(3, 25) || !unchanged", "!unchanged"),
                   ("pump.pump(3, 0) || !unchanged", "!unchanged"),
                   ("pump.pump(2, 5) || !unchanged(id, expected, sample)", "false"),
                   (REFUSALS, REFUSALS.replace("if (i == 1", "if (i == 2")),
                   ("now && equal(*now, expected) && pump.latest() == sample", "now && pump.latest() == sample"))

    def test_cpu_presentation_samples_and_redraws_without_advancing(self):
        def verify(source):
            presentation = body(body(source, EXERCISE), "if (present)")
            require_order(presentation,
                          "const PresentationInput current{ sample->records, bases, sample->epoch, sample->outcome.completed };",
                          "const auto &prior = trace.samples[i ? i - 1 : 0];",
                          "const PresentationInput previous{ prior->records, bases, prior->epoch, prior->outcome.completed };",
                          "frame = extract_presentation(current, i ? &previous : nullptr,"
                          " static_cast<double>(expected.remainder) / 10.0); if (!frame) { return false; }",
                          "const unsigned draws = i == 0 ? 2 : (i == 1 ? 0 : 1);",
                          "for (unsigned n = 0; n < draws; ++n) {",
                          "trace.draws.push_back(frame->tick); if (!unchanged(id, expected, sample)) { return false; }")
            self.assertNotIn("pump.pump(", presentation)
            retained = body(source, "bool retained(")
            require_order(retained,
                          "if (bool(frame) != present) { return false; }",
                          "frame->tick != i + 1 || frame->epoch != sample->epoch || frame->alpha != (i ? 0.5 : 1.0)",
                          "present ? trace.draws == std::vector<std::uint64_t>{ 1, 1, 3 } : trace.draws.empty()")

        self.check(verify,
                   ("i ? &previous : nullptr", "nullptr"),
                   ("if (!frame) { return false; }", ""),
                   ("i == 0 ? 2 : (i == 1 ? 0 : 1)", "1"),
                   ("trace.draws.push_back(frame->tick);", ""),
                   ("trace.draws.push_back(frame->tick);", "pump.pump(id, 0); trace.draws.push_back(frame->tick);"),
                   ("bool(frame) != present", "false"),
                   ("{ 1, 1, 3 } : trace.draws.empty()", "{ 1, 2, 3 } : trace.draws.empty()"))

    def test_matrix_compares_all_ordered_samples_in_distinct_epochs(self):
        def verify(source):
            self.assertEqual(body(source, "bool run_session_pump_cases()"), compact("""
                namespace cases = egp::native_world_test::session_pump_cases;
                cases::Trace one, one_present, two, two_present;
                return cases::exercise(1, false, one) && cases::exercise(1, true, one_present) &&
                       cases::exercise(2, false, two) && cases::exercise(2, true, two_present) &&
                       cases::equivalent(one, one_present) && cases::equivalent(two, two_present) &&
                       cases::equivalent(one, two);
            """))
            require_order(body(source, "bool equivalent("),
                          "a.initial_hash != b.initial_hash || a.samples[0]->epoch == b.samples[0]->epoch",
                          "for (std::size_t i = 0; i < 3; ++i)",
                          "const auto &left = *a.samples[i]; const auto &right = *b.samples[i];",
                          "if (" + COMPARE + ") { return false; }")
            self.assertEqual(body(source, "bool equal("), compact("""
                return a.scheduled == b.scheduled && a.completed == b.completed && a.outstanding == b.outstanding &&
                       a.remainder == b.remainder && a.state_hash == b.state_hash;
            """))

        self.check(verify,
                   ("cases::exercise(1, true, one_present)", "cases::exercise(1, false, one_present)"),
                   ("cases::exercise(2, true, two_present)", "true"),
                   ("cases::equivalent(two, two_present)", "cases::equivalent(one, one_present)"),
                   (COMPARE, "left.outcome.state_hash != right.outcome.state_hash"),
                   ("a.samples[0]->epoch == b.samples[0]->epoch", "false"),
                   ("a.remainder == b.remainder && a.state_hash == b.state_hash", "a.state_hash == b.state_hash"))


if __name__ == "__main__":
    unittest.main()
