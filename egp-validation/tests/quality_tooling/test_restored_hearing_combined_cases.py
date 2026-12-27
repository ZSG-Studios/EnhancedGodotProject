"""Portable source controls for combined restored-hearing dispatch."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "restored_hearing_combined_cases.h"
WRAPPER = "inline bool run_restored_hearing_combined_cases()"
ATTEMPT = "const auto attempt = [&](auto run)"
ISOLATED = "const auto isolated = [&](auto check)"
WITH_REGISTRY = "const auto with_registry = [&](auto check)"
CALLS = (
    "const bool forked = attempt(::run_restored_hearing_cases);",
    "const bool retry = isolated(cases::retry_and_isolation);",
    "const bool cursor = with_registry(cases::invalid_cursor);",
    "const bool graph = with_registry(cases::failed_dispatch);",
    "const bool order = attempt(::run_restored_hearing_order_cases);",
)
RETHROW = "if (failure) { std::rethrow_exception(failure); }"
OUTCOME = "return forked && retry && cursor && graph && order;"


class RestoredHearingCombinedCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                original, replacement = compact(before), compact(after)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def test_attempt_retains_first_exception_and_returns_normally_for_later_calls(self):
        def verify(source):
            wrapper = body(source, WRAPPER)
            self.assertTrue(wrapper.startswith(compact("""
                namespace cases = egp::native_world_test::restored_hearing_cases;
                namespace capture = egp::native_world_test::sequence_capture_cases;
                std::exception_ptr failure;
                const auto attempt = [&](auto run) {
            """)))
            self.assertEqual(body(wrapper, ATTEMPT), compact("""
                try { return run(); }
                catch (...) {
                    if (!failure) { failure = std::current_exception(); }
                    return false;
                }
            """))

        self.check_mutations(
            verify,
            ("std::exception_ptr failure; const auto attempt", "std::exception_ptr failure; if (failure) { return false; } const auto attempt"),
            ("const auto attempt = [&](auto run)", "const auto attempt = [=](auto run)"),
            ("return run();", "run(); return true;"),
            ("catch (...) {", "catch (const std::exception &) {"),
            ("if (!failure) {", "if (true) {"),
            ("failure = std::current_exception();", "failure = {};"),
            ("return false; } }; const auto isolated", "throw; } }; const auto isolated"),
        )

    def test_each_isolated_route_builds_a_real_image_and_stops_its_donor(self):
        def verify(source):
            wrapper = body(source, WRAPPER)
            self.assertEqual(body(wrapper, ISOLATED), compact("""
                return attempt([&] {
                    egp::Standalone donor;
                    if (!capture::launch(donor, capture::Route::Normal)) { return false; }
                    const auto image = donor.capture_sequences();
                    donor.stop();
                    return image && check(*image);
                });
            """))

        self.check_mutations(
            verify,
            ("return attempt([&] {", "return [&] {"),
            ("egp::Standalone donor;", "static egp::Standalone donor;"),
            ("capture::launch(donor, capture::Route::Normal)", "capture::launch(donor, capture::Route::Fail)"),
            ("const auto image = donor.capture_sequences();", "static const auto image = donor.capture_sequences();"),
            ("donor.stop();", ""),
            ("donor.stop();", "donor.stop(); donor.stop();"),
            ("donor.stop(); return image && check(*image);", "return image && check(*image); donor.stop();"),
            ("return image && check(*image);", "return !!image;"),
            ("return image && check(*image);", "return check(*image);"),
        )

    def test_cursor_and_graph_routes_get_an_independent_frozen_registry(self):
        def verify(source):
            self.assertEqual(body(body(source, WRAPPER), WITH_REGISTRY), compact("""
                return isolated([&](const egp::SequenceCapture &image) {
                    egp::TypeRegistry types;
                    return types.register_type(capture::marker) == egp::RegistrationResult::Added &&
                           types.register_type(capture::unused) == egp::RegistrationResult::Added &&
                           types.freeze() && check(types, image);
                });
            """))

        self.check_mutations(
            verify,
            ("egp::TypeRegistry types;", "static egp::TypeRegistry types;"),
            ("types.register_type(capture::marker) == egp::RegistrationResult::Added &&", ""),
            ("types.register_type(capture::unused) == egp::RegistrationResult::Added &&", ""),
            ("types.freeze() &&", ""),
            ("check(types, image)", "true"),
        )

    def test_all_five_routes_run_in_order_before_result_or_rethrow(self):
        def verify(source):
            self.assertEqual(source.count(compact(WRAPPER)), 1)
            self.assertTrue(source.startswith(compact("""
                #pragma once
                #include "restored_hearing_cases.h"
                #include "restored_hearing_order_cases.h"
                #include <exception>
            """ + WRAPPER)))
            wrapper = body(source, WRAPPER)
            prefix = compact("""
                namespace cases = egp::native_world_test::restored_hearing_cases;
                namespace capture = egp::native_world_test::sequence_capture_cases;
                std::exception_ptr failure;
            """)
            helpers = "".join(compact(signature) + "{" + body(wrapper, signature) + "};"
                              for signature in (ATTEMPT, ISOLATED, WITH_REGISTRY))
            self.assertEqual(wrapper, prefix + helpers + compact("".join((*CALLS, RETHROW, OUTCOME))))

        mutations = []
        for statement, result in zip(CALLS, ("forked", "retry", "cursor", "graph", "order"), strict=True):
            mutations.extend((
                (statement, ""),
                (statement, f"{statement} if (!{result}) {{ return false; }}"),
                (OUTCOME, OUTCOME.replace(result, "true")),
            ))
        mutations.extend((
            ('#include "restored_hearing_order_cases.h"', ""),
            (CALLS[1], "const bool retry = forked && isolated(cases::retry_and_isolation);"),
            (CALLS[2], "const bool cursor = with_registry(cases::failed_dispatch);"),
            (CALLS[4], "const bool order = ::run_restored_hearing_order_cases();"),
            (CALLS[4], f"{CALLS[4]} attempt(::run_restored_hearing_order_cases);"),
            (CALLS[4] + "\n" + RETHROW, RETHROW + "\n" + CALLS[4]),
            (RETHROW, "failure = {};"),
            (OUTCOME, f"failure = {{}}; {OUTCOME}"),
        ))
        self.check_mutations(verify, *mutations)


if __name__ == "__main__":
    unittest.main()
