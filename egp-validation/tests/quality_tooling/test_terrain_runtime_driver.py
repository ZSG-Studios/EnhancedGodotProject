"""Portable source controls for the eight-suite terrain Runtime driver."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
DRIVER = NATIVE / "runtime.cpp"
SUITES = (
    "runtime", "history", "component_snapshot", "presentation", "live_participant",
    "terrain_identity", "terrain_checkpoint", "terrain_runtime",
)
CALLS = tuple(
    f'const bool {name}_passed = run_suite("{name}", ::run_{name}_cases);'
    for name in SUITES
)
OUTCOME = " && ".join(f"{name}_passed" for name in SUITES)


class TerrainRuntimeDriverTests(unittest.TestCase):
    def setUp(self):
        self.source = compact(DRIVER.read_text(encoding="utf-8"))

    def assert_driver(self, source):
        self.assertEqual(
            re.findall(r'#include"([^"]+)"', source),
            [f"{name}_cases.h" for name in SUITES],
        )
        self.assertEqual(
            body(source, "int main()"),
            compact(" ".join(CALLS) + f" return {OUTCOME} ? EXIT_SUCCESS : EXIT_FAILURE;"),
        )
        self.assertEqual(
            body(source, "bool run_suite("),
            compact(r'''
                try {
                    const bool passed = run_cases();
                    std::cout << "native_world_runtime: " << name << ": "
                              << (passed ? "PASS" : "FAIL") << '\n';
                    return passed;
                } catch (...) {
                    std::cout << "native_world_runtime: " << name << ": FAIL (unexpected exception)\n";
                    return false;
                }
            '''),
        )

    def assert_rejected(self, original, replacement):
        before, after = compact(original), compact(replacement)
        self.assertEqual(self.source.count(before), 1)
        self.assertNotEqual(before, after)
        with self.assertRaises(AssertionError):
            self.assert_driver(self.source.replace(before, after, 1))

    def test_eight_labels_route_to_real_wrappers_in_order(self):
        self.assert_driver(self.source)
        for name in SUITES:
            with self.subTest(suite=name):
                fixture = (NATIVE / f"{name}_cases.h").read_text(encoding="utf-8")
                self.assertTrue(body(compact(fixture), f"bool run_{name}_cases()"))

    def test_each_include_call_label_callback_and_exit_operand_is_required(self):
        self.assert_driver(self.source)
        for index, (name, call) in enumerate(zip(SUITES, CALLS, strict=True)):
            wrong = SUITES[(index + 1) % len(SUITES)]
            include = f'#include "{name}_cases.h"'
            operands = tuple(f"{suite}_passed" for suite in SUITES if suite != name)
            for original, changed in (
                (include, ""),
                (include, include + include),
                (call, ""),
                (call, call + call),
                (call, call.replace(f'"{name}"', f'"{wrong}"')),
                (call, call.replace(f"::run_{name}_cases", f"::run_{wrong}_cases")),
                (OUTCOME, " && ".join(operands)),
            ):
                with self.subTest(suite=name, original=original, changed=changed):
                    self.assert_rejected(original, changed)

    def test_reordered_or_short_circuited_calls_are_rejected(self):
        self.assert_driver(self.source)
        for index, (previous, current) in enumerate(zip(CALLS[:-1], CALLS[1:], strict=True)):
            with self.subTest(suite=SUITES[index + 1]):
                self.assert_rejected(previous + current, current + previous)
                self.assert_rejected(
                    current, current.replace("= run_suite", f"= {SUITES[index]}_passed && run_suite"),
                )

    def test_failed_or_throwing_suite_cannot_report_success(self):
        self.assert_driver(self.source)
        for original, changed in (
            ('passed ? "PASS" : "FAIL"', '"PASS"'),
            ("return passed;", "return true;"),
            ("return false;", "return true;"),
            ("? EXIT_SUCCESS : EXIT_FAILURE;", "? EXIT_SUCCESS : EXIT_SUCCESS;"),
            (OUTCOME, OUTCOME.replace("&& terrain_runtime_passed", "|| terrain_runtime_passed")),
        ):
            with self.subTest(original=original, changed=changed):
                self.assert_rejected(original, changed)


if __name__ == "__main__":
    unittest.main()
