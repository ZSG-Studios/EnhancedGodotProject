"""Exact-pin receipt checks with synthetic envelopes for the A326 observations."""

import unittest

from test_world_extended_contracts import IMPORTS, PROFILE, WORLD, normalized_fixture
from test_world_parity_evidence import ATTACHED_LINE, PASS_LINE, REFERENCE_LINE
from test_world_receipts import bind
from world_receipt_contracts import EXACT_CONTRACT_VERSION, REVIEWED_CONTRACTS, WorldReceiptContract
from world_receipts import compare_target


REVISIONS = {
    "root": "057c321e6221e20d7b5c0dc2ab1304995eb1543f",
    "engine": "e20b5e4aa7502d26fb12b62228346c1a8720287a",
    "gde": "e1002b81cb30532a1c82578c95a908f4df1e7415",
}
PIN = (REVISIONS["root"], REVISIONS["engine"], REVISIONS["gde"])
EXTENDED = "egp-world-extended"
PARITY = "egp-world-parity"
CONTRACTS = {
    EXTENDED: WorldReceiptContract(
        compile_sources=frozenset(
            [f"{WORLD}{unit}.cpp" for unit in ("world", "scheduler", "type_registry", "query", "lifecycle")]
            + ["egp-validation/tests/native_world/extended.cpp"]
        ),
        stdout_lines=tuple(
            f"native_world_extended: {suite}: PASS" for suite in ("registry", "query", "lifecycle", "oracle")
        ),
        imports=IMPORTS,
    ),
    PARITY: WorldReceiptContract(
        compile_sources=frozenset(
            [f"{WORLD}{unit}.cpp" for unit in ("lifecycle", "world", "scheduler")]
            + ["egp-validation/tests/native_world/parity.cpp"]
        ),
        # A326 reported the same three literal lines as the original measured fixture.
        stdout_lines=(ATTACHED_LINE, REFERENCE_LINE, PASS_LINE),
        imports=IMPORTS,
    ),
}


class WorldOracleContractTests(unittest.TestCase):
    def compare(self, receipt, requested=REVISIONS, observed=REVISIONS):
        raw, identity = bind(receipt, observed)
        return compare_target(
            receipt["target"], requested, raw, identity, contract_version=EXACT_CONTRACT_VERSION,
        )

    def assert_incomplete(self, receipt, reason, **pins):
        self.assertEqual(self.compare(receipt, **pins), {"status": "incomplete", "differences": [reason]})

    def test_both_exact_contracts_accept_complete_fixtures(self):
        for target, expected in CONTRACTS.items():
            with self.subTest(target=target):
                self.assertEqual(REVIEWED_CONTRACTS[target, PROFILE, PIN], expected)
                self.assertEqual(
                    self.compare(normalized_fixture(target, expected)),
                    {"status": "fresh", "differences": []},
                )

    def test_requires_exact_labels_and_line_order(self):
        for target, expected in CONTRACTS.items():
            receipt = normalized_fixture(target, expected)
            lines = list(expected.stdout_lines)
            for changed in (
                [lines[-1]],
                list(reversed(lines)),
                [*lines[:-1], lines[-1].replace("PASS", "FAIL")],
                [*lines, lines[-1]],
            ):
                with self.subTest(target=target, stdout=changed):
                    self.assert_incomplete({**receipt, "stdout_lines": changed}, "stdout_mismatch")

    def test_parity_requires_each_of_the_ten_literal_values(self):
        receipt = normalized_fixture(PARITY, CONTRACTS[PARITY])
        values = receipt["stdout_lines"]
        for line_index, count in ((0, 3), (1, 7)):
            prefix, numbers = values[line_index].split(" hashes ", 1)
            original = numbers.split()
            self.assertEqual(len(original), count)
            for index, number in enumerate(original):
                for replacement in ([], [str(int(number) - 1)]):
                    with self.subTest(line=line_index, field=index, replacement=replacement):
                        fields = [*original[:index], *replacement, *original[index + 1:]]
                        stdout = values.copy()
                        stdout[line_index] = f"{prefix} hashes {' '.join(fields)}"
                        self.assert_incomplete({**receipt, "stdout_lines": stdout}, "stdout_mismatch")

    def test_requires_exact_sources_empty_stderr_and_imports(self):
        for target, expected in CONTRACTS.items():
            for path in expected.compile_sources:
                with self.subTest(target=target, omitted=path):
                    receipt = normalized_fixture(target, expected)
                    del receipt["compile_flags"][path]
                    self.assert_incomplete(receipt, "compile_sources_mismatch")
            receipt = normalized_fixture(target, expected)
            with self.subTest(target=target):
                self.assert_incomplete({**receipt, "imports": receipt["imports"][:-1]}, "imports_mismatch")
                del receipt["stderr_lines"]
                self.assert_incomplete(receipt, "stderr_missing_or_nonempty")

    def test_wrong_requested_and_observed_child_or_root_are_rejected(self):
        for target, expected in CONTRACTS.items():
            receipt = normalized_fixture(target, expected)
            for repository in REVISIONS:
                with self.subTest(target=target, repository=repository):
                    wrong = {**REVISIONS, repository: "1" * 40}
                    self.assert_incomplete(receipt, "source_pin_unreviewed", requested=wrong, observed=wrong)
                    self.assert_incomplete(receipt, "revision_mismatch", observed=wrong)


if __name__ == "__main__":
    unittest.main()
