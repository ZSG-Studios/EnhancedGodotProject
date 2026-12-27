"""Offline contract for the independent Transition results."""

import re
import unittest

import test_native_world_graph as graph
import test_world_driver_contracts as contracts


ORIGINAL_SUITES = (
    "level_handoff", "clock_handoff", "shutdown", "reservation", "restored_transfer",
    "cell_recovery", "cell_move", "cell_resume", "cell_move_owner", "cell_save_proposal",
    "proposal_lifetime", "cell_move_successor", "successor_proposal", "cell_pose", "cell_pose_refusal",
    "cell_component", "cell_component_refusal", "cell_component_policy", "cell_component_survivor",
    "cell_tag_resume", "cell_tag_dormant",
)
TERRAIN_SUITES = ("terrain_transition", "terrain_resume")
MOVE_VALUE_SUITE = "cell_move_value"
SAVE_SUITES = ("save_reconstruct", "save_reconstruct_negative", "save_duration")
SUITES = (*ORIGINAL_SUITES, *TERRAIN_SUITES, MOVE_VALUE_SUITE, *SAVE_SUITES)
OWNER_ENTRY = '{ "cell_move_owner", ::run_cell_move_owner_cases },'
RESUME_ENTRY = '{ "cell_resume", ::run_cell_resume_cases },'
PROPOSAL_ENTRY = '{ "cell_save_proposal", ::run_cell_save_proposal_cases },'


def suite_pointer(suite):
    return "run_dormant_recovery" if suite == "cell_tag_dormant" else f"::run_{suite}_cases"


