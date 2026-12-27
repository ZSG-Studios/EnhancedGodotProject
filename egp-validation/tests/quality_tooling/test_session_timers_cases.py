"""Portable source controls for the combined Session timer result."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
FIXTURE = "session_timers_cases.h"
WRAPPER = "inline bool run_session_timers_cases()"
CHILDREN = ("session_timer", "session_timer_rejection", "session_timer_lifetime", "session_timer_limit")
RESULTS = ("normal", "rejection", "lifetime", "limit")
INCLUDES = tuple(f'#include "{child}_cases.h"' for child in CHILDREN)
CALLS = tuple(f"const bool {result} = invoke(::run_{child}_cases);"
              for result, child in zip(RESULTS, CHILDREN, strict=True))
CATCH = """catch (...) {
    if (!first) { first = std::current_exception(); }
    return false;
}"""
RETHROW = "if (first) { std::rethrow_exception(first); }"
OUTCOME = "return normal && rejection && lifetime && limit;"


class SessionTimersCasesTests(unittest.TestCase):
    def check_mutations(self, name, verify, *mutations):
        source = compact((NATIVE / name).read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(file=name, mutation=before, replacement=after):
                original, replacement = compact(before), compact(after)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def assert_wrapper(self, source):
        self.assertEqual(source, compact(
            "#pragma once " + " ".join(INCLUDES) + " #include <exception> " + WRAPPER + """
                {
                    std::exception_ptr first;
                    const auto invoke = [&first](bool (*run)()) {
                        try { return run(); }
            """ + CATCH + "}; " + " ".join((*CALLS, RETHROW, OUTCOME)) + " }"
        ))

    def test_four_children_are_called_independently_in_order_and_all_can_fail(self):
        mutations = []
        for previous, call, result in zip(CALLS[:-1], CALLS[1:], RESULTS[:-1], strict=True):
            mutations.extend((
                (f"{previous} {call}", f"{call} {previous}"),
                (call, call.replace("= invoke(", f"= {result} && invoke(")),
                (f"{previous} {call}", f"{previous} if (!{result}) {{ return false; }} {call}"),
            ))
        alternatives = ("session_timer_rejection", "session_timer_lifetime", "session_timer", "session_timer_lifetime")
        for child, call, result, other in zip(CHILDREN, CALLS, RESULTS, alternatives, strict=True):
            include = f'#include "{child}_cases.h"'
            mutations.extend((
                (include, ""),
                (include, include + "\n" + include),
                (call, ""),
                (call, f"{call} {call}"),
                (call, call.replace(f"::run_{child}_cases", f"::run_{other}_cases")),
                (call, call.replace("= invoke(", "= (invoke(").replace(");", "), true);")),
                (OUTCOME, OUTCOME.replace(result, "true")),
            ))
        mutations.extend((
            (f"{INCLUDES[0]} {INCLUDES[1]}", f"{INCLUDES[1]} {INCLUDES[0]}"),
            (OUTCOME, "return normal || rejection || lifetime;"),
            (OUTCOME, 'std::cout << "session_timers"; ' + OUTCOME),
        ))
        self.check_mutations(FIXTURE, self.assert_wrapper, *mutations)

    def test_exceptions_are_collected_and_first_is_rethrown_after_limit(self):
        self.check_mutations(
            FIXTURE, self.assert_wrapper,
            ("return run();", "run(); return true;"),
            ("catch (...) {", "catch (const std::exception &) {"),
            ("if (!first) {", "if (true) {"),
            ("first = std::current_exception();", "first = {};"),
            (CATCH, "catch (...) { throw; }"),
            (CATCH, CATCH.replace("return false;", "return true;")),
            (RETHROW, ""),
            (f"{CALLS[-1]} {RETHROW}", f"{RETHROW} {CALLS[-1]}"),
            (f"{CALLS[-2]} {CALLS[-1]} {RETHROW}", f"{RETHROW} {CALLS[-2]} {CALLS[-1]}"),
            (CALLS[-1], f"if (first) {{ return false; }} {CALLS[-1]}"),
            (CALLS[-1], f"first = {{}}; {CALLS[-1]}"),
            (CALLS[-1], "const bool limit = ::run_session_timer_limit_cases();"),
            (f"{RETHROW} {OUTCOME}", f"{OUTCOME} {RETHROW}"),
        )

    def test_each_child_exposes_the_exact_global_entry_and_required_result(self):
        for stem in CHILDREN:
            signature = f"inline bool run_{stem}_cases()"
            namespace = f"namespace egp::native_world_test::{stem}_cases"
            if stem == "session_timer_rejection":
                expected = "return egp::native_world_test::session_timer_rejection_cases::exercise();"
                mutation = (expected, "return true;")
            elif stem == "session_timer_limit":
                expected = "return egp::native_world_test::session_timer_limit_cases::run();"
                mutation = (expected, "return true;")
            else:
                namespace_alias = ""
                call = "egp::native_world_test::session_timer_cases::exercise"
                if stem == "session_timer_lifetime":
                    namespace_alias = "namespace cases = egp::native_world_test::session_timer_lifetime_cases;"
                    call = "cases::exercise"
                expected = (f"{namespace_alias} const bool serial = {call}(1); "
                            f"const bool parallel = {call}(2); return serial && parallel;")
                mutation = ("return serial && parallel;", "return serial;")

            def verify(source):
                self.assertEqual(source.count(compact(signature)), 1)
                self.assertNotIn(compact(signature), body(source, namespace))
                self.assertEqual(body(source, signature), compact(expected))

            self.check_mutations(
                f"{stem}_cases.h", verify,
                (signature, signature.replace("run_", "skip_", 1)),
                mutation,
            )


if __name__ == "__main__":
    unittest.main()
