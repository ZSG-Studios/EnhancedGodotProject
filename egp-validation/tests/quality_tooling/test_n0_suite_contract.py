"""Independent contract checks for the offline N0 source regression entry point."""

from contextlib import redirect_stderr, redirect_stdout
import importlib
import io
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import test_n0_suite as aggregate


HERE = Path(__file__).resolve().parent
EXPECTED_MODULE_COUNTS = {
    "test_n0_runner": 5,
    "test_n0_manifest": 5,
    "test_n0_comparison": 14,
    "test_continuity": 2,
    "test_shader_continuity": 5,
    "test_replacements": 3,
}


def case_ids(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from case_ids(item)
        else:
            yield item.id()


class SuiteContractTests(unittest.TestCase):
    def discovered_ids(self):
        loader = unittest.TestLoader()
        for name, count in EXPECTED_MODULE_COUNTS.items():
            module = importlib.import_module(name)
            self.assertEqual(Path(module.__file__).resolve(), HERE / f"{name}.py")
            ids = list(case_ids(loader.loadTestsFromModule(module)))
            self.assertFalse(loader.errors, loader.errors)
            self.assertEqual(len(ids), count, name)
            self.assertEqual(len(set(ids)), count, f"Duplicate discovery in {name}")
            yield from ids

    def run_aggregate(self):
        started = []
        output = io.StringIO()
        runner = unittest.TextTestRunner

        class RecordingResult(unittest.TextTestResult):
            def startTest(self, test):
                started.append(test.id())
                super().startTest(test)

        with (
            patch.object(sys, "path", sys.path.copy()),
            patch.object(sys, "dont_write_bytecode", True),
            patch.dict(os.environ, {"GIT_NO_LAZY_FETCH": "1"}),
            patch.object(aggregate.unittest, "TextTestRunner",
                         side_effect=lambda **kwargs: runner(resultclass=RecordingResult, **kwargs)),
            redirect_stdout(output),
            redirect_stderr(output),
        ):
            code = aggregate.main()
        return code, started, output.getvalue()

    def test_registration_matches_independent_discovery_once(self):
        self.assertCountEqual(aggregate.INTENDED_MODULES, EXPECTED_MODULE_COUNTS.keys())
        self.assertCountEqual([name for name, _, _ in aggregate.REGISTERED],
                              EXPECTED_MODULE_COUNTS.keys())
        registered = [
            f"{module}.{case_class}.{name}"
            for module, case_class, names in aggregate.REGISTERED
            for name in names
        ]
        self.assertCountEqual(registered, list(self.discovered_ids()))

    def test_entrypoint_runs_every_discovered_case_once(self):
        expected = list(self.discovered_ids())
        code, started, output = self.run_aggregate()
        self.assertCountEqual(started, expected, output)
        self.assertEqual(code, 0, output)

    def test_incomplete_or_duplicate_registrations_cannot_pass(self):
        registration = aggregate.REGISTERED
        shader = next(row for row in registration if row[0] == "test_shader_continuity")
        module, case_class, names = shader
        method = "test_generated_shader_routes_and_header_consumers"
        case_id = f"{module}.{case_class}.{method}"
        without_shader = tuple(row for row in registration if row != shader)
        missing_method = (module, case_class, tuple(name for name in names if name != method))
        duplicate_method = (module, case_class, (*names, method))
        controls = (
            (without_shader, f"{module}: missing module registration"),
            ((*registration, shader), f"{module}: duplicate module registration"),
            ((*without_shader, missing_method), f"{case_id}: discovered test is not registered"),
            ((*without_shader, duplicate_method), f"{case_id}: duplicate registered test"),
        )
        for edited, diagnostic in controls:
            with self.subTest(diagnostic=diagnostic):
                with patch.object(aggregate, "REGISTERED", edited):
                    code, started, output = self.run_aggregate()
                self.assertEqual(code, 1, output)
                self.assertIn(diagnostic, output)
                self.assertNotIn(case_id, started)
                self.assertTrue(started, output)

    def test_skips_and_expected_failures_cannot_pass(self):
        runner = importlib.import_module("test_n0_runner")
        name = "test_plan_and_execution_forward_the_same_explicit_selection"

        def fail(case):
            case.fail("synthetic expected failure")

        replacements = (
            unittest.skip("synthetic skip")(lambda case: None),
            unittest.expectedFailure(fail),
        )
        for replacement, diagnostic in zip(replacements, ("synthetic skip", "expected failure")):
            with self.subTest(diagnostic=diagnostic):
                with patch.object(runner.N0RunnerTests, name, replacement):
                    code, _, output = self.run_aggregate()
                self.assertNotEqual(code, 0, output)
                self.assertIn(diagnostic, output)

    def test_missing_registered_module_surfaces_alongside_other_cases(self):
        missing = HERE / "test_n0_runner.py"
        is_file = Path.is_file

        def without_module(path, *args, **kwargs):
            return path != missing and is_file(path, *args, **kwargs)

        with patch.object(Path, "is_file", without_module):
            code, _, output = self.run_aggregate()
        self.assertNotEqual(code, 0, output)
        self.assertIn(missing.name, output)
        self.assertIn("missing", output.lower())

    def test_missing_source_ledger_surfaces_as_case_error(self):
        shader = importlib.import_module("test_shader_continuity")
        open_path = Path.open

        def without_ledger(path, *args, **kwargs):
            if path == shader.TABLES / "shader-producers.tsv":
                raise FileNotFoundError("synthetic missing shader-producers.tsv")
            return open_path(path, *args, **kwargs)

        with patch.object(Path, "open", without_ledger):
            code, _, output = self.run_aggregate()
        self.assertNotEqual(code, 0, output)
        self.assertIn("FileNotFoundError: synthetic missing shader-producers.tsv", output)


if __name__ == "__main__":
    unittest.main()
