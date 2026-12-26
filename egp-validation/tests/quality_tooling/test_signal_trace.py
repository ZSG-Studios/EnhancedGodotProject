"""Offline continuity checks for the authored local Signal Recovery trace."""

from collections import Counter
from decimal import Decimal
import re
import unittest

from test_continuity import BASELINE, TABLES, git, read_tsv


SCENARIO = "r0-successor.demo-wasm-signal-recovery"
DEMO = "egp-project/demos/egp_demo"
ENGINE = "ecf906306ff94958aaf7e70481b09f51c37fbf46"
ACTORS = {
    "Start": "session", "Pause": "session", "Resume": "session", "Stop": "session",
    "Drive": "rover", "Interact": "rover", "Pulse": "rover", "CancelCalibration": "rover",
    "SelectView": "view", "Observe": "trace",
}
LOCAL_STEPS = {
    "SR-L01": "start duplicate-start",
    "SR-L02": "pad-too-early drive-west collect-west",
    "SR-L03": "repeat-west drive-north-early north-too-early",
    "SR-L04": "drive-lab open-lab modal-drive cancel-lab reopen-for-miss",
    "SR-L05": "miss-pulse miss-observed cancel-after-miss reopen-for-catch catch-pulse catch-observed collect-lab",
    "SR-L06": "drive-north collect-north drive-pad complete repeat-complete",
    "SR-L07": "seed-view",
    "SR-L08": "seed-view rover-view",
    "SR-L09": "pause paused-interact",
    "SR-L10": "resume resume-sample",
    "SR-L11": "stop repeat-stop",
}
PAUSED_STEPS = "start overview pause stop-paused repeat-stop".split()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def contains(text, *terms):
    for term in terms:
        require(term in text, f"Missing trace contract text: {term}")


def grouped_actions(rows):
    grouped = {}
    for row in rows:
        variant = row["variant"]
        steps = grouped.setdefault(variant, {})
        step = row["step_id"]
        require(row["scenario_id"] == SCENARIO, f"Wrong scenario: {step}")
        require(step not in steps and row["seq"] == str(len(steps) + 1), f"Duplicate or misordered action: {step}")
        require(ACTORS.get(row["operation"]) == row["actor"], f"Wrong operation or actor: {step}")
        rule = row["tick_rule"]
        control = re.fullmatch(r"control:(?:after-([\w-]+)|([\w-]+)\+(\d+)|\d+)", rule)
        if control:
            anchor = control[1] or control[2]
            require(anchor is None or anchor in steps, f"Control references a missing or future action: {step}")
            require(control[3] is None or int(control[3]) > 0, f"Empty control delay: {step}")
        else:
            require(re.fullmatch(r"next|sim:\d+|rig:\d+|next-until:[A-Za-z]+|first-within:[A-Za-z]+:[1-9]\d*", rule),
                    f"Unknown tick rule: {step}")
        require(all(row[key] for key in ("baseline_expectation", "successor_expectation")), f"Missing expectation: {step}")
        steps[step] = row
    return grouped


def observation_index(rows):
    indexed = {}
    for row in rows:
        id = row["trace_id"]
        require(id not in indexed, f"Duplicate observation: {id}")
        require(row["status"] == "specified-unrun", f"Unsupported runtime claim: {id}")
        require(all(row.values()), f"Incomplete observation: {id}")
        indexed[id] = row
    require(set(indexed) == set(LOCAL_STEPS) | {"SR-L12", "SR-P01", "SR-V01"}, "Wrong observation identities")
    return indexed


def typed_payload(row):
    fields = row["typed_payload"].split(";")
    require(all(re.fullmatch(r"[A-Za-z][\w]*=[^;=]+", field) for field in fields), "Malformed payload")
    parsed = dict(field.split("=", 1) for field in fields)
    require(len(parsed) == len(fields), "Duplicate payload field")
    return parsed


def drive_payload(row, site, contact_range):
    value = typed_payload(row)
    require(value.keys() == {"target_x_m", "target_z_m", "radius_m", "max_ticks"}, "Drive coordinate/tick units differ")
    require((Decimal(value["target_x_m"]), Decimal(value["target_z_m"])) == (site[0], site[2]),
            "Drive target differs from authored X/Z")
    require(Decimal(value["radius_m"]) == Decimal("2.5") < contact_range, "Steering radius must be inside interaction range")
    require(value["max_ticks"] == "600", "Changed provisional drive budget")


def source(path):
    return git("show", f"{BASELINE}:{DEMO}/{path}").decode()


class SignalTraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.action_rows = read_tsv(TABLES / "signal-actions.tsv")
        cls.observation_rows = read_tsv(TABLES / "signal-observations.tsv")
        cls.actions = grouped_actions(cls.action_rows)
        cls.observations = observation_index(cls.observation_rows)
        cls.spec = (TABLES / "signal-recovery.md").read_text(encoding="utf-8")

    def test_identity_coverage_of_both_variants_and_observation_lanes(self):
        self.assertEqual(set(self.actions), {"local-mission", "stop-while-paused"})
        local = self.actions["local-mission"]
        self.assertEqual(len(local), 33)
        self.assertEqual(list(self.actions["stop-while-paused"]), PAUSED_STEPS)
        self.assertEqual(set(local), {step for group in LOCAL_STEPS.values() for step in group.split()})
        for steps in self.actions.values():
            for row in steps.values():
                with self.subTest(step=row["step_id"]):
                    if row["operation"] not in {"Drive", "SelectView"}:
                        self.assertEqual(row["typed_payload"], "-")
                    if row["operation"] == "SelectView":
                        self.assertIn(typed_payload(row), ({"mode": "Rover"}, {"mode": "Overview"}))
        view_steps = [(row["step_id"], typed_payload(row)["mode"])
                      for row in local.values() if row["operation"] == "SelectView"]
        self.assertEqual(view_steps, [("seed-view", "Overview"), ("rover-view", "Rover")])
        view_order = " then ".join(mode for _, mode in view_steps)
        self.assertEqual(self.observations["SR-L08"]["trigger"],
                         f"Select {view_order} at matched committed ticks")
        self.assertEqual(Counter(r["lane"] for r in self.observation_rows),
                         {"local-state": 12, "presentation-input": 1, "visual-only": 1})
        ledger = read_tsv(TABLES / "fixtures.tsv")
        self.assertEqual([row["baseline_path"] for row in ledger if row["proposed_successor_test_id"] == SCENARIO],
                         [f"{DEMO}/egp_demo.tscn"])
        contains(self.spec, SCENARIO, "specification pending implementation and execution")
        for row in self.observation_rows:
            names = set(re.findall(r"([\w.]+\.(?:cs|tscn)):", row["source_anchor"]))
            for name in names:
                self.assertTrue(source(name), name)

    def test_authored_coordinates_and_observables_use_distinct_world_and_rig_units(self):
        demo = source("EgpDemo.cs")
        contact = Decimal(re.search(r"ContactRange = ([\d.]+)f;", demo)[1])
        pad = re.search(r"Vector3 Pad = new\(([^)]+)\)", demo)[1]
        relays = re.search(r"RelaySites = \[([^\]]+)\];", demo)[1]
        points = [tuple(Decimal(v.strip()) for v in text.split(",")) for text in re.findall(r"new\(([^)]+)\)", relays)]
        sites = dict(zip(("WestArray", "SurveyLab", "NorthMast", "Pad"),
                         points + [tuple(Decimal(v.strip()) for v in pad.split(","))], strict=True))
        drives = [row for row in self.actions["local-mission"].values() if row["tick_rule"].startswith("next-until:")]
        self.assertEqual([row["tick_rule"].split(":")[1] for row in drives],
                         ["WestArray", "NorthMast", "SurveyLab", "NorthMast", "Pad"])
        for row in drives:
            drive_payload(row, sites[row["tick_rule"].split(":")[1]], contact)
        contains(demo, "DriveSpeed = 9f", "Distance(Run.Rover, ActiveSite()) > ContactRange")
        self.assertEqual(contact, Decimal("3.15"))
        approach = self.observations["SR-L02"]
        contains(approach["documented_limit"], "9 m/s before traction", "<=3.15 m inclusive")
        contains(approach["observables_units"], "position (m)", "velocity (m/s)", "distance (m)")
        self.assertEqual(typed_payload(self.actions["local-mission"]["modal-drive"]),
                         {"axis_x": "1", "axis_z": "0", "duration_ticks": "1"})
        rig = source("DemoPhysicsPanel.cs")
        contains(rig, "GateX = 150", "GateHalfWidth = 7", "GateHalfHeight = 13", "GateTravel = 30",
                 "GatePeriod = 3.2f", "PulseSpeed = 340", "Receiver = new(268", "_pulseElapsed >= 1.3f")
        pulse = self.observations["SR-L05"]
        contains(pulse["observables_units"], "(rig units)", "(rig units/s)", "phase time (s)")
        contains(pulse["documented_limit"], "150", "7x13", "3.2 s", "340", "268", "1.3 s")
        contains(self.observations["SR-L06"]["observables_units"], "run time (ns)", "velocity (m/s)")
        contains(self.observations["SR-L09"]["observables_units"], "rover m and m/s", "elapsed ns")

    def test_pause_resume_and_both_stop_sequences_are_successor_contracts(self):
        local, paused = self.actions["local-mission"], self.actions["stop-while-paused"]
        self.assertEqual([(local[id]["operation"], local[id]["tick_rule"]) for id in
                          ("pause", "paused-interact", "resume", "resume-sample", "stop", "repeat-stop")],
                         [("Pause", "control:after-rover-view"), ("Interact", "control:pause+1"),
                          ("Resume", "control:pause+4"), ("Observe", "next"),
                          ("Stop", "control:after-repeat-complete"), ("Stop", "control:stop+1")])
        self.assertEqual(list(local).index("resume") - list(local).index("pause"), 2)
        self.assertEqual([(paused[id]["operation"], paused[id]["tick_rule"]) for id in
                          ("pause", "stop-paused", "repeat-stop")],
                         [("Pause", "control:after-overview"), ("Stop", "control:pause+4"),
                          ("Stop", "control:stop-paused+1")])
        self.assertNotIn("Resume", [row["operation"] for row in paused.values()])
        contains(local["pause"]["baseline_expectation"], "No mapped global pause")
        contains(local["resume"]["baseline_expectation"], "No mapped global resume")
        contains(local["resume"]["successor_expectation"], "Three intervening control intervals", "no tick")
        contains(local["resume-sample"]["successor_expectation"], "Exactly one next step", "no buffered interaction")
        contains(self.observations["SR-L09"]["documented_limit"], "zero step", "time deltas")
        contains(self.observations["SR-L10"]["documented_limit"], "exactly one step", "no queued interact")
        contains(self.observations["SR-L11"]["documented_limit"], "zero late deltas", "opening baseline")
        contains(self.observations["SR-L12"]["expected_outcome"], "without Resume or late outcomes")

    def test_predicted_timing_and_presentation_are_not_runtime_results(self):
        local = self.actions["local-mission"]
        for pulse, outcome, tick, state in (
            ("miss-pulse", "miss-observed", 30, "Missed"),
            ("catch-pulse", "catch-observed", 80, "CalibratedClosed"),
        ):
            self.assertEqual(local[pulse]["tick_rule"], f"rig:{tick}")
            self.assertEqual(local[outcome]["tick_rule"], f"first-within:{state}:120")
            self.assertEqual(int(local[outcome]["seq"]), int(local[pulse]["seq"]) + 1)
            contains(local[pulse]["baseline_expectation"], "predicted")
        contains(self.observations["SR-L05"]["assertion"], "pulse ticks", "pending")
        contains(self.observations["SR-L02"]["assertion"], "route samples, ticks", "pending")
        contains(self.spec, "fixed tick duration in integer nanoseconds", "freeze those action ticks for replay")
        default_tick = git("-C", "egp-engine", "show", f"{ENGINE}:main/main.cpp").decode()
        contains(default_tick, 'PROPERTY_HINT_RANGE, "1,1000,1"), 60)')
        self.assertNotIn("physics_ticks_per_second", git("show", f"{BASELINE}:egp-project/project.godot").decode())
        contains(source("EgpDemo.Swarm.cs"), "DroneUpdatesPerTick = 4096")
        contains(source("EgpDemo.DroneVisuals.cs"), "DroneOrbitSamples = 512", "vec3(0.42, 0.59, 0.87)")
        contains(self.observations["SR-L07"]["documented_limit"], "4096 updates/block", "modulo 128", "modulo 512")
        contains(self.observations["SR-P01"]["documented_limit"], "127.5 samples modulo 128")
        contains(self.observations["SR-V01"]["observables_units"], "native resolution (px)", "linear RGB")
        contains(self.observations["SR-V01"]["assertion"], "provisional", "pending matched repeats")

    def test_missing_actions_unit_drift_and_observed_claims_are_detected(self):
        with self.assertRaisesRegex(ValueError, "missing or future action"):
            edit = {**self.actions["local-mission"]["pause"], "tick_rule": "control:after-complete"}
            grouped_actions([edit if row is self.actions["local-mission"]["pause"] else row for row in self.action_rows])
        with self.assertRaisesRegex(ValueError, "coordinate/tick units"):
            row = self.actions["local-mission"]["drive-west"]
            drive_payload({**row, "typed_payload": row["typed_payload"].replace("radius_m", "radius_cm")},
                          (-16, 0, 10), Decimal("3.15"))
        with self.assertRaisesRegex(ValueError, "Unsupported runtime claim"):
            observation_index([{**row, "status": "observed"} if row["trace_id"] == "SR-L05" else row
                               for row in self.observation_rows])
        with self.assertRaisesRegex(ValueError, "Wrong observation identities"):
            observation_index([row for row in self.observation_rows if row["trace_id"] != "SR-L12"])


if __name__ == "__main__":
    unittest.main()
