"""Portable structured receipt adapter controls using synthetic observations."""

from copy import deepcopy
from hashlib import sha256
import json
import unittest

from test_world_d_output import D_REVISIONS, observation, parity_lines
from world_d_output import EXTENDED, EXTENDED_LINES, HEADLESS, HEADLESS_LINES, PARITY
from world_receipts import PROFILE, STAGES, compare_d_target, compare_target


def fixture(target, lines):
    record = observation(target, lines)
    sources = record["source_blobs"]
    return {
        "schema": 1, "target": target, "profile": PROFILE, "state": "PASS",
        "source_blobs": sources, "stdout_lines": lines, "stderr_lines": [],
        "native_world_only": "1", "exits": dict.fromkeys(STAGES, 0),
        "diagnostics": 0, "artifact_sha256": "f" * 64,
        "compile_flags": {
            path.rsplit("/", 1)[-1]: ["-std=c++23", "-fexceptions", "-pthread"]
            for path in sources if path.endswith(".cpp")
        },
        "link_flags": ["-pthread"], "imports": ["libstdc++.so.6", "libgcc_s.so.1", "libc.so.6"],
    }


def bind(record, revisions=D_REVISIONS):
    raw = json.dumps(record).encode()
    return raw, {"profile": PROFILE, "revisions": revisions, "receipt_sha256": sha256(raw).hexdigest()}


class WorldDReceiptConsumerTests(unittest.TestCase):
    def compare(self, record, *, version=1, revisions=D_REVISIONS, reuse=None):
        return compare_d_target(
            record.get("target"), revisions, *bind(record, revisions),
            output_contract_version=version, reuse_revisions=reuse,
        )

    def assert_incomplete(self, verdict, reason):
        self.assertEqual(verdict["status"], "incomplete")
        self.assertIn(reason, verdict["differences"])
        self.assertNotIn("parity_hashes", verdict)

    def test_projects_only_bound_parity_output(self):
        for target, lines in ((EXTENDED, EXTENDED_LINES), (HEADLESS, HEADLESS_LINES), (PARITY, parity_lines())):
            with self.subTest(target=target):
                verdict = self.compare(fixture(target, lines))
                self.assertEqual(verdict["status"], "output_match")
                self.assertEqual(verdict["differences"], [])
                if target == PARITY:
                    self.assertEqual(verdict["parity_hashes"], {
                        "attached": [22, 22, 22], "reference": [11, 22, 22, 33, 44, 55, 55],
                    })
                else:
                    self.assertNotIn("parity_hashes", verdict)

    def test_rejects_every_missing_ordinary_metadata_field(self):
        record = fixture(PARITY, parity_lines())
        for field, difference in (
            ("exits", "run_output_mismatch"), ("stderr_lines", "run_output_mismatch"),
            ("diagnostics", "run_output_mismatch"), ("artifact_sha256", "artifact_digest_missing_or_invalid"),
            ("compile_flags", "compile_sources_mismatch"), ("link_flags", "link_flags_mismatch"),
            ("imports", "imports_mismatch"), ("native_world_only", "standalone_selector_mismatch"),
            ("source_blobs", "source_blobs_mismatch"), ("profile", "receipt_target_or_profile_mismatch"),
            ("state", "execution_state_mismatch"), ("stdout_lines", "run_output_mismatch"),
            ("schema", "receipt_missing_or_invalid"),
        ):
            with self.subTest(field=field):
                missing = record.copy()
                del missing[field]
                self.assert_incomplete(self.compare(missing), difference)

    def test_rejects_stage_failures_and_wrong_observed_numeric_results(self):
        record = fixture(PARITY, parity_lines())
        for stage in STAGES:
            for bad in (None, 1, False):
                changed = deepcopy(record)
                changed["exits"][stage] = bad
                self.assert_incomplete(self.compare(changed), "run_output_mismatch" if stage == "run" else "missing_or_failed_stage")
        for lines in (parity_lines((22, 22, 33)), parity_lines((22, 22)), parity_lines((22, 22, 22, 22))):
            self.assert_incomplete(self.compare({**record, "stdout_lines": lines}), "run_output_mismatch")
        self.assert_incomplete(self.compare({**record, "parity_hashes": {}}), "conflicting_observation")

    def test_d_output_and_legacy_proof_cannot_stand_in_for_each_other(self):
        record = fixture(EXTENDED, EXTENDED_LINES)
        older = {**record, "stdout_lines": EXTENDED_LINES[:-1]}
        self.assert_incomplete(self.compare(older), "run_output_mismatch")
        self.assert_incomplete(self.compare(record, reuse=D_REVISIONS), "historical_reuse_unsupported")
        self.assert_incomplete(compare_target(EXTENDED, D_REVISIONS, *bind(record)), "stdout_mismatch")
        self.assert_incomplete(compare_target(EXTENDED, D_REVISIONS, *bind(record), contract_version=2),
                               "source_pin_unreviewed")

    def test_rejects_conflicting_identity_version_or_source(self):
        record = fixture(PARITY, parity_lines())
        other = {**D_REVISIONS, "root": "1" * 40}
        self.assert_incomplete(self.compare(record, revisions=other), "source_pin_unreviewed")
        self.assert_incomplete(self.compare(record, version=2), "unknown_contract_version")
        self.assert_incomplete(self.compare({**record, "revisions": other}), "conflicting_observation")
        raw, identity = bind(record)
        for supplied, reason in (
            ({**identity, "revisions": other}, "revision_mismatch"),
            ({**identity, "profile": "linux-x86_64-release"}, "identity_profile_mismatch"),
            ({**identity, "receipt_sha256": "0" * 64}, "receipt_digest_mismatch"),
        ):
            self.assert_incomplete(compare_d_target(PARITY, D_REVISIONS, raw, supplied,
                                                    output_contract_version=1), reason)
        sources = record["source_blobs"].copy()
        sources[next(iter(sources))] = "0" * 40
        self.assert_incomplete(self.compare({**record, "source_blobs": sources}), "source_blobs_mismatch")


if __name__ == "__main__":
    unittest.main()
