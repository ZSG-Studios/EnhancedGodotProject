"""Portable shape checks for participant and terrain Runtime receipts."""

import unittest
from unittest.mock import patch

from test_world_extended_contracts import IMPORTS, PROFILE, WORLD, expected_contract, normalized_fixture
from test_world_receipts import bind, fixture
from world_receipt_contracts import EXACT_CONTRACT_VERSION, WorldReceiptContract
import world_receipts
from world_receipts import REVIEWED_CONTRACTS, compare_target


REVISIONS = {
    "root": "dfaf05c223d5b5f05238797f4f8b0e6eb952879d",
    "engine": "12fa4e27c7fc4738065c1a926a4392689a0d32ba",
    "gde": "e1002b81cb30532a1c82578c95a908f4df1e7415",
}
PIN = (REVISIONS["root"], REVISIONS["engine"], REVISIONS["gde"])
RUNTIME = "egp-world-runtime"
RUNTIME_TAGS = "egp-world-runtime-tags"

# Imports are synthetic for these fixtures. The exact executables still
# require measured imports before an evidence-backed catalog entry is possible.
SHAPES = {
    RUNTIME: WorldReceiptContract(
        compile_sources=frozenset(
            [f"{WORLD}{unit}.cpp" for unit in (
                "world", "scheduler", "type_registry", "query", "lifecycle", "component_store",
                "change_set", "documents", "transform", "fixed_step", "system_graph", "world_runtime",
                "checkpoint", "tag_snapshot", "sparse_tags", "component_snapshot", "document_history",
                "presentation",
            )] + ["egp-validation/tests/native_world/runtime.cpp"]
        ),
        stdout_lines=tuple(
            f"native_world_runtime: {suite}: PASS"
            for suite in ("runtime", "history", "component_snapshot", "presentation", "live_participant")
        ),
        imports=IMPORTS,
    ),
    RUNTIME_TAGS: expected_contract(
        "runtime_tags",
        ("type_registry", "lifecycle", "component_store", "component_snapshot", "fixed_step",
         "system_graph", "tag_snapshot", "sparse_tags", "world_runtime", "checkpoint", "runtime_restore"),
        ("runtime_tag_start", "runtime_tag_restore", "runtime_tag_capture", "runtime_tag_retirement",
         "restored_participant"),
    ),
}


TERRAIN_LINES = (
    "native_world_runtime: terrain_identity: PASS",
    "native_world_runtime: terrain_checkpoint: PASS",
    "native_world_runtime: terrain_runtime: PASS",
)
TERRAIN_RUNTIME = SHAPES[RUNTIME]._replace(stdout_lines=SHAPES[RUNTIME].stdout_lines + TERRAIN_LINES)

# A test-only tuple isolates output validation from actual admission decisions.
SYNTHETIC_REVISIONS = {"root": "1" * 40, "engine": "2" * 40, "gde": "3" * 40}
SYNTHETIC_PIN = tuple(SYNTHETIC_REVISIONS[name] for name in ("root", "engine", "gde"))


