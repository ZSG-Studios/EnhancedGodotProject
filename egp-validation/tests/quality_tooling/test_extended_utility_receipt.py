"""Portable controls for the unreviewed Extended utility receipt shape."""

import unittest

from test_world_extended_contracts import normalized_fixture
from test_world_oracle_contracts import CONTRACTS, EXTENDED, REVISIONS as HISTORICAL_REVISIONS
from test_world_receipts import bind, fixture
from world_receipt_contracts import EXACT_CONTRACT_VERSION
from world_receipts import compare_target


UNREVIEWED_REVISIONS = {"root": "1" * 40, "engine": "2" * 40, "gde": "3" * 40}
UTILITY_MARKER = "native_world_extended: utility_selection: PASS"


class ExtendedUtilityReceiptTests(unittest.TestCase):
    def test_historical_exact_pin_still_accepts_four_markers(self):
        historical = normalized_fixture(EXTENDED, CONTRACTS[EXTENDED])
        self.assertEqual(len(historical["stdout_lines"]), 4)
        self.assertEqual(
            compare_target(
                EXTENDED, HISTORICAL_REVISIONS, *bind(historical, HISTORICAL_REVISIONS),
                contract_version=EXACT_CONTRACT_VERSION,
            ),
            {"status": "fresh", "differences": []},
        )

    def test_exact_version_rejects_both_complete_shapes_at_an_unreviewed_pin(self):
        four = normalized_fixture(EXTENDED, CONTRACTS[EXTENDED])
        five = {**four, "stdout_lines": [*four["stdout_lines"], UTILITY_MARKER]}
        for receipt in (four, five):
            with self.subTest(markers=len(receipt["stdout_lines"])):
                self.assertEqual(
                    compare_target(
                        EXTENDED, UNREVIEWED_REVISIONS, *bind(receipt, UNREVIEWED_REVISIONS),
                        contract_version=EXACT_CONTRACT_VERSION,
                    ),
                    {"status": "incomplete", "differences": ["source_pin_unreviewed"]},
                )

    def test_default_comparison_only_recognizes_the_legacy_shape(self):
        four = fixture(EXTENDED)
        five = {**four, "stdout_lines": [*four["stdout_lines"], UTILITY_MARKER]}
        self.assertEqual(
            compare_target(EXTENDED, UNREVIEWED_REVISIONS, *bind(four, UNREVIEWED_REVISIONS)),
            {"status": "fresh", "differences": []},
        )
        self.assertEqual(
            compare_target(EXTENDED, UNREVIEWED_REVISIONS, *bind(five, UNREVIEWED_REVISIONS)),
            {"status": "incomplete", "differences": ["stdout_mismatch"]},
        )
