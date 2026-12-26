"""Materialize the authored local Signal Recovery replay without running it."""

import csv
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from math import isfinite
import re


class State(StrEnum):
    NEW = "new"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"


class Operation(StrEnum):
    START = "Start"
    PAUSE = "Pause"
    RESUME = "Resume"
    STOP = "Stop"
    DRIVE = "Drive"
    INTERACT = "Interact"
    PULSE = "Pulse"
    CANCEL = "CancelCalibration"
    VIEW = "SelectView"
    OBSERVE = "Observe"


class Timing(StrEnum):
    CONTROL = "control"
    SIM = "sim"
    NEXT = "next"
    ROUTE = "next-until"
    RIG = "rig"
    WINDOW = "first-within"


@dataclass(frozen=True)
class Boundary:
    rule: str
    kind: Timing
    reference: str | None = None
    offset: int | None = None


@dataclass(frozen=True)
class Step:
    scenario_id: str
    variant: str
    sequence: int
    step_id: str
    operation: Operation
    actor: str
    boundary: Boundary
    payload: tuple[tuple[str, int | float | str], ...]
    state_before: State
    state_after: State
    tick_before: int | None
    tick_after: int | None
    disposition: str
    observation_ids: tuple[str, ...]
    baseline_expectation: str
    successor_expectation: str


CONTROL = {
    Operation.START: (State.NEW, State.RUNNING),
    Operation.PAUSE: (State.RUNNING, State.PAUSED),
    Operation.RESUME: (State.PAUSED, State.RUNNING),
}
SCENARIO = "r0-successor.demo-wasm-signal-recovery"


def rows(tsv: str) -> tuple[dict[str, str], ...]:
    """Parse caller-supplied TSV text. No paths are opened."""
    records = tuple(csv.DictReader(tsv.lstrip("\ufeff").splitlines(), delimiter="\t"))
    if any(None in record or None in record.values() for record in records):
        raise ValueError("malformed TSV row")
    return records


def _boundary(rule: str, prior: set[str]) -> Boundary:
    head, _, tail = rule.partition(":")
    kind = Timing(head)
    if kind is Timing.NEXT and rule == "next":
        return Boundary(rule, kind)
    if kind in (Timing.SIM, Timing.RIG, Timing.CONTROL) and re.fullmatch(r"[0-9]+", tail):
        return Boundary(rule, kind, offset=int(tail))
    if kind is Timing.CONTROL:
        if tail.startswith("after-") and tail[6:] in prior:
            return Boundary(rule, kind, tail[6:])
        match = re.fullmatch(r"(.+)\+([0-9]+)", tail)
        if match and match[1] in prior:
            return Boundary(rule, kind, match[1], int(match[2]))
    if kind is Timing.ROUTE and tail and ":" not in tail:
        return Boundary(rule, kind, tail)
    if kind is Timing.WINDOW:
        condition, _, offset = tail.partition(":")
        if condition and re.fullmatch(r"[1-9][0-9]*", offset):
            return Boundary(rule, kind, condition, int(offset))
    raise ValueError(f"invalid boundary {rule}")


def _payload(text: str, operation: Operation, boundary: Boundary):
    if operation is Operation.DRIVE and boundary.kind is Timing.ROUTE:
        fields = {"target_x_m": float, "target_z_m": float, "radius_m": float, "max_ticks": int}
    elif operation is Operation.DRIVE:
        fields = {"axis_x": float, "axis_z": float, "duration_ticks": int}
    elif operation is Operation.VIEW:
        fields = {"mode": str}
    else:
        fields = {}
    items = [] if text == "-" else [item.split("=", 1) for item in text.split(";")]
    if any(len(item) != 2 for item in items) or len(items) != len(fields):
        raise ValueError(f"invalid {operation} payload")
    raw = dict(items)
    if raw.keys() != fields.keys():
        raise ValueError(f"invalid {operation} fields")
    values = {key: convert(raw[key]) for key, convert in fields.items()}
    for key, value in values.items():
        if (
            isinstance(value, float) and not isfinite(value)
            or key.startswith("axis_") and abs(value) > 1
            or key in ("duration_ticks", "max_ticks", "radius_m") and value <= 0
            or key == "mode" and value not in ("Rover", "Overview")
        ):
            raise ValueError(f"invalid {operation} value for {key}")
    return tuple(values.items())


