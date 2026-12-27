"""Portable source controls for the separate two-result observer witness."""

from hashlib import sha1
from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact

ROOT = Path(__file__).resolve().parents[3]
NATIVE = "egp-validation/tests/native_world"
DRIVER = f"{NATIVE}/session_observer_main.cpp"
SEVEN = f"{NATIVE}/session_pump_main.cpp"
MULTITICK = "const Result multitick = attempt(run_session_multitick_cases);"
EDGES = "const Result edges = attempt(run_session_observer_edge_cases);"
EXIT = "return multitick == Result::Passed && edges == Result::Passed ? EXIT_SUCCESS : EXIT_FAILURE;"
GUARD = "#if !defined(__cpp_exceptions) && !defined(_CPPUNWIND)"
FIXTURES = (
    (f"{NATIVE}/session_multitick_cases.h", "run_session_multitick_cases",
     "368fdcb21289537c7bf1929c29215eab2d58231f"),
    (f"{NATIVE}/session_observer_edge_cases.h", "run_session_observer_edge_cases",
     "e763b23ea19febb23ff701ae56232ad687d38200"),
)


def read_source(path):
    return (ROOT / path).read_text(encoding="utf-8")


def lf_blob(text):
    raw = text.replace("\r\n", "\n").encode("utf-8")
    return sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


class ObserverDriverTests(unittest.TestCase):
    read = staticmethod(read_source)

    def check(self, verify, *mutations):
        source = compact(self.read(DRIVER))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                original = compact(before)
                self.assertEqual(source.count(original), 1)
                changed = source.replace(original, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_requires_cpp_exceptions_and_separate_fixture_headers(self):
        def verify(source):
            prefix = GUARD + '\n#error "Session observer checks require C++ exceptions"\n#endif'
            self.assertTrue(source.startswith(compact(prefix)))
            self.assertEqual(re.findall(r'#include("[^"]+"|<[^>]+>)', source),
                             ['"session_multitick_cases.h"', '"session_observer_edge_cases.h"', "<cstdlib>", "<iostream>"])
            self.assertEqual(source.count(compact("int main(")), 1)
            self.assertNotIn("native_world_session_pump", source)

        self.check(verify,
                   (GUARD, "#if !defined(__cpp_exceptions) || !defined(_CPPUNWIND)"),
                   (GUARD, "#if !defined(__cpp_exceptions)"),
                   ('#error "Session observer checks require C++ exceptions"', ""),
                   ('#include "session_observer_edge_cases.h"', '#include "session_pump_cases.h"'),
                   ('#include "session_multitick_cases.h"', '#include "session_observer_edge_cases.h"'),
                   ("int main() {", "int main() { } int main() {"))

    def test_false_and_throw_are_distinct_failed_attempts(self):
        def verify(source):
            self.assertIn(compact("enum class Result { Passed, Failed, Threw };"), source)
            self.assertEqual(body(source, "Result attempt(bool (*run)()) noexcept"), compact("""
                try { return run() ? Result::Passed : Result::Failed; }
                catch (...) { return Result::Threw; }
            """))
            self.assertEqual(body(source, "void report(const char *name, Result result)"), compact(r"""
                const bool passed = result == Result::Passed;
                (passed ? std::cout : std::cerr) << "native_world_session_observer: " << name << ": "
                    << (passed ? "PASS" : result == Result::Threw ? "FAIL (unexpected exception)" : "FAIL") << '\n';
            """))

        self.check(verify,
                   ("run() ? Result::Passed : Result::Failed", "run() ? Result::Passed : Result::Passed"),
                   ("run() ? Result::Passed : Result::Failed", "Result::Passed"),
                   ("catch (...) { return Result::Threw; }", "catch (int) { return Result::Threw; }"),
                   ("return Result::Threw;", "throw;"),
                   ("return Result::Threw;", "return Result::Failed;"),
                   ("result == Result::Passed", "result != Result::Failed"),
                   ("passed ? std::cout : std::cerr", "std::cout"),
                   ('"FAIL (unexpected exception)"', '"FAIL"'),
                   ('"native_world_session_observer: "', '"native_world_session_pump: "'))

    def test_both_attempts_precede_reporting_and_both_results_gate_exit(self):
        def verify(source):
            self.assertEqual(body(source, "int main()"), compact(
                MULTITICK + EDGES +
                'report("session_multitick", multitick); report("session_observer_edge", edges);' + EXIT
            ))

        self.check(verify,
                   (MULTITICK, ""),
                   (EDGES, ""),
                   (EDGES, EDGES + EDGES),
                   (EDGES, EDGES.replace("run_session_observer_edge_cases", "run_session_multitick_cases")),
                   (MULTITICK + "\n" + EDGES, EDGES + "\n" + MULTITICK),
                   (EDGES, "if (multitick != Result::Passed) { return EXIT_FAILURE; } " + EDGES),
                   (EDGES, EDGES.replace("attempt(", "multitick == Result::Passed ? attempt(").replace(");", ") : Result::Failed;")),
                   ('report("session_observer_edge", edges);', 'report("session_observer_edge", multitick);'),
                   ('report("session_observer_edge", edges);', 'report("session_multitick", edges);'),
                   (EXIT, "return edges == Result::Passed ? EXIT_SUCCESS : EXIT_FAILURE;"),
                   (EXIT, EXIT.replace("&&", "||")),
                   (EXIT, EXIT.replace("EXIT_FAILURE", "EXIT_SUCCESS")))

    def test_fixture_entry_points_and_seven_result_driver_are_disjoint(self):
        self.assertEqual(lf_blob(self.read(DRIVER)), "006ac740f857c8e15746d76a771b8b6dcc8f0ec8")
        for relative_path, entry, expected in FIXTURES:
            with self.subTest(fixture=relative_path):
                text = self.read(relative_path)
                self.assertEqual(lf_blob(text), expected)
                source = compact(text)
                self.assertEqual(source.count(compact(f"inline bool {entry}() {{")), 1)
                self.assertNotIn(compact("int main("), source)
        seven = self.read(SEVEN)
        self.assertEqual(lf_blob(seven), "a72bbc8cb9fef07dfcbb294ccf2e6d773f4526cf")
        seven_main = body(compact(seven), "int main()")
        self.assertEqual(seven_main.count("=run_suite("), 7)
        for _, entry, _ in FIXTURES:
            self.assertNotIn(entry, seven_main)


def run(read=read_source):
    """Run the checks with a UTF-8 reader accepting workspace-relative paths."""
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ObserverDriverTests)
    for test in suite:
        test.read = read
    return unittest.TextTestRunner(verbosity=2).run(suite)


if __name__ == "__main__":
    unittest.main()
