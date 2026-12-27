"""Source controls for Extended's Running-to-destruction lifecycle trial."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


CASES = Path(__file__).resolve().parents[1] / "native_world" / "lifecycle_cases.h"
TRIAL = "inline bool check_running_destruction()"


class LifecycleDestructionTests(unittest.TestCase):
    def setUp(self):
        self.source = compact(CASES.read_text(encoding="utf-8"))

    def check_mutations(self, source, verify, *changes):
        verify(source)
        for before, after in changes:
            with self.subTest(before=before, after=after):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                with self.assertRaises(AssertionError):
                    verify(source.replace(needle, compact(after), 1))

    def test_running_owner_leaves_scope_without_stop(self):
        def verify(trial):
            self.assertTrue(trial.startswith("Servicesservices;"))
            self.assertNotIn(".stop(", trial)
            self.assertEqual(trial.count("return"), 2)
            require_order(trial, """
                const Trace startup{ "+world", "+baseline", "+scheduler" };
                const Trace shutdown{ "+world", "+baseline", "+scheduler", "-scheduler", "-baseline", "-world" };
            """, """
                {
                    auto registrations = services.registrations();
                    Lifecycle lifecycle({ std::move(registrations[0]), std::move(registrations[1]),
                                          std::move(registrations[2]) });
                    if (!check(lifecycle.start() && lifecycle.state() == State::Running && services.trace == startup &&
                               services.world && services.snapshot && services.scheduler &&
                               services.scheduler->started() == 1 && services.scheduler->joined() == 0,
            """, """
                    )) { return false; }
                }
                return check(services.trace == shutdown && services.released(),
            """)

        self.check_mutations(body(self.source, TRIAL), verify,
                             ("Services services;", "{ Services services;"),
                             ("State::Running", "State::Stopped"),
                             ("services.scheduler->joined() == 0", "true"),
                             ("return false; } }", "return false; } lifecycle.stop(); }"),
                             ("return false; } }", "return true; } }"),
                             ('"-scheduler", "-baseline"', '"-baseline", "-scheduler"'),
                             ('"-world"', '"-world", "-world"'),
                             ("services.trace == shutdown &&", ""),
                             ("services.released()", "true"))

    def test_external_witness_requires_join_before_world_release(self):
        def verify(source):
            require_order(body(source, "struct Services"), """
                trace.push_back("-scheduler");
                scheduler->stop();
                joined_before_world_shutdown = world.has_value() && scheduler->joined() == 1;
                scheduler.reset();
            """)
            self.assertEqual(body(source, "bool released() const"), compact(
                "return !world && !scheduler && !snapshot && joined_before_world_shutdown;"))

        self.check_mutations(self.source, verify,
                             ("scheduler->stop();", ""),
                             ("world.has_value() &&", ""),
                             ("scheduler->joined() == 1", "true"),
                             ("!snapshot && joined_before_world_shutdown;", "true;"))

    def test_same_result_requires_prior_cases_and_destruction(self):
        def verify(wrapper):
            self.assertEqual(wrapper, compact("""
                namespace cases = egp::native_world_test::lifecycle_cases;
                return cases::check_success_order() && cases::check_rollback() && cases::check_invalid_graph() &&
                       cases::check_running_destruction();
            """))

        self.check_mutations(body(self.source, "inline bool run_lifecycle_cases()"), verify,
                             ("cases::check_success_order() &&", ""),
                             ("cases::check_rollback() &&", ""),
                             ("cases::check_invalid_graph() &&", ""),
                             ("&& cases::check_running_destruction()", ""),
                             ("&& cases::check_running_destruction()", "|| cases::check_running_destruction()"))


if __name__ == "__main__":
    unittest.main()
