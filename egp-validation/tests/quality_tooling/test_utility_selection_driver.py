"""Portable source checks for the fifth Extended driver result."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
SUITES = ("registry", "query", "lifecycle", "oracle", "utility_selection")
UTILITY_INCLUDE = '#include "utility_selection_cases.h"'
UTILITY_CALL = 'const bool utility_selection_passed = run_suite("utility_selection", ::run_utility_selection_cases);'
ORACLE_CALL = 'const bool oracle_passed = run_suite("oracle", ::run_oracle_cases);'


class UtilitySelectionDriverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.driver = (NATIVE / "extended.cpp").read_text(encoding="utf-8")

    def assert_driver(self, source):
        code = compact(source)
        self.assertNotRegex(code, r"#(?:if|elif|else)")
        self.assertEqual(re.findall(r'#include"([^"]+)"', code),
                         [f"{suite}_cases.h" for suite in SUITES])
        calls = " ".join(
            f'const bool {suite}_passed = run_suite("{suite}", ::run_{suite}_cases);'
            for suite in SUITES
        )
        outcome = " && ".join(f"{suite}_passed" for suite in SUITES)
        self.assertEqual(body(code, "int main()"), compact(f"{calls} return {outcome} ? 0 : 1;"))
        self.assertEqual(body(code, "bool run_suite("), compact(r"""
            try {
                const bool passed = run_cases();
                std::cout << "native_world_extended: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
                return passed;
            } catch (...) {
                std::cout << "native_world_extended: " << name << ": FAIL (unexpected exception)\n";
                return false;
            }
        """))

    def assert_mutations_rejected(self, *mutations):
        self.assert_driver(self.driver)
        for before, after in mutations:
            with self.subTest(before=before, after=after):
                self.assertEqual(self.driver.count(before), 1)
                self.assertNotEqual(before, after)
                with self.assertRaises(AssertionError):
                    self.assert_driver(self.driver.replace(before, after, 1))

    def test_extended_requires_the_real_fifth_wrapper(self):
        self.assert_driver(self.driver)
        fixture = compact((NATIVE / "utility_selection_cases.h").read_text(encoding="utf-8"))
        signature = compact("inline bool run_utility_selection_cases() {")
        self.assertEqual(fixture.count(signature), 1)

    def test_rejects_missing_duplicate_or_misbound_fifth_registration(self):
        self.assert_mutations_rejected(
            (UTILITY_INCLUDE, ""),
            (UTILITY_INCLUDE, f"{UTILITY_INCLUDE}\n{UTILITY_INCLUDE}"),
            (UTILITY_CALL, ""),
            (UTILITY_CALL, f"{UTILITY_CALL}\n\t{UTILITY_CALL}"),
            (UTILITY_CALL, UTILITY_CALL.replace("::run_utility_selection_cases", "::run_oracle_cases")),
            (UTILITY_CALL, UTILITY_CALL.replace('"utility_selection"', '"utility"')),
        )

    def test_rejects_reordering_or_skipping_the_fifth_dispatch(self):
        ordered = f"{ORACLE_CALL}\n\t{UTILITY_CALL}"
        self.assert_mutations_rejected(
            (ordered, f"{UTILITY_CALL}\n\t{ORACLE_CALL}"),
            (UTILITY_CALL, UTILITY_CALL.replace("= run_suite", "= oracle_passed && run_suite")),
            (UTILITY_CALL, f"#if 0\n\t{UTILITY_CALL}\n#endif"),
            (ORACLE_CALL, ""),
        )

    def test_rejects_false_or_exception_returning_success(self):
        self.assert_mutations_rejected(
            (" && utility_selection_passed", ""),
            (" && utility_selection_passed", " && true"),
            ("? 0 : 1;", "? 0 : 0;"),
            ("return passed;", "return true;"),
            ("return false;", "return true;"),
            ('"FAIL"', '"PASS"'),
            (r'": FAIL (unexpected exception)\n"', r'": PASS\n"'),
        )


if __name__ == "__main__":
    unittest.main()
