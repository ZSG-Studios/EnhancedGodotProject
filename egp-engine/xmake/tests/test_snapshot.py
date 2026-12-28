"""Regression checks for stale authored input and preserved-mtime edits."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "snapshot.py"
WORKSPACE = SCRIPT.parents[2]
spec = importlib.util.spec_from_file_location("egp_snapshot", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class SnapshotRegression(unittest.TestCase):
    def setUp(self):
        scratch = WORKSPACE / ".egp-data/tests/xmake-migration/worker-1"
        scratch.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix="snapshot-regression-", dir=scratch)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "authored"
        self.source.mkdir()
        self.output = self.root / "build/source"

    def receipt(self):
        return json.loads((self.output.parent / "source-snapshot.json").read_text())

    def test_removal_and_same_stat_edit_preserve_generated_and_unowned_files(self):
        changed = self.source / "consumer.cpp"
        changed.write_bytes(b"old-code\r\n")
        removed = self.source / "removed.h"
        removed.write_bytes(b"old-header\r\n")
        (self.source / "stale.gen.h").write_bytes(b"must not be imported")
        module.snapshot(self.source, self.output)
        self.assertFalse((self.output / "stale.gen.h").exists())
        generated = self.output / "generated/config.gen.h"
        generated.parent.mkdir()
        generated.write_bytes(b"generated-output\r\n")
        unowned = self.output / "recovery.txt"
        unowned.write_bytes(b"preserve-recovery")
        prior = changed.stat()
        changed.write_bytes(b"new-code\r\n")
        os.utime(changed, ns=(prior.st_atime_ns, prior.st_mtime_ns))
        self.assertEqual(changed.stat().st_size, prior.st_size)
        self.assertEqual(changed.stat().st_mtime_ns, prior.st_mtime_ns)
        removed.unlink()
        (self.source / "added.cpp").write_bytes(b"new input")
        module.snapshot(self.source, self.output)
        self.assertEqual((self.output / "consumer.cpp").read_bytes(), b"new-code\r\n")
        self.assertFalse((self.output / "removed.h").exists())
        self.assertEqual((self.output / "added.cpp").read_bytes(), b"new input")
        self.assertEqual(generated.read_bytes(), b"generated-output\r\n")
        self.assertEqual(unowned.read_bytes(), b"preserve-recovery")
        self.assertEqual(self.receipt()["removed"], ["removed.h"])
        self.assertEqual(self.receipt()["copied"], 2)
        module.snapshot(self.source, self.output)
        self.assertEqual(self.receipt()["copied"], 0)
        self.assertEqual(self.receipt()["removed"], [])

    def test_manifest_cannot_prune_outside_owned_root(self):
        (self.source / "safe.cpp").write_text("safe")
        module.snapshot(self.source, self.output)
        outside = self.output.parent / "outside.txt"
        outside.write_text("keep")
        receipt = self.receipt()
        receipt["authored_files"].append("../outside.txt")
        (self.output.parent / "source-snapshot.json").write_text(json.dumps(receipt))
        with self.assertRaisesRegex(ValueError, "Unsafe snapshot manifest path"):
            module.snapshot(self.source, self.output)
        self.assertEqual(outside.read_text(), "keep")


if __name__ == "__main__":
    unittest.main()
