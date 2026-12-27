"""Portable source contract for the isolated current editor data entrypoint."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
ENTRY = NATIVE / "editor_data_consumer.cpp"
CASE = NATIVE / "editor_data_consumer_cases.h"


class EditorDataCurrentEntryTests(unittest.TestCase):
    def check(self, source, expected, *mutations):
        expected = compact(expected)
        self.assertEqual(source, expected)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                self.assertNotEqual(changed, expected)

    def test_entry_requires_the_case_and_distinguishes_all_exit_paths(self):
        source = compact(ENTRY.read_text(encoding="utf-8"))
        case_gate = "if (!::run_editor_data_consumer_cases()) { return 1; }"
        output_gate = 'if (std::puts("editor_data_current: PASS") == EOF || std::fflush(stdout) != 0) { return 3; }'
        self.check(source, f"""
            #include "editor_data_consumer_cases.h"
            #include <cstdio>
            int main() {{
                try {{
                    {case_gate}
                }} catch (...) {{
                    return 2;
                }}
                {output_gate}
                return 0;
            }}
        """,
            (case_gate, ""),
            (case_gate, "::run_editor_data_consumer_cases();"),
            (case_gate, f"{case_gate} ::run_editor_data_consumer_cases();"),
            ("return 1;", "return 0;"),
            ("return 2;", "return 1;"),
            ("catch (...) { return 2; }", ""),
            ("try {", f"{output_gate} try {{"),
            ('std::puts("editor_data_current: PASS")', 'std::fputs("editor_data_current: PASS", stdout)'),
            ('"editor_data_current: PASS"', '"editor_data_current: FAIL"'),
            ('std::puts("editor_data_current: PASS") == EOF || ', ""),
            (" || std::fflush(stdout) != 0", ""),
            ("std::fflush(stdout) != 0", "std::fflush(stderr) != 0"),
            ("return 3;", "return 0;"),
            ("return 0;", ""),
        )

    def test_global_case_requires_the_typed_exercise_and_retained_value(self):
        source = compact(CASE.read_text(encoding="utf-8"))
        self.assertEqual(source.count("inlineboolrun_editor_data_consumer_cases()"), 1)
        self.check(body(source, "inline bool run_editor_data_consumer_cases()"), """
            std::optional<std::string> retained, expected;
            return egp::native_world_test::editor_data_consumer_cases::exercise(retained, expected) &&
                retained && retained == expected;
        """,
            ("egp::native_world_test::editor_data_consumer_cases::exercise(retained, expected) && ", ""),
            ("retained && retained == expected", "retained"),
            ("return egp::native_world_test", "return true; return egp::native_world_test"),
        )


if __name__ == "__main__":
    unittest.main()
