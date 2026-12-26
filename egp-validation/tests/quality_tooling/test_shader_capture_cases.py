"""Source-only contract for the S0 shader-capture and visual-trace tables."""

from collections import Counter
import csv
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[3]
CONTINUITY = ROOT / "egp-validation/tests/continuity"

# Independent case-to-producer and case-to-visual expectations from S0-08.
CASES = {
    "S0-C01": ("editor/scene/material_editor_plugin.cpp", (
        "S0-V06-preview", "S0-V06-debug-export", "S0-V06-release-export",
    )),
    "S0-C02": ("modules/glslang/register_types.cpp", ("S0-V01", "S0-V06-preview")),
    "S0-C03": ("modules/lightmapper_rd/lightmapper_rd.cpp", ()),
    "S0-C04": ("scene/resources/shader.cpp", ()),
    "S0-C05": ("scene/resources/shader_include_resource_format.cpp", ()),
    "S0-C06": ("scene/resources/shader_resource_format.cpp", ()),
    "S0-C07": ("servers/rendering/dummy/storage/material_storage.cpp", ()),
    "S0-C08": ("servers/rendering/renderer_rd/shader_rd.cpp", (
        "S0-V01", "S0-V04", "S0-V06-preview", "S0-V06-debug-export", "S0-V06-release-export",
    )),
    "S0-C09": ("servers/rendering/rendering_device.cpp", ("S0-V01",)),
    "S0-C10": ("servers/rendering/rendering_device_binds.cpp", ("S0-V06-preview",)),
    "S0-C11": ("servers/rendering/rendering_server_default.h", ()),
}

# Declarations have no separate capture row. These are their implementation or
# consumer inputs, with an existing capture for each runtime route they serve.
DECLARATIONS = {
    "modules/glslang/shader_compile.h": tuple(CASES[case][0] for case in ("S0-C02", "S0-C09", "S0-C10")),
    "servers/rendering/dummy/storage/material_storage.h": (CASES["S0-C07"][0],),
    "servers/rendering/rendering_device.h": (CASES["S0-C09"][0],),
    "servers/rendering/rendering_server.h": (CASES["S0-C04"][0], CASES["S0-C11"][0]),
    "servers/rendering/storage/material_storage.h": (
        CASES["S0-C07"][0], "servers/rendering/renderer_rd/storage_rd/material_storage.cpp",
    ),
}

VISUAL_WITHOUT_CAPTURE_LINKS = {
    "S0-V02", "S0-V03-normal", "S0-V03-fail", "S0-V05",
}


def read_tsv(name):
    with (CONTINUITY / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


class ShaderCaptureCasesTest(unittest.TestCase):
    def rows_by_id(self, name, key):
        rows = read_tsv(name)
        counts = Counter(row[key] for row in rows)
        self.assertNotIn("", counts, name)
        self.assertEqual(
            [row_id for row_id, count in counts.items() if count > 1], [],
            f"Duplicate {key} in {name}",
        )
        return {row[key]: row for row in rows}

    def assert_source_row(self, row, path):
        self.assertEqual((row["kind"], row["repository"], row["path"]), ("source", "engine", path))
        self.assertTrue((ROOT / "egp-engine" / path).is_file(), path)

    def test_pending_observations_have_one_capture_and_real_targets(self):
        ledger = self.rows_by_id("shader-producers.tsv", "id")
        captures = self.rows_by_id("shader-capture-cases.tsv", "case_id")
        self.assertEqual(captures.keys(), CASES.keys())
        pending = Counter({row_id: 1 for row_id, row in ledger.items()
                           if row["status"] == "classified-pending-trace"})
        self.assertEqual(sum(pending.values()), 11)
        self.assertEqual(Counter(row["producer_id"] for row in captures.values()), pending)

        for case_id, (producer, _) in CASES.items():
            with self.subTest(case=case_id):
                row = captures[case_id]
                producer_id = f"engine:{producer}"
                self.assertEqual(row["producer_id"], producer_id)
                self.assert_source_row(ledger[producer_id], producer)
                self.assertEqual(row["gates"], ledger[producer_id]["gates"])
                self.assertEqual(row["platforms"], "linux-x86_64|windows-x64")
                for field in ("readiness", "target_profile", "capture_recipe", "expected_observables", "unresolved"):
                    self.assertTrue(row[field].strip(), field)

                targets = set()
                for target in row["fixture_or_source_targets"].split("; "):
                    path, _, locator = target.partition(":")
                    self.assertNotIn(path, targets)
                    targets.add(path)
                    source = ROOT / path
                    self.assertTrue(source.is_file(), path)
                    if locator:
                        self.assertRegex(locator, r"^\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*$")
                        line_count = len(source.read_bytes().splitlines())
                        for span in locator.split(","):
                            start, _, end = span.partition("-")
                            self.assertTrue(1 <= int(start) <= int(end or start) <= line_count, target)
                self.assertIn(f"egp-engine/{producer}", targets)

    def test_declarations_trace_to_existing_implementation_inputs(self):
        ledger = self.rows_by_id("shader-producers.tsv", "id")
        declarations = {
            row_id for row_id, row in ledger.items()
            if row["disposition"].startswith("declaration-only |")
        }
        self.assertEqual(len(declarations), 5)
        self.assertEqual(declarations, {f"engine:{path}" for path in DECLARATIONS})
        captures = self.rows_by_id("shader-capture-cases.tsv", "case_id")
        self.assertTrue(declarations.isdisjoint(row["producer_id"] for row in captures.values()))
        for declaration, inputs in DECLARATIONS.items():
            with self.subTest(declaration=declaration):
                row = ledger[f"engine:{declaration}"]
                self.assert_source_row(row, declaration)
                self.assertEqual(row["status"], "classified-static")
                for path in inputs:
                    self.assert_source_row(ledger[f"engine:{path}"], path)
                    # The compiler definition is named in the disposition.
                    references = row["producer_or_reference"] + " " + row["disposition"]
                    self.assertRegex(references, rf"\b{re.escape(Path(path).name)}\b")

    def test_visual_links_and_baseline_inputs(self):
        visual = self.rows_by_id("visual-traces.tsv", "case_id")
        captures = self.rows_by_id("shader-capture-cases.tsv", "case_id")
        linked = set()
        self.assertEqual(captures.keys(), CASES.keys())
        for case_id, (_, expected) in CASES.items():
            with self.subTest(case=case_id):
                related = captures[case_id]["related_visual_cases"]
                actual = [] if related == "none" else related.split("; ")
                self.assertEqual(Counter(actual), Counter(expected))
                linked.update(actual)

        self.assertEqual(len(linked), 5)
        self.assertTrue(linked.isdisjoint(VISUAL_WITHOUT_CAPTURE_LINKS))
        self.assertEqual(visual.keys(), linked | VISUAL_WITHOUT_CAPTURE_LINKS)
        for case_id, row in visual.items():
            with self.subTest(visual_case=case_id):
                paths = set()
                for item in row["baseline_input_blobs"].split("|"):
                    path, _, blob = item.partition("=")
                    self.assertRegex(blob, r"^[0-9a-f]{40}$")
                    self.assertNotIn(path, paths)
                    paths.add(path)
                    self.assertTrue((ROOT / path).is_file(), path)


if __name__ == "__main__":
    unittest.main()
