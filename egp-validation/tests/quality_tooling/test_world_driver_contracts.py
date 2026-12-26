"""Offline control-flow checks for the native World fixture drivers."""

import re
import unittest

import test_native_world_graph as graph


SUITES = {
    driver: tuple(suites.split())
    for _, driver, _, suites in graph.ACTIVE + graph.LATER
    if suites
}
# Check the driver even before the continuity target is activated in the root graph.
SUITES.setdefault("continuity", ("survival", "level", "restore_clock", "hierarchy", "viewport"))
# Require the editor-input additions while the xmake inventory is updated independently.
SUITES["editor_input"] = ("editor_session", "manipulation", "viewport_controller", "frame_delivery", "multi_edit")
TABLE_DRIVERS = {"systems", "authoring", "continuity", "transition"}


def without_comments(code):
    """Remove C++ comments without removing quoted diagnostics."""
    pattern = r"""("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|//[^\n]*|/\*.*?\*/"""
    return re.sub(pattern, lambda match: match[1] or " ", code, flags=re.S)


def tokens(code):
    """Preserve literal contents and token boundaries while ignoring layout."""
    return re.findall(r""" "(?:\\.|[^"\\])*" | '(?:\\.|[^'\\])*' | :: | && | \|\| | \w+ | [^\w\s] """, code, re.X)


class WorldDriverContractTests(unittest.TestCase):
    def assert_body(self, code, name, expected):
        actual = graph.NativeWorldGraphTests().function(code, name)
        self.assertEqual(tokens(actual), tokens(expected), f"{name} control flow")

    def assert_aggregate(self, driver, code):
        code = without_comments(code)
        suites = SUITES[driver]
        self.assertNotRegex(code, r"(?m)^\s*#\s*(?:if|ifdef|ifndef|elif|else)\b")
        found = [
            (name or item, call or function)
            for name, call, item, function in re.findall(graph.SUITE_CALL, code)
        ]
        self.assertEqual(found, [(name, f"run_{name}_cases") for name in suites], "mandatory suite entries")
        prefix = f'"native_world_{driver}: "'
        if driver in TABLE_DRIVERS:
            table = re.search(r"constexpr Suite suites\[\]\s*=\s*\{(.*?)\};", code, re.S)
            self.assertIsNotNone(table, "mandatory suite table")
            self.assertEqual(
                tokens(table[1]),
                tokens("".join(f'{{ "{name}", ::run_{name}_cases }},' for name in suites)),
                "literal suite table",
            )
            self.assert_body(code, "main", f"""
                bool all_passed = true;
                for (const Suite &suite : suites) {{
                    bool passed = false;
                    const char *result;
                    try {{
                        passed = suite.run();
                        result = passed ? "PASS" : "FAIL";
                    }} catch (...) {{
                        result = "FAIL (unexpected exception)";
                    }}
                    std::cout << {prefix} << suite.name << ": " << result << '\\n';
                    all_passed = all_passed && passed;
                }}
                return all_passed ? 0 : 1;
            """)
        else:
            calls = "".join(
                f'const bool {name}_passed = run_suite("{name}", ::run_{name}_cases);'
                for name in suites
            )
            outcome = " && ".join(f"{name}_passed" for name in suites)
            success, failure = ("0", "1") if driver == "extended" else ("EXIT_SUCCESS", "EXIT_FAILURE")
            self.assert_body(code, "main", f"{calls} return {outcome} ? {success} : {failure};")
            result_stream, exception_stream = (
                ("(passed ? std::cout : std::cerr)", "std::cerr")
                if driver == "editor_input"
                else ("std::cout", "std::cout")
            )
            self.assert_body(code, "run_suite", f"""
                try {{
                    const bool passed = run_cases();
                    {result_stream} << {prefix} << name << ": " << (passed ? "PASS" : "FAIL") << '\\n';
                    return passed;
                }} catch (...) {{
                    {exception_stream} << {prefix} << name << ": FAIL (unexpected exception)\\n";
                    return false;
                }}
            """)

    def test_aggregate_drivers_require_every_result(self):
        for driver in SUITES:
            with self.subTest(driver=driver):
                self.assert_aggregate(driver, graph.source(graph.FIXTURES / f"{driver}.cpp"))

    def test_headless_driver_returns_failure_for_any_check(self):
        checks = [
            f"!{name}()" for name in graph.HEADLESS_CHECKS
        ]
        negative = graph.HEADLESS_CHECKS.index("check_negative_cases")
        checks[negative] = "!egp::native_world_test::check_negative_cases(check)"
        first_failure = graph.HEADLESS_CHECKS.index("check_failed_producer")
        checks[first_failure:first_failure + 2] = ["!check_failed_producer(1)", "!check_failed_producer(2)"]
        condition = " || ".join(checks)
        self.assert_body(graph.cpp(graph.FIXTURES / "main.cpp"), "main", f"""
            if ({condition}) {{
                return 1;
            }}
            std::cout << "native_world: world and scheduler checks passed\\n";
            return 0;
        """)

    def test_missing_and_duplicate_suites_fail(self):
        for driver, entry in (
            ("runtime", 'const bool history_passed = run_suite("history", ::run_history_cases);'),
            ("systems", '{ "ordering", ::run_ordering_cases },'),
            ("editor_input", 'const bool frame_delivery_passed = run_suite("frame_delivery", ::run_frame_delivery_cases);'),
            ("editor_input", 'const bool multi_edit_passed = run_suite("multi_edit", ::run_multi_edit_cases);'),
            ("transition", '{ "reservation", ::run_reservation_cases },'),
        ):
            original = graph.source(graph.FIXTURES / f"{driver}.cpp")
            self.assertIn(entry, original)
            changes = {
                "omitted": "",
                "duplicate": entry + "\n" + entry,
                "line_comment": "// " + entry,
                "block_comment": "/* " + entry + " */",
            }
            for control, change in changes.items():
                with self.subTest(driver=driver, entry=entry, control=control):
                    with self.assertRaisesRegex(AssertionError, "mandatory suite entries"):
                        self.assert_aggregate(driver, original.replace(entry, change, 1))

    def test_false_exception_and_skip_controls_fail(self):
        for driver, before, after in (
            ("session", "return false;", "return true;"),
            ("systems", "bool passed = false;", "bool passed = true;"),
            ("systems", "passed = suite.run();", "if (!all_passed) continue; passed = suite.run();"),
            ("runtime", ": EXIT_FAILURE;", ": EXIT_SUCCESS;"),
            ("transition", "passed = suite.run();", "if (!all_passed) continue; passed = suite.run();"),
            ("transition", "all_passed = all_passed && passed;", "all_passed = passed;"),
            ("editor_input", "frame_delivery_passed && multi_edit_passed", "frame_delivery_passed"),
            ("editor_input", "std::cerr <<", "std::cout <<"),
        ):
            original = graph.source(graph.FIXTURES / f"{driver}.cpp")
            self.assertIn(before, original)
            with self.subTest(driver=driver, altered=before):
                with self.assertRaisesRegex(AssertionError, "control flow"):
                    self.assert_aggregate(driver, original.replace(before, after, 1))


if __name__ == "__main__":
    unittest.main()
