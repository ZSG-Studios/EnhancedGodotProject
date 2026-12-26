"""W289 and T294 exact-pin catalog checks with synthetic receipt envelopes."""

import unittest

from test_world_extended_contracts import IMPORTS, PROFILE, WORLD, expected_contract, normalized_fixture
from test_world_receipts import LATER_PINS, bind, fixture
from world_receipt_contracts import EXACT_CONTRACT_VERSION, WorldReceiptContract
import world_receipts


REVISIONS = {
    "root": "5630242f38d7153ce6eceb4f0e9994ac9d975a66",
    "engine": "047cee6f67fe80593cbcee40d75b192a3ecc3c26",
    "gde": "e1002b81cb30532a1c82578c95a908f4df1e7415",
}
PIN = (REVISIONS["root"], REVISIONS["engine"], REVISIONS["gde"])
RECORD = "egp-world-record"
EDITOR_INPUT = "egp-world-editor-input"
SCENE_ROLES = "egp-world-scene-roles"
TRANSITION = "egp-world-transition"
CONTRACTS = {
    RECORD: expected_contract(
        "authoring_record",
        ("documents", "document_history", "field_migration", "document_migration",
         "scene_operations", "inspector", "authoring_json_writer"),
        ("authoring_record", "authoring_json_writer"),
    )._replace(stdout_lines=(
        "native_world_record: authoring_record: PASS",
        "native_world_record: authoring_json_writer: PASS",
    )),
    EDITOR_INPUT: WorldReceiptContract(
        compile_sources=frozenset(
            [f"{WORLD}{unit}.cpp" for unit in (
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
    SCENE_ROLES: expected_contract("scene_roles", ("documents",), ("scene_role",)),
    TRANSITION: WorldReceiptContract(
        compile_sources=frozenset(
            [f"{WORLD}{unit}.cpp" for unit in (
                "world", "scheduler", "fixed_step", "system_graph", "tick_schedule", "world_runtime",
                "lifecycle", "type_registry", "component_store", "documents", "cell_lifecycle",
                "level_transition", "checkpoint", "tag_snapshot", "sparse_tags", "component_snapshot",
                "runtime_restore",
            )] + ["egp-validation/tests/native_world/transition.cpp"]
        ),
        stdout_lines=tuple(
            f"native_world_transition: {suite}: PASS"
            for suite in ("level_handoff", "clock_handoff", "shutdown", "reservation", "restored_transfer")
        ),
        imports=IMPORTS,
    ),
}
FRESH = {"status": "fresh", "differences": []}


def compare(receipt, requested=REVISIONS, observed=REVISIONS):
    raw, identity = bind(receipt, observed)
    return world_receipts.compare_target(
        receipt["target"], requested, raw, identity, contract_version=EXACT_CONTRACT_VERSION,
    )


def incomplete(reason):
    return {"status": "incomplete", "differences": [reason]}


class WorldCompactContractTests(unittest.TestCase):
    def test_real_catalog_accepts_complete_synthetic_shapes(self):
        self.assertEqual(
            {key[0] for key in world_receipts.REVIEWED_CONTRACTS if key[1:] == (PROFILE, PIN)},
            set(CONTRACTS),
        )
        for target, expected in CONTRACTS.items():
            with self.subTest(target=target):
                self.assertEqual(world_receipts.REVIEWED_CONTRACTS[target, PROFILE, PIN], expected)
                self.assertEqual(compare(normalized_fixture(target, expected)), FRESH)

    def test_reviewed_source_still_requires_receipt_identity_and_selector(self):
        for target, expected in CONTRACTS.items():
            with self.subTest(target=target):
                receipt = normalized_fixture(target, expected)
                self.assertEqual(
                    world_receipts.compare_target(
                        target, REVISIONS, None, None, contract_version=EXACT_CONTRACT_VERSION,
                    ),
                    incomplete("receipt_missing_or_invalid"),
                )
                raw, identity = bind(receipt, REVISIONS)
                identity["receipt_sha256"] = "0" * 64
                self.assertEqual(
                    world_receipts.compare_target(
                        target, REVISIONS, raw, identity, contract_version=EXACT_CONTRACT_VERSION,
                    ),
                    incomplete("receipt_digest_mismatch"),
                )
                self.assertEqual(
                    compare({**receipt, "native_world_only": "0"}), incomplete("standalone_selector_mismatch"),
                )

    def test_each_dropped_or_stale_marker_is_rejected(self):
        stale = {
            RECORD: "native_world_authoring_record: authoring_record: PASS",
            EDITOR_INPUT: "native_world_editor_input: input: PASS",
            SCENE_ROLES: "native_world_scene_roles: scene_roles: PASS",
            TRANSITION: "native_world_transition: transfer: PASS",
        }
        for target, expected in CONTRACTS.items():
            receipt = normalized_fixture(target, expected)
            lines = receipt["stdout_lines"]
            for index, line in enumerate(lines):
                for changed in (
                    lines[:index] + lines[index + 1:],
                    lines[:index] + [line, line] + lines[index + 1:],
                ):
                    with self.subTest(target=target, index=index, stdout=changed):
                        self.assertEqual(compare({**receipt, "stdout_lines": changed}), incomplete("stdout_mismatch"))
            self.assertEqual(
                compare({**receipt, "stdout_lines": [stale[target], *lines[1:]]}),
                incomplete("stdout_mismatch"),
            )
            if len(lines) > 1:
                self.assertEqual(
                    compare({**receipt, "stdout_lines": lines[::-1]}), incomplete("stdout_mismatch"),
                )

    def test_wrong_requested_or_observed_revisions_are_rejected(self):
        for target, expected in CONTRACTS.items():
            receipt = normalized_fixture(target, expected)
            for repository in REVISIONS:
                with self.subTest(target=target, repository=repository):
                    wrong = {**REVISIONS, repository: "1" * 40}
                    self.assertEqual(
                        compare(receipt, requested=wrong, observed=wrong), incomplete("source_pin_unreviewed"),
                    )
                    self.assertEqual(compare(receipt, observed=wrong), incomplete("revision_mismatch"))

    def test_earlier_reviewed_editor_input_receipt_cannot_cross_pins(self):
        earlier = {
            **REVISIONS,
            "root": "8dc7ba9183da12f2c2e4b2e16a0d847f87afc8ed",
            "engine": "5f0e9ce325174daa85ce0b60cd190cf490e4cabc",
        }
        earlier_pin = (earlier["root"], earlier["engine"], earlier["gde"])
        old_contract = world_receipts.REVIEWED_CONTRACTS[EDITOR_INPUT, PROFILE, earlier_pin]
        self.assertEqual(old_contract, CONTRACTS[EDITOR_INPUT])
        receipt = normalized_fixture(EDITOR_INPUT, old_contract)
        self.assertEqual(compare(receipt, requested=earlier, observed=earlier), FRESH)
        self.assertEqual(compare(receipt, observed=earlier), incomplete("revision_mismatch"))

    def test_transition_cannot_reuse_the_legacy_four_marker_receipt(self):
        old_receipt = fixture(TRANSITION)
        old_pin = LATER_PINS[TRANSITION]
        self.assertEqual(len(old_receipt["stdout_lines"]), 4)
        self.assertEqual(world_receipts.compare_target(TRANSITION, old_pin, *bind(old_receipt, old_pin)), FRESH)
        self.assertEqual(compare(old_receipt, observed=old_pin), incomplete("revision_mismatch"))
        current = normalized_fixture(TRANSITION, CONTRACTS[TRANSITION])
        self.assertEqual(
            compare({**current, "stdout_lines": old_receipt["stdout_lines"]}),
            incomplete("stdout_mismatch"),
        )

    def test_incomplete_compile_or_link_evidence_is_rejected(self):
        for target, expected in CONTRACTS.items():
            with self.subTest(target=target):
                receipt = normalized_fixture(target, expected)
                del receipt["compile_flags"][f"{WORLD}world.cpp"]
                self.assertEqual(compare(receipt), incomplete("compile_sources_mismatch"))
                receipt = normalized_fixture(target, expected)
                self.assertEqual(compare({**receipt, "link_flags": []}), incomplete("link_flags_mismatch"))


if __name__ == "__main__":
    unittest.main()
