"""Check the standalone scene-role driver without compiling or running C++."""

from pathlib import Path
import re
import unittest


FIXTURES = Path(__file__).resolve().parents[1] / "native_world"
INCLUDE = '#include "scene_role_cases.h"'
CALL = "if (!::run_scene_role_cases()) {"
PASS = r'std::cout << "native_world_scene_roles: scene_role: PASS\n";'
FAIL = r'std::cerr << "native_world_scene_roles: scene_role: FAIL\n";'
EXCEPTION = r'std::cerr << "native_world_scene_roles: scene_role: FAIL (unexpected exception)\n";'
DRIVER = f"""
    {INCLUDE}
    #include <cstdlib>
    #include <iostream>
    int main() {{
        try {{
            {CALL}
                {FAIL}
                return EXIT_FAILURE;
            }}
        }} catch (...) {{
            {EXCEPTION}
            return EXIT_FAILURE;
        }}
        {PASS}
        return EXIT_SUCCESS;
    }}
"""
WRAPPER = """
    inline bool run_scene_role_cases() {
        return egp::native_world_test::scene_role_cases::run();
    }
"""
LEXEME = re.compile(r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\w+|[^\s]""")


def tokens(source):
    return [token for token in LEXEME.findall(source) if not token.startswith(("//", "/*"))]


class NativeSceneRolesDriverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.driver = (FIXTURES / "scene_roles.cpp").read_text(encoding="utf-8")
        cls.fixture = (FIXTURES / "scene_role_cases.h").read_text(encoding="utf-8")

    def assert_driver(self, source):
        self.assertEqual(tokens(source), tokens(DRIVER))

    def assert_wrapper(self, source):
        actual = tokens(source)
        wrapper = tokens(WRAPPER)
        self.assertEqual(actual.count("run_scene_role_cases"), 1)
        self.assertEqual(actual[-len(wrapper):], wrapper)

    def assert_rejects(self, check, source, old, replacement):
        self.assertEqual(source.count(old), 1, f"expected one mutation anchor: {old}")
        changed = source.replace(old, replacement, 1)
        self.assertNotEqual(changed, source)
        with self.assertRaises(AssertionError):
            check(changed)

    def test_live_driver_and_fixture_delegate_once(self):
        self.assert_driver(self.driver)
        self.assert_wrapper(self.fixture)

    def test_missing_duplicate_or_skipped_case_is_rejected(self):
        for original, replacement in (
            (INCLUDE, ""),
            (INCLUDE, f"{INCLUDE}\n{INCLUDE}"),
            (CALL, "if (false) {"),
            (CALL, f"::run_scene_role_cases();\n{CALL}"),
            (CALL, "if (false && !::run_scene_role_cases()) {"),
        ):
            with self.subTest(replacement=replacement):
                self.assert_rejects(self.assert_driver, self.driver, original, replacement)

        delegate = "return egp::native_world_test::scene_role_cases::run();"
        for replacement in ("return true;", f"egp::native_world_test::scene_role_cases::run();\n{delegate}"):
            with self.subTest(replacement=replacement):
                self.assert_rejects(self.assert_wrapper, self.fixture, delegate, replacement)

    def test_false_result_and_exception_cannot_succeed(self):
        for diagnostic in (FAIL, EXCEPTION):
            with self.subTest(diagnostic=diagnostic):
                branch = f"{diagnostic}\n"
                outcome = re.search(r"\s*return EXIT_FAILURE;", self.driver.split(branch)[1])
                self.assertIsNotNone(outcome)
                original = branch + outcome.group()
                self.assert_rejects(self.assert_driver, self.driver, original,
                                    original.replace("EXIT_FAILURE", "EXIT_SUCCESS"))

    def test_exact_one_marker_on_each_path(self):
        for marker in (PASS, FAIL, EXCEPTION):
            for replacement in ("", f"{marker}\n{marker}", marker.replace(": scene_role:", ": wrong_case:")):
                with self.subTest(marker=marker, replacement=replacement):
                    self.assert_rejects(self.assert_driver, self.driver, marker, replacement)


if __name__ == "__main__":
    unittest.main()
