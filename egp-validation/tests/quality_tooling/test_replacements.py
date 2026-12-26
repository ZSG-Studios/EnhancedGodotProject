"""R0 regression for replacement coverage declarations and their source evidence."""

import ast
import csv
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[3]
TABLES = ROOT / "egp-validation/tests/continuity"
BASELINE = "83e2c76c19d00b7154dda4cd055423f051367cf4"
PROOF = re.compile(r"(?P<path>[^#]+)#(?P<symbol>[^@]+)"
                   r"@(?P<origin>baseline|committed):(?P<sha>[0-9a-f]{64})")
OPEN_RESULT = "Source inspection only; no successor result claimed."
OPEN_STATES = {"supporting_probe_only", "legacy_comparison_only", "no_successor_probe_found"}


def read_tsv(name):
    with (TABLES / name).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t", quoting=csv.QUOTE_NONE)
        columns = reader.fieldnames
        rows = list(reader)
    if not columns or len(set(columns)) != len(columns) or not rows:
        raise ValueError(f"Missing records or invalid header: {name}")
    if any(None in row or None in row.values() for row in rows):
        raise ValueError(f"Malformed record: {name}")
    return rows


def parts(value, delimiter):
    return [part.strip() for part in value.split(delimiter)] if value else []


def git_bytes(*args):
    return subprocess.run(
        ["git", "--no-optional-locks", "-C", str(ROOT), *args],
        capture_output=True, check=True, env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
    ).stdout


class ReplacementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixtures = read_tsv("fixtures.tsv")
        cls.associated = read_tsv("associated.tsv")
        cls.rows = read_tsv("replacements.tsv")

    def test_exact_corpus_identity_and_links(self):
        self.assertEqual((len(self.fixtures), len(self.associated), len(self.rows)), (48, 35, 83))
        corpus = self.fixtures + self.associated
        key = "proposed_successor_test_id"
        ids = [row[key] for row in corpus]
        self.assertEqual(len(set(ids)), 83)
        for column in ("baseline_path", key):
            original = [row[column] for row in corpus]
            self.assertNotIn("", original)
            self.assertEqual(len(set(original)), 83)
            self.assertCountEqual([row[column] for row in self.rows], original)
        expected = {row[key]: row for row in corpus}
        for row in self.rows:
            id = row[key]
            original = expected[id]
            with self.subTest(id=id):
                fields = ("baseline_path", "item_kind", "baseline_revision", "planned_owner_subsystem",
                          "first_gate", "retirement_pass_condition", "exception_note")
                stale = [field for field in fields if row[field] != original[field]]
                if row["baseline_blob_oid"] != original["git_blob_oid"]:
                    stale.append("baseline_blob_oid")
                linked = parts(row["related_proposed_test_ids"], ",")
                if sorted(linked) != sorted(parts(original["related_proposed_test_ids"], ",")):
                    stale.append("related_proposed_test_ids")
                self.assertEqual(stale, [], f"Stale corpus fields for {row['baseline_path']}")
                self.assertEqual(row["baseline_revision"], BASELINE)
                self.assertLessEqual(set(linked), expected.keys())
                self.assertNotIn(id, linked)

    def test_current_metadata_cannot_claim_full_coverage(self):
        by_id = {row["proposed_successor_test_id"]: row for row in self.rows}
        observed = set()
        for row in self.rows:
            with self.subTest(path=row["baseline_path"]):
                state = row["coverage_status"]
                observed.add(state)
                self.assertIn(state, OPEN_STATES)
                self.assertEqual(row["executed_result"], OPEN_RESULT)
                for field in ("missing_behavior", "required_output", "retirement_pass_condition"):
                    self.assertTrue(row[field].strip(), field)
                supporting = parts(row["successor_probe_source"], " | ")
                legacy = parts(row["legacy_comparison_source"], " | ")
                self.assertEqual(bool(supporting), state == "supporting_probe_only")
                self.assertFalse(any("@baseline:" in ref for ref in supporting))
                self.assertEqual(bool(row["supported_behavior"].strip()), bool(supporting))
                if not supporting:
                    self.assertEqual(bool(legacy), state == "legacy_comparison_only")
                if row["supported_behavior"].startswith("Linked fixture support only."):
                    self.assertEqual(row["item_kind"], "project-build-input")
                    fixture_probes = {
                        ref for id in parts(row["related_proposed_test_ids"], ",")
                        if by_id[id]["item_kind"] == "fixture"
                        for ref in parts(by_id[id]["successor_probe_source"], " | ")
                    }
                    self.assertLessEqual(set(supporting), fixture_probes)
        self.assertEqual(observed, OPEN_STATES)

    def checked_current_bytes(self, revision, path):
        local = ROOT / path
        self.assertTrue(local.is_file() and not local.is_symlink(),
                        f"Missing or linked checkout proof: {path}")
        committed = git_bytes("cat-file", "blob", f"{revision}:{path}")
        indexed = git_bytes("cat-file", "blob", f":{path}")
        self.assertTrue(indexed == committed, f"Index proof differs from {revision}: {path}")
        checkout = local.read_bytes()
        # Checkout conversion can add CR before LF. Hash the unchanged Git blob.
        self.assertTrue(checkout == committed or checkout.replace(b"\r\n", b"\n") == committed,
                        f"Checkout proof differs from {revision}: {path}")
        return committed

    def test_proof_sources_match_declared_bytes_and_symbols(self):
        refs = {
            ref for row in self.rows
            for column in ("successor_probe_source", "legacy_comparison_source")
            for ref in parts(row[column], " | ")
        }
        self.assertTrue(refs, "No supporting or legacy proof source references")
        revision = git_bytes("rev-parse", "--verify", "HEAD^{commit}").decode("ascii").strip()
        current_data = {}
        baseline_data = {}
        for ref in sorted(refs):
            with self.subTest(reference=ref):
                matched = PROOF.fullmatch(ref)
                self.assertIsNotNone(matched, "Expected path#symbol@origin:sha256")
                path, symbol, origin, sha = matched.groups()
                relative = PurePosixPath(path)
                self.assertFalse(relative.is_absolute() or ".." in relative.parts or "\\" in path)
                self.assertTrue(path.startswith("egp-validation/"))
                if path not in current_data:
                    current_data[path] = self.checked_current_bytes(revision, path)
                source = current_data[path]
                if origin == "baseline":
                    if path not in baseline_data:
                        baseline_data[path] = git_bytes("cat-file", "blob", f"{BASELINE}:{path}")
                    source = baseline_data[path]
                self.assertEqual(hashlib.sha256(source).hexdigest(), sha,
                                 f"{origin} digest differs for {path}")
                if relative.suffix == ".targets":
                    self.assertIn(symbol.encode("utf-8"), source)
                elif relative.suffix == ".py":
                    tree = ast.parse(source, filename=path)
                    if symbol == "body":
                        self.assertTrue(tree.body, path)
                    else:
                        self.assertIn(symbol, {node.name for node in ast.walk(tree)
                                               if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))})
                else:
                    self.assertRegex(source.decode("utf-8"), rf"(?m)^[ \t]*[\w:<>&* ,]+\s+{re.escape(symbol)}\s*\(")


if __name__ == "__main__":
    unittest.main()
