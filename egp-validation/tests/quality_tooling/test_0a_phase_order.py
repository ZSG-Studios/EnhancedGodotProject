"""Source controls for phase ordering in the native Systems suite."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


CASES = Path(__file__).resolve().parents[1] / "native_world" / "system_cases.h"


class PhaseOrderTests(unittest.TestCase):
    def setUp(self):
        self.source = compact(CASES.read_text(encoding="utf-8"))
        self.trial = body(self.source, "inline bool check_rejections(")

    def mutations(self, verify, *changes):
        verify(self.trial)
        for old, new in changes:
            with self.subTest(old=old, new=new):
                needle = compact(old)
                self.assertEqual(self.trial.count(needle), 1)
                with self.assertRaises(AssertionError):
                    verify(self.trial.replace(needle, compact(new), 1))

    def test_distinct_cycles_and_backward_edge(self):
        def verify(trial):
            require_order(trial, """
                const SystemDeclaration prefix{ { Phase::Collect, 90, probe }, {}, {}, {} };
            """, """
                const SystemGraph cycle(registry, {
                    prefix,
                    { { Phase::Prepare, 1, probe }, {}, {}, { 2 } },
                    { { Phase::Prepare, 2, probe }, {}, {}, { 1 } },
                });
                const SystemGraph backward(registry, {
                    { { Phase::Publish, 2, probe }, {}, {}, {} },
                    { { Phase::Prepare, 1, probe }, {}, {}, { 2 } },
                    prefix,
                });
            """, "return rejects(cycle, GraphStatus::Cycle,",
                          "&& rejects(backward, GraphStatus::InvalidDependency,",
                          "&& rejects(same_stage_conflict,", "&& rejects(later_stage_conflict,",
                          "&& rejects(write_conflict,", "&& check(")

        self.mutations(verify,
                       ("Phase::Publish, 2, probe }, {}, {}, {}",
                        "Phase::Publish, 2, probe }, {}, {}, { 1 }"),
                       ("Phase::Prepare, 2, probe", "Phase::Publish, 2, probe"),
                       ("{ 2 } }, prefix,", "{ 99 } }, prefix,"),
                       ("{ 2 } }, prefix,", "{} }, prefix,"),
                       ("GraphStatus::Cycle", "GraphStatus::InvalidDependency"),
                       ("GraphStatus::InvalidDependency", "GraphStatus::Cycle"),
                       ("&& rejects(backward,", "|| rejects(backward,"))

    def test_no_partial_dispatch(self):
        def verify(trial):
            require_order(trial, "std::atomic<unsigned> calls{ 0 };",
                          "const auto probe = [&calls](const Snapshot &) { ++calls; return Commands{}; };",
                          """return check(graph.status() == status && graph.stages().empty() &&
                              !graph.run(world, scheduler) && calls.load() == 0 && world.alive(seed) &&
                              world.snapshot() == before && world.state_hash() == hash &&
                              world.events() == events, description);""")

        self.mutations(verify, ("++calls;", ""), ("!graph.run(world, scheduler) &&", ""),
                       ("calls.load() == 0 &&", ""), ("world.events() == events", "true"))

    def test_reversed_registration_runs_in_phase_order(self):
        def verify(trial):
            require_order(trial, """
                const SystemGraph forward(registry, {
                    { { Phase::Publish, 2, probe }, {}, {}, { 1 } },
                    { { Phase::Prepare, 1, probe }, {}, {}, {} },
                    prefix,
                });
                const auto &stages = forward.stages();
            """, """&& check(forward.status() == GraphStatus::Ready && stages.size() == 3 &&
                    stages[0].size() == 1 && stages[0][0].producer == 90 &&
                    stages[1].size() == 1 && stages[1][0].producer == 1 &&
                    stages[2].size() == 1 && stages[2][0].producer == 2 &&
                    forward.run(world, scheduler) && calls.load() == 3,""")

        self.mutations(verify,
                       ("Phase::Publish, 2, probe }, {}, {}, { 1 }", "Phase::Publish, 2, probe }, {}, {}, {}"),
                       ("stages[0][0].producer == 90", "true"),
                       ("stages[1][0].producer == 1", "stages[1][0].producer == 2"),
                       ("forward.run(world, scheduler) &&", ""), ("calls.load() == 3", "true"))

    def test_existing_suite_requires_trial_and_parity(self):
        wrapper = body(self.source, "inline bool run_system_cases()")
        require_order(wrapper, """return cases::check_rejections(registry) &&
            cases::check_ordered(registry, serial, 1, false) &&
            cases::check_ordered(registry, parallel, 2, true) &&
            cases::check(serial.snapshot() == parallel.snapshot()""")


if __name__ == "__main__":
    unittest.main()
