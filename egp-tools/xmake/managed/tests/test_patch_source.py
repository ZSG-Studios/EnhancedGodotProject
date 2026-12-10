"""patch-source runs the product's Friflo patch step on a scratch copy, then the test-only patches with --tests.

Run from egp-tools/xmake/managed/tests: python -B -m unittest test_patch_source -v   (needs git on PATH)
"""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

HERE = Path(__file__).parent
_spec = importlib.util.spec_from_file_location("egp_test_friflo_patch_fixture", HERE / "test_friflo_patch.py")
fixture = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fixture)
metadata = fixture.metadata


class PatchSourceTests(unittest.TestCase):
    # The Friflo patch fixture (pristine export, product patch 0001), without re-running its own tests here.
    write_patch = fixture.FrifloPatchTests.write_patch

    def setUp(self):
        fixture.FrifloPatchTests.setUp(self)
        repo = Path(tempfile.mkdtemp(prefix="patch-test-", dir=self.root.parent))
        fixture.git(repo, "init", "-q")
        (repo / "src/Tests").mkdir(parents=True)
        (repo / "src/Tests/Invariant.cs").write_bytes(b"class Invariant { }\n")
        fixture.git(repo, "add", "-A")
        (self.patches / "tests").mkdir()
        (self.patches / "tests/0001-test.patch").write_bytes(fixture.git(repo, "diff", "--cached"))
        self.dest = self.out / "scratch/friflo-tests"

    def patch_args(self, tests):
        return SimpleNamespace(root=self.root, out=self.out, data_root=None, module="friflo-ecs",
                               source=self.pristine, dest=self.dest, tests=tests)

    def test_product_patches_then_test_patches(self):
        metadata.patch_source(self.patch_args(True))
        self.assertEqual((self.dest / "src/ECS/B.cs").read_bytes(), fixture.CRLF_AFTER)
        self.assertEqual((self.dest / "src/Tests/Invariant.cs").read_bytes(), b"class Invariant { }\n")
        receipt = json.loads(self.dest.with_name(self.dest.name + ".patch-receipt.json").read_text())
        self.assertEqual([Path(p["path"]).name for p in receipt["patches"]], ["0001-change.patch", "0001-test.patch"])
        self.assertEqual(receipt["result"], "OK")
        self.assertFalse((self.out / "friflo-patch-receipt.json").exists())

    def test_without_tests_matches_the_product_step(self):
        metadata.patch_source(self.patch_args(False))
        self.assertFalse((self.dest / "src/Tests/Invariant.cs").exists())
        product = self.out / "addon-source/friflo-ecs/upstream-patched"
        metadata.friflo_patch(SimpleNamespace(root=self.root, out=self.out), self.pristine, product)
        self.assertEqual(metadata.tree_rows(product), metadata.tree_rows(self.dest))

    def test_other_modules_are_refused(self):
        a = self.patch_args(True)
        a.module = "litenet"
        with self.assertRaisesRegex(RuntimeError, "friflo-ecs only"):
            metadata.patch_source(a)


if __name__ == "__main__":
    unittest.main()
