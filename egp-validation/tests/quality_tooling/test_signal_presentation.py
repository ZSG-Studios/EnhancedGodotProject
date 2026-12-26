"""Offline regression for the authored Signal Recovery presentation samples."""

from fractions import Fraction
import re
import unittest

from test_continuity import TABLES, read_tsv
from test_signal_trace import SCENARIO, grouped_actions, observation_index, typed_payload


PERIOD = 128


class SignalPresentationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.actions = grouped_actions(read_tsv(TABLES / "signal-actions.tsv"))["local-mission"]
        cls.observations = observation_index(read_tsv(TABLES / "signal-observations.tsv"))
        cls.rows = read_tsv(TABLES / "signal-presentation.tsv")

    def test_view_order_and_committed_snapshot_bindings(self):
        overview = self.actions["seed-view"]
        rover = self.actions["rover-view"]
        self.assertLess(int(overview["seq"]), int(rover["seq"]))
        self.assertEqual(overview["operation"], "SelectView")
        self.assertEqual(rover["operation"], "SelectView")
        self.assertEqual(typed_payload(overview), {"mode": "Overview"})
        self.assertEqual(typed_payload(rover), {"mode": "Rover"})
        self.assertEqual(self.observations["SR-L08"]["trigger"], "Select Overview then Rover at matched committed ticks")
        self.assertIn("same simulation tick", self.observations["SR-L08"]["documented_limit"])

        groups = {}
        pairs = {"SR-SNAP-LOCAL-A": "seed-view", "SR-SNAP-LOCAL-B": "rover-view"}
        for row in self.rows:
            if row["observation_id"] != "SR-V01":
                continue
            snapshot = row["snapshot_to_id"]
            with self.subTest(sample=row["sample_id"]):
                self.assertEqual(row["sample_group"], "matched-local-capture")
                self.assertEqual(row["snapshot_from_id"], snapshot)
                self.assertEqual(row["action_step_id"], pairs[snapshot])
                self.assertIn(f"Bind {snapshot}", row["sampling_rule"])
                self.assertIn(f"at {pairs[snapshot]}", row["sampling_rule"])
                self.assertRegex(row["sampling_rule"], r"\bblend=1$")
                group = groups.setdefault(row["camera_id"], [])
                self.assertEqual(row["paired_sample_id"], group[0]["sample_id"] if group else "-")
                group.append(row)
        self.assertEqual(set(groups), {"SR-CAM-ROVER-FROZEN", "SR-CAM-OVERVIEW-FROZEN"})
        for camera, frames in groups.items():
            with self.subTest(camera=camera):
                self.assertEqual([row["snapshot_to_id"] for row in frames], list(pairs))
                self.assertEqual(frames[0]["authored_input"], frames[1]["authored_input"])
                self.assertRegex(frames[0]["authored_input"], r"54 deg FOV, zoom 1;.*\) m(?:;| looking at )")
                self.assertIn("far plane 2048 m", frames[0]["authored_input"])
                self.assertIn("identical recorded native extent", frames[0]["authored_input"])

    def test_phase_wrap_and_retarget_are_continuous(self):
        self.assertIn("phase (samples)", self.observations["SR-P01"]["observables_units"])
        self.assertIn("blend [0,1]", self.observations["SR-P01"]["observables_units"])
        self.assertIn("output pose (m)", self.observations["SR-P01"]["observables_units"])
        groups = {}
        for row in self.rows:
            if row["observation_id"] != "SR-P01":
                continue
            with self.subTest(sample=row["sample_id"]):
                self.assertEqual(row["camera_id"], "-")
                self.assertEqual(row["action_step_id"], "-")
                sequence = groups.setdefault(row["sample_group"], [])
                self.assertEqual(row["paired_sample_id"], sequence[-1]["sample_id"] if sequence else "-")
                sequence.append(row)
        self.assertEqual(set(groups), {"wrap-only", "retarget-at-half"})

        wrap = groups["wrap-only"]
        retarget = groups["retarget-at-half"]
        self.assertEqual([row["sample_id"] for row in wrap], ["SR-P01-W00", "SR-P01-W50", "SR-P01-W100"])
        self.assertEqual([row["sample_id"] for row in retarget],
                         ["SR-P01-RPRE", "SR-P01-RPOST", "SR-P01-R50", "SR-P01-R100"])
        old_edge = ("SR-SNAP-PH127", "SR-SNAP-PH000")
        new_edge = ("SR-SNAP-PH000", "SR-SNAP-PH002")
        self.assertEqual([(row["snapshot_from_id"], row["snapshot_to_id"]) for row in wrap + retarget],
                         [old_edge] * 4 + [new_edge] * 3)

        def blend(row):
            match = re.search(r"\bblend=([0-9]+(?:\.[0-9]+)?)(?![\d.])", row["sampling_rule"])
            self.assertIsNotNone(match, row["sample_id"])
            return Fraction(match[1])

        def phase(row):
            match = re.search(r"\bphase (?:remains )?([0-9]+(?:\.[0-9]+)?) (?:of|modulo) (\d+)\b",
                              row["expected_source_invariant"])
            self.assertIsNotNone(match, row["sample_id"])
            self.assertEqual(int(match[2]), PERIOD, row["sample_id"])
            return Fraction(match[1])

        def forward(start, end, fraction):
            return (start + (end - start) % PERIOD * fraction) % PERIOD

        self.assertEqual([blend(row) for row in wrap], [0, Fraction(1, 2), 1])
        self.assertEqual([blend(row) for row in retarget], [Fraction(1, 2), 0, Fraction(1, 2), 1])
        self.assertEqual([phase(row) for row in wrap], [forward(127, 0, blend(row)) for row in wrap])
        boundary = forward(127, 0, blend(retarget[0]))
        self.assertEqual(phase(retarget[0]), boundary)
        self.assertEqual(phase(retarget[1]), boundary)
        self.assertIn("before any time advance", retarget[1]["sampling_rule"])
        self.assertEqual([phase(row) for row in retarget[1:]],
                         [forward(boundary, 2, blend(row)) for row in retarget[1:]])
        self.assertIn("remaining forward delta is 2.5 samples", retarget[1]["expected_source_invariant"])

    def test_capture_identities_and_pending_tolerances(self):
        self.assertEqual(len(self.rows), 11)
        for field in ("sample_id", "capture_id"):
            values = [row[field] for row in self.rows]
            self.assertNotIn("-", values)
            self.assertEqual(len(values), len(set(values)), field)
        for row in self.rows:
            with self.subTest(sample=row["sample_id"]):
                self.assertEqual(row["scenario_id"], SCENARIO)
                self.assertEqual(row["variant"], "local-mission")
                self.assertEqual(row["status"], "specified-unrun")
                self.assertTrue(all(row.values()))
                if row["observation_id"] == "SR-P01":
                    self.assertRegex(row["capture_id"], r"^SR-TRACE-[A-Z0-9]+$")
                    self.assertRegex(row["pending_runtime_evidence"], r"sample timestamps and float/pose tolerances pending$")
                else:
                    self.assertEqual(row["observation_id"], "SR-V01")
                    self.assertRegex(row["capture_id"], r"^SR-CAP-[OR][AB]$")
                    self.assertIn("linear source albedo (0.42,0.59,0.87)", row["expected_source_invariant"])
                    self.assertIn("nonempty selected-drone material mask", row["expected_source_invariant"])
                    self.assertRegex(row["pending_runtime_evidence"], r"tolerance from repeated matched frames pending$")
        visual = self.observations["SR-V01"]
        for unit in ("native resolution (px)", "material mask (px)", "linear RGB"):
            self.assertIn(unit, visual["observables_units"])
        self.assertIn("pending matched repeats", visual["assertion"])
        self.assertIn("pose/continuity tolerance pending", self.observations["SR-P01"]["assertion"])


if __name__ == "__main__":
    unittest.main()
