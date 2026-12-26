"""Offline source-level contract tests for the N0 quality runner entry point."""

from contextlib import redirect_stderr
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS))
import run_quality_registry as runner


N0_IDS = (
    "libraries-inventory",
    "build-adapter-flag-argv",
    "build-vendor-patches",
    "n0-registry-inputs",
)
SELECTION = ",".join(N0_IDS)
# Parsing uses these values as paths. The tests replace the execution call
# before the runner can read any host information or use a filesystem fixture.
REQUIRED = [
    "--source-root", str(TESTS.parents[1]),
    "--host", "unused-host.json",
    "--output", "unused-output",
]


class N0RunnerTests(unittest.TestCase):
    def setUp(self):
        self.stderr = io.StringIO()
        self.enterContext(redirect_stderr(self.stderr))
        self.execute = self.enterContext(patch.object(runner, "execute", autospec=True))
        self.execute.return_value = 0
        self.enterContext(patch.object(runner.signal, "signal"))

    def invoke(self, *extra):
        with patch.object(sys, "argv", ["run_quality_registry.py", *REQUIRED, *extra]):
            return runner.main()

    def test_plan_and_execution_forward_the_same_explicit_selection(self):
        for plan in (False, True):
            with self.subTest(plan=plan):
                self.execute.reset_mock()
                mode = ["--plan"] if plan else []
                self.assertEqual(self.invoke("--select", SELECTION, *mode), 0)
                self.execute.assert_called_once()
                (args,), kwargs = self.execute.call_args
                self.assertEqual(kwargs, {})
                self.assertEqual(args.select.split(","), list(N0_IDS))
                self.assertIs(args.plan, plan)
                self.assertEqual(args.host, Path("unused-host.json"))

    def test_plan_flag_never_supplies_a_default_selection(self):
        for mode in ([], ["--plan"]):
            with self.subTest(mode=mode), self.assertRaises(SystemExit) as error:
                self.invoke(*mode)
            self.assertEqual(error.exception.code, 2)
        self.execute.assert_not_called()
        self.assertIn("--select", self.stderr.getvalue())

    def test_failed_execution_is_returned_as_nonzero(self):
        self.execute.return_value = 1
        self.assertEqual(self.invoke("--select", SELECTION), 1)
        self.execute.assert_called_once()

    def test_preparation_failure_is_reported_as_exit_two(self):
        self.execute.side_effect = ValueError("synthetic plan preparation failure")
        self.assertEqual(self.invoke("--select", SELECTION, "--plan"), 2)
        self.execute.assert_called_once()
        self.assertIn("Quality registry: synthetic plan preparation failure", self.stderr.getvalue())

    def test_stable_n0_ids_are_source_checks_on_both_native_platforms(self):
        entries = runner.read_registry(TESTS / "quality_registry.json")["entries"]
        for platform in ("linux", "windows"):
            with self.subTest(platform=platform):
                applicable = [
                    entry for entry in entries if entry["id"] in N0_IDS
                    and platform in entry["platforms"]
                ]
                self.assertCountEqual([entry["id"] for entry in applicable], N0_IDS)
                self.assertTrue(all(entry["kind"] == "source-check" for entry in applicable))


if __name__ == "__main__":
    unittest.main()
