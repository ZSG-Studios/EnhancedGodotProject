"""Exact discard and editor-input receipt checks with synthetic envelopes."""

import unittest

from test_world_extended_contracts import IMPORTS, PROFILE, WORLD, expected_contract, normalized_fixture
from test_world_receipts import bind
from world_receipt_contracts import EXACT_CONTRACT_VERSION, REVIEWED_CONTRACTS, WorldReceiptContract
from world_receipts import compare_target


REVISIONS = {
    "root": "8dc7ba9183da12f2c2e4b2e16a0d847f87afc8ed",
    "engine": "5f0e9ce325174daa85ce0b60cd190cf490e4cabc",
    "gde": "e1002b81cb30532a1c82578c95a908f4df1e7415",
}
EARLIER_SESSION = {
    **REVISIONS,
    "root": "64cd7c67e8a88888229e0b0304e0861b85b2445d",
    "engine": "c5c8bbfd3ec6368e94800a89c17fa9756c54f4ce",
}
PIN = (REVISIONS["root"], REVISIONS["engine"], REVISIONS["gde"])
DISCARD = "egp-world-discard"
EDITOR_INPUT = "egp-world-editor-input"
MIGRATIONS = ("field_migration.cpp", "document_migration.cpp")
CONTRACTS = {
    DISCARD: expected_contract(
        "authoring_discard",
        ("documents", "document_history", "field_migration", "document_migration", "inspector"),
        ("authoring_discard", "authoring_discard_rejection", "authoring_discard_panel", "authoring_budget"),
    ),
    EDITOR_INPUT: WorldReceiptContract(
        compile_sources=frozenset(
            [f"{WORLD}{stem}.cpp" for stem in (
                "world", "documents", "document_history", "field_migration", "document_migration",
                "play_session", "inspector", "hierarchy", "manipulation", "query", "change_set",
                "transform", "presentation", "viewport_selection", "viewport_controller",
                "editor_session", "multi_edit",
            )] + ["egp-validation/tests/native_world/editor_input.cpp"]
        ),
        stdout_lines=tuple(
            f"native_world_editor_input: {suite}: PASS"
            for suite in ("editor_session", "manipulation", "viewport_controller", "frame_delivery", "multi_edit")
        ),
        imports=IMPORTS,
    ),
}


class WorldSessionContractTests(unittest.TestCase):
    def compare(self, receipt, requested=REVISIONS, observed=REVISIONS):
        raw, identity = bind(receipt, observed)
        return compare_target(
            receipt["target"], requested, raw, identity, contract_version=EXACT_CONTRACT_VERSION,
        )

    def assert_incomplete(self, receipt, reason, **pins):
        self.assertEqual(self.compare(receipt, **pins), {"status": "incomplete", "differences": [reason]})

    def test_exact_closures_and_observed_stdout_are_accepted(self):
        for target, expected in CONTRACTS.items():
            with self.subTest(target=target):
                self.assertEqual(REVIEWED_CONTRACTS[target, PROFILE, PIN], expected)
                self.assertEqual(
                    self.compare(normalized_fixture(target, expected)),
                    {"status": "fresh", "differences": []},
                )

    def test_rejects_earlier_editor_input_with_the_same_five_markers(self):
        receipt = normalized_fixture(EDITOR_INPUT, CONTRACTS[EDITOR_INPUT])
        for migration in MIGRATIONS:
            del receipt["compile_flags"][f"{WORLD}{migration}"]
        self.assertEqual(len(receipt["compile_flags"]), 16)
        self.assert_incomplete(receipt, "revision_mismatch", observed=EARLIER_SESSION)
        self.assert_incomplete(
            receipt, "source_pin_unreviewed", requested=EARLIER_SESSION, observed=EARLIER_SESSION,
        )
        self.assert_incomplete(receipt, "compile_sources_mismatch")

    def test_rejects_missing_migrations_archive_units_and_wrong_paths(self):
        for target, filenames in (
            (DISCARD, (*MIGRATIONS, "world.cpp", "scheduler.cpp")),
            (EDITOR_INPUT, MIGRATIONS),
        ):
            for filename in filenames:
                with self.subTest(target=target, filename=filename):
                    receipt = normalized_fixture(target, CONTRACTS[target])
                    flags = receipt["compile_flags"].pop(f"{WORLD}{filename}")
                    self.assert_incomplete(receipt, "compile_sources_mismatch")
                    receipt["compile_flags"][filename] = flags
                    self.assert_incomplete(receipt, "compile_sources_mismatch")

    def test_rejects_reordered_omitted_and_invented_top_level_markers(self):
        for target, expected in CONTRACTS.items():
            receipt = normalized_fixture(target, expected)
            lines = receipt["stdout_lines"]
            for changed in (
                list(reversed(lines)), lines[:-1], [*lines, lines[-1]],
                [*lines, "native_world_editor_input: authoring_session_discard: PASS"],
            ):
                with self.subTest(target=target, stdout=changed):
                    self.assert_incomplete({**receipt, "stdout_lines": changed}, "stdout_mismatch")

    def test_rejects_wrong_pin_and_incomplete_execution_metadata(self):
        for target, expected in CONTRACTS.items():
            receipt = normalized_fixture(target, expected)
            for repository in REVISIONS:
                with self.subTest(target=target, repository=repository):
                    wrong = {**REVISIONS, repository: "1" * 40}
                    self.assert_incomplete(receipt, "source_pin_unreviewed", requested=wrong, observed=wrong)
                    self.assert_incomplete(receipt, "revision_mismatch", observed=wrong)
            self.assert_incomplete({**receipt, "stderr_lines": ["unexpected"]}, "stderr_missing_or_nonempty")
            self.assert_incomplete({**receipt, "imports": receipt["imports"][:-1]}, "imports_mismatch")
            self.assert_incomplete({**receipt, "link_flags": []}, "link_flags_mismatch")


if __name__ == "__main__":
    unittest.main()
