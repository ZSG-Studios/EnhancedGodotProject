"""R0 continuity regression against the trusted project ledgers and Git baseline."""

import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest

TESTS = Path(__file__).resolve().parents[1]
ROOT = TESTS.parents[1]
sys.path.insert(0, str(TESTS))
from run_quality_registry import read_registry


BASELINE = "83e2c76c19d00b7154dda4cd055423f051367cf4"
REGISTRY = "egp-validation/tests/quality_registry.json"
ADDITIVE = "n0-registry-inputs"
TABLES = TESTS / "continuity"
AUDIT = ROOT / "Plan/EGP-Embedded-Source-Audit.md"


def git(*args, data=None):
    return subprocess.run(
        ["git", "--no-optional-locks", "-C", str(ROOT), *args],
        input=data, capture_output=True, check=True,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
    ).stdout


def read_tsv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t", quoting=csv.QUOTE_NONE)
        fields = reader.fieldnames
        if not fields or len(set(fields)) != len(fields):
            raise ValueError(f"Invalid TSV header: {path.name}")
        rows = list(reader)
    if not rows or any(None in row or None in row.values() for row in rows):
        raise ValueError(f"Missing or malformed TSV records: {path.name}")
    return rows


def audit_paths():
    audit = AUDIT.read_text(encoding="utf-8")
    section = audit.split("\n## 10 · First-party scene and resource dispositions\n", 1)[1]
    section = section.split("\n## 11 ·", 1)[0]
    fixtures, associated = section.split("\n### Project files, test drivers and export presets\n", 1)
    fixture_paths = re.findall(r"`((?:egp-project|egp-validation)/[^`]+\.(?:tscn|tres))`", fixtures)
    associated_paths = []
    for line in associated.splitlines():
        if line.startswith("| `"):
            directory, *names = re.findall(r"`([^`]+)`", line)
            associated_paths.extend(directory + name for name in names)
    return fixture_paths, associated_paths


class ContinuityTests(unittest.TestCase):
    def test_quality_map_preserves_registry_identity_and_applicability(self):
        old = json.loads(git("show", f"{BASELINE}:{REGISTRY}"))["entries"]
        current = read_registry(ROOT / REGISTRY)["entries"]
        ledger = read_tsv(TABLES / "quality-map.tsv")
        self.assertEqual(len(old), 45)
        self.assertEqual([entry["id"] for entry in current], [entry["id"] for entry in old] + [ADDITIVE])
        self.assertEqual([row["registry_id"] for row in ledger], [entry["id"] for entry in current])
        successors = [row["intended_successor_id"] for row in ledger]
        self.assertNotIn("", successors)
        self.assertEqual(len(set(successors)), len(successors))
        for row, entry in zip(ledger, current):
            with self.subTest(id=entry["id"]):
                additive = entry["id"] == ADDITIVE
                self.assertEqual(row["origin"], "n0-additive" if additive else "original")
                expected_path = (
                    "egp-validation/tests/quality_tooling/test_registry_n0.py" if additive else REGISTRY
                )
                self.assertEqual(row["source_path"], expected_path)
                self.assertTrue((ROOT / expected_path).is_file(), expected_path)
                self.assertEqual(row["kind"], entry["kind"])
                self.assertEqual(row["target_os"].split(","), entry["platforms"])
                required = entry["requirements"]
                self.assertEqual(row["declared_requirements"].split(","), required["tools"] + required["artifacts"])

    def test_fixture_and_associated_paths_match_audit_and_baseline_blobs(self):
        fixture_paths, associated_paths = audit_paths()
        fixtures = read_tsv(TABLES / "fixtures.tsv")
        associated = read_tsv(TABLES / "associated.tsv")
        self.assertEqual(len(fixture_paths), 48)
        self.assertEqual(len(associated_paths), 35)
        self.assertEqual([row["baseline_path"] for row in fixtures], fixture_paths)
        self.assertEqual([row["baseline_path"] for row in associated], associated_paths)
        rows = fixtures + associated
        paths = fixture_paths + associated_paths
        self.assertEqual(len(set(paths)), len(paths))

        records = git("ls-tree", "-r", "-z", BASELINE, "--", *paths)
        actual = {}
        for record in records.rstrip(b"\0").split(b"\0"):
            metadata, _, path = record.partition(b"\t")
            mode, kind, oid = metadata.decode("ascii").split()
            self.assertEqual(kind, "blob", path)
            actual[path.decode("utf-8")] = (mode, oid)
        self.assertCountEqual(actual, paths)

        oids = [actual[path][1] for path in paths]
        blobs = io.BytesIO(git("cat-file", "--batch", data=("\n".join(oids) + "\n").encode("ascii")))
        successors = [row["proposed_successor_test_id"] for row in rows]
        successor_ids = set(successors)
        self.assertNotIn("", successors)
        self.assertEqual(len(successor_ids), len(successors))
        item_kinds = ["fixture"] * len(fixtures) + ["project-build-input"] * len(associated)
        for row, path, item_kind in zip(rows, paths, item_kinds):
            # Consume each complete batch record before reporting row-level failures.
            blob_oid, kind, size = blobs.readline().decode("ascii").split()
            body = blobs.read(int(size))
            terminator = blobs.read(1)
            with self.subTest(path=path):
                self.assertTrue((ROOT / path).is_file(), path)
                self.assertEqual(row["item_kind"], item_kind)
                self.assertEqual(row["baseline_revision"], BASELINE)
                mode, oid = actual[path]
                self.assertEqual((row["git_mode"], row["git_blob_oid"]), (mode, oid))
                self.assertEqual((blob_oid, kind), (oid, "blob"))
                self.assertEqual(row["byte_count"], size)
                self.assertEqual(len(body), int(size))
                self.assertEqual(terminator, b"\n")
                self.assertEqual(row["sha256"], hashlib.sha256(body).hexdigest())
                related = row["related_proposed_test_ids"]
                if related:
                    self.assertLessEqual({item.strip() for item in related.split(",")}, successor_ids)
        self.assertEqual(blobs.read(), b"")


if __name__ == "__main__":
    unittest.main()
