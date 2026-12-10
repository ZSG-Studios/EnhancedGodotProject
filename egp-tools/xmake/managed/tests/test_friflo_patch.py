"""metadata.friflo_patch applies EGP's Friflo patches to a copy of the pristine export, byte-exact, and guards it.

Run from egp-tools/xmake/managed/tests: python -B -m unittest test_friflo_patch -v   (needs git on PATH)
The fixture's patch is made by git from a small tree with one CRLF file and one LF file, like upstream's mix.
The output folder sits inside a Git work tree, as .egp-data does in the integration checkout.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).parents[1]))
_spec = importlib.util.spec_from_file_location("egp_managed_metadata_patch", Path(__file__).parents[1] / "metadata.py")
metadata = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(metadata)

CRLF_BEFORE = b"namespace A {\r\n    class B { }\r\n}\r\n"
CRLF_AFTER = b"namespace A {\r\n    sealed class B { }\r\n}\r\n"
LF_BEFORE = b"<Project>\n  <PropertyGroup />\n</Project>\n"
LF_AFTER = b"<Project>\n  <PropertyGroup><IsTrimmable>true</IsTrimmable></PropertyGroup>\n</Project>\n"


def targets(revision):
    return ("<Project>\n  <PropertyGroup>\n    <EgpFrifloRevision>%s</EgpFrifloRevision>\n  </PropertyGroup>\n</Project>\n"
            % revision).encode()


def git(cwd, *args):
    return subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                           *args], cwd=cwd, check=True, capture_output=True).stdout


class FrifloPatchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="egp-friflo-patch-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "workspace"
        self.root.mkdir()
        git(self.root, "init", "-q")
        self.out = self.root / ".egp-data/build/managed"
        self.pristine = self.out / "addon-source/friflo-ecs/upstream"
        self.patched = self.out / "addon-source/friflo-ecs/upstream-patched"
        self.patches = self.root / metadata.FRIFLO_PATCHES
        self.patches.mkdir(parents=True)
        for rel, data in (("src/ECS/B.cs", CRLF_BEFORE), ("src/ECS/Friflo.Engine.ECS.csproj", LF_BEFORE), ("LICENSE", b"MIT\n")):
            path = self.pristine / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (self.pristine / ".egp-inputs.json").write_text("[]\n")
        self.write_patch("0001-change.patch", metadata.FRIFLO_REV)
        self.args = SimpleNamespace(root=self.root, out=self.out)

    def write_patch(self, name, revision, crlf_after=CRLF_AFTER):
        repo = Path(tempfile.mkdtemp(prefix="patch-src-", dir=self.root.parent))
        git(repo, "init", "-q")
        for rel, data in (("src/ECS/B.cs", CRLF_BEFORE), ("src/ECS/Friflo.Engine.ECS.csproj", LF_BEFORE)):
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_bytes(data)
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "pristine")
        (repo / "src/ECS/B.cs").write_bytes(crlf_after)
        (repo / "src/ECS/Friflo.Engine.ECS.csproj").write_bytes(LF_AFTER)
        (repo / "src/Directory.Build.targets").write_bytes(targets(revision))
        git(repo, "add", "-A")
        (self.patches / name).write_bytes(git(repo, "diff", "--cached"))

    def receipt(self):
        return json.loads((self.out / "friflo-patch-receipt.json").read_text())

    def test_applies_byte_exact_to_a_copy(self):
        receipt = metadata.friflo_patch(self.args, self.pristine, self.patched)
        self.assertEqual((self.patched / "src/ECS/B.cs").read_bytes(), CRLF_AFTER)
        self.assertEqual((self.patched / "src/ECS/Friflo.Engine.ECS.csproj").read_bytes(), LF_AFTER)
        self.assertEqual((self.patched / "src/Directory.Build.targets").read_bytes(), targets(metadata.FRIFLO_REV))
        self.assertFalse((self.patched / ".egp-inputs.json").exists())
        # The export stays pristine.
        self.assertEqual((self.pristine / "src/ECS/B.cs").read_bytes(), CRLF_BEFORE)
        self.assertFalse((self.pristine / "src/Directory.Build.targets").exists())
        # Nothing reached the enclosing work tree.
        self.assertFalse((self.root / "src").exists())
        self.assertEqual(receipt, self.receipt())
        self.assertEqual(receipt["result"], "OK")
        patch = self.patches / "0001-change.patch"
        self.assertEqual(receipt["patches"], [{"path": patch.relative_to(self.root).as_posix(),
                                               "sha256": hashlib.sha256(patch.read_bytes()).hexdigest()}])
        self.assertEqual(receipt["command"], ["git", "-c", "core.autocrlf=false", "apply", "--whitespace=nowarn"])
        self.assertIn({"path": "src/Directory.Build.targets",
                       "sha256": hashlib.sha256(targets(metadata.FRIFLO_REV)).hexdigest()}, receipt["patched"])
        self.assertNotIn(".egp-inputs.json", [r["path"] for r in receipt["pristine"]])
        metadata.verify_friflo_patch(self.args)

    def test_rerun_with_same_inputs_keeps_the_copy(self):
        first = metadata.friflo_patch(self.args, self.pristine, self.patched)
        stamp = (self.patched / "src/ECS/B.cs").stat().st_mtime_ns
        self.assertEqual(metadata.friflo_patch(self.args, self.pristine, self.patched), first)
        self.assertEqual((self.patched / "src/ECS/B.cs").stat().st_mtime_ns, stamp)

    def test_changed_copy_is_damage(self):
        metadata.friflo_patch(self.args, self.pristine, self.patched)
        (self.patched / "src/ECS/B.cs").write_bytes(b"edited\n")
        with self.assertRaisesRegex(RuntimeError, "Damaged patched Friflo source"):
            metadata.friflo_patch(self.args, self.pristine, self.patched)
        with self.assertRaisesRegex(RuntimeError, "changed after preparation"):
            metadata.verify_friflo_patch(self.args)

    def test_changed_patch_rebuilds_the_copy(self):
        metadata.friflo_patch(self.args, self.pristine, self.patched)
        other = b"namespace A {\r\n    static class B { }\r\n}\r\n"
        self.write_patch("0001-change.patch", metadata.FRIFLO_REV, crlf_after=other)
        receipt = metadata.friflo_patch(self.args, self.pristine, self.patched)
        self.assertEqual((self.patched / "src/ECS/B.cs").read_bytes(), other)
        self.assertEqual(receipt["result"], "OK")

    def test_targets_must_name_the_pin(self):
        self.write_patch("0001-change.patch", "0" * 40)
        with self.assertRaisesRegex(RuntimeError, "must name the Friflo pin"):
            metadata.friflo_patch(self.args, self.pristine, self.patched)
        self.assertFalse(self.patched.exists())

    def test_patch_that_does_not_apply_fails_and_leaves_no_copy(self):
        (self.pristine / "src/ECS/B.cs").write_bytes(b"something else\r\n")
        with self.assertRaisesRegex(RuntimeError, "does not apply: 0001-change.patch"):
            metadata.friflo_patch(self.args, self.pristine, self.patched)
        self.assertFalse(self.patched.exists())
        self.assertEqual(self.receipt()["result"], "FAILED")
        self.assertNotEqual(self.receipt()["applied"][0]["exit"], 0)

    def test_patches_apply_in_name_order(self):
        # A second patch that only applies on top of the first.
        repo = Path(tempfile.mkdtemp(prefix="patch-two-", dir=self.root.parent))
        git(repo, "init", "-q")
        (repo / "src/ECS").mkdir(parents=True)
        (repo / "src/ECS/B.cs").write_bytes(CRLF_AFTER)
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "after first")
        final = b"namespace A {\r\n    sealed partial class B { }\r\n}\r\n"
        (repo / "src/ECS/B.cs").write_bytes(final)
        (self.patches / "0002-more.patch").write_bytes(git(repo, "diff"))
        receipt = metadata.friflo_patch(self.args, self.pristine, self.patched)
        self.assertEqual([Path(r["path"]).name for r in receipt["patches"]], ["0001-change.patch", "0002-more.patch"])
        self.assertEqual((self.patched / "src/ECS/B.cs").read_bytes(), final)


if __name__ == "__main__":
    unittest.main()
