"""Portable source controls for the standalone terrain regeneration driver."""

from pathlib import Path
import unittest

from test_utility_terrain_driver import cpp_tokens


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
CASE_HEADER = "terrain_regeneration_cases.h"
WRAPPER = "run_terrain_regeneration_cases"
CALL = f"::{WRAPPER}()"
EXPECTED_DRIVER = r'''
    #include "terrain_regeneration_cases.h"
    #include <cstdio>

    int main() {
        try {
            if (!::run_terrain_regeneration_cases()) {
                std::fputs("native_world_terrain_regeneration: FAIL\n", stderr);
                return 1;
            }
        } catch (...) {
            std::fputs("native_world_terrain_regeneration: EXCEPTION\n", stderr);
            return 2;
        }
        std::puts("native_world_terrain_regeneration: PASS");
        return 0;
    }
'''


class TerrainRegenerationDriverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.driver = (NATIVE / "terrain_regeneration.cpp").read_text(encoding="utf-8")
        cls.fixture = (NATIVE / CASE_HEADER).read_text(encoding="utf-8")

    def verify_driver(self, source):
        self.assertEqual(cpp_tokens(source), cpp_tokens(EXPECTED_DRIVER))

    def verify_wrapper(self, source):
        tokens = cpp_tokens(source)
        self.assertNotIn("main", tokens)
        self.assertEqual(tokens.count(WRAPPER), 1)
        start = tokens.index(WRAPPER) - 2
        signature = cpp_tokens(f"inline bool {WRAPPER}() {{")
        self.assertEqual(tokens[start:start + len(signature)], signature)

    def check_mutations(self, source, verify, *mutations):
        verify(source)
        for before, after in mutations:
            with self.subTest(original=before, replacement=after):
                self.assertEqual(source.count(before), 1)
                changed = source.replace(before, after, 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_exact_fixture_wrapper_is_required_once(self):
        header = f'#include "{CASE_HEADER}"'
        self.check_mutations(
            self.driver, self.verify_driver,
            (header, ""),
            (header, f"{header}\n{header}"),
            (header, '#include "utility_terrain_cases.h"'),
            (CALL, "true"),
            (CALL, "::run_utility_terrain_cases()"),
            (CALL, f"({CALL} && {CALL})"),
            (f"if (!{CALL}) {{", f"{CALL};\n\t\tif (false) {{"),
            ("int main() {", f"static const bool extra = {CALL};\nint main() {{"),
            ("int main() {", "int main() { return 0;\n"),
            ("int main() {", "// Hidden by splice \\\nint main() {"),
        )
        signature = f"inline bool {WRAPPER}() {{"
        self.check_mutations(
            self.fixture, self.verify_wrapper,
            (signature, "inline bool run_other_cases() {"),
            (signature, f"inline bool {WRAPPER}();\n{signature}"),
            (signature, f"int main() {{ return 0; }}\n{signature}"),
        )

    def test_false_result_reports_failure_and_exits_nonzero(self):
        self.check_mutations(
            self.driver, self.verify_driver,
            (f"if (!{CALL})", f"if ({CALL})"),
            ("return 1;", "return 0;"),
            ("return 1;", "return 2;"),
            ("return 1;", ""),
            (r'"native_world_terrain_regeneration: FAIL\n", stderr',
             r'"native_world_terrain_regeneration: FAIL\n", stdout'),
            (r'native_world_terrain_regeneration: FAIL\n', r'native_world_terrain_regeneration: PASS\n'),
        )

    def test_exception_refuses_and_pass_requires_normal_success(self):
        self.check_mutations(
            self.driver, self.verify_driver,
            ("catch (...)", "catch (const std::exception &)"),
            ("return 2;", "return 0;"),
            ("return 2;", "return 1;"),
            ("return 2;", ""),
            (r'native_world_terrain_regeneration: EXCEPTION\n', r'native_world_terrain_regeneration: FAIL\n'),
            ("return 2;", 'std::puts("native_world_terrain_regeneration: PASS"); return 2;'),
            ('std::puts("native_world_terrain_regeneration: PASS");', ""),
            ("return 0;", "return 1;"),
        )
