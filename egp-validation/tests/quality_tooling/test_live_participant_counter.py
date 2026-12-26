"""Source controls for the rejected by-value physics participant's lifetime."""

import unittest

import test_native_world_graph as graph
from test_world_driver_contracts import tokens, without_comments


CALL = "runtime.attach_physics(std::make_unique<Probe>(refused, runtime, mode))"
OBSERVE = "!refused.binds && !refused.commits && refused.destroyed == 1 && !trace.destroyed"
SEPARATE = f"const bool accepted = {CALL}; return !accepted && {OBSERVE};"
ABSENT = "!trace.binds && !trace.commits && !trace.destroyed"
MODES = ("absent", "attached", "reject_bind", "reject_commit", "stop_commit",
         "failed_graph", "retirement", "throw_bind", "throw_commit")


def compact(source):
    return " ".join(tokens(without_comments(source)))


class LiveParticipantCounterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (graph.FIXTURES / "live_participant_cases.h").read_text(encoding="utf-8")

    def check_probe(self, source):
        code = compact(source)
        start = compact("const auto refuse = [&] {")
        self.assertEqual(code.count(start), 1)
        body = code.split(start)[1].lstrip()
        # A by-value parameter can live until the end of the full-expression.
        self.assertTrue(body.startswith(compact(f"const bool accepted = {CALL};")), "statement boundary")
        self.assertTrue(body.startswith(compact(SEPARATE + " };")), "rejection counters")
        for part in (
            "Trace trace, refused;",
            "trace(state), runtime(owner), mode(scenario)",
            "bool bind(const World &world, const FixedStep &clock) override { ++trace.binds;",
            "bool commit(World &world, Count tick) override { ++trace.commits;",
            "~Probe() override { ++trace.destroyed;",
        ):
            self.assertIn(compact(part), code, "counter wiring")
        self.assertIn(compact("""
            if (mode != Mode::absent && !refuse()) { return false; }
            if (!runtime.advance(0) || trace.produced || trace.commits ||
                capture_runtime_checkpoint(runtime) != WorldCheckpoint{ 0, { { 1, 0, {} } }, {} }) {
                return false;
            }
            if (mode == Mode::absent && !refuse()) { return false; }
            const bool advanced = runtime.advance(35);
        """), body, "admission order")
        self.assertIn(compact("""
            runtime.stop();
            return mode == Mode::attached ? closed(3, 3) :
                !runtime.running() && !capture_runtime_checkpoint(runtime) && trace.worker.expired() &&
        """ + ABSENT + "; }"), body, "absent cleanup")

    def test_current_probe(self):
        self.check_probe(self.source)

    def replace_once(self, source, before, after):
        self.assertEqual(source.count(before), 1, before)
        return source.replace(before, after)

    def test_original_and_premature_observations(self):
        # Reverse both changed hunks in memory without requiring a Git checkout.
        old = self.replace_once(self.source, "trace.worker.expired() &&\n\t\t\t\t\t" + ABSENT,
                                "trace.worker.expired() && !trace.destroyed")
        old = self.replace_once(old, "\t\t// The by-value candidate may be destroyed at the end "
                                "of the call's full-expression.\n", "")
        old = self.replace_once(old, f"const bool accepted = {CALL};", f"return !{CALL} &&")
        old = self.replace_once(old, f"return !accepted && {OBSERVE};",
                                "\t\t!refused.binds && refused.destroyed == 1 && !trace.destroyed;")
        with self.assertRaisesRegex(AssertionError, "statement boundary"):
            self.check_probe(old)
        for premature in (
            f"return !{CALL} && {OBSERVE};",
            f"const bool accepted = ({CALL}, refused.destroyed != 1); return !accepted && {OBSERVE};",
            f"const bool accepted = {CALL} || refused.destroyed != 1; return !accepted && {OBSERVE};",
        ):
            with self.subTest(expression=premature):
                mutant = self.replace_once(compact(self.source), compact(SEPARATE), compact(premature))
                with self.assertRaisesRegex(AssertionError, "statement boundary"):
                    self.check_probe(mutant)

    def test_weakened_checks(self):
        for before, after, reason in (
            ("!refused.binds &&", "", "rejection counters"),
            ("!refused.commits &&", "", "rejection counters"),
            ("refused.destroyed == 1", "refused.destroyed", "rejection counters"),
            ("refused.destroyed == 1 && !trace.destroyed;", "refused.destroyed == 1;", "rejection counters"),
            (ABSENT, "!trace.destroyed", "absent cleanup"),
            ("++trace.destroyed;", "", "counter wiring"),
            ("++trace.binds;", "", "counter wiring"),
            ("++trace.commits;", "", "counter wiring"),
            ("mode == Mode::absent && !refuse()", "false", "admission order"),
            ("mode != Mode::absent && !refuse()", "false", "admission order"),
        ):
            with self.subTest(removed=before):
                mutant = self.replace_once(self.source, before, after)
                with self.assertRaisesRegex(AssertionError, reason):
                    self.check_probe(mutant)

    def test_case_dispatch(self):
        code = compact(self.source)
        table = code.split(compact("constexpr std::pair<Mode, const char *> cases[] = {"))[1]
        rows, dispatch = table.split("} ;", 1)
        expected = []
        for mode in MODES:
            if mode == "throw_bind":
                expected.extend(tokens("#if defined(__cpp_exceptions) || defined(_CPPUNWIND)"))
            expected.extend(tokens("{ Mode::" + mode + ", LABEL },"))
        expected.extend(tokens("#endif"))
        actual = ["LABEL" if token.startswith('"') else token for token in tokens(rows)]
        self.assertEqual(actual, expected)
        self.assertEqual(dispatch.strip(), compact(r"""
            for (const auto &[mode, name] : cases) {
                if (!exercise(mode)) {
                    std::cerr << "native_world live_participant failed: " << name << '\n';
                    return false;
                }
            }
            return true;
        }
        """))
