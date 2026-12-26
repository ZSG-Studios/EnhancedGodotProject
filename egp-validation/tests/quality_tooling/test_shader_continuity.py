"""S0 source-ledger regressions. Only pinned Git blobs are read as source."""

from collections import Counter
import csv
import hashlib
import io
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[3]
TABLES = ROOT / "egp-validation/tests/continuity"
PINS = {
    "root": "83e2c76c19d00b7154dda4cd055423f051367cf4",
    "engine": "ecf906306ff94958aaf7e70481b09f51c37fbf46",
    "gde": "e1002b81cb30532a1c82578c95a908f4df1e7415",
}
REPOS = {"root": ROOT, "engine": ROOT / "egp-engine"}
SHADER_SUFFIXES = {".glsl", ".slang", ".gdshader", ".gdshaderinc", ".hlsl",
                   ".wgsl", ".vert", ".frag", ".comp"}
INCLUDE = re.compile(rb'^\s*#include\s+"([^"]+)"', re.MULTILINE)
CASES = {
    "S0-V01", "S0-V02", "S0-V03-normal", "S0-V03-fail", "S0-V04", "S0-V05",
    "S0-V06-preview", "S0-V06-debug-export", "S0-V06-release-export",
}


def git(repo, *args, data=None):
    return subprocess.run(
        ["git", "--no-optional-locks", "-C", str(REPOS[repo]), *args],
        input=data, capture_output=True, check=True,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
    ).stdout


def read_tsv(name):
    with (TABLES / name).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t", quoting=csv.QUOTE_NONE)
        header = reader.fieldnames
        rows = list(reader)
    if not header or len(set(header)) != len(header) or not rows:
        raise ValueError(f"Missing or invalid ledger: {name}")
    if any(None in row or None in row.values() for row in rows):
        raise ValueError(f"Malformed ledger: {name}")
    return rows


def object_ids(repo):
    listing = git(repo, "ls-tree", "-r", "-z", PINS[repo])
    objects = {}
    for record in listing.rstrip(b"\0").split(b"\0"):
        meta, _, path = record.partition(b"\t")
        _, kind, oid = meta.split()
        objects[path.decode("utf-8")] = (kind.decode("ascii"), oid.decode("ascii"))
    return objects


def read_blobs(repo, oids):
    request = "".join(oid + "\n" for oid in oids).encode("ascii")
    stream = io.BytesIO(git(repo, "cat-file", "--batch", data=request))
    blobs = {}
    for oid in oids:
        actual, kind, size = stream.readline().decode("ascii").split()
        if actual != oid or kind != "blob":
            raise ValueError(f"Unexpected {repo} Git object: {oid}")
        body = stream.read(int(size))
        if len(body) != int(size) or stream.read(1) != b"\n":
            raise ValueError(f"Incomplete {repo} Git blob: {oid}")
        blobs[oid] = body
    if stream.read():
        raise ValueError(f"Unexpected data after {repo} Git blobs")
    return blobs


class ShaderContinuityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shader = read_tsv("shader-producers.tsv")
        cls.visual = read_tsv("visual-traces.tsv")
        cls.trees = {repo: object_ids(repo) for repo in REPOS}
        cls.sources = {row["id"]: row for row in cls.shader if row["kind"] == "source"}
        cls.blobs = {
            repo: read_blobs(repo, sorted({
                cls.trees[repo][row["path"]][1]
                for row in cls.sources.values() if row["repository"] == repo
            })) for repo in REPOS
        }

    def test_source_inventory_covers_shader_files_and_matches_pinned_bytes(self):
        ids = [row["id"] for row in self.shader]
        self.assertNotIn("", ids)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(Counter(row["kind"] for row in self.shader),
                         {"source": 243, "include": 110, "route": 12, "gate": 9})
        expected = {
            f"{repo}:{path}"
            for repo, tree in self.trees.items()
            for path, (kind, _) in tree.items()
            if kind == "blob" and PurePosixPath(path).suffix in SHADER_SUFFIXES
        }
        self.assertEqual(len(expected), 127)
        self.assertEqual(expected, {
            key for key, row in self.sources.items()
            if PurePosixPath(row["path"]).suffix in SHADER_SUFFIXES
        })
        for key, row in self.sources.items():
            with self.subTest(source=key):
                repo, path = row["repository"], row["path"]
                self.assertEqual(key, f"{repo}:{path}")
                self.assertEqual(row["revision"], PINS[repo])
                self.assertEqual(self.trees[repo][path], ("blob", row["blob_oid"]))
                self.assertEqual(row["sha256"], hashlib.sha256(self.blobs[repo][row["blob_oid"]]).hexdigest())

    def test_producer_routes_and_literal_edges_have_live_baseline_inputs(self):
        gates = {row["id"] for row in self.shader if row["kind"] == "gate"}
        self.assertEqual(gates, {f"G{i:02d}" for i in range(1, 10)})
        route_rows = [row for row in self.shader if row["kind"] == "route"]
        self.assertEqual(len(route_rows), 12)
        for row in route_rows:
            with self.subTest(route=row["id"]):
                _, separator, references = row["producer_or_reference"].partition(" | ")
                self.assertTrue(separator and references)
                self.assertLessEqual({key.strip() for key in references.split(";")}, self.sources.keys())
                self.assertLessEqual(set(row["gates"].split()), gates)
                self.assertEqual(row["status"], "pending-measurement")

        expected_edges = set()
        for key, row in self.sources.items():
            path = row["path"]
            role = row["producer_or_reference"].partition(" | ")[0]
            if row["repository"] != "engine" or not (path.endswith(".glsl") or "include-input" in role):
                continue
            body = self.blobs["engine"][row["blob_oid"]]
            for raw in INCLUDE.findall(body):
                include = raw.decode("utf-8")
                target = posixpath.normpath(
                    include if include.startswith("thirdparty/") else posixpath.join(posixpath.dirname(path), include)
                )
                if self.trees["engine"].get(target, (None,))[0] == "blob":
                    self.assertIn(f"engine:{target}", self.sources, f"Unmapped include of {key}")
                    expected_edges.add(f"{key} -> engine:{target}")
        self.assertEqual({
            row["id"] for row in self.shader if row["kind"] == "include"
        }, expected_edges)

    def test_generated_shader_routes_and_header_consumers(self):
        generated = {}
        consumers = []
        engine = self.trees["engine"]
        for path in engine:
            if not path.endswith(".glsl") or not path.startswith((
                "servers/rendering/renderer_rd/shaders/", "modules/betsy/", "modules/lightmapper_rd/",
            )):
                continue
            row = self.sources[f"engine:{path}"]
            reference = row["producer_or_reference"]
            builder = "build_raw_header" if path.endswith("_inc.glsl") or path.startswith("modules/") else "build_rd_header"
            generated[path] = builder
            with self.subTest(shader=path):
                self.assertIn(f" -> {builder} -> {path}.gen.h", reference)
                for field in reference.split(" | "):
                    if not field.startswith("header consumers "):
                        continue
                    for consumer in field.removeprefix("header consumers ").split(";"):
                        consumer_path, _, line = consumer.strip().rpartition(":")
                        kind, oid = engine[consumer_path]
                        self.assertEqual(kind, "blob")
                        consumers.append((path, consumer_path, int(line), oid))

        self.assertEqual(list(generated.values()).count("build_raw_header"), 31)
        self.assertEqual(list(generated.values()).count("build_rd_header"), 81)
        self.assertTrue(consumers, "No header consumer references were retained")
        blobs = read_blobs("engine", sorted({oid for _, _, _, oid in consumers}))
        for shader, consumer, line, oid in consumers:
            with self.subTest(shader=shader, consumer=consumer, line=line):
                lines = blobs[oid].splitlines()
                self.assertTrue(1 <= line <= len(lines))
                included = INCLUDE.match(lines[line - 1])
                self.assertIsNotNone(included)
                self.assertEqual(PurePosixPath(included[1].decode("utf-8")).name,
                                 PurePosixPath(shader + ".gen.h").name)

    def test_embedded_and_secondary_calls_remain_explicitly_classified(self):
        plan = git("root", "show", PINS["root"] + ":Plan/EGP-Shader-Packs.md").decode("utf-8")
        inventory = plan.split("### Embedded and generated sources", 1)[1].split("### Non-file entry points", 1)[0]
        embedded = set(re.findall(r"^\| `([^`]+\.(?:cpp|h))` \|", inventory, re.M))
        secondary = set(re.findall(r"^- `([^`]+\.(?:cpp|h))`$", inventory, re.M))
        self.assertEqual(len(embedded), 38)
        self.assertEqual(len(secondary), 16)
        for path in sorted(embedded | secondary):
            with self.subTest(path=path):
                row = self.sources[f"engine:{path}"]
                reference = row["producer_or_reference"]
                self.assertTrue(reference and row["disposition"] and row["expected_evidence"])
                if path in embedded:
                    self.assertIn("embedded", reference.partition(" | ")[0])
                    self.assertEqual(row["status"], "static")
                else:
                    self.assertIn(row["status"], {
                        "unclassified", "classified-pending-trace", "classified-static",
                    })
                    if row["status"] == "unclassified":
                        self.assertIn("callsite", reference.partition(" | ")[0])

    def test_visual_cases_keep_exact_baseline_inputs_and_open_gaps(self):
        self.assertCountEqual([row["case_id"] for row in self.visual], CASES)
        for repo, path in (("engine", "egp-engine"), ("gde", "egp-gde")):
            self.assertEqual(self.trees["root"][path], ("commit", PINS[repo]))
        referenced = set()
        for row in self.visual:
            with self.subTest(case=row["case_id"]):
                self.assertEqual([row[f"baseline_{repo}"] for repo in PINS], list(PINS.values()))
                self.assertCountEqual(row["platforms"].split("|"), ["linux-x86_64", "windows-x64"])
                self.assertEqual(row["renderer"], "vulkan/forward_plus")
                self.assertTrue(row["readiness"].startswith(("ready-after-staging", "blocked-")))
                self.assertTrue(row["oracle"] and row["expected_observations"] and row["open_gaps"])
                paths = set()
                for pair in row["baseline_input_blobs"].split("|"):
                    path, separator, oid = pair.partition("=")
                    self.assertTrue(separator and path and oid)
                    self.assertNotIn(path, paths)
                    paths.add(path)
                    referenced.add((path, oid))
                    self.assertEqual(self.trees["root"].get(path), ("blob", oid), path)
        self.assertEqual(len(referenced), 35)


if __name__ == "__main__":
    unittest.main()
