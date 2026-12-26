"""Compare trusted scheduler witnesses with the attached World oracle checkpoint."""

from typing import NamedTuple


class Witness(NamedTuple):
    workers: int
    order: tuple[str, str]
    state_hash: int


class Checkpoint(NamedTuple):
    operation: str
    state_hash: int


_LEFT_FIRST = ("probe_left", "probe_right")
_RUNS = ((1, _LEFT_FIRST), (2, _LEFT_FIRST), (2, ("probe_right", "probe_left")))
_OPERATIONS = (
    "spawn_A_committed",
    "spawn_B_committed",
    "cycle_rejected",
    "detach_B_committed",
    "destroy_A_committed",
    "spawn_C_committed",
    "snapshot_restored",
)


def _is_hash(value: int) -> bool:
    return type(value) is int and 0 <= value < 1 << 64


def compare_attached(
    witnesses: tuple[Witness, Witness, Witness],
    reference: tuple[Checkpoint, Checkpoint, Checkpoint, Checkpoint, Checkpoint, Checkpoint, Checkpoint],
) -> bool:
    """Require complete ordered observations. Compare only the pose before cycle rejection."""
    if type(reference) is not tuple or len(reference) != len(_OPERATIONS):
        return False
    if type(witnesses) is not tuple or len(witnesses) != len(_RUNS):
        return False

    for point, operation in zip(reference, _OPERATIONS):
        if type(point) is not Checkpoint or point.operation != operation or not _is_hash(point.state_hash):
            return False

    # oracle_cases.h records attached state at hashes[1]. Later states may
    # involve a different C pose in other fixtures and cannot stand in for it.
    attached = reference[1].state_hash
    for sample, (workers, order) in zip(witnesses, _RUNS):
        if type(sample) is not Witness or type(sample.workers) is not int:
            return False
        if sample.workers != workers or type(sample.order) is not tuple or sample.order != order:
            return False
        if not _is_hash(sample.state_hash) or sample.state_hash != attached:
            return False
    return True
