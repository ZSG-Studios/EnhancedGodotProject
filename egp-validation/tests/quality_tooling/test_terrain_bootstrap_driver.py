"""Portable source controls for the opt-in terrain bootstrap driver."""

from pathlib import Path
import unittest

from test_utility_terrain_driver import cpp_tokens


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
HEADER = '#include "terrain_bootstrap_cases.h"'
WRAPPER = "run_terrain_bootstrap_cases"
CALL = f"::{WRAPPER}()"
FAILURE = r'std::fputs("native_world_terrain_bootstrap: FAIL\n", stderr);'
EXCEPTION = r'std::fputs("native_world_terrain_bootstrap: EXCEPTION\n", stderr);'
SUCCESS = 'std::puts("native_world_terrain_bootstrap: PASS");'

EXPECTED_DRIVER = f"""
    {HEADER}
    #include <cstdio>

    int main() {{
        try {{
            if (!{CALL}) {{
                {FAILURE}
                return 1;
            }}
        }} catch (...) {{
            {EXCEPTION}
            return 2;
        }}
        {SUCCESS}
        return 0;
    }}
"""


class TerrainBootstrapDriverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.driver = (NATIVE / "terrain_bootstrap.cpp").read_text(encoding="utf-8")
        cls.fixture = (NATIVE / "terrain_bootstrap_cases.h").read_text(encoding="utf-8")

    def verify_driver(self, source):
        self.assertEqual(cpp_tokens(source), cpp_tokens(EXPECTED_DRIVER))

    def verify_wrapper(self, source):
        tokens = cpp_tokens(source)
        self.assertNotIn("main", tokens)
        self.assertEqual(tokens.count(WRAPPER), 1)
        signature = cpp_tokens(f"inline bool {WRAPPER}() {{")
        start = tokens.index(WRAPPER) - 2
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

    def test_real_global_entry_is_required_exactly_once(self):
        self.check_mutations(
            self.driver, self.verify_driver,
            (HEADER, ""),
            (HEADER, f"{HEADER}\n{HEADER}"),
            (HEADER, '#include "terrain_regeneration_cases.h"'),
            (CALL, "true"),
            (CALL, "::run_terrain_regeneration_cases()"),
            (CALL, f"({CALL} && {CALL})"),
            (f"if (!{CALL}) {{", f"{CALL};\n\t\tif (false) {{"),
            ("int main() {", f"static const bool bypass = {CALL};\nint main() {{"),
            ("int main() {", "int main() { return 0;\n"),
            ("int main() {", "// Hidden by splice \\\nint main() {"),
        )
        signature = f"inline bool {WRAPPER}() {{"
        self.check_mutations(
            self.fixture, self.verify_wrapper,
            (signature, "inline bool run_other_cases() {"),
            (signature, f"inline bool {WRAPPER}();\n{signature}"),
            (signature, f"int main() {{ return 0; }}\n{signature}"),
            (signature, f"inline int {WRAPPER}() {{"),
        )

    def test_false_and_exception_paths_report_distinct_nonzero_results(self):
        self.check_mutations(
            self.driver, self.verify_driver,
            (f"if (!{CALL})", f"if ({CALL})"),
            (FAILURE, ""),
            (FAILURE, FAILURE.replace("stderr", "stdout")),
            (FAILURE, EXCEPTION),
            ("return 1;", "return 0;"),
            ("return 1;", ""),
            ("catch (...)", "catch (const std::exception &)"),
            (EXCEPTION, ""),
            (EXCEPTION, EXCEPTION.replace("stderr", "stdout")),
            (EXCEPTION, FAILURE),
            ("return 2;", "return 0;"),
            ("return 2;", "return 1;"),
            ("return 2;", ""),
        )

    def test_only_normal_success_prints_one_pass_line(self):
        self.check_mutations(
            self.driver, self.verify_driver,
            (SUCCESS, ""),
            (SUCCESS, f"{SUCCESS}\n{SUCCESS}"),
            (SUCCESS, r'std::fputs("native_world_terrain_bootstrap: PASS", stdout);'),
            (SUCCESS, r'std::fputs("native_world_terrain_bootstrap: PASS\n", stderr);'),
            ("return 1;", f"{SUCCESS} return 1;"),
            ("return 2;", f"{SUCCESS} return 2;"),
            ("return 0;", "return 1;"),
        )


if __name__ == "__main__":
    unittest.main()