class WorldRuntimeContractShapeTests(unittest.TestCase):
    def test_both_complete_synthetic_shapes_remain_unreviewed(self):
        for target, shape in SHAPES.items():
            with self.subTest(target=target):
                self.assertNotIn((target, PROFILE, PIN), REVIEWED_CONTRACTS)
                raw, identity = bind(normalized_fixture(target, shape), REVISIONS)
                self.assertEqual(
                    compare_target(target, REVISIONS, raw, identity, contract_version=EXACT_CONTRACT_VERSION),
                    {"status": "incomplete", "differences": ["source_pin_unreviewed"]},
                )

    def test_historical_runtime_shape_remains_four_markers(self):
        legacy = fixture(RUNTIME)
        self.assertEqual(tuple(legacy["stdout_lines"]), SHAPES[RUNTIME].stdout_lines[:-1])
        self.assertEqual(len(legacy["stdout_lines"]), 4)
        self.assertEqual(compare_target(RUNTIME, REVISIONS, *bind(legacy, REVISIONS))["status"], "fresh")

    def test_terrain_shape_appends_three_results_to_the_existing_five(self):
        self.assertEqual(TERRAIN_RUNTIME.stdout_lines[:5], SHAPES[RUNTIME].stdout_lines)
        self.assertEqual(TERRAIN_RUNTIME.stdout_lines[4], "native_world_runtime: live_participant: PASS")
        self.assertEqual(TERRAIN_RUNTIME.stdout_lines[5:], TERRAIN_LINES)
        self.assertEqual(len(TERRAIN_RUNTIME.stdout_lines), 8)
        self.assertEqual(TERRAIN_RUNTIME.compile_sources, SHAPES[RUNTIME].compile_sources)
        self.assertEqual(len(TERRAIN_RUNTIME.compile_sources), 19)

    def test_complete_terrain_shape_remains_unreviewed(self):
        receipt = normalized_fixture(RUNTIME, TERRAIN_RUNTIME)
        for revisions in (REVISIONS, SYNTHETIC_REVISIONS):
            with self.subTest(revisions=revisions):
                self.assertEqual(
                    compare_target(RUNTIME, revisions, *bind(receipt, revisions),
                                   contract_version=EXACT_CONTRACT_VERSION),
                    {"status": "incomplete", "differences": ["source_pin_unreviewed"]},
                )

    def test_terrain_stdout_requires_all_eight_results_in_position(self):
        receipt = normalized_fixture(RUNTIME, TERRAIN_RUNTIME)
        stdout = receipt["stdout_lines"]
        malformed = {
            "old four": stdout[:4],
            "old five": stdout[:5],
            "six": stdout[:6],
            "seven": stdout[:7],
            "participant too late": [*stdout[:4], *stdout[5:], stdout[4]],
            "reordered terrain": [*stdout[:5], stdout[6], stdout[5], stdout[7]],
            "old target ID": [line.replace("native_world_runtime:", "native_world_runtime_tags:") for line in stdout],
            "duplicate result": [*stdout[:-1], stdout[-2]],
        }
        for position in range(4, len(stdout)):
            malformed[f"omit position {position + 1}"] = stdout[:position] + stdout[position + 1:]

        def compare(candidate, observed=SYNTHETIC_REVISIONS):
            return compare_target(RUNTIME, SYNTHETIC_REVISIONS, *bind(candidate, observed),
                                  contract_version=EXACT_CONTRACT_VERSION)

        # Replace the catalog only during this verification of the output matcher.
        test_catalog = {(RUNTIME, PROFILE, SYNTHETIC_PIN): TERRAIN_RUNTIME}
        with patch.object(world_receipts, "REVIEWED_CONTRACTS", test_catalog):
            self.assertEqual(compare(receipt), {"status": "fresh", "differences": []})
            for case, lines in malformed.items():
                with self.subTest(case=case):
                    self.assertEqual(
                        compare({**receipt, "stdout_lines": lines}),
                        {"status": "incomplete", "differences": ["stdout_mismatch"]},
                    )
            self.assertEqual(
                compare(receipt, REVISIONS),
                {"status": "incomplete", "differences": ["revision_mismatch"]},
            )
        self.assertNotIn((RUNTIME, PROFILE, SYNTHETIC_PIN), world_receipts.REVIEWED_CONTRACTS)

    def test_legacy_routes_cannot_verify_the_new_source_shapes(self):
        runtime = normalized_fixture(RUNTIME, SHAPES[RUNTIME])
        runtime["compile_flags"] = {path.rsplit("/", 1)[-1]: flags for path, flags in runtime["compile_flags"].items()}
        self.assertEqual(
            compare_target(RUNTIME, REVISIONS, *bind(runtime, REVISIONS)),
            {"status": "incomplete", "differences": ["stdout_mismatch", "compile_sources_mismatch"]},
        )
        tags = normalized_fixture(RUNTIME_TAGS, SHAPES[RUNTIME_TAGS])
        self.assertEqual(
            compare_target(RUNTIME_TAGS, REVISIONS, *bind(tags, REVISIONS)),
            {"status": "incomplete", "differences": ["invalid_expectation"]},
        )


if __name__ == "__main__":
    unittest.main()
