"""Portable source controls for the standalone terrain trial driver."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import QUOTED


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
DRIVER = NATIVE / "utility_terrain.cpp"
CASES = (
    ("sampler", "utility_terrain_cases"),
    ("selection", "terrain_service_selection_cases"),
    ("refusal", "terrain_service_refusal_cases"),
)
TOKENS = re.compile(QUOTED + r"|//[^\n]*|/\*[\s\S]*?\*/|\w+|[^\w\s]")


def cpp_tokens(source):
    # C++ splices physical lines before removing line comments.
    source = re.sub(r"\\\r?\n", "", source)
    return tuple(token for token in TOKENS.findall(source) if not token.startswith(("//", "/*")))


class UtilityTerrainDriverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.driver = DRIVER.read_text(encoding="utf-8")
        cls.fixtures = {
            case: (NATIVE / f"{case}.h").read_text(encoding="utf-8")
            for _, case in CASES
        }

    def verify(self, driver, fixtures):
        self.assertEqual(cpp_tokens(driver), cpp_tokens(r'''
            #include "utility_terrain_cases.h"
            #include "terrain_service_selection_cases.h"
            #include "terrain_service_refusal_cases.h"
            #include <cstdio>

            int main() {
                try {
                    const bool sampler = run_utility_terrain_cases();
                    const bool selection = run_terrain_service_selection_cases();
                    const bool refusal = run_terrain_service_refusal_cases();
                    if (!sampler || !selection || !refusal) {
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
        self.assertEqual(set(fixtures), {case for _, case in CASES})
        for _, case in CASES:
            fixture_code = cpp_tokens(fixtures[case])
            entry = f"run_{case}"
            self.assertNotIn("main", fixture_code)
            wrapper = cpp_tokens(f"inline bool {entry}() {{")
            self.assertEqual(fixture_code.count(entry), 1)
            index = fixture_code.index(entry) - 2
            self.assertEqual(fixture_code[index:index + len(wrapper)], wrapper)

    def check_mutations(self, *mutations, fixture_case=None):
        self.verify(self.driver, self.fixtures)
        source = self.driver if fixture_case is None else self.fixtures[fixture_case]
        for original, replacement in mutations:
            with self.subTest(case=fixture_case, original=original, replacement=replacement):
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                changed = source.replace(original, replacement, 1)
                if fixture_case is None:
                    with self.assertRaises(AssertionError):
                        self.verify(changed, self.fixtures)
                else:
                    with self.assertRaises(AssertionError):
                        self.verify(self.driver, {**self.fixtures, fixture_case: changed})

    def test_each_mandatory_body_is_called_once_and_has_its_own_wrapper(self):
        for result, case in CASES:
            call = f"run_{case}()"
            line = f"const bool {result} = {call};"
            include = f'#include "{case}.h"'
            self.check_mutations(
                (line, ""),
                (call, "false"),
                (call, "run_utility_selection_cases()"),
                (call, f"{call} || {call}"),
                (include, ""),
                (include, f"{include}\n{include}"),
                (include, '#include "utility_selection_cases.h"'),
            )
            wrapper = f"inline bool {call} {{"
            self.check_mutations(
                (wrapper, "inline bool run_other() {"),
                (wrapper, f"int main() {{ return 0; }}\n{wrapper}"),
                fixture_case=case,
            )

    def test_driver_has_no_alternate_entry(self):
        self.check_mutations(
            ("int main() {", "static const bool ran = run_utility_terrain_cases();\nint main() {"),
            ("int main() {", "#if 0\nint main() { return 0; }\n#endif\nint main() {"),
            ("int main() {", "int main_legacy() { return 0; }\nint main() {"),
            ("int main() {", "// Hidden by splice \\\nint main() {"),
        )

    def test_all_calls_finish_before_the_failure_gate_in_declared_order(self):
        sampler = "const bool sampler = run_utility_terrain_cases();"
        selection = "const bool selection = run_terrain_service_selection_cases();"
        refusal = "const bool refusal = run_terrain_service_refusal_cases();"
        gate = "if (!sampler || !selection || !refusal) {"
        ordered_tail = f"{selection}\n\t\t{refusal}\n\t\t{gate}"
        self.check_mutations(
            (f"{sampler}\n\t\t{selection}", f"{selection}\n\t\t{sampler}"),
            (ordered_tail, f"{refusal}\n\t\t{selection}\n\t\t{gate}"),
            (ordered_tail, "if (!sampler || !run_terrain_service_selection_cases() || "
             "!run_terrain_service_refusal_cases()) {"),
            (sampler, f"{sampler}\n\t\tif (!sampler) {{ return 1; }}"),
            (selection, f"{selection}\n\t\tif (!selection) {{ return 1; }}"),
            (gate, "if (!sampler && !selection && !refusal) {"),
            (gate, "if (!sampler) {"),
            (gate, "if (!selection || !refusal) {"),
            (gate, "if (!sampler || !refusal) {"),
            (gate, "if (!sampler || !selection) {"),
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