def _operation(state: State, operation: Operation, boundary: Boundary):
    if operation is Operation.STOP and boundary.kind is Timing.CONTROL:
        if state is State.STOPPED:
            return state, "idempotent"
        if state in (State.RUNNING, State.PAUSED):
            return State.STOPPED, "planned-control"
    elif operation in CONTROL and boundary.kind is Timing.CONTROL:
        required, target = CONTROL[operation]
        if state is required:
            return target, "planned-control"
        if operation is Operation.START and state is State.RUNNING:
            return state, "duplicate-start-no-transition"
    elif (
        operation not in CONTROL and operation is not Operation.STOP
        and state is State.PAUSED and boundary.kind is Timing.CONTROL
    ):
        return state, "ignored-while-paused"
    elif state is State.RUNNING and boundary.kind is not Timing.CONTROL and operation is not Operation.STOP and operation not in CONTROL:
        return state, "await-observation" if operation is Operation.OBSERVE else "planned-action"
    raise ValueError(f"invalid {operation} at {boundary.rule} while {state}")


def materialize(
    actions: Iterable[Mapping[str, str]],
    observations: Iterable[Mapping[str, str]],
    *,
    variant: str,
    links: Mapping[str, tuple[str, ...]] | None = None,
) -> tuple[Step, ...]:
    """Reduce one variant in authored order. Optional links join step IDs to trace IDs."""
    observation_ids = [record["trace_id"] for record in observations]
    known = set(observation_ids)
    if len(known) != len(observation_ids) or "" in known:
        raise ValueError("invalid observation IDs")
    links = {} if links is None else links
    result = []
    prior = set()
    state = State.NEW
    tick = None
    for record in actions:
        if record["variant"] != variant:
            continue
        sequence = int(record["seq"])
        step_id = record["step_id"]
        if record["scenario_id"] != SCENARIO or not step_id or step_id in prior or sequence != len(result) + 1:
            raise ValueError(f"invalid action order or identity at {step_id}")
        operation = Operation(record["operation"])
        boundary = _boundary(record["tick_rule"], prior)
        if boundary.kind is Timing.ROUTE and operation is not Operation.DRIVE or boundary.kind is Timing.WINDOW and operation is not Operation.OBSERVE:
            raise ValueError(f"invalid scheduling rule for {operation}")
        actor = record["actor"]
        expected_actor = {
            Operation.START: "session", Operation.PAUSE: "session", Operation.RESUME: "session",
            Operation.STOP: "session", Operation.VIEW: "view", Operation.OBSERVE: "trace",
        }.get(operation, "rover")
        if actor != expected_actor:
            raise ValueError(f"invalid actor for {operation}")
        trace_ids = tuple(links.get(step_id, ()))
        if any(trace_id not in known for trace_id in trace_ids):
            raise ValueError(f"unknown observation for {step_id}")
        new_state, disposition = _operation(state, operation, boundary)
        after = tick
        if state is State.NEW and new_state is State.RUNNING:
            after = 0
        elif boundary.kind is Timing.SIM:
            after = boundary.offset
            if tick is not None and after < tick:
                raise ValueError(f"simulation boundary goes backwards at {step_id}")
        elif boundary.kind is Timing.NEXT and tick is not None:
            after = tick + 1
        elif boundary.kind is not Timing.CONTROL:
            after = None
        result.append(Step(
            SCENARIO, variant, sequence, step_id, operation, actor, boundary,
            _payload(record["typed_payload"], operation, boundary), state, new_state, tick, after,
            disposition, trace_ids, record["baseline_expectation"], record["successor_expectation"],
        ))
        prior.add(step_id)
        state, tick = new_state, after
    if not result or links.keys() - prior:
        raise ValueError(f"unknown variant or observation link for {variant}")
    return tuple(result)


