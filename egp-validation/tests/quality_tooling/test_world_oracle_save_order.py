"""Source controls for rejecting a retired handle before saving World state."""

import re
import unittest

import test_native_world_graph as graph


ORACLE = graph.FIXTURES / "oracle_cases.h"
SAVE = "constSnapshotsaved=world.snapshot();"
REUSE = (
    "world.id(c0)==c&&world.world_position(c0)==c_pose&&"
    "c0.slot==a0.slot&&c0.generation!=a0.generation&&"
    "!world.alive(a0)&&!world.world_position(a0)"
)
CHECKPOINT = r"hashes\[(\d+)\]=world\.state_hash\(\);"


def check_save_order(case, trace):
    case.assertEqual(trace.count(SAVE), 1, "expected one production snapshot capture")
    guard = re.search(
        r'if\(!expect\((?:saved==saved_expected&&)?' + re.escape(REUSE) + r','
        r'"[^"]*"\)\)\{(?P<failure>[^}]+)\}',
        trace,
    )
    case.assertIsNotNone(guard, "C reuse and both stale A0 checks must gate snapshot capture")
    reuse = trace.find("constHandlec0=world.find(c);")
    acquire = trace.find("submit(scheduler,world,{Spawn{{{c,0,c_pose}}}})")
    save = trace.index(SAVE)
    case.assertTrue(
        0 <= acquire < reuse < guard.start() < guard.end() <= save,
        "reject stale A0 before production snapshot capture",
    )
    case.assertEqual(guard["failure"], "returnfinish(false);", "stale-handle failure must stop and join")

    saved_guard = re.search(
        r'if\(!expect\(saved==saved_expected,"[^"]*"\)\)\{returnfinish\(false\);\}',
        trace[save + len(SAVE):],
    )
    case.assertIsNotNone(saved_guard, "validate the captured records before restore")
    samples = list(re.finditer(CHECKPOINT, trace))
    case.assertEqual([sample[1] for sample in samples], list("0123456"),
                     "preserve all seven World checkpoint samples in order")
    restore = trace.find("submit(scheduler,world,{Restore{saved}})")
    case.assertTrue(
        samples[4].end() < acquire < save < save + len(SAVE) + saved_guard.end() <=
        samples[5].start() < restore < samples[6].start(),
        "validate and sample the same saved value, then restore it before checkpoint six",
    )
    case.assertIn("hashes[6]==hashes[5]", trace, "restore must preserve the saved logical checkpoint")


class WorldOracleSaveOrderTests(unittest.TestCase):
    def setUp(self):
        self.source = graph.cpp(ORACLE)
        body = graph.NativeWorldGraphTests().function(self.source, "run_trace")
        self.trace = re.sub(r"\s+", "", body)

    def test_stale_a0_rejection_precedes_saved_checkpoint(self):
        self.assertRegex(self.source, r"using CheckpointHashes\s*=\s*std::array<std::uint64_t,\s*7>;")
        check_save_order(self, self.trace)

    def test_moving_the_real_capture_before_the_stale_checks_is_rejected(self):
        self.assertEqual(self.trace.count(SAVE), 1)
        without_save = self.trace.replace(SAVE, "", 1)
        for anchor in ("constHandlec0=world.find(c);", f"if(!expect({REUSE},"):
            self.assertIn(anchor, without_save)
            early = without_save.replace(anchor, SAVE + anchor, 1)
            with self.subTest(anchor=anchor), self.assertRaisesRegex(AssertionError, "before production snapshot"):
                check_save_order(self, early)

    def test_dropped_stale_checks_or_checkpoint_evidence_are_rejected(self):
        for before, after, diagnostic in (
            ("&&!world.alive(a0)", "", "both stale A0 checks"),
            ("&&!world.world_position(a0)", "", "both stale A0 checks"),
            ("hashes[5]=world.state_hash();", "", "all seven"),
            ("Restore{saved}", "Restore{world.snapshot()}", "same saved value"),
        ):
            self.assertIn(before, self.trace)
            with self.subTest(before=before), self.assertRaisesRegex(AssertionError, diagnostic):
                check_save_order(self, self.trace.replace(before, after, 1))


if __name__ == "__main__":
    unittest.main()
