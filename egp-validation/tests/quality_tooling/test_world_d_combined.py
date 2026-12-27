"""Synthetic controls for the separate Services D combined reader."""

from copy import deepcopy
import unittest

from test_world_d_archive import bound, fixtures
from test_world_d_output_consumer import bind, fixture
from test_world_d_output import D_REVISIONS, parity_lines
from world_d_combined import compare_d_combined
from world_d_output import EXTENDED, EXTENDED_LINES, HEADLESS, HEADLESS_LINES, PARITY


def linked_observations(target):
    lines = parity_lines() if target == PARITY else HEADLESS_LINES
    receipt = fixture(target, lines)
    producer, link = fixtures(target)
    link["executable_sha256"] = receipt["artifact_sha256"]
    for index, row in enumerate(link["direct_sources"], 3):
        row["object_sha256"] = str(index) * 64
    def units(rows):
        return [
            {
                "source_path": row["source_path"], "source_blob": row["source_blob"],
                "object_sha256": row["object_sha256"], "exit": 0,
                "flags": receipt["compile_flags"][row["source_path"].rsplit("/", 1)[-1]].copy(),
            }
            for row in rows
        ]
    compiled = {
        "schema": 1, "target": target, "revisions": D_REVISIONS.copy(), "profile": receipt["profile"],
        "direct_compiler": producer["compiler"].copy(), "archive_compiler": producer["compiler"].copy(),
        "direct_units": units(link["direct_sources"]), "archive_units": units(producer["members"]),
    }
    return receipt, compiled, producer, link


def pack(compiled, producer, link, *, bind_compile=True):
    pr, ph = bound(producer)
    cr, ch = bound(compiled)
    witness = {**link, "producer_record_sha256": ph}
    if bind_compile:
        witness["compile_record_sha256"] = ch
    lr, lh = bound(witness)
    return {
        "compile_bytes": cr, "compile_record_sha256": ch, "producer_bytes": pr,
        "producer_record_sha256": ph, "link_bytes": lr, "link_record_sha256": lh,
    }


def evaluate(receipt, **observations):
    return compare_d_combined(
        receipt["target"], D_REVISIONS, *bind(receipt), output_contract_version=1, **observations,
    )


class WorldDCombinedTests(unittest.TestCase):
    def assert_incomplete(self, verdict, reason):
        self.assertEqual(verdict["status"], "incomplete")
        self.assertIn(reason, verdict["differences"])

    def test_combines_matches_and_retains_independent_subverdicts(self):
        for target in (HEADLESS, PARITY):
            receipt, compiled, producer, link = linked_observations(target)
            link["archive_use"] = "reuse"
            verdict = evaluate(receipt, **pack(compiled, producer, link))
            self.assertEqual(verdict["status"], "combined_match")
            self.assertEqual(verdict["output"]["status"], "output_match")
            self.assertEqual(verdict["archive"], {"status": "archive_match", "differences": [], "archive_use": "reuse"})
            if target == PARITY:
                self.assertEqual(verdict["output"]["parity_hashes"], {
                    "attached": [22, 22, 22], "reference": [11, 22, 22, 33, 44, 55, 55],
                })

    def test_extended_needs_only_ordinary_output_and_metadata(self):
        receipt = fixture(EXTENDED, EXTENDED_LINES)
        verdict = evaluate(receipt)
        self.assertEqual(verdict["status"], "combined_match")
        self.assertEqual(verdict["archive"], {"status": "not_applicable", "differences": []})
        self.assert_incomplete(evaluate(receipt, producer_record_sha256="0" * 64), "archive_not_expected")
        self.assert_incomplete(evaluate(receipt, compile_bytes=b"{}"), "archive_compile_evidence_not_expected")
        self.assert_incomplete(evaluate({**receipt, "stdout_lines": EXTENDED_LINES[:-1]}), "run_output_mismatch")

    def test_matching_output_does_not_replace_any_of_the_three_records(self):
        for target in (HEADLESS, PARITY):
            receipt, compiled, producer, link = linked_observations(target)
            for missing, reason in (
                ("compile_bytes", "compile_record_missing_or_unbound"),
                ("producer_bytes", "producer_record_missing_or_unbound"),
                ("link_bytes", "link_record_missing_or_unbound"),
            ):
                with self.subTest(target=target, missing=missing):
                    evidence = pack(compiled, producer, link)
                    del evidence[missing]
                    verdict = evaluate(receipt, **evidence)
                    self.assert_incomplete(verdict, reason)
                    self.assertEqual(verdict["output"]["status"], "output_match")

    def test_rejects_conflicting_binary_source_flags_objects_and_tuple(self):
        receipt, compiled, producer, link = linked_observations(PARITY)
        for field, value, reason in (
            ("source_path", "foreign.cpp", "compile_source_membership_mismatch"),
            ("source_blob", "0" * 40, "compile_source_membership_mismatch"),
            ("flags", ["-pthread"], "compile_flags_mismatch"),
            ("object_sha256", "0" * 64, "compiled_object_identity_mismatch"),
            ("exit", False, "compile_exit_missing_or_failed"),
        ):
            for role in ("direct_units", "archive_units"):
                with self.subTest(field=field, role=role):
                    changed = deepcopy(compiled)
                    changed[role][0][field] = value
                    self.assert_incomplete(evaluate(receipt, **pack(changed, producer, link)), reason)
        changed = {**compiled, "archive_compiler": {"name": "foreign", "sha256": "0" * 64}}
        self.assert_incomplete(evaluate(receipt, **pack(changed, producer, link)), "archive_compiler_mismatch")
        changed = {**compiled, "profile": "linux-x86_64-release"}
        self.assert_incomplete(evaluate(receipt, **pack(changed, producer, link)), "compile_tuple_mismatch")
        self.assert_incomplete(evaluate(receipt, **pack(compiled, producer, {**link, "executable_sha256": "0" * 64})),
                               "linked_artifact_identity_mismatch")

    def test_rejects_unbound_or_shared_compile_record_and_reordered_units(self):
        receipt, compiled, producer, link = linked_observations(PARITY)
        self.assert_incomplete(evaluate(receipt, **pack(compiled, producer, link, bind_compile=False)),
                               "link_compile_binding_mismatch")
        changed = {**compiled, "archive_units": compiled["archive_units"][::-1]}
        self.assert_incomplete(evaluate(receipt, **pack(changed, producer, link)), "compile_source_membership_mismatch")
        evidence = pack(compiled, producer, link)
        self.assert_incomplete(evaluate(receipt, **{**evidence, "compile_bytes": evidence["compile_bytes"] + b" "}),
                               "compile_record_missing_or_unbound")
        self.assert_incomplete(evaluate(receipt, **{**evidence, "compile_record_sha256": evidence["link_record_sha256"]}),
                               "independent_compile_record_required")

    def test_failed_receipt_is_not_repaired_by_other_records(self):
        receipt, compiled, producer, link = linked_observations(PARITY)
        receipt["stdout_lines"] = parity_lines((22, 22, 33))
        verdict = evaluate(receipt, **pack(compiled, producer, link))
        self.assert_incomplete(verdict, "run_output_mismatch")
        self.assertIsNone(verdict["archive"])


if __name__ == "__main__":
    unittest.main()
