"""Exercise the three reviewed e16156d2 contracts with synthetic fixtures."""

import unittest

from test_world_receipts import bind
from world_receipt_contracts import EXACT_CONTRACT_VERSION, REVIEWED_CONTRACTS, WorldReceiptContract
from world_receipts import compare_target


PROFILE = "linux-x86_64-debug"
REVISIONS = {
    "root": "e16156d2394337f2711afdc584e6c0d8485bd969",
    "engine": "606b12812930d93092acff346654cc23a8ff79f1",
    "gde": "e1002b81cb30532a1c82578c95a908f4df1e7415",
}
PREVIOUS_ROUNDTRIP = {
    **REVISIONS,
    "root": "3feff39eac7853115a6e4f9e6bd3c7c8dc7d8b63",
    "engine": "1db9aa55e2e7a44fa911509a612196d87a6b7cbe",
}
PIN = (REVISIONS["root"], REVISIONS["engine"], REVISIONS["gde"])
WORLD = "egp-engine/core/egp_world/"
ARCHIVE = ("world", "scheduler")
IMPORTS = frozenset({"libc.so.6", "libgcc_s.so.1", "libm.so.6", "libstdc++.so.6"})
FLAGS = ("-std=c++23", "-fexceptions", "-pthread")
STAGES = ("configure", "discovery", "metadata", "build", "run", "imports")


def expected_contract(driver: str, units: tuple[str, ...], suites: tuple[str, ...]) -> WorldReceiptContract:
    return WorldReceiptContract(
        compile_sources=frozenset(
            [f"{WORLD}{unit}.cpp" for unit in (*ARCHIVE, *units)]
            + [f"egp-validation/tests/native_world/{driver}.cpp"]
        ),
        stdout_lines=tuple(f"native_world_{driver}: {suite}: PASS" for suite in suites),
        imports=IMPORTS,
    )


EXPECTED = {
    "egp-world-tags": expected_contract(
        "tags",
        ("tag_snapshot", "sparse_tags", "type_registry", "component_store", "component_snapshot",
         "checkpoint", "state_delta", "change_stream", "change_set", "query"),
        ("tag_snapshot", "tag_lifetime", "tag_checkpoint", "tag_delta"),
    ),
    "egp-world-prefab": expected_contract(
        "prefab",
        ("documents", "document_history", "inspector", "prefab_edits"),
        ("prefab_edit", "prefab_definition"),
    ),
    "egp-world-roundtrip": expected_contract(
        "roundtrip",
        ("documents", "document_history", "field_migration", "document_migration", "scene_operations",
         "inspector", "physics_pose", "component_store", "type_registry", "checkpoint",
         "tag_snapshot", "sparse_tags", "component_snapshot", "fixed_step", "read_frame", "system_graph"),
        ("authoring_snapshot", "history_reopen", "physics_pose", "registry_identity"),
    ),
}


def normalized_fixture(target: str, contract: WorldReceiptContract) -> dict:
    return {
        "schema": 1,
        "target": target,
        "profile": PROFILE,
        "state": "PASS",
        "native_world_only": "1",
        "exits": dict.fromkeys(STAGES, 0),
        "stdout_lines": list(contract.stdout_lines),
        "stderr_lines": [],
        "artifact_sha256": "a" * 64,
        "diagnostics": 0,
        "compile_flags": {path: list(FLAGS) for path in sorted(contract.compile_sources)},
        "link_flags": ["-pthread"],
        "imports": sorted(contract.imports),
    }


class WorldExtendedContractsTests(unittest.TestCase):
    def compare(self, receipt, *, requested=REVISIONS, observed=REVISIONS):
        raw, identity = bind(receipt, observed)
        return compare_target(
            receipt["target"], requested, raw, identity, contract_version=EXACT_CONTRACT_VERSION,
        )

    def assert_incomplete(self, receipt, reason, **pins):
        self.assertEqual(
            self.compare(receipt, **pins),
            {"status": "incomplete", "differences": [reason]},
        )

    def test_reviewed_contracts_accept_fresh_fixtures(self):
        for target, expected in EXPECTED.items():
            with self.subTest(target=target):
                self.assertEqual(REVIEWED_CONTRACTS[(target, PROFILE, PIN)], expected)
                self.assertEqual(
                    self.compare(normalized_fixture(target, expected)),
                    {"status": "fresh", "differences": []},
                )

    def test_rejects_cross_pin_and_agreeing_unreviewed_pin(self):
        for target, contract in EXPECTED.items():
            receipt = normalized_fixture(target, contract)
            with self.subTest(target=target, case="cross-pin"):
                self.assert_incomplete(receipt, "revision_mismatch", observed=PREVIOUS_ROUNDTRIP)
            if target != "egp-world-roundtrip":
                with self.subTest(target=target, case="unreviewed-pin"):
                    self.assert_incomplete(
                        receipt, "source_pin_unreviewed", requested=PREVIOUS_ROUNDTRIP,
                        observed=PREVIOUS_ROUNDTRIP,
                    )

        # Roundtrip has a reviewed contract at both pins. Its newer unit set
        # must still be rejected when both sides claim the old pin.
        target = "egp-world-roundtrip"
        self.assert_incomplete(
            normalized_fixture(target, EXPECTED[target]), "compile_sources_mismatch",
            requested=PREVIOUS_ROUNDTRIP, observed=PREVIOUS_ROUNDTRIP,
        )

    def test_rejects_missing_and_same_count_substituted_sources(self):
        for target, contract in EXPECTED.items():
            for substitute in (False, True):
                with self.subTest(target=target, substitute=substitute):
                    receipt = normalized_fixture(target, contract)
                    flags = receipt["compile_flags"]
                    flags_without_scheduler = flags.pop(f"{WORLD}scheduler.cpp")
                    if substitute:
                        flags["scheduler.cpp"] = flags_without_scheduler
                    self.assert_incomplete(receipt, "compile_sources_mismatch")

    def test_rejects_incompatible_archive_flags(self):
        for target, contract in EXPECTED.items():
            with self.subTest(target=target):
                receipt = normalized_fixture(target, contract)
                receipt["compile_flags"][f"{WORLD}world.cpp"].append("-fno-exceptions")
                self.assert_incomplete(receipt, "compile_flags_mismatch")

    def test_rejects_failed_build_or_run(self):
        for target, contract in EXPECTED.items():
            for stage in ("build", "run"):
                with self.subTest(target=target, stage=stage):
                    receipt = normalized_fixture(target, contract)
                    receipt["exits"][stage] = 1
                    self.assert_incomplete(receipt, "missing_or_failed_stage")

    def test_requires_explicit_empty_stderr(self):
        for target, contract in EXPECTED.items():
            with self.subTest(target=target, case="missing"):
                receipt = normalized_fixture(target, contract)
                del receipt["stderr_lines"]
                self.assert_incomplete(receipt, "stderr_missing_or_nonempty")
            with self.subTest(target=target, case="nonempty"):
                receipt = normalized_fixture(target, contract)
                receipt["stderr_lines"].append("synthetic diagnostic")
                self.assert_incomplete(receipt, "stderr_missing_or_nonempty")

    def test_rejects_reordered_missing_and_duplicate_markers(self):
        for target, contract in EXPECTED.items():
            first, *remaining = contract.stdout_lines
            for lines in ([*remaining, first], remaining, [first, *remaining, first]):
                with self.subTest(target=target, lines=lines):
                    receipt = normalized_fixture(target, contract)
                    receipt["stdout_lines"] = lines
                    self.assert_incomplete(receipt, "stdout_mismatch")


if __name__ == "__main__":
    unittest.main()
