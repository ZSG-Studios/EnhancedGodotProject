"""Portable replay of the measured Linux parity trace at root 2a8a01c."""

import re
import unittest

from world_parity import Checkpoint, Witness, compare_attached


# Linux parity retest A296, initial run and five identical direct replays.
# These are World state hashes as emitted in stdout.
ATTACHED_LINE = (
    "scheduler parity: attached hashes "
    "16180205643963960364 16180205643963960364 16180205643963960364"
)
REFERENCE_LINE = (
    "scheduler parity: reference hashes "
    "15017110087645922692 16180205643963960364 16180205643963960364 "
    "14307358645761527389 11590924823486792927 13603448142472331998 "
    "13603448142472331998"
)
PASS_LINE = "native_world_parity: scheduler_parity: PASS"
MEASURED_STDOUT = "\n".join((ATTACHED_LINE, REFERENCE_LINE, PASS_LINE)) + "\n"

WITNESS_RUNS = (
    (1, ("probe_left", "probe_right")),
    (2, ("probe_left", "probe_right")),
    (2, ("probe_right", "probe_left")),
)
CHECKPOINT_OPERATIONS = (
    "spawn_A_committed",
    "spawn_B_committed",
    "cycle_rejected",
    "detach_B_committed",
    "destroy_A_committed",
    "spawn_C_committed",
    "snapshot_restored",
)


def decode_measured_stdout(stdout):
    """Convert complete fixture stdout into the comparator's named records."""
    match = re.fullmatch(
        r"scheduler parity: attached hashes ((?:[0-9]+ ){2}[0-9]+)\n"
        r"scheduler parity: reference hashes ((?:[0-9]+ ){6}[0-9]+)\n"
        + re.escape(PASS_LINE) + r"\n",
        stdout,
    )
    if match is None:
        raise ValueError("Expected three witnesses, seven checkpoints, and the PASS line")
    attached, reference = (tuple(map(int, group.split())) for group in match.groups())
    return (
        tuple(Witness(workers, order, value)
              for (workers, order), value in zip(WITNESS_RUNS, attached, strict=True)),
        tuple(Checkpoint(operation, value)
              for operation, value in zip(CHECKPOINT_OPERATIONS, reference, strict=True)),
    )


class WorldParityEvidenceTests(unittest.TestCase):
    def test_measured_trace_matches_attached_checkpoint(self):
        witnesses, reference = decode_measured_stdout(MEASURED_STDOUT)
        self.assertTrue(compare_attached(witnesses, reference))
        self.assertEqual(reference[2].state_hash, reference[1].state_hash)
        self.assertEqual(reference[6].state_hash, reference[5].state_hash)

    def test_measured_trace_rejects_zeroed_single_witness(self):
        witnesses, reference = decode_measured_stdout(MEASURED_STDOUT)
        zeroed = (witnesses[0]._replace(state_hash=0), *witnesses[1:])
        self.assertFalse(compare_attached(zeroed, reference))

    def test_measured_trace_rejects_missing_witness(self):
        witnesses, reference = decode_measured_stdout(MEASURED_STDOUT)
        self.assertFalse(compare_attached(witnesses[:-1], reference))

    def test_measured_trace_rejects_reordered_distinct_checkpoints(self):
        witnesses, reference = decode_measured_stdout(MEASURED_STDOUT)
        self.assertNotEqual(reference[0].state_hash, reference[3].state_hash)
        reordered = (reference[3], reference[1], reference[2], reference[0], *reference[4:])
        self.assertFalse(compare_attached(witnesses, reordered))

    def test_measured_trace_rejects_each_independent_witness_mismatch(self):
        witnesses, reference = decode_measured_stdout(MEASURED_STDOUT)
        for index, witness in enumerate(witnesses):
            with self.subTest(index=index):
                detached = witness._replace(state_hash=reference[3].state_hash)
                self.assertFalse(compare_attached(
                    (*witnesses[:index], detached, *witnesses[index + 1:]), reference,
                ))

    def test_measured_trace_rejects_truncated_stdout(self):
        for stdout in (
            MEASURED_STDOUT.removesuffix(PASS_LINE + "\n"),
            MEASURED_STDOUT[:-2],
            "\n".join((ATTACHED_LINE.rsplit(" ", 1)[0], REFERENCE_LINE, PASS_LINE, "")),
            "\n".join((ATTACHED_LINE, REFERENCE_LINE.rsplit(" ", 1)[0], PASS_LINE, "")),
        ):
            with self.subTest(stdout=stdout), self.assertRaises(ValueError):
                decode_measured_stdout(stdout)


if __name__ == "__main__":
    unittest.main()