@dataclass(frozen=True)
class PresentationBinding:
    """An authored sample association. Snapshot IDs and rules are symbolic."""

    sample_id: str
    sample_group: str
    observation_id: str
    action_step: Step | None
    snapshot_from_id: str
    snapshot_to_id: str
    camera_id: str | None
    capture_id: str
    paired_sample_id: str | None
    sampling_rule: str
    status: str


def bind_presentation(
    steps: Iterable[Step],
    observations: Iterable[Mapping[str, str]],
    samples: Iterable[Mapping[str, str]],
) -> tuple[PresentationBinding, ...]:
    """Join trusted SR-P01/SR-V01 rows to a materialized local mission.

    Preserve authored ordering and references. A linked step's tick is the
    action schedule, not an observed snapshot tick or presentation timestamp.
    """
    by_step = {}
    for step in steps:
        if step.scenario_id != SCENARIO or step.variant != "local-mission" or step.step_id in by_step:
            raise ValueError("presentation bindings require one local-mission trace")
        by_step[step.step_id] = step
    by_observation = {}
    for row in observations:
        observation_id = row["trace_id"]
        if observation_id in by_observation:
            raise ValueError(f"duplicate observation {observation_id}")
        by_observation[observation_id] = row

    bindings = {}
    capture_ids = set()
    action_ids_by_snapshot = {}
    expected_lanes = {"SR-P01": "presentation-input", "SR-V01": "visual-only"}
    for row in samples:
        sample_id = row["sample_id"]
        observation_id = row["observation_id"]
        observation = by_observation.get(observation_id)
        lane = expected_lanes.get(observation_id)
        if (
            row["scenario_id"] != SCENARIO or row["variant"] != "local-mission"
            or lane is None or observation is None or observation["lane"] != lane
            or row["status"] != "specified-unrun" or observation["status"] != row["status"]
        ):
            raise ValueError(f"invalid observation or status for {sample_id}")

        capture_id = row["capture_id"]
        if not sample_id or sample_id in bindings or capture_id in capture_ids or capture_id in ("", "-"):
            raise ValueError(f"invalid or duplicate sample/capture ID for {sample_id}")
        step_id = row["action_step_id"]
        camera_id = None if row["camera_id"] == "-" else row["camera_id"]
        snapshot_from = row["snapshot_from_id"]
        snapshot_to = row["snapshot_to_id"]
        if snapshot_from in ("", "-") or snapshot_to in ("", "-"):
            raise ValueError(f"missing snapshot ID for {sample_id}")

        step = by_step.get(step_id)
        if observation_id == "SR-P01":
            if step_id != "-" or camera_id is not None:
                raise ValueError(f"presentation-only sample has a gameplay or camera anchor: {sample_id}")
        else:
            if step is None or step.operation is not Operation.VIEW:
                raise ValueError(f"missing or invalid view action {step_id} for {sample_id}")
            if not camera_id or snapshot_from != snapshot_to:
                raise ValueError(f"invalid camera or committed snapshot for {sample_id}")
            if action_ids_by_snapshot.setdefault(snapshot_to, step_id) != step_id:
                raise ValueError(f"snapshot {snapshot_to} has conflicting action anchors")

        paired_id = None if row["paired_sample_id"] == "-" else row["paired_sample_id"]
        if paired_id is not None:
            previous = bindings.get(paired_id)
            if (
                previous is None or previous.observation_id != observation_id
                or previous.sample_group != row["sample_group"] or previous.camera_id != camera_id
            ):
                raise ValueError(f"invalid pair {paired_id} for {sample_id}")
            if step is not None and (
                previous.action_step.sequence >= step.sequence or previous.snapshot_to_id == snapshot_to
            ):
                raise ValueError(f"camera pair requires ordered actions and distinct snapshots: {sample_id}")

        capture_ids.add(capture_id)
        bindings[sample_id] = PresentationBinding(
            sample_id, row["sample_group"], observation_id, step, snapshot_from, snapshot_to,
            camera_id, capture_id, paired_id, row["sampling_rule"], row["status"],
        )
    return tuple(bindings.values())
