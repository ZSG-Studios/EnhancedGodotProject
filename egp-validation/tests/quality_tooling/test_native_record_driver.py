"""Verify the trusted record driver contract from source without running C++."""

from pathlib import Path
import re
import unittest


FIXTURES = Path(__file__).resolve().parents[1] / "native_world"
SUITES = (
    "authoring_record",
    "authoring_json_writer",
    "scene_export",
    "scene_role_record",
    "scene_role_versions",
    "scene_role_writer",
)
HEADERS = tuple(f"{suite}_cases.h" for suite in SUITES)
CALLS = tuple(
    f'const bool {suite}_passed = run_suite("{suite}", ::run_{suite}_cases);'
    for suite in SUITES
)
OUTCOMES = tuple(f"{suite}_passed" for suite in SUITES)
RESULT = "return " + " && ".join(OUTCOMES) + " ? EXIT_SUCCESS : EXIT_FAILURE;"
RESULT_PATTERN = r"return\s+" + r"\s*&&\s*".join(OUTCOMES) + r"\s*\?\s*EXIT_SUCCESS\s*:\s*EXIT_FAILURE;"
WRAPPER = r"""
    try {
        const bool passed = run_cases();
        std::cout << "native_world_record: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
        return passed;
    } catch (...) {
        std::cout << "native_world_record: " << name << ": FAIL (unexpected exception)\n";
        return false;
    }
"""
LEXEME = re.compile(r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\w+|[^\s]""")


def tokens(source):
    return [token for token in LEXEME.findall(source) if not token.startswith(("//", "/*"))]


class NativeRecordDriverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.driver = (FIXTURES / "authoring_record.cpp").read_text(encoding="utf-8")

    def assert_driver(self, source):
        expected = "\n".join((
            *(f'#include "{header}"' for header in HEADERS),
            "#include <cstdlib>",
            "#include <iostream>",
            "namespace {",
            "bool run_suite(const char *name, bool (*run_cases)()) {",
            WRAPPER,
            "}",
            "}",
            "int main() {",
            *CALLS,
            RESULT,
            "}",
        ))
        self.assertEqual(tokens(source), tokens(expected))

    def mutation(self, old, replacement):
        self.assertEqual(self.driver.count(old), 1, f"source must have one mutation anchor: {old}")
        return self.driver.replace(old, replacement, 1)

    def test_live_driver_and_all_fixture_definitions(self):
        self.assert_driver(self.driver)
        for header, suite in zip(HEADERS, SUITES, strict=True):
            with self.subTest(header=header):
                source = (FIXTURES / header).read_text(encoding="utf-8")
                definitions = re.findall(rf"(?m)^inline bool run_{suite}_cases\(\)\s*\{{", source)
                self.assertEqual(len(definitions), 1, "expected one global bool fixture definition")

    def test_missing_or_duplicate_fixture_include_is_rejected(self):
        for header in HEADERS:
            include = f'#include "{header}"'
            for replacement in ("", f"{include}\n{include}"):
                with self.subTest(header=header, replacement=replacement):
                    changed = self.mutation(include, replacement)
                    with self.assertRaises(AssertionError):
                        self.assert_driver(changed)

    def test_wrong_duplicate_skipped_or_reordered_calls_are_rejected(self):
        for suite, call in zip(SUITES, CALLS, strict=True):
            wrong_wrappers = (call.replace(f"::run_{suite}_cases", f"::run_{other}_cases")
                              for other in SUITES if other != suite)
            skipped = call.replace("= run_suite(", "= false && run_suite(")
            for replacement in ("", *wrong_wrappers, f"{call}\n{call}", skipped):
                with self.subTest(call=call, replacement=replacement):
                    with self.assertRaises(AssertionError):
                        self.assert_driver(self.mutation(call, replacement))
        for first, second in zip(CALLS, CALLS[1:]):
            with self.subTest(first=first, second=second):
                swapped = self.mutation(first, "RECORD_CALL").replace(second, first, 1)
                with self.assertRaises(AssertionError):
                    self.assert_driver(swapped.replace("RECORD_CALL", second, 1))

    def test_success_requires_every_suite_result(self):
        result_matches = re.findall(RESULT_PATTERN, self.driver)
        self.assertEqual(len(result_matches), 1)
        for result in (
            *(RESULT.replace(outcome, "true") for outcome in OUTCOMES),
            RESULT.replace("&&", "||"),
            "return EXIT_SUCCESS;",
        ):
            with self.subTest(result=result):
                changed = self.mutation(result_matches[0], result)
                with self.assertRaises(AssertionError):
                    self.assert_driver(changed)


    def test_wrapper_cannot_hide_false_result_or_exception(self):
        for original, replacement in (
            ("const bool passed = run_cases();", "const bool passed = true;"),
            ('passed ? "PASS" : "FAIL"', 'passed ? "PASS" : "PASS"'),
            ("return passed;", "return true;"),
            ("return false;", "return true;"),
            (": FAIL (unexpected exception)", ": PASS (unexpected exception)"),
        ):
            with self.subTest(original=original):
                changed = self.mutation(original, replacement)
                with self.assertRaises(AssertionError):
                    self.assert_driver(changed)


if __name__ == "__main__":
    unittest.main()
