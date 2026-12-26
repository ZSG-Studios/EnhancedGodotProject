"""Offline contract for the independent Transition results."""

import unittest
from unittest.mock import patch

import test_native_world_graph as graph
import test_world_driver_contracts as contracts


SUITES = (
    "level_handoff", "clock_handoff", "shutdown", "reservation", "restored_transfer",
    "cell_recovery", "cell_move", "cell_resume", "cell_move_owner", "cell_save_proposal",
    "proposal_lifetime", "cell_move_successor", "successor_proposal",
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

    def test_lifetime_successor_and_successor_proposal_are_the_last_three_entries(self):
        def entry(label, suite):
            return f'{{ "{label}", ::run_{suite}_cases }},'

        for previous, suite in (
            ("cell_save_proposal", "proposal_lifetime"),
            ("proposal_lifetime", "cell_move_successor"),
            ("cell_move_successor", "successor_proposal"),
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

    def test_owner_and_latest_wrappers_return_their_fixture_results(self):
        for suite, implementation in (
            ("cell_move_owner", "exercise"),
            ("cell_save_proposal", "run"),
            ("proposal_lifetime", "detached_proposal_lifetime"),
            ("cell_move_successor", "run"),
            ("successor_proposal", "run"),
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
