"""Offline checks for the scroll continuity ledger and its evidence boundaries."""

import hashlib
from pathlib import PurePosixPath
import re
import unittest

from test_continuity import BASELINE, TABLES, git, read_tsv


ENGINE = "ecf906306ff94958aaf7e70481b09f51c37fbf46"
DIRECTORY = "egp-validation/tests/quality_core/scroll"
FIXTURE = "r0-successor.ui-scroll-selection-focus"
QUALITY = "R0-SUC-core-scroll-boundary"
PLATFORMS = "Windows x64 | Linux x86_64 X11 | Linux x86_64 Wayland"
STUB = "stubbed native method oracle only"
CASES = {
    "product-fixture": (
        "product-native-touch", "product-emulated-touch", "product-emulated-wheel",
        "product-native-wheel", "product-result",
    ),
    "stub-oracle": ("boundary-native-touch", "boundary-emulated-touch", "boundary-wheel"),
    "source-rule-needs-capture": (
        "follow-focus", "resize", "endpoints", "keyboard-scrollbar-arrows",
        "keyboard-home-end", "keyboard-focus-order",
    ),
    "needs-capture": ("selection",),
}


def baseline_file(path):
    """Resolve a portable corpus path in the original root or its engine gitlink."""
    relative = PurePosixPath(path)
    if relative.is_absolute() or relative.as_posix() != path or ".." in relative.parts or "\\" in path:
        raise ValueError(f"Nonportable source path: {path}")
    if path.startswith("egp-engine/"):
        return git("-C", "egp-engine", "show", f"{ENGINE}:{path.removeprefix('egp-engine/')}")
    return git("show", f"{BASELINE}:{path}")


def contains(text, *fragments):
    for fragment in fragments:
        if fragment not in text:
            raise ValueError(f"Missing required evidence: {fragment}")


def index_cases(rows):
    indexed = {}
    for row in rows:
        case = row["interaction_id"].removeprefix("r0-scroll.")
        if row["interaction_id"] != f"r0-scroll.{case}" or case in indexed:
            raise ValueError(f"Invalid or duplicated scroll ID: {case}")
        indexed[case] = row
    expected = {case for cases in CASES.values() for case in cases}
    if indexed.keys() != expected:
        raise ValueError("Scroll interaction omitted or unexpected")
    return indexed


def check_expectation_boundary(row, status):
    if row["expectation_status"] != status or row["execution_status"] != "not run":
        raise ValueError("Incorrect expectation status or unsupported execution claim")
    scope = STUB if status == "stub-oracle" else PLATFORMS
    if row["qualification_scope"] != scope:
        raise ValueError("Incorrect evidence scope")
    if not row["needs_capture"].strip():
        raise ValueError("Missing capture requirement")
    expected = row["expected_from_source"]
    if status.endswith("needs-capture") and not re.search(
        r"need(?:s)? capture|require a fixture trace|no .*asserted|not measured", expected, re.IGNORECASE
    ):
        raise ValueError("Unsupported expectation presented as captured")
    if status.endswith("needs-capture") and re.search(
        r"\b(?:counts?|deliveries|signals|starts|ends|offsets?)\s*(?:=|:|is|are)?\s*\d+\b",
        expected, re.IGNORECASE,
    ):
        raise ValueError("Unsupported numeric capture claim")


def check_touch(row, device):
    contains(row["input_sequence"], f"Device {device}", "SubViewport 256x256", "ScrollContainer 128x128",
             "content minimum 1000x1000", "deadzone 8", "set to 200", "settle three frames",
             "Press index 0 at (60,60)", "drag to (60,36) relative (0,-24)",
             "cancel-release index 0 at (60,36)", "Push all three through the SubViewport")
    contains(row["expected_from_source"], "Input events 3", "GUI deliveries 3", "starts 1", "ends 1",
             "final vertical > measured initial vertical")
    if "224" in row["expected_from_source"]:
        raise ValueError("Stub endpoint promoted to product evidence")


class ScrollContinuityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = read_tsv(TABLES / "scroll-interactions.tsv")
        cls.cases = index_cases(cls.rows)
        cls.managed = baseline_file(f"{DIRECTORY}/ScrollRegression.cs").decode()
        cls.stub = baseline_file(f"{DIRECTORY}/source_boundary.py").decode()

    def test_ledger_identity_and_baseline_source_anchors(self):
        self.assertEqual(git("rev-parse", f"{BASELINE}:egp-engine").decode().strip(), ENGINE)
        blobs = {}
        for row in self.rows:
            with self.subTest(case=row["interaction_id"]):
                self.assertEqual((row["baseline_root"], row["baseline_engine"]), (BASELINE, ENGINE))
                refs = [part.split("#", 1) for part in row["source_refs"].split(" | ")]
                recorded = [part.rsplit("=", 1) for part in row["source_sha256"].split(" | ")]
                self.assertEqual(len(recorded), len(dict(recorded)))
                self.assertEqual(set(dict(recorded)), {path for path, _ in refs})
                for path, anchor in refs:
                    if path not in blobs:
                        blobs[path] = baseline_file(path)
                    self.assertTrue(anchor)
                    self.assertIn(anchor, blobs[path].decode("utf-8-sig"), path)
                    self.assertEqual(dict(recorded)[path], hashlib.sha256(blobs[path]).hexdigest())
        self.assertEqual(len(blobs), 10)

    def test_scroll_links_resolve_in_the_83_file_corpus(self):
        fixtures = read_tsv(TABLES / "fixtures.tsv")
        associated = read_tsv(TABLES / "associated.tsv")
        replacement = read_tsv(TABLES / "replacements.tsv")
        self.assertEqual((len(fixtures), len(associated), len(replacement)), (48, 35, 83))
        all_rows = fixtures + associated
        fields = ("baseline_path", "proposed_successor_test_id", "related_proposed_test_ids",
                  "retirement_pass_condition")
        def identities(rows):
            return [tuple(row[field] for field in fields) for row in rows]

        self.assertEqual(identities(all_rows), identities(replacement))
        self.assertEqual(len({row["baseline_path"] for row in all_rows}), 83)
        ids = {row["proposed_successor_test_id"] for row in all_rows}
        self.assertEqual(len(ids), 83)
        for row in all_rows:
            self.assertLessEqual(set(filter(None, row["related_proposed_test_ids"].split(","))), ids)
        scroll = [row for row in replacement if row["baseline_path"].startswith(DIRECTORY + "/")]
        self.assertEqual({row["baseline_path"] for row in scroll}, {
            f"{DIRECTORY}/main.tscn", f"{DIRECTORY}/project.godot", f"{DIRECTORY}/ScrollRegression.csproj",
        })
        for row in scroll:
            self.assertEqual(row["related_quality_successor_ids"], QUALITY)
            self.assertEqual(row["proposed_successor_test_id"] if row["item_kind"] == "fixture"
                             else row["related_proposed_test_ids"], FIXTURE)
        quality = [row for row in read_tsv(TABLES / "quality-map.tsv") if row["registry_id"] == "core-scroll-boundary"]
        self.assertEqual([row["intended_successor_id"] for row in quality], [QUALITY])
        contains(quality[0]["successor_acceptance"], FIXTURE)
        for row in self.rows:
            self.assertEqual((row["fixture_successor_id"], row["quality_successor_id"]), (FIXTURE, QUALITY))

    def test_product_touch_and_wheel_records_follow_the_managed_fixture(self):
        contains(self.managed, "i < 3", "Vector2I(256, 256)", "HandleInputLocally = true",
                 "Vector2(128, 128)", "ScrollDeadzone = 8", "Vector2(1000, 1000)",
                 "ScrollHorizontal = 200", "ScrollVertical = 200")
        touch = self.managed.split("private async Task RunTouch", 1)[1].split("private async Task RunMouseControl", 1)[0]
        contains(touch, "Index = 0, Pressed = true, Position = new Vector2(60, 60)",
                 "Index = 0, Position = new Vector2(60, 36), Relative = new Vector2(0, -24)",
                 "Index = 0, Pressed = false, Canceled = true, Position = new Vector2(60, 36)",
                 "delivered == 3", "after > before", "started == 1 && ended == 1")
        self.assertEqual(touch.count("view.PushInput("), 3)
        self.assertLess(touch.index("view.PushInput(press"), touch.index("view.PushInput(drag"))
        self.assertLess(touch.index("view.PushInput(drag"), touch.index("view.PushInput(release"))
        for device, suffix, source_case in ((0, "native-touch", "native-touch"), (-1, "emulated-touch", "mouse-emulated-touch")):
            row = self.cases[f"product-{suffix}"]
            self.assertEqual(row["legacy_case"], source_case)
            contains(self.managed, f'RunTouch({device}, "{source_case}")')
            check_touch(row, device)
        wheel = self.managed.split("private async Task RunMouseControl", 1)[1]
        contains(wheel, "Device = -1", "Device = 0", "MouseButton.WheelDown", "Factor = 1",
                 "ignored == before", "after > before && started == 0")
        self.assertEqual(wheel.count("view.PushInput("), 2)
        self.assertEqual(wheel.count("Position = new Vector2(60, 60)"), 4)
        emulated, native = (self.cases[f"product-{kind}-wheel"] for kind in ("emulated", "native"))
        self.assertEqual(emulated["legacy_case"], native["legacy_case"])
        contains(emulated["input_sequence"], "WheelDown", "(60,60)", "factor 1", "device -1")
        contains(emulated["expected_from_source"], "events 1", "equals measured initial vertical")
        contains(native["input_sequence"], "device 0 WheelDown", "factor 1", "(60,60)")
        contains(native["expected_from_source"], "events 1 here, 2 across", "final vertical > initial", "starts 0")
        contains(self.managed, "schema = 1", "success = failure == null", "SCROLL_REGRESSION_PASS", "failure == null ? 0 : 1")
        contains(self.cases["product-result"]["expected_from_source"], "Three ordered JSON case entries",
                 "schema 1", "success true", "null failure", "SCROLL_REGRESSION_PASS", "exit 0")

    def test_boundary_oracle_keeps_stub_counts_and_historical_predecessor_separate(self):
        contains(self.stub, "value=200,page=100", "std::fmin(900,d)", "deadzone=8", "relative={0,-24}",
                 "p->pressed=false;p->canceled=true", "c.v.value==224&&c.h.value==200",
                 "c.started==1&&c.ended==1&&!c.drag_touching")
        for device, suffix in ((0, "native-touch"), (-1, "emulated-touch")):
            row = self.cases[f"boundary-{suffix}"]
            observation = f"device={device} scroll=224 started=1 ended=1 pass=1"
            contains(self.stub, f"'{observation}'")
            if device == 0:
                contains(row["input_sequence"], "h=200 v=200", "page=100", "deadzone=8", "[0,900]",
                         "One press", "one drag relative (0,-24)", "one canceled release")
            else:
                contains(row["input_sequence"], "same three direct calls", "device -1")
            contains(row["expected_from_source"], "v=224", "h=200", "starts 1", "ends 1", "dragging false", observation)
        contains(self.stub, "'device=-1 scroll=200 started=0 ended=0 pass=0'", "'wheel-control pass=1'",
                 "c.v.value==200", "c.v.value>200&&c.started==0")
        contains(self.cases["boundary-emulated-touch"]["needs_capture"], "predecessor-only", "v=200", "starts=0", "ends=0")
        contains(self.cases["boundary-wheel"]["input_sequence"], "v=200", "device -1 and then device 0", "factor 1")
        contains(self.cases["boundary-wheel"]["expected_from_source"], "v=200", "above 200", "starts 0", "wheel-control pass=1")

    def test_capture_cases_have_no_product_results(self):
        for status, cases in CASES.items():
            for case in cases:
                with self.subTest(case=case):
                    check_expectation_boundary(self.cases[case], status)
        for case, terms in {
            "follow-focus": ("focus", "offsets"),
            "selection": ("selected key", "selection notifications"),
            "resize": ("sizes", "offsets"),
            "endpoints": ("range configurations", "axis positions"),
            "keyboard-scrollbar-arrows": ("pressed action", "event counts"),
            "keyboard-home-end": ("Home/End positions", "event counts"),
            "keyboard-focus-order": ("focused stable key", "selected keys"),
        }.items():
            contains(self.cases[case]["needs_capture"], *terms)

    def test_an_omitted_case_or_touch_event_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "omitted"):
            index_cases([r for r in self.rows if r is not self.cases["product-emulated-touch"]])
        row = self.cases["product-native-touch"]
        with self.assertRaisesRegex(ValueError, "cancel-release"):
            check_touch({**row, "input_sequence": row["input_sequence"].replace("cancel-release index 0 at (60,36)", "release")}, 0)
        with self.assertRaisesRegex(ValueError, "GUI deliveries 3"):
            check_touch({**row, "expected_from_source": row["expected_from_source"].replace("GUI deliveries 3", "GUI deliveries 2")}, 0)

    def test_unsupported_claims_are_rejected(self):
        resize = self.cases["resize"]
        with self.assertRaisesRegex(ValueError, "execution claim"):
            check_expectation_boundary({**resize, "execution_status": "passed"}, "source-rule-needs-capture")
        with self.assertRaisesRegex(ValueError, "numeric capture claim"):
            check_expectation_boundary({**resize, "expected_from_source": "Offsets = 224; other counts need capture."},
                                       "source-rule-needs-capture")
        with self.assertRaisesRegex(ValueError, "Stub endpoint"):
            touch = self.cases["product-native-touch"]
            check_touch({**touch, "expected_from_source": touch["expected_from_source"] + " Exactly 224."}, 0)
        with self.assertRaisesRegex(ValueError, "evidence scope"):
            check_expectation_boundary({**self.cases["boundary-wheel"], "qualification_scope": PLATFORMS}, "stub-oracle")


if __name__ == "__main__":
    unittest.main()
