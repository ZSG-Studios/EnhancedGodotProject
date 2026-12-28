"""Actual image-header generator: output integrity and owned-output removal."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "generate.py"
WORKSPACE = SCRIPT.parents[2]
spec = importlib.util.spec_from_file_location("egp_generate", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class GeneratorIntegrityRegression(unittest.TestCase):
    def test_corruption_missing_output_noop_and_removed_job(self):
        scratch = Path(os.environ.get("EGP_GENERATOR_TEST_ROOT", WORKSPACE / ".egp-data/tests/xmake-migration/worker-1"))
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="generator-integrity-", dir=scratch) as directory:
            root = Path(directory)
            source = root / "authored"
            (source / "main").mkdir(parents=True)
            shutil.copy2(WORKSPACE / "egp-engine/main/main_builders.py", source / "main/main_builders.py")
            image = source / "main/app_icon.png"
            image.write_bytes((WORKSPACE / "egp-engine/main/app_icon.png").read_bytes())
            output = root / "generated"
            output.mkdir()
            header = output / "main/app_icon.gen.h"
            job = dict(name="app_icon", helper="main/main_builders.py", function="make_app_icon",
                       outputs=[str(header)], inputs=[str(image)], values=None, extra=[])

            def run(jobs):
                buffer = io.StringIO()
                with contextlib.redirect_stdout(buffer):
                    module.execute(source, output, jobs, module.Options(production=False))
                return json.loads(buffer.getvalue())

            self.assertEqual(run([job])["regenerated"], ["app_icon"])
            expected = header.read_bytes()
            timestamp = header.stat().st_mtime_ns
            self.assertEqual(run([job])["regenerated"], [])
            self.assertEqual(header.stat().st_mtime_ns, timestamp)
            header.write_bytes(b"corrupted generated data")
            self.assertEqual(run([job])["regenerated"], ["app_icon"])
            self.assertEqual(header.read_bytes(), expected)
            header.unlink()
            self.assertEqual(run([job])["regenerated"], ["app_icon"])
            self.assertEqual(header.read_bytes(), expected)
            record = json.loads((output / ".egp-generator-state.json").read_text())["app_icon"]
            self.assertEqual(record["outputs"][str(header)], hashlib.sha256(expected).hexdigest())
            unowned = output / "recovery.gen.h"
            unowned.write_bytes(b"unowned output")
            removed = run([])
            self.assertEqual(removed["removed"], [str(header)])
            self.assertFalse(header.exists())
            self.assertEqual(unowned.read_bytes(), b"unowned output")


class GeneratorOwnershipRegression(unittest.TestCase):
    def setUp(self):
        scratch = Path(os.environ.get("EGP_GENERATOR_TEST_ROOT", WORKSPACE / ".egp-data/tests/engine-audit-20261208/EGP-AUDIT-BUILD-repairs/engine"))
        scratch.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="generator-ownership-", dir=scratch)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / "authored"
        (self.source / "main").mkdir(parents=True)
        for name in ("main_builders.py", "app_icon.png"):
            shutil.copy2(WORKSPACE / "egp-engine/main" / name, self.source / "main" / name)
        self.output = self.root / "generated"
        self.output.mkdir()
        self.header = self.output / "main/app_icon.gen.h"
        self.receipt = self.output / ".egp-generator-state.json"
        self.job = dict(name="app_icon", helper="main/main_builders.py", function="make_app_icon",
                        outputs=[str(self.header)], inputs=[str(self.source / "main/app_icon.png")],
                        values=None, extra=[])

    def run_generator(self):
        with contextlib.redirect_stdout(io.StringIO()):
            module.execute(self.source, self.output, [self.job], module.Options(production=False))

    def link(self, path, target, directory=False):
        """A link at path to target. Windows uses a directory junction, which needs no privilege (a
        symbolic link does, and neither the build environments nor this check grant it), so there the
        link is always a folder: a test of a linked file links the file's folder instead."""
        if os.name == "nt":
            self.assertTrue(directory, "Windows links folders only (junctions)")
            subprocess.run(["cmd", "/c", "mklink", "/J", str(path), str(target)], check=True, capture_output=True)
        else:
            path.symlink_to(target, target_is_directory=directory)
        self.assertTrue(module.linked_path(path))

    def outside_folder(self, name, files):
        outside = self.root / name
        outside.mkdir()
        for filename, data in files.items():
            (outside / filename).write_bytes(data)
        return outside

    def test_active_output_symlink_preserves_outside_file_and_receipt(self):
        self.run_generator()
        receipt = self.receipt.read_bytes()
        if os.name == "nt":
            # The header's folder becomes a junction to a folder outside holding a same-named file.
            sentinel = self.outside_folder("outside-main", {self.header.name: b"outside artifact"}) / self.header.name
            shutil.rmtree(self.header.parent)
            self.link(self.header.parent, sentinel.parent, directory=True)
        else:
            sentinel = self.root / "sentinel.h"
            sentinel.write_bytes(b"outside artifact")
            self.header.unlink()
            self.link(self.header, sentinel)
        image = self.source / "main/app_icon.png"
        image.write_bytes(image.read_bytes() + b"\x00")
        with self.assertRaisesRegex(ValueError, "Unsafe generated output ownership path"):
            self.run_generator()
        self.assertEqual(sentinel.read_bytes(), b"outside artifact")
        self.assertEqual(self.receipt.read_bytes(), receipt)
        self.assertTrue(module.linked_path(self.header.parent if os.name == "nt" else self.header))

    def test_output_parent_symlink_preserves_outside_file(self):
        outside = self.root / "outside"
        outside.mkdir()
        sentinel = outside / self.header.name
        sentinel.write_bytes(b"outside artifact")
        self.link(self.header.parent, outside, directory=True)
        with self.assertRaisesRegex(ValueError, "Unsafe generated output ownership path"):
            self.run_generator()
        self.assertEqual(sentinel.read_bytes(), b"outside artifact")
        self.assertFalse(self.receipt.exists())

    def test_previous_active_escape_rejected_before_obsolete_pruning(self):
        obsolete = self.output / "obsolete.gen.h"
        obsolete.write_bytes(b"owned predecessor")
        sentinel = self.root / "outside.gen.h"
        sentinel.write_bytes(b"outside artifact")
        previous = {"obsolete": {"outputs": {str(obsolete): "old"}},
                    "app_icon": {"outputs": {str(sentinel): "old"}}}
        self.receipt.write_text(json.dumps(previous))
        receipt = self.receipt.read_bytes()
        with self.assertRaisesRegex(ValueError, "Unsafe generated output ownership path"):
            self.run_generator()
        self.assertEqual(obsolete.read_bytes(), b"owned predecessor")
        self.assertEqual(sentinel.read_bytes(), b"outside artifact")
        self.assertEqual(self.receipt.read_bytes(), receipt)
        self.assertFalse(self.header.exists())

    def test_receipt_symlink_preserves_outside_state(self):
        if os.name == "nt":
            # The receipt sits in the output root, so the root itself becomes a junction to a folder
            # outside holding a same-named state file.
            sentinel = self.outside_folder("outside-output", {self.receipt.name: b"{}"}) / self.receipt.name
            self.output.rmdir()
            self.link(self.output, sentinel.parent, directory=True)
        else:
            sentinel = self.root / "outside-state.json"
            sentinel.write_bytes(b"{}")
            self.link(self.receipt, sentinel)
        with self.assertRaisesRegex(ValueError, "Unsafe generated output ownership path"):
            self.run_generator()
        self.assertEqual(sentinel.read_bytes(), b"{}")
        self.assertFalse(self.header.exists())


if __name__ == "__main__":
    unittest.main()
