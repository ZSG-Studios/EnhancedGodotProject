"""Portable source controls for the ordinary Session Pump proof entry."""

from pathlib import Path
import unittest

from test_utility_terrain_driver import cpp_tokens


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
DRIVER = NATIVE / "session_pump_main.cpp"
CASES = ("session_pump", "session_pump_failure", "session_host", "session_host_60", "session_batch", "session_host_terminal", "session_host_batch")
HOST_BINDING = 'const bool session_host_passed = run_suite("session_host", ::run_session_host_cases);'
HOST_60_BINDING = 'const bool session_host_60_passed = run_suite("session_host_60", ::run_session_host_60_cases);'


class SessionPumpDriverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.driver = DRIVER.read_text(encoding="utf-8")
        cls.fixtures = {
            case: (NATIVE / f"{case}_cases.h").read_text(encoding="utf-8")
            for case in CASES
        }

    def assert_driver(self, source):
        self.assertEqual(cpp_tokens(source), cpp_tokens(r"""
            #include "session_pump_cases.h"
            #include "session_pump_failure_cases.h"
            #include "session_host_cases.h"
            #include "session_host_60_cases.h"
            #include "session_batch_cases.h"
            #include "session_host_terminal_cases.h"
            #include "session_host_batch_cases.h"
            #include <cstdlib>
            #include <iostream>
            namespace {
            bool run_suite(const char *name, bool (*run_cases)()) {
                try {
                    const bool passed = run_cases();
                    (passed ? std::cout : std::cerr) << "native_world_session_pump: " << name << ": "
                            << (passed ? "PASS" : "FAIL") << '\n';
                    return passed;
                } catch (...) {
                    std::cerr << "native_world_session_pump: " << name << ": FAIL (unexpected exception)\n";
                    return false;
                }
            }
            }
            int main() {
                const bool session_pump_passed = run_suite("session_pump", ::run_session_pump_cases);
                const bool session_pump_failure_passed = run_suite("session_pump_failure", ::run_session_pump_failure_cases);
                const bool session_host_passed = run_suite("session_host", ::run_session_host_cases);
                const bool session_host_60_passed = run_suite("session_host_60", ::run_session_host_60_cases);
                const bool session_batch_passed = run_suite("session_batch", ::run_session_batch_cases);
                const bool session_host_terminal_passed = run_suite("session_host_terminal", ::run_session_host_terminal_cases);
                const bool session_host_batch_passed = run_suite("session_host_batch", ::run_session_host_batch_cases);
                return session_pump_passed && session_pump_failure_passed && session_host_passed && session_host_60_passed && session_batch_passed && session_host_terminal_passed && session_host_batch_passed ? EXIT_SUCCESS : EXIT_FAILURE;
            }
        """))

    def assert_fixture(self, source, case):
        tokens = cpp_tokens(source)
        name = f"run_{case}_cases"
        self.assertEqual(tokens.count(name), 1)
        position = tokens.index(name) - 2
        wrapper = cpp_tokens(f"inline bool {name}() {{")
        self.assertEqual(tokens[position:position + len(wrapper)], wrapper)
        self.assertNotIn("main", tokens)

    def reject_mutations(self, source, verify, mutations):
        verify(source)
        for old, new in mutations:
            with self.subTest(original=old, replacement=new):
                self.assertEqual(source.count(old), 1)
                changed = source.replace(old, new, 1)
                self.assertNotEqual(cpp_tokens(source), cpp_tokens(changed))
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_requires_all_real_fixtures_and_one_independent_call_each(self):
        for case, other in zip(CASES, (*CASES[1:], CASES[0]), strict=True):
            callback = f"::run_{case}_cases"
            call = f'run_suite("{case}", {callback})'
            binding = f"const bool {case}_passed = {call};"
            include = f'#include "{case}_cases.h"'
            self.reject_mutations(self.driver, self.assert_driver, (
                (include, ""),
                (include, '#include "session_pump_main.h"'),
                (binding, ""),
                (call, "true"),
                (callback, f"::run_{other}_cases"),
                (call, f"true || {call}"),
                (call, f"{call} && {call}"),
                (binding, f"return EXIT_SUCCESS;\n{binding}"),
            ))
            wrapper = f"inline bool run_{case}_cases() {{"
            self.reject_mutations(self.fixtures[case], lambda source: self.assert_fixture(source, case), (
                (wrapper, "inline bool run_other_cases() {"),
                (wrapper, f"int main() {{ return 0; }}\n{wrapper}"),
            ))
        self.reject_mutations(self.driver, self.assert_driver, (
            ("const bool passed = run_cases();", "const bool passed = true;"),
            ("const bool passed = run_cases();", "const bool passed = run_cases() && run_cases();"),
        ))

    def test_reports_all_ordered_results_only_after_their_calls(self):
        binding = "const bool passed = run_cases();"
        diagnostic = '(passed ? std::cout : std::cerr) << "native_world_session_pump: "'
        first = 'const bool session_pump_passed = run_suite("session_pump", ::run_session_pump_cases);'
        second = (
            'const bool session_pump_failure_passed = '
            'run_suite("session_pump_failure", ::run_session_pump_failure_cases);'
        )
        self.reject_mutations(self.driver, self.assert_driver, (
            (diagnostic, 'std::cout << "native_world_session_pump: "'),
            ('(passed ? "PASS" : "FAIL")', '"PASS"'),
            ('"native_world_session_pump: " << name << ": "', '"native_world_session_pump: other: "'),
            (r"<< '\n';", ";"),
            (binding, r'std::cout << "native_world_session_pump: session_pump: PASS\n";' + "\n" + binding),
            (binding, r'std::cout << "premature result\n";' + "\n" + binding),
            (f"{first}\n\t{second}", f"{second}\n\t{first}"),
            (f"{second}\n\t{HOST_BINDING}", f"{HOST_BINDING}\n\t{second}"),
            (f"{HOST_BINDING}\n\t{HOST_60_BINDING}", f"{HOST_60_BINDING}\n\t{HOST_BINDING}"),
            ('run_suite("session_host_60",', 'run_suite("session_host",'),
            ('run_suite("session_pump_failure",', 'run_suite("session_pump",'),
            ('run_suite("session_host",', 'run_suite("session_pump_failure",'),
        ))

    def test_batch_and_terminal_dispatch_are_independent_and_ordered(self):
        def binding(case):
            return f'const bool {case}_passed = run_suite("{case}", ::run_{case}_cases);'

        for previous, case in (("session_host_60", "session_batch"), ("session_batch", "session_host_terminal"),
                               ("session_host_terminal", "session_host_batch")):
            previous_call, call = binding(previous), binding(case)
            self.reject_mutations(self.driver, self.assert_driver, (
                (f"{previous_call}\n\t{call}", f"{call}\n\t{previous_call}"),
                (f'run_suite("{case}",', f'run_suite("{previous}",'),
                (call, call.replace("= run_suite", f"= {previous}_passed && run_suite")),
                (call, f"if (!{previous}_passed) {{ return EXIT_FAILURE; }}\n{call}"),
            ))

    def test_false_and_exception_attempt_later_suites_and_fail(self):
        exit_line = (
            "return session_pump_passed && session_pump_failure_passed && session_host_passed"
            " && session_host_60_passed && session_batch_passed && session_host_terminal_passed && session_host_batch_passed"
            " ? EXIT_SUCCESS : EXIT_FAILURE;"
        )
        second = (
            'const bool session_pump_failure_passed = '
            'run_suite("session_pump_failure", ::run_session_pump_failure_cases);'
        )
        self.reject_mutations(self.driver, self.assert_driver, (
            (exit_line, "return EXIT_SUCCESS;"),
            (exit_line, exit_line.replace("EXIT_SUCCESS : EXIT_FAILURE", "EXIT_FAILURE : EXIT_SUCCESS")),
            (exit_line, exit_line.replace("session_pump_passed && ", "")),
            (exit_line, exit_line.replace(" && session_pump_failure_passed", "")),
            (exit_line, exit_line.replace(" && session_host_passed &&", " &&")),
            (exit_line, exit_line.replace(" && session_host_60_passed", "")),
            (exit_line, exit_line.replace(" && session_batch_passed", "")),
            (exit_line, exit_line.replace(" && session_host_terminal_passed", "")),
            (exit_line, exit_line.replace(" && session_host_batch_passed", "")),
            (exit_line, exit_line.replace(" && ", " || ")),
            (second, f"if (!session_pump_passed) {{ return EXIT_FAILURE; }}\n{second}"),
            (second, second.replace("= run_suite", "= session_pump_passed && run_suite")),
            (HOST_BINDING, "if (!session_pump_failure_passed) { return EXIT_FAILURE; }\n" + HOST_BINDING),
            (HOST_BINDING, HOST_BINDING.replace(
                "= run_suite", "= session_pump_passed && session_pump_failure_passed && run_suite"
            )),
            (HOST_60_BINDING, "if (!session_host_passed) { return EXIT_FAILURE; }\n" + HOST_60_BINDING),
            (HOST_60_BINDING, HOST_60_BINDING.replace("= run_suite", "= session_host_passed && run_suite")),
            ("catch (...) {", "catch (int) {"),
            ("std::cerr <<", "std::cout <<"),
            (r'FAIL (unexpected exception)\n";', r'PASS\n";'),
            ("return passed;", "return true;"),
            ("return false;", "return true;"),
            ("return false;", "throw;"),
        ))


if __name__ == "__main__":
    unittest.main()
