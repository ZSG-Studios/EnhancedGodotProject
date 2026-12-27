"""Portable source controls for the standalone terrain trial driver."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import QUOTED


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
DRIVER = NATIVE / "utility_terrain.cpp"
FIXTURE = NATIVE / "utility_terrain_cases.h"
TOKENS = re.compile(QUOTED + r"|//[^\n]*|/\*[\s\S]*?\*/|\w+|[^\w\s]")


def cpp_tokens(source):
    # C++ splices physical lines before removing line comments.
    source = re.sub(r"\\\r?\n", "", source)
    return tuple(token for token in TOKENS.findall(source) if not token.startswith(("//", "/*")))


class UtilityTerrainDriverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.driver = DRIVER.read_text(encoding="utf-8")
        cls.fixture = FIXTURE.read_text(encoding="utf-8")

    def verify(self, driver, fixture):
        self.assertEqual(cpp_tokens(driver), cpp_tokens(r'''
            #include "utility_terrain_cases.h"
            #include <cstdio>

            int main() {
                try {
                    if (!run_utility_terrain_cases()) {
                        std::fputs("native_world_utility_terrain: FAIL\n", stderr);
                        return 1;
                    }
                } catch (...) {
                    std::fputs("native_world_utility_terrain: EXCEPTION\n", stderr);
                    return 2;
                }
                std::puts("native_world_utility_terrain: PASS");
                return 0;
            }
        '''))
        fixture_code = cpp_tokens(fixture)
        self.assertNotIn("main", fixture_code)
        wrapper = cpp_tokens("inline bool run_utility_terrain_cases() {")
        self.assertEqual(fixture_code.count("run_utility_terrain_cases"), 1)
        index = fixture_code.index("run_utility_terrain_cases") - 2
        self.assertEqual(fixture_code[index:index + len(wrapper)], wrapper)

    def check_mutations(self, *mutations, in_fixture=False):
        self.verify(self.driver, self.fixture)
        source = self.fixture if in_fixture else self.driver
        for original, replacement in mutations:
            with self.subTest(original=original, replacement=replacement):
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                changed = source.replace(original, replacement, 1)
                driver, fixture = (self.driver, changed) if in_fixture else (changed, self.fixture)
                with self.assertRaises(AssertionError):
                    self.verify(driver, fixture)

    def test_one_real_call_and_no_alternate_entry(self):
        self.check_mutations(
            ("!run_utility_terrain_cases()", "false"),
            ("!run_utility_terrain_cases()", "!run_utility_selection_cases()"),
            ("!run_utility_terrain_cases()", "!run_utility_terrain_cases() || !run_utility_terrain_cases()"),
            ("int main() {", "static const bool ran = run_utility_terrain_cases();\nint main() {"),
            ("int main() {", "#if 0\nint main() { return 0; }\n#endif\nint main() {"),
            ("int main() {", "int main_legacy() { return 0; }\nint main() {"),
            ("int main() {", "// Hidden by splice \\\nint main() {"),
            ('#include "utility_terrain_cases.h"', '#include "utility_selection_cases.h"'),
        )
        self.check_mutations(
            ("inline bool run_utility_terrain_cases() {", "inline bool run_other() {"),
            ("inline bool run_utility_terrain_cases() {", "int main() { return 0; }\ninline bool run_utility_terrain_cases() {"),
            in_fixture=True,
        )

    def test_false_and_exception_exit_nonzero_without_pass(self):
        self.check_mutations(
            ("return 1;", "return 0;"),
            ("return 2;", "return 0;"),
            ("return 1;", ""),
            ("return 2;", ""),
            ("catch (...)", "catch (const std::exception &)"),
            (r'"native_world_utility_terrain: FAIL\n", stderr', r'"native_world_utility_terrain: PASS\n", stderr'),
            (r'"native_world_utility_terrain: EXCEPTION\n", stderr', r'"native_world_utility_terrain: PASS\n", stderr'),
            ("return 1;", 'std::puts("native_world_utility_terrain: PASS"); return 1;'),
            ("return 2;", 'std::puts("native_world_utility_terrain: PASS"); return 2;'),
        )

    def test_success_has_exactly_one_stable_stdout_line_and_zero_exit(self):
        line = 'std::puts("native_world_utility_terrain: PASS");'
        self.check_mutations(
            (line, ""),
            (line, f"{line}\n\t{line}"),
            (line, 'std::puts("native_world_utility_terrain:  PASS");'),
            (line, 'std::puts("native_world_utility_terrain:PASS");'),
            (line, r'std::fputs("native_world_utility_terrain: PASS\n", stderr);'),
            (line, 'std::fputs("native_world_utility_terrain: PASS", stdout);'),
            ("return 0;", "return 1;"),
        )


if __name__ == "__main__":
    unittest.main()
