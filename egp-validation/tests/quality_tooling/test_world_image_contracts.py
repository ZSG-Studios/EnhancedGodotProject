"""Portable checks for the image-pin contracts using synthetic receipt envelopes."""

import unittest

from test_world_extended_contracts import IMPORTS, PROFILE, WORLD, expected_contract, normalized_fixture
from test_world_receipts import bind
from world_receipt_contracts import EXACT_CONTRACT_VERSION, REVIEWED_CONTRACTS, WorldReceiptContract
from world_receipts import OUTPUT, compare_target


REVISIONS = {
    "root": "eec8231e0f6192bb121bbb44d51a5e570a39a2c5",
    "engine": "e6efa294f14841bb1c16868e32d9b55987feed56",
    "gde": "e1002b81cb30532a1c82578c95a908f4df1e7415",
}
PIN = (REVISIONS["root"], REVISIONS["engine"], REVISIONS["gde"])
ROUNDTRIP = "egp-world-roundtrip"
SYSTEMS = "egp-world-systems"
CONTRACTS = {
    ROUNDTRIP: expected_contract(
        "roundtrip",
        ("documents", "document_history", "field_migration", "document_migration", "scene_operations",
         "inspector", "physics_pose", "component_store", "type_registry", "checkpoint", "tag_snapshot",
         "sparse_tags", "component_snapshot", "fixed_step", "read_frame", "system_graph"),
        ("authoring_snapshot", "history_reopen", "physics_pose", "registry_identity",
         "authoring_image", "authoring_image_conflict"),
    ),
    SYSTEMS: WorldReceiptContract(
        compile_sources=frozenset(
            [f"{WORLD}{stem}.cpp" for stem in (
                "world", "scheduler", "type_registry", "query", "lifecycle", "component_store",
                "change_set", "documents", "transform", "fixed_step", "system_graph",
            )] + ["egp-validation/tests/native_world/systems.cpp"]
        ),
        # Linux-image.md reports that the fresh I224 stream matched A308 exactly.
        stdout_lines=tuple(OUTPUT[SYSTEMS]),
        imports=IMPORTS,
    ),
}


class WorldImageContractTests(unittest.TestCase):
    def compare(self, receipt, requested=REVISIONS, observed=REVISIONS):
        raw, identity = bind(receipt, observed)
        return compare_target(
            receipt["target"], requested, raw, identity, contract_version=EXACT_CONTRACT_VERSION,
        )

    def assert_incomplete(self, receipt, reason, **pins):
        self.assertEqual(self.compare(receipt, **pins), {"status": "incomplete", "differences": [reason]})

    def test_exact_contracts_accept_complete_synthetic_fixtures(self):
        for target, expected in CONTRACTS.items():
            with self.subTest(target=target):
                self.assertEqual(REVIEWED_CONTRACTS[target, PROFILE, PIN], expected)
                self.assertEqual(
                    self.compare(normalized_fixture(target, expected)),
                    {"status": "fresh", "differences": []},
                )

    def test_roundtrip_rejects_old_reordered_or_substituted_markers(self):
        receipt = normalized_fixture(ROUNDTRIP, CONTRACTS[ROUNDTRIP])
        lines = receipt["stdout_lines"]
        for changed in (lines[:4], [*lines[:4], lines[5], lines[4]], list(OUTPUT[SYSTEMS])):
            with self.subTest(stdout=changed):
                self.assert_incomplete({**receipt, "stdout_lines": changed}, "stdout_mismatch")

    def test_systems_requires_complete_ordered_auxiliary_output(self):
        receipt = normalized_fixture(SYSTEMS, CONTRACTS[SYSTEMS])
        lines = receipt["stdout_lines"]
        self.assertEqual(len(lines), 29)
        storage_hash = next(i for i, line in enumerate(lines) if "source_hash=" in line)
        ordering_hash = next(i for i, line in enumerate(lines) if line.startswith("ordering: "))
        for changed in (
            [line for line in lines if line.startswith("native_world_systems: ")],
            [*lines[:7], lines[8], lines[7], *lines[9:]],
            [*lines[:storage_hash], lines[storage_hash].replace("3988311692989085766", "1", 1),
             *lines[storage_hash + 1:]],
            [*lines[:ordering_hash], lines[ordering_hash].replace("14307358645761527389", "1", 1),
             *lines[ordering_hash + 1:]],
        ):
            with self.subTest(stdout=changed):
                self.assert_incomplete({**receipt, "stdout_lines": changed}, "stdout_mismatch")

    def test_rejects_archive_path_substitution_or_missing_units(self):
        for target, expected in CONTRACTS.items():
            for unit in ("world.cpp", "scheduler.cpp"):
                with self.subTest(target=target, unit=unit):
                    receipt = normalized_fixture(target, expected)
                    flags = receipt["compile_flags"].pop(f"{WORLD}{unit}")
                    self.assert_incomplete(receipt, "compile_sources_mismatch")
                    receipt["compile_flags"][unit] = flags
                    self.assert_incomplete(receipt, "compile_sources_mismatch")

    def test_rejects_missing_or_conflicting_flags(self):
        for target, expected in CONTRACTS.items():
            for flag in ("-std=c++20", "-fno-exceptions"):
                with self.subTest(target=target, flag=flag):
                    receipt = normalized_fixture(target, expected)
                    receipt["compile_flags"][f"{WORLD}world.cpp"].append(flag)
                    self.assert_incomplete(receipt, "compile_flags_mismatch")
            receipt = normalized_fixture(target, expected)
            self.assert_incomplete({**receipt, "link_flags": []}, "link_flags_mismatch")

    def test_wrong_requested_and_observed_pins_are_rejected(self):
        for target, expected in CONTRACTS.items():
            receipt = normalized_fixture(target, expected)
            for repository in REVISIONS:
                with self.subTest(target=target, repository=repository):
                    wrong = {**REVISIONS, repository: "1" * 40}
                    self.assert_incomplete(receipt, "source_pin_unreviewed", requested=wrong, observed=wrong)
                    self.assert_incomplete(receipt, "revision_mismatch", observed=wrong)


if __name__ == "__main__":
    unittest.main()
