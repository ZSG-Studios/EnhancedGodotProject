"""Synthetic controls for the ordered attached-state comparison."""

import unittest

from world_parity import Checkpoint, Witness, compare_attached


LEFT_FIRST = ("probe_left", "probe_right")
RIGHT_FIRST = ("probe_right", "probe_left")
# These values exercise the comparison contract only.
ATTACHED = 1
WITNESSES = (
    Witness(1, LEFT_FIRST, ATTACHED),
    Witness(2, LEFT_FIRST, ATTACHED),
    Witness(2, RIGHT_FIRST, ATTACHED),
)
REFERENCE = (
    Checkpoint("spawn_A_committed", 11),
    Checkpoint("spawn_B_committed", ATTACHED),
    Checkpoint("cycle_rejected", ATTACHED),
    Checkpoint("detach_B_committed", 41),
    Checkpoint("destroy_A_committed", 51),
    Checkpoint("spawn_C_committed", 61),
    Checkpoint("snapshot_restored", 71),
)


class WorldParityTests(unittest.TestCase):
    def test_complete_ordered_attached_match(self):
        self.assertTrue(compare_attached(WITNESSES, REFERENCE))
        for value in (0, (1 << 64) - 1):
            with self.subTest(value=value):
                witnesses = tuple(sample._replace(state_hash=value) for sample in WITNESSES)
                reference = (REFERENCE[0], REFERENCE[1]._replace(state_hash=value),
                             REFERENCE[2]._replace(state_hash=value), *REFERENCE[3:])
                self.assertTrue(compare_attached(witnesses, reference))

    def test_missing_or_extra_observations(self):
        for witnesses, reference in (
            (None, REFERENCE),
            (WITNESSES, None),
            (WITNESSES[:-1], REFERENCE),
            ((*WITNESSES, WITNESSES[-1]), REFERENCE),
            (WITNESSES, REFERENCE[:-1]),
            (WITNESSES, (*REFERENCE, REFERENCE[-1])),
        ):
            with self.subTest(witnesses=witnesses, reference=reference):
                self.assertFalse(compare_attached(witnesses, reference))

    def test_wrong_witness_or_checkpoint_order(self):
        self.assertFalse(compare_attached((WITNESSES[0], WITNESSES[2], WITNESSES[1]), REFERENCE))
        self.assertFalse(compare_attached((WITNESSES[0], WITNESSES[1], WITNESSES[1]), REFERENCE))
        self.assertFalse(compare_attached((WITNESSES[0]._replace(workers=2), *WITNESSES[1:]), REFERENCE))
        swapped_checkpoints = (REFERENCE[0], REFERENCE[2], REFERENCE[1], *REFERENCE[3:])
        self.assertFalse(compare_attached(WITNESSES, swapped_checkpoints))

    def test_any_single_wrong_witness_hash_fails(self):
        for index, sample in enumerate(WITNESSES):
            with self.subTest(index=index):
                witnesses = (*WITNESSES[:index], sample._replace(state_hash=2), *WITNESSES[index + 1:])
                self.assertFalse(compare_attached(witnesses, REFERENCE))

    def test_boolean_does_not_count_as_an_integer(self):
        self.assertFalse(compare_attached((WITNESSES[0]._replace(workers=True), *WITNESSES[1:]), REFERENCE))
        self.assertFalse(compare_attached((WITNESSES[0]._replace(state_hash=True), *WITNESSES[1:]), REFERENCE))
        boolean_reference = (REFERENCE[0], REFERENCE[1]._replace(state_hash=True), *REFERENCE[2:])
        self.assertFalse(compare_attached(WITNESSES, boolean_reference))

    def test_hashes_must_be_unsigned_64_bit_integers(self):
        for value in (-1, 1 << 64, 1.0):
            with self.subTest(value=value):
                witnesses = (WITNESSES[0]._replace(state_hash=value), *WITNESSES[1:])
                reference = (REFERENCE[0], REFERENCE[1]._replace(state_hash=value), *REFERENCE[2:])
                self.assertFalse(compare_attached(witnesses, REFERENCE))
                self.assertFalse(compare_attached(WITNESSES, reference))

    def test_unrelated_c_values_do_not_replace_the_attached_checkpoint(self):
        other_c_trace = (*REFERENCE[:5], REFERENCE[5]._replace(state_hash=62),
                         REFERENCE[6]._replace(state_hash=72))
        self.assertTrue(compare_attached(WITNESSES, other_c_trace))
        for point in (other_c_trace[5], other_c_trace[6]):
            with self.subTest(operation=point.operation):
                late_witnesses = tuple(sample._replace(state_hash=point.state_hash) for sample in WITNESSES)
                self.assertFalse(compare_attached(late_witnesses, other_c_trace))
        wrong_attached_reference = (REFERENCE[0], REFERENCE[1]._replace(state_hash=2), *REFERENCE[2:])
        self.assertFalse(compare_attached(WITNESSES, wrong_attached_reference))

    def test_observations_use_the_named_records(self):
        self.assertFalse(compare_attached((tuple(WITNESSES[0]), *WITNESSES[1:]), REFERENCE))
        self.assertFalse(compare_attached(WITNESSES, (tuple(REFERENCE[0]), *REFERENCE[1:])))


if __name__ == "__main__":
    unittest.main()
