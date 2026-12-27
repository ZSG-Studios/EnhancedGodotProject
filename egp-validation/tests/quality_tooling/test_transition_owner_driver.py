"""Offline contract for the independent Transition results."""

import unittest
from unittest.mock import patch

import test_native_world_graph as graph
import test_world_driver_contracts as contracts


SUITES = (
    "level_handoff", "clock_handoff", "shutdown", "reservation", "restored_transfer",
    "cell_recovery", "cell_move", "cell_resume", "cell_move_owner", "cell_save_proposal",
    "proposal_lifetime", "cell_move_successor", "successor_proposal", "cell_pose", "cell_pose_refusal",
    "cell_component", "cell_component_refusal", "cell_component_policy", "cell_component_survivor",
)
OWNER_ENTRY = '{ "cell_move_owner", ::run_cell_move_owner_cases },'
RESUME_ENTRY = '{ "cell_resume", ::run_cell_resume_cases },'
PROPOSAL_ENTRY = '{ "cell_save_proposal", ::run_cell_save_proposal_cases },'


class TransitionOwnerDriverTests(unittest.TestCase):
    def setUp(self):
        self.driver = graph.source(graph.FIXTURES / "transition.cpp")
        self.contract = contracts.WorldDriverContractTests()

    def assert_driver(self, source):
        with patch.dict(contracts.SUITES, transition=SUITES):
            self.contract.assert_aggregate("transition", source)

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
            return f'{{ "{label}", ::run_{suite}_cases }},'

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

    def test_every_suite_runs_after_failure_and_can_fail_the_driver(self):
        for suite in SUITES:
            wrapper = f"::run_{suite}_cases"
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

    def test_scalar_component_exceptions_cannot_be_reported_as_success(self):
        caught = 'result = "FAIL (unexpected exception)";'
        for suite in (
            "cell_component", "cell_component_refusal", "cell_component_policy", "cell_component_survivor",
        ):
            with self.subTest(suite=suite):
                wrapper = f"::run_{suite}_cases"
                self.reject_edits(self.driver, self.assert_driver, (
                    (caught, f'passed = suite.run == {wrapper}; result = passed ? "PASS" : "FAIL (unexpected exception)";'),
                ))
        self.reject_edits(self.driver, self.assert_driver, (
            (caught, 'result = "PASS";'),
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
