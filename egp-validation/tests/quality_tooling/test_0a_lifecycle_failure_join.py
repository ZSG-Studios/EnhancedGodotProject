"""Extended must join the worker even if its dependent fails during shutdown."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


HEADER = Path(__file__).resolve().parents[1] / "native_world" / "lifecycle_cases.h"


class FailureJoinTests(unittest.TestCase):
    def setUp(self):
        self.source = compact(HEADER.read_text(encoding="utf-8"))
        self.trial = body(self.source, "inline bool check_dependent_shutdown(bool fail)")

    def mutations(self, source, verify, changes):
        verify(source)
        for old, new in changes:
            with self.subTest(old=old, new=new):
                self.assertEqual(source.count(compact(old)), 1)
                with self.assertRaises(AssertionError):
                    verify(source.replace(compact(old), compact(new)))

    def test_pair_after_original_rollback(self):
        def verify(rollback):
            self.assertEqual(rollback.count("return"), 3)
            self.assertTrue(rollback.endswith(compact("""
                return check(services.trace == expected && services.released(),
                             "destruction after rollback invokes no callbacks") &&
                       check_dependent_shutdown(false) && check_dependent_shutdown(true);
            """)))

        self.mutations(body(self.source, "inline bool check_rollback()"), verify, [
            ("check_dependent_shutdown(false) &&", ""),
            ("check_dependent_shutdown(true)", "true"),
            ("&& check_dependent_shutdown(true)", "|| check_dependent_shutdown(true)"),
            ("services.released(), \"destruction", "true, \"destruction"),
        ])

    def test_failure_after_child_commit_before_join(self):
        def verify(trial):
            require_order(trial, """
                Services services;
                const Snapshot rows{ { 1, 0, {} }, { 2, 1, {} } };
                const Trace startup{ "+world", "+scheduler", "+baseline" };
                const Trace shutdown{ "+world", "+scheduler", "+baseline", "-baseline", "-scheduler", "-world" };
            """, """
                const auto live = [&] {
                    return services.world && services.snapshot == rows && services.world->snapshot() == rows &&
                           services.scheduler && services.scheduler->started() == 1 && services.scheduler->joined() == 0;
                };
            """, """
                auto registrations = services.registrations();
                registrations[2].dependencies.push_back("scheduler");
                auto &baseline = registrations[2].shutdown;
                baseline = [&, cleanup = std::move(baseline)] {
                    ++calls;
                    before_join = live();
                    cleanup();
                    if (fail) {
                        threw = true;
                        throw ShutdownFailure{};
                    }
                };
            """)
            self.assertNotIn("scheduler->stop(", trial)

        self.mutations(self.trial, verify, [
            ("{ 2, 1, {} }", "{ 2, 0, {} }"),
            ("services.snapshot == rows &&", ""),
            ("services.world->snapshot() == rows &&", ""),
            ("services.scheduler->joined() == 0", "true"),
            ('dependencies.push_back("scheduler")', "dependencies.clear()"),
            ("before_join = live()", "before_join = true"),
            ("cleanup();", ""),
            ("if (fail)", "if (!fail)"),
            ("throw ShutdownFailure{};", ""),
            ('"-baseline", "-scheduler"', '"-scheduler", "-baseline"'),
        ])

    def test_terminal_outcome_survives_owner(self):
        def verify(trial):
            self.assertEqual(trial.count("return"), 6)
            self.assertEqual(trial.count("lifecycle.stop();"), 2)
            require_order(trial, """
                const State terminal = fail ? State::Failed : State::Stopped;
                unsigned calls = 0;
                bool before_join = false;
                bool threw = false;
            """, """
                const auto released = [&] {
                    return calls == 1 && before_join && threw == fail && services.trace == shutdown && services.released();
                };
                {
            """, """
                if (!check(lifecycle.start() && lifecycle.state() == State::Running && services.trace == startup && live(),
            """, """
                return false; } lifecycle.stop();
                if (!check(lifecycle.state() == terminal && released(),
            """, """
                return false; } lifecycle.stop();
                if (!check(!lifecycle.start() && lifecycle.state() == terminal && released(),
            """, """
                return false; } } return check(released(),
            """)

        self.mutations(self.trial, verify, [
            ("fail ? State::Failed : State::Stopped", "State::Stopped"),
            ("calls == 1 &&", ""),
            ("before_join &&", ""),
            ("threw == fail &&", ""),
            ("services.trace == shutdown &&", ""),
            ("services.released()", "true"),
            ("!lifecycle.start() &&", ""),
            ("return check(released(),", "return check(true,"),
            ("Services services;", "return true; Services services;"),
        ])


if __name__ == "__main__":
    unittest.main()