class TransitionOwnerDriverTests(unittest.TestCase):
    def setUp(self):
        self.driver = graph.source(graph.FIXTURES / "transition.cpp")
        self.contract = contracts.WorldDriverContractTests()

    def assert_driver(self, source):
        source = contracts.without_comments(source)
        self.assertNotRegex(source, r"(?m)^\s*#\s*(?:if|ifdef|ifndef|elif|else)\b")
        includes = (*ORIGINAL_SUITES, "cell_resume_continuity", *TERRAIN_SUITES, MOVE_VALUE_SUITE, *SAVE_SUITES)
        self.assertEqual(re.findall(graph.CPP_INCLUDE, source, re.M),
                         [f"{suite}_cases.h" for suite in includes])
        table = re.search(r"constexpr Suite suites\[\]\s*=\s*\{(.*?)\};", source, re.S)
        self.assertIsNotNone(table)
        expected = "".join(f'{{ "{suite}", {suite_pointer(suite)} }},' for suite in SUITES)
        self.assertEqual(contracts.tokens(table[1]), contracts.tokens(expected))
        branches = "::run_cell_tag_dormant_cases, ::run_cell_resume_continuity_cases,"
        self.contract.assert_body(source, "run_dormant_recovery", f"""
            bool passed = true;
            std::exception_ptr first_exception;
            bool (*const cases[])() = {{ {branches} }};
            for (auto run_case : cases) {{
                try {{
                    if (!run_case()) {{
                        passed = false;
                    }}
                }} catch (...) {{
                    if (!first_exception) {{
                        first_exception = std::current_exception();
                    }}
                }}
            }}
            if (first_exception) {{
                std::rethrow_exception(first_exception);
            }}
            return passed;
        """)
        self.contract.assert_body(source, "main", r"""
            bool all_passed = true;
            for (const Suite &suite : suites) {
                bool passed = false;
                const char *result;
                try {
                    passed = suite.run();
                    result = passed ? "PASS" : "FAIL";
                } catch (...) {
                    result = "FAIL (unexpected exception)";
                }
                std::cout << "native_world_transition: " << suite.name << ": " << result << '\n';
                all_passed = all_passed && passed;
            }
            return all_passed ? 0 : 1;
        """)

    def reject_edits(self, source, check, edits):
        check(source)
        for before, after in edits:
            with self.subTest(replacement=after):
                self.assertEqual(source.count(before), 1)
                with self.assertRaises(AssertionError):
                    check(source.replace(before, after, 1))

    def test_owner_is_the_ninth_independent_table_entry(self):
        adjacent = f"{RESUME_ENTRY}\n\t{OWNER_ENTRY}"
        header = '#include "cell_move_owner_cases.h"'
        self.reject_edits(self.driver, self.assert_driver, (
            (OWNER_ENTRY, ""),
            (OWNER_ENTRY, OWNER_ENTRY + "\n\t" + OWNER_ENTRY),
            (OWNER_ENTRY, OWNER_ENTRY.replace("::run_cell_move_owner_cases", "::run_cell_resume_cases")),
            (adjacent, f"{OWNER_ENTRY}\n\t{RESUME_ENTRY}"),
            (header, ""),
        ))

    def test_proposal_is_the_tenth_independent_table_entry(self):
        adjacent = f"{OWNER_ENTRY}\n\t{PROPOSAL_ENTRY}"
        swapped_labels = adjacent.replace(
            '"cell_move_owner"', '"cell_save_proposal"', 1,
        ).replace(
            PROPOSAL_ENTRY, PROPOSAL_ENTRY.replace('"cell_save_proposal"', '"cell_move_owner"'), 1,
        )
        self.reject_edits(self.driver, self.assert_driver, (
            (PROPOSAL_ENTRY, ""),
            (PROPOSAL_ENTRY, PROPOSAL_ENTRY + "\n\t" + PROPOSAL_ENTRY),
            (adjacent, f"{PROPOSAL_ENTRY}\n\t{OWNER_ENTRY}"),
            (adjacent, swapped_labels),
            ('#include "cell_save_proposal_cases.h"', ""),
        ))

    def test_followup_results_are_independent_and_in_order(self):
        def entry(label, suite):
            return f'{{ "{label}", {suite_pointer(suite)} }},'

        for previous, suite in (
            ("cell_save_proposal", "proposal_lifetime"),
            ("proposal_lifetime", "cell_move_successor"),
            ("cell_move_successor", "successor_proposal"),
            ("successor_proposal", "cell_pose"),
            ("cell_pose", "cell_pose_refusal"),
            ("cell_pose_refusal", "cell_component"),
            ("cell_component", "cell_component_refusal"),
            ("cell_component_refusal", "cell_component_policy"),
            ("cell_component_policy", "cell_component_survivor"),
            ("cell_component_survivor", "cell_tag_resume"),
            ("cell_tag_resume", "cell_tag_dormant"),
            ("cell_tag_dormant", "terrain_transition"),
            ("terrain_transition", "terrain_resume"),
            ("terrain_resume", MOVE_VALUE_SUITE),
            *zip((MOVE_VALUE_SUITE, *SAVE_SUITES[:-1]), SAVE_SUITES),
        ):
            with self.subTest(suite=suite):
                before, current = entry(previous, previous), entry(suite, suite)
                adjacent = f"{before}\n\t{current}"
                swapped_labels = f"{entry(suite, previous)}\n\t{entry(previous, suite)}"
                self.reject_edits(self.driver, self.assert_driver, (
                    (current, ""),
                    (current, current + "\n\t" + current),
                    (adjacent, f"{current}\n\t{before}"),
                    (adjacent, swapped_labels),
                    (f'#include "{suite}_cases.h"', ""),
                ))

    def test_terrain_callbacks_and_include_tail_are_exact(self):
        fresh, resume = TERRAIN_SUITES
        fresh_header = f'#include "{fresh}_cases.h"'
        resume_header = f'#include "{resume}_cases.h"'
        tail = f"{fresh_header}\n{resume_header}"
        edits = [
            (tail, f"{resume_header}\n{fresh_header}"),
            (resume_header, f"{resume_header}\n{resume_header}"),
            (resume_header, f"// {resume_header}"),
        ]
        for suite, wrong in ((fresh, resume), (resume, fresh)):
            entry = f'{{ "{suite}", {suite_pointer(suite)} }},'
            edits.append((entry, entry.replace(suite_pointer(suite), suite_pointer(wrong))))
        self.reject_edits(self.driver, self.assert_driver, edits)

    def test_move_value_cannot_hide_inside_a_shortened_terrain_tail(self):
        header = '#include "cell_move_value_cases.h"'
        terrain_header = '#include "terrain_resume_cases.h"'
        value = '{ "cell_move_value", ::run_cell_move_value_cases },'
        terrain = '{ "terrain_resume", ::run_terrain_resume_cases },'
        self.assert_driver(self.driver)
        shortened = self.driver.replace(header + "\n", "", 1).replace("\t" + value + "\n", "", 1)
        self.assertNotEqual(shortened, self.driver)
        with self.assertRaises(AssertionError):
            self.assert_driver(shortened)
        self.reject_edits(self.driver, self.assert_driver, (
            (header, f"// {header}"),
            (header, f"{header}\n{header}"),
            (f"{terrain_header}\n{header}", f"{header}\n{terrain_header}"),
            (value, value.replace("::run_cell_move_value_cases", "::run_terrain_resume_cases")),
            (terrain, terrain.replace("::run_terrain_resume_cases", "::run_cell_move_value_cases")),
            ("bool passed = false;", "if (suite.run == ::run_cell_move_value_cases) { break; } bool passed = false;"),
            ("all_passed = all_passed && passed;", "if (!passed) { return 1; }"),
        ))

    def test_save_suffix_is_required_without_gating_later_attempts(self):
        self.assert_driver(self.driver)
        shortened = self.driver
        for suite in SAVE_SUITES:
            header = f'#include "{suite}_cases.h"'
            entry = f'{{ "{suite}", {suite_pointer(suite)} }},'
            shortened = shortened.replace(header + "\n", "", 1).replace("\t" + entry + "\n", "", 1)
            self.reject_edits(self.driver, self.assert_driver, (
                (header, f"{header}\n{header}"),
                (entry, entry.replace(suite_pointer(suite), suite_pointer(MOVE_VALUE_SUITE))),
            ))
        with self.assertRaises(AssertionError):
            self.assert_driver(shortened)
        caught = 'result = "FAIL (unexpected exception)";'
        self.reject_edits(self.driver, self.assert_driver, (
            (caught, "throw;"),
            (caught, "return 1;"),
            ("all_passed = all_passed && passed;", "if (!passed) { break; }"),
        ))

    def test_every_suite_runs_after_failure_and_can_fail_the_driver(self):
        for suite in SUITES:
            wrapper = suite_pointer(suite)
            with self.subTest(suite=suite):
                self.reject_edits(self.driver, self.assert_driver, (
                    (
                        "passed = suite.run();",
                        f"passed = (suite.run != {wrapper} || all_passed) && suite.run();",
                    ),
                    (
                        "all_passed = all_passed && passed;",
                        f"all_passed = all_passed && (suite.run == {wrapper} || passed);",
                    ),
                    ("bool passed = false;", f"bool passed = suite.run == {wrapper};"),
                ))
        self.reject_edits(self.driver, self.assert_driver, (
            ("return all_passed ? 0 : 1;", "return 0;"),
        ))

    def test_late_exceptions_cannot_be_reported_as_success(self):
        caught = 'result = "FAIL (unexpected exception)";'
        for suite in (
            "cell_component", "cell_component_refusal", "cell_component_policy", "cell_component_survivor",
            "cell_tag_resume", "cell_tag_dormant", *TERRAIN_SUITES, MOVE_VALUE_SUITE, *SAVE_SUITES,
        ):
            with self.subTest(suite=suite):
                wrapper = suite_pointer(suite)
                self.reject_edits(self.driver, self.assert_driver, (
                    (caught, f'passed = suite.run == {wrapper}; result = passed ? "PASS" : "FAIL (unexpected exception)";'),
                ))
        self.reject_edits(self.driver, self.assert_driver, (
            (caught, 'result = "PASS";'),
        ))

    def test_dormant_group_requires_both_branches_even_after_failure(self):
        dormant = "::run_cell_tag_dormant_cases,"
        continuity = "::run_cell_resume_continuity_cases,"
        ordered = f"{dormant}\n\t\t{continuity}"
        self.reject_edits(self.driver, self.assert_driver, (
            (dormant, ""),
            (continuity, ""),
            (continuity, continuity + continuity),
            (ordered, f"{continuity}\n\t\t{dormant}"),
            ("if (!run_case())", "if (passed && !run_case())"),
            ("passed = false;\n\t\t\t}", "passed = true;\n\t\t\t}"),
            ("first_exception = std::current_exception();", "return false;"),
            ("std::rethrow_exception(first_exception);", "return passed;"),
            ('{ "cell_tag_dormant", run_dormant_recovery },', '{ "cell_tag_dormant", ::run_cell_tag_dormant_cases },'),
            ('#include "cell_resume_continuity_cases.h"', ""),
        ))

    def test_owner_and_latest_wrappers_return_their_fixture_results(self):
        for suite, implementation in (
            ("cell_move_owner", "exercise"),
            ("cell_save_proposal", "run"),
            ("proposal_lifetime", "detached_proposal_lifetime"),
            ("cell_move_successor", "run"),
            ("successor_proposal", "run"),
            ("cell_pose", "run"),
            ("cell_component", "run"),
            ("cell_component_refusal", "run"),
            ("cell_component_policy", "run"),
            ("terrain_transition", "exercise"),
            (MOVE_VALUE_SUITE, "run"),
        ):
            with self.subTest(suite=suite):
                source = graph.cpp(graph.FIXTURES / f"{suite}_cases.h")
                call = f"egp::native_world_test::{suite}_cases::{implementation}();"
                expected = f"return {call}"

                def check(code):
                    self.contract.assert_body(code, f"run_{suite}_cases", expected)

                self.reject_edits(source, check, (
                    (expected, f"{call} return true;"),
                ))

    def test_terrain_resume_wrapper_attempts_and_requires_all_four_paths(self):
        source = graph.source(graph.FIXTURES / "terrain_resume_cases.h")
        attempts = (
            "const bool plain = cases::exercise(false, false);",
            "const bool bound = cases::exercise(true, false);",
            "const bool plain_linked = cases::exercise(false, true);",
            "const bool bound_linked = cases::exercise(true, true);",
        )
        outcome = "return plain && bound && plain_linked && bound_linked;"

        def check(code):
            self.contract.assert_body(
                contracts.without_comments(code),
                "run_terrain_resume_cases",
                "namespace cases = egp::native_world_test::terrain_resume_cases; "
                + " ".join((*attempts, outcome)),
            )

        self.reject_edits(source, check, (
            *((attempt, "") for attempt in attempts),
            (attempts[-1], attempts[-1].replace("= cases", "= plain_linked && cases")),
            (attempts[-1], attempts[-1].replace("(true, true)", "(false, true)")),
            (outcome, "return plain && bound && plain_linked;"),
        ))

    def test_pose_refusal_wrapper_evaluates_and_requires_all_four_groups(self):
        source = graph.cpp(graph.FIXTURES / "cell_pose_refusal_cases.h")

        def check(code):
            self.contract.assert_body(code, "run_cell_pose_refusal_cases", """
                namespace cases = egp::native_world_test::cell_pose_refusal_cases;
                egp::TypeRegistry types;
                auto clock = egp::FixedStep::from_completed(10, 2, 7);
                if (!clock || types.register_type(cases::base::marker) != egp::RegistrationResult::Added || !types.freeze()) {
                    return false;
                }
                const bool hierarchy = cases::hierarchy(types, *clock);
                const bool payload = cases::root_payload(types, *clock);
                const bool pending = cases::pending_work(types, *clock);
                const bool barrier = cases::open_tick(types, *clock);
                return hierarchy && payload && pending && barrier;
            """)

        self.reject_edits(source, check, (
            ("&& payload && pending && barrier;", "&& pending && barrier;"),
            ("&& payload && pending && barrier;", "&& payload && barrier;"),
            ("&& payload && pending && barrier;", "&& payload && pending;"),
            ("return hierarchy &&", "return true &&"),
            ("const bool barrier = cases::open_tick(types, *clock);",
             "const bool barrier = pending && cases::open_tick(types, *clock);"),
            ("const bool barrier = cases::open_tick(types, *clock);",
             "const bool barrier = cases::pending_work(types, *clock);"),
        ))

    def test_survivor_wrapper_runs_and_requires_both_cleanup_branches(self):
        source = graph.source(graph.FIXTURES / "cell_component_survivor_cases.h")
        exercise = "egp::native_world_test::cell_component_survivor_cases::exercise"
        refusal = f"const bool refusal = {exercise}(true);"
        success = f"const bool success = {exercise}(false);"
        required = "return refusal && success;"

        def check(code):
            self.contract.assert_body(
                contracts.without_comments(code),
                "run_cell_component_survivor_cases",
                f"{refusal} {success} {required}",
            )

        self.reject_edits(source, check, (
            (refusal, f"// {refusal}"),
            (success, ""),
            (success, success + "\n\t" + success),
            (f"{refusal}\n\t{success}", f"{success}\n\t{refusal}"),
            (success, f"const bool success = refusal && {exercise}(false);"),
            (success, success.replace("(false)", "(true)")),
            (required, "return refusal;"),
            (required, "return success;"),
        ))

    def test_survivor_exercise_requires_direct_and_restored_reentry(self):
        source = graph.source(graph.FIXTURES / "cell_component_survivor_cases.h")
        direct = "reenter(donor, *saved, check_refusal)"
        restored = "reenter(receiver, *saved, check_refusal)"

        def check(code):
            body = graph.NativeWorldGraphTests().function(contracts.without_comments(code), "exercise")
            actual = " ".join(contracts.tokens(body))
            donor_scope_end = contracts.tokens(
                f"if (!{direct}) {{ return false; }} }} TypeRegistry types;"
            )
            receiver_publication = contracts.tokens(f"""
                LevelTransition receiver(types, *clock);
                const auto publication = receiver.prepare_resume(saved->proof);
                return publication && receiver.publish(publication) && receiver.world() &&
                    receiver.world()->epoch() != saved->west_owner.epoch &&
                    !receiver.world()->alive(saved->west_owner) && {restored};
            """)
            self.assertIn(" ".join(donor_scope_end), actual)
            self.assertTrue(actual.endswith(" ".join(receiver_publication)))
            self.assertEqual(contracts.tokens(body).count("reenter"), 2)

        self.reject_edits(source, check, (
            (direct, "true"),
            (direct, f"{direct} && false"),
            (direct, direct.replace("check_refusal", "false")),
            (restored, "true"),
            (restored, f"{restored} || true"),
            (restored, f"{restored} && {restored}"),
            (restored, restored.replace("receiver", "donor")),
            (restored, restored.replace("check_refusal", "true")),
            ("receiver.publish(publication)", "true"),
        ))


    def test_tag_resume_requires_both_reentries_and_configured_empty_recovery(self):
        source = graph.source(graph.FIXTURES / "cell_tag_resume_cases.h")
        tags_only = "const bool tags_only = cases::round_trip(false);"
        with_scalar = "const bool with_scalar = cases::round_trip(true);"
        empty_header = '#include "cell_tag_empty_cases.h"'
        empty = "const bool empty = ::run_cell_tag_empty_cases();"
        outcome = "return tags_only && with_scalar && empty;"
        direct = "if (!direct(scalar, saved) || !saved) { return false; }"
        restored = "!receiver.world()->alive(saved->west_owner) && reenter(receiver, *saved, scalar, false)"

        def check(code):
            code = contracts.without_comments(code)
            includes = re.findall(graph.CPP_INCLUDE, code, re.M)
            self.assertEqual(includes.count("cell_tag_empty_cases.h"), 1, "configured-empty fixture include")
            self.contract.assert_body(code, "run_cell_tag_resume_cases", f"""
                namespace cases = egp::native_world_test::cell_tag_resume_cases;
                {tags_only} {with_scalar} {empty} {outcome}
            """)
            function = graph.NativeWorldGraphTests().function(code, "round_trip")
            body = " ".join(contracts.tokens(function))
            for required in (direct, restored):
                self.assertIn(" ".join(contracts.tokens(required)), body)

        self.reject_edits(source, check, (
            (tags_only, f"// {tags_only}"),
            (with_scalar, ""),
            (with_scalar, with_scalar.replace("= cases", "= tags_only && cases")),
            (with_scalar, with_scalar.replace("true", "false")),
            (empty_header, ""),
            (empty_header, f"{empty_header}\n{empty_header}"),
            (empty, ""),
            (empty, f"// {empty}"),
            (empty, empty + "\n\t" + empty),
            (empty, "const bool empty = true;"),
            (empty, empty.replace("= ::", "= with_scalar && ::")),
            (f"{with_scalar}\n\t{empty}", f"{empty}\n\t{with_scalar}"),
            (outcome, "return tags_only && with_scalar;"),
            (outcome, "return tags_only && empty;"),
            (outcome, "return with_scalar && empty;"),
            (outcome, "return tags_only;"),
            (outcome, "return with_scalar;"),
            ("!direct(scalar, saved)", "false"),
            ("reenter(receiver, *saved, scalar, false)", "true"),
        ))

    def test_dormant_tag_requires_save_restore_and_both_cell_activations(self):
        source = graph.source(graph.FIXTURES / "cell_tag_dormant_cases.h")
        first = "!level.activate_for_resume_with_tags(epoch, east, first)"
        last = "!level.activate_for_resume_with_tags(epoch, north, last)"
        outcome = "return saved && cases::restart(*saved);"

        def check(code):
            code = contracts.without_comments(code)
            self.contract.assert_body(code, "run_cell_tag_dormant_cases", f"""
                namespace cases = egp::native_world_test::cell_tag_dormant_cases;
                const auto saved = cases::save();
                {outcome}
            """)
            function = graph.NativeWorldGraphTests().function(code, "restart")
            body = " ".join(contracts.tokens(function))
            for required in (
                f"if ({first} || !level.capture_resume()",
                f"|| {last}) {{ return false; }}",
                "return level.capture() == saved.complete && level.capture_resume()",
            ):
                self.assertIn(" ".join(contracts.tokens(required)), body)

        self.reject_edits(source, check, (
            ("const auto saved = cases::save();", "// const auto saved = cases::save();"),
            (outcome, "return saved.has_value();"),
            (outcome, "return cases::restart(*saved);"),
            (first, "false"),
            (last, "false"),
            (last, last.replace("north", "east")),
            ("return level.capture() == saved.complete &&", "return"),
        ))
