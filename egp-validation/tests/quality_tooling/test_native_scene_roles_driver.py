"""Check the standalone scene-role driver without compiling or running C++."""

from pathlib import Path
import re
import unittest


FIXTURES = Path(__file__).resolve().parents[1] / "native_world"
SUITES = ("scene_role", "scene_role_membership")
INCLUDES = tuple(f'#include "{suite}_cases.h"' for suite in SUITES)
CALLS = tuple(
    f'const bool {suite}_passed = run_suite("{suite}", ::run_{suite}_cases);'
    for suite in SUITES
)
RESULT = "return scene_role_passed && scene_role_membership_passed ? EXIT_SUCCESS : EXIT_FAILURE;"
OUTCOME = r"""(passed ? std::cout : std::cerr) << "native_world_scene_roles: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';"""
EXCEPTION = r'std::cerr << "native_world_scene_roles: " << name << ": FAIL (unexpected exception)\n";'
DRIVER = f"""
    {INCLUDES[0]}
    {INCLUDES[1]}
    #include <cstdlib>
    #include <iostream>

    namespace {{
    bool run_suite(const char *name, bool (*run_cases)()) {{
        try {{
            const bool passed = run_cases();
            {OUTCOME}
            return passed;
        }} catch (...) {{
            {EXCEPTION}
            return false;
        }}
    }}
    }}

    int main() {{
        {CALLS[0]}
        {CALLS[1]}
        {RESULT}
    }}
"""
LEXEME = re.compile(r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\w+|[^\s]""")


def tokens(source):
    return [token for token in LEXEME.findall(source) if not token.startswith(("//", "/*"))]


class NativeSceneRolesDriverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.driver = (FIXTURES / "scene_roles.cpp").read_text(encoding="utf-8")
        cls.fixtures = {
            suite: (FIXTURES / f"{suite}_cases.h").read_text(encoding="utf-8")
            for suite in SUITES
        }

    def assert_driver(self, source):
        self.assertEqual(tokens(source), tokens(DRIVER))

    def assert_wrapper(self, source, suite):
        actual = tokens(source)
        name = f"run_{suite}_cases"
        wrapper = tokens(f"""
            inline bool {name}() {{
                return egp::native_world_test::{suite}_cases::run();
            }}
        """)
        self.assertEqual(actual.count(name), 1)
        start = actual.index(name) - 2
        self.assertGreaterEqual(start, 0)
        self.assertEqual(actual[start:start + len(wrapper)], wrapper)

    def assert_rejects(self, check, source, original, replacement):
        self.assertEqual(source.count(original), 1, f"expected one mutation anchor: {original}")
        self.assertNotEqual(original, replacement)
        with self.assertRaises(AssertionError):
            check(source.replace(original, replacement, 1))

    def test_live_driver_and_fixtures_delegate_once_in_order(self):
        self.assert_driver(self.driver)
        for suite, fixture in self.fixtures.items():
            with self.subTest(suite=suite):
                self.assert_wrapper(fixture, suite)

    def test_omitted_duplicate_skipped_or_reordered_suite_is_rejected(self):
        for suite, include, call in zip(SUITES, INCLUDES, CALLS, strict=True):
            for original, replacement in (
                (include, ""),
                (include, f"{include}\n{include}"),
                (call, ""),
                (call, f"{call}\n{call}"),
                (call, call.replace(f'run_suite("{suite}"', f'false && run_suite("{suite}"')),
                (call, call.replace(f'"{suite}"', '"wrong_case"')),
            ):
                with self.subTest(suite=suite, replacement=replacement):
                    self.assert_rejects(self.assert_driver, self.driver, original, replacement)

        for statements in (INCLUDES, CALLS):
            with self.subTest(statements=statements):
                original = re.search(rf"{re.escape(statements[0])}\n[ \t]*{re.escape(statements[1])}", self.driver)
                self.assertIsNotNone(original)
                self.assert_rejects(self.assert_driver, self.driver, original[0], "\n".join(reversed(statements)))

    def test_wrapper_cannot_skip_duplicate_or_ignore_fixture_result(self):
        for suite, fixture in self.fixtures.items():
            run = f"egp::native_world_test::{suite}_cases::run();"
            for replacement in ("return true;", f"{run}\nreturn true;", f"{run}\nreturn {run}"):
                with self.subTest(suite=suite, replacement=replacement):
                    self.assert_rejects(
                        lambda source: self.assert_wrapper(source, suite), fixture, f"return {run}", replacement,
                    )

    def test_failed_or_ignored_result_cannot_succeed(self):
        for original, replacement in (
            ("return passed;", "return true;"),
            ("return false;", "return true;"),
            (RESULT, RESULT.replace(" && ", " || ")),
            (RESULT, RESULT.replace("scene_role_passed && ", "")),
            (RESULT, RESULT.replace(" && scene_role_membership_passed", "")),
            (CALLS[1], CALLS[1].replace("= run_suite(", "= scene_role_passed && run_suite(")),
        ):
            with self.subTest(replacement=replacement):
                self.assert_rejects(self.assert_driver, self.driver, original, replacement)

    def test_exact_outcome_and_exception_marker_is_emitted_once(self):
        for marker in (OUTCOME, EXCEPTION):
            for replacement in ("", f"{marker}\n{marker}", marker.replace("native_world_scene_roles", "wrong_target")):
                with self.subTest(marker=marker, replacement=replacement):
                    self.assert_rejects(self.assert_driver, self.driver, marker, replacement)

        self.assert_rejects(self.assert_driver, self.driver, OUTCOME, OUTCOME.replace("std::cerr", "std::cout"))
        self.assert_rejects(self.assert_driver, self.driver, EXCEPTION, EXCEPTION.replace("std::cerr", "std::cout"))


if __name__ == "__main__":
    unittest.main()
