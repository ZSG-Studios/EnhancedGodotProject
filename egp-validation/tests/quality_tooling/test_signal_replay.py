"""Behavioral contract for the local Signal Recovery trace reducer."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


CONTINUITY = Path(__file__).resolve().parents[1] / "continuity"
SCENARIO = "r0-successor.demo-wasm-signal-recovery"
RUN = "local-mission"
STOP_PAUSED = "stop-while-paused"
ACTORS = {
    "Start": "session",
    "Pause": "session",
    "Resume": "session",
    "Stop": "session",
    "Drive": "rover",
    "Interact": "rover",
    "Pulse": "rover",
    "CancelCalibration": "rover",
    "SelectView": "view",
    "Observe": "trace",
}


def action_rows(*steps, variant=RUN):
    """Build trusted rows using the authored TSV's ten columns."""
    return [
        dict(zip(
            ("scenario_id", "variant", "seq", "step_id", "operation", "actor", "tick_rule",
             "typed_payload", "baseline_expectation", "successor_expectation"),
            (SCENARIO, variant, str(seq), step_id, operation, ACTORS[operation], tick_rule,
             payload, "Source comparison is separate.", "Expected outcome requires observation."),
            strict=True,
        ))
        for seq, (step_id, operation, tick_rule, payload) in enumerate(steps, 1)
    ]


def load_adapter():
    with patch.object(sys, "path", [str(CONTINUITY), *sys.path]):
        import signal_trace
    return signal_trace


@unittest.skipUnless((CONTINUITY / "signal_trace.py").is_file(),
                     "G3 local replay adapter has not landed")
class SignalReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.adapter = load_adapter()

    def test_resolved_controls_repeat_without_advancing_paused_simulation(self):
        actions = action_rows(
            ("start", "Start", "control:0", "-"),
            ("duplicate-start", "Start", "control:1", "-"),
            ("overview", "SelectView", "sim:2", "mode=Overview"),
            ("pause", "Pause", "control:after-overview", "-"),
            ("paused-interact", "Interact", "control:pause+1", "-"),
            ("resume", "Resume", "control:pause+4", "-"),
            ("resume-sample", "Observe", "next", "-"),
            ("stop", "Stop", "control:after-resume-sample", "-"),
            ("repeat-stop", "Stop", "control:stop+1", "-"),
        )
        observations = (
            {"trace_id": "SR-L09", "status": "specified-unrun"},
            {"trace_id": "SR-L10", "status": "specified-unrun"},
            {"trace_id": "SR-L11", "status": "specified-unrun"},
        )
        original = deepcopy(actions)
        links = {"pause": ("SR-L09",), "resume-sample": ("SR-L10",), "stop": ("SR-L11",)}
        steps = self.adapter.materialize(actions, observations, variant=RUN, links=links)
        self.assertEqual(steps, self.adapter.materialize(iter(actions), iter(observations),
                                                        variant=RUN, links=links))
        self.assertEqual(actions, original)
        self.assertEqual([step.step_id for step in steps], [row["step_id"] for row in actions])
        self.assertEqual([(step.state_before, step.state_after) for step in steps], [
            ("new", "running"), ("running", "running"), ("running", "running"),
            ("running", "paused"), ("paused", "paused"), ("paused", "running"),
            ("running", "running"), ("running", "stopped"), ("stopped", "stopped"),
        ])
        self.assertEqual([(step.tick_before, step.tick_after) for step in steps], [
            (None, 0), (0, 0), (0, 2), (2, 2), (2, 2), (2, 2), (2, 3), (3, 3), (3, 3),
        ])
        self.assertEqual(steps[1].disposition, "duplicate-start-no-transition")
        self.assertEqual(steps[4].disposition, "ignored-while-paused")
        self.assertEqual((steps[5].boundary.reference, steps[5].boundary.offset), ("pause", 4))
        self.assertEqual(steps[6].disposition, "await-observation")
        self.assertEqual(steps[6].observation_ids, ("SR-L10",))
        self.assertEqual(steps[8].disposition, "idempotent")

    def test_stop_while_paused_is_terminal_and_idempotent(self):
        actions = action_rows(
            ("start", "Start", "control:0", "-"),
            ("overview", "SelectView", "sim:2", "mode=Overview"),
            ("pause", "Pause", "control:after-overview", "-"),
            ("stop-paused", "Stop", "control:pause+4", "-"),
            ("repeat-stop", "Stop", "control:stop-paused+1", "-"),
            variant=STOP_PAUSED,
        )
        unrelated = action_rows(("start", "Start", "control:0", "-"))
        steps = self.adapter.materialize([*unrelated, *actions], (), variant=STOP_PAUSED)
        self.assertEqual([step.step_id for step in steps], [row["step_id"] for row in actions])
        self.assertEqual(steps[3].state_before, "paused")
        self.assertEqual([step.state_after for step in steps[2:]], ["paused", "stopped", "stopped"])
        self.assertEqual([(step.tick_before, step.tick_after) for step in steps[2:]], [(2, 2)] * 3)
        self.assertEqual((steps[3].boundary.reference, steps[3].boundary.offset), ("pause", 4))
        self.assertEqual([step.disposition for step in steps[3:]], ["planned-control", "idempotent"])

        late = action_rows(
            ("start", "Start", "control:0", "-"),
            ("overview", "SelectView", "sim:2", "mode=Overview"),
            ("pause", "Pause", "control:after-overview", "-"),
            ("stop-paused", "Stop", "control:pause+4", "-"),
            ("late-resume", "Resume", "control:stop-paused+1", "-"),
            variant=STOP_PAUSED,
        )
        with self.assertRaisesRegex(ValueError, "Resume.*stopped"):
            self.adapter.materialize(late, (), variant=STOP_PAUSED)

    def test_outcome_and_relative_tick_rules_remain_unresolved(self):
        actions = action_rows(
            ("start", "Start", "control:0", "-"),
            ("drive-west", "Drive", "next-until:WestArray",
             "target_x_m=-16;target_z_m=10;radius_m=2.5;max_ticks=600"),
            ("collect-west", "Interact", "next", "-"),
            ("pause", "Pause", "control:after-collect-west", "-"),
            ("resume", "Resume", "control:pause+4", "-"),
        )
        rig = action_rows(
            ("start", "Start", "control:0", "-"),
            ("miss-pulse", "Pulse", "rig:30", "-"),
            ("miss-observed", "Observe", "first-within:Missed:120", "-"),
            ("catch-pulse", "Pulse", "rig:80", "-"),
            ("catch-observed", "Observe", "first-within:CalibratedClosed:120", "-"),
        )
        route_steps = self.adapter.materialize(actions, (), variant=RUN)
        self.assertEqual(dict(route_steps[1].payload), {
            "target_x_m": -16.0, "target_z_m": 10.0, "radius_m": 2.5, "max_ticks": 600,
        })
        self.assertEqual(route_steps[1].boundary.reference, "WestArray")
        self.assertIsNone(route_steps[1].boundary.offset)
        self.assertEqual([(step.tick_before, step.tick_after) for step in route_steps[1:]], [
            (0, None), (None, None), (None, None), (None, None),
        ])
        self.assertEqual((route_steps[4].boundary.reference, route_steps[4].boundary.offset),
                         ("pause", 4))
        self.assertEqual(route_steps[4].state_after, "running")

        observations = ({"trace_id": "SR-L05", "status": "specified-unrun"},)
        steps = self.adapter.materialize(
            rig, observations, variant=RUN,
            links={"miss-observed": ("SR-L05",), "catch-observed": ("SR-L05",)},
        )
        self.assertEqual([step.boundary.offset for step in steps[1:]], [30, 120, 80, 120])
        self.assertEqual([step.boundary.reference for step in steps[1:]],
                         [None, "Missed", None, "CalibratedClosed"])
        self.assertEqual([step.tick_after for step in steps], [0, None, None, None, None])
        self.assertEqual([step.disposition for step in steps[1:]], [
            "planned-action", "await-observation", "planned-action", "await-observation",
        ])
        self.assertEqual(steps[-1].observation_ids, ("SR-L05",))
        self.assertEqual(steps[-1].successor_expectation, rig[-1]["successor_expectation"])


@unittest.skipUnless((CONTINUITY / "signal_trace.py").is_file(),
                     "G3 local replay adapter has not landed")
class SignalPresentationBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.adapter = load_adapter()
        cls.actions = cls.adapter.rows((CONTINUITY / "signal-actions.tsv").read_text(encoding="utf-8"))
        cls.observations = cls.adapter.rows((CONTINUITY / "signal-observations.tsv").read_text(encoding="utf-8"))
        cls.presentation = cls.adapter.rows((CONTINUITY / "signal-presentation.tsv").read_text(encoding="utf-8"))
        cls.steps = cls.adapter.materialize(cls.actions, cls.observations, variant=RUN, links={
            "seed-view": ("SR-L08", "SR-V01"),
            "rover-view": ("SR-L08", "SR-V01"),
        })

    def test_capture_observations_are_linked_to_real_view_steps(self):
        by_id = {step.step_id: step for step in self.steps}
        self.assertEqual(
            {step.step_id for step in self.steps if "SR-V01" in step.observation_ids},
            {"seed-view", "rover-view"},
        )
        overview, rover = by_id["seed-view"], by_id["rover-view"]
        self.assertEqual([step.operation for step in (overview, rover)], ["SelectView"] * 2)
        self.assertEqual([dict(step.payload)["mode"] for step in (overview, rover)],
                         ["Overview", "Rover"])
        self.assertEqual((overview.tick_after, rover.tick_after), (2, None))


    def test_missing_reducer_action_cannot_carry_capture_observation(self):
        local_rows = [
            row for row in self.actions
            if row["variant"] == RUN and row["step_id"] != "seed-view"
        ]
        actions = [{**row, "seq": str(seq)} for seq, row in enumerate(local_rows, 1)]
        with self.assertRaisesRegex(ValueError, "observation link"):
            self.adapter.materialize(actions, self.observations, variant=RUN, links={
                "seed-view": ("SR-V01",),
            })


    def test_matched_cameras_share_snapshot_ids_and_actual_reducer_steps(self):
        bindings = self.adapter.bind_presentation(self.steps, self.observations, self.presentation)
        visual = {sample.sample_id: sample for sample in bindings if sample.observation_id == "SR-V01"}
        steps = {step.step_id: step for step in self.steps}

        for label, action, scheduled_tick in (("A", "seed-view", 2), ("B", "rover-view", None)):
            with self.subTest(snapshot=label):
                rover, overview = visual[f"SR-V01-R{label}"], visual[f"SR-V01-O{label}"]
                self.assertNotEqual(rover.camera_id, overview.camera_id)
                self.assertNotEqual(rover.capture_id, overview.capture_id)
                for sample in (rover, overview):
                    self.assertEqual(sample.snapshot_from_id, f"SR-SNAP-LOCAL-{label}")
                    self.assertEqual(sample.snapshot_to_id, sample.snapshot_from_id)
                    self.assertIs(sample.action_step, steps[action])
                    self.assertIn("SR-V01", sample.action_step.observation_ids)
                    self.assertEqual(sample.action_step.tick_after, scheduled_tick)
                    self.assertEqual(sample.status, "specified-unrun")

        for camera in ("R", "O"):
            early, late = visual[f"SR-V01-{camera}A"], visual[f"SR-V01-{camera}B"]
            self.assertEqual(late.paired_sample_id, early.sample_id)
            self.assertEqual(late.camera_id, early.camera_id)

    def test_presentation_bindings_preserve_unobserved_rules(self):
        by_id = {row["sample_id"]: row for row in self.presentation}
        bindings = self.adapter.bind_presentation(self.steps, self.observations, self.presentation)
        self.assertEqual(bindings, self.adapter.bind_presentation(
            iter(self.steps), iter(self.observations), iter(self.presentation),
        ))
        for sample in bindings:
            with self.subTest(sample=sample.sample_id):
                authored = by_id[sample.sample_id]
                self.assertEqual(sample.status, "specified-unrun")
                self.assertEqual(sample.sampling_rule, authored["sampling_rule"])
                if sample.observation_id == "SR-P01":
                    self.assertIsNone(sample.action_step)

        pre, post = (next(item for item in bindings if item.sample_id == name)
                     for name in ("SR-P01-RPRE", "SR-P01-RPOST"))
        self.assertEqual(post.paired_sample_id, pre.sample_id)
        self.assertEqual((pre.snapshot_to_id, post.snapshot_from_id, post.snapshot_to_id),
                         ("SR-SNAP-PH000", "SR-SNAP-PH000", "SR-SNAP-PH002"))
        self.assertIn("before any time advance", post.sampling_rule)

    def test_presentation_binding_rejects_missing_or_non_view_action(self):
        missing = tuple(step for step in self.steps if step.step_id != "seed-view")
        with self.assertRaisesRegex(ValueError, "view action seed-view"):
            self.adapter.bind_presentation(missing, self.observations, self.presentation)

        changed = [
            {**row, "action_step_id": "collect-west"} if row["sample_id"] == "SR-V01-RA" else row
            for row in self.presentation
        ]
        with self.assertRaisesRegex(ValueError, "view action collect-west"):
            self.adapter.bind_presentation(self.steps, self.observations, changed)

    def test_same_snapshot_cannot_bind_conflicting_camera_actions(self):
        changed = [
            {**row, "action_step_id": "rover-view"} if row["sample_id"] == "SR-V01-OA" else row
            for row in self.presentation
        ]
        with self.assertRaisesRegex(ValueError, "snapshot SR-SNAP-LOCAL-A.*conflicting action"):
            self.adapter.bind_presentation(self.steps, self.observations, changed)


if __name__ == "__main__":
    unittest.main()
