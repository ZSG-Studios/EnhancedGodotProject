"""Metadata-only regression tests; engine and .NET subprocesses are mocked."""
import configparser
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bindings
import bindings_projection as projection


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.prefix = self.root / ".egp-data/install/project"
        self.addon = self.prefix / "addons/gde_glaze"
        self.manifest = self.addon / "bin/gde_glaze.gdextension"
        self.receipt = self.addon / "xmake-install-receipt.json"
        self.platform, self.arch, self.precision = "linux", "x86_64", "single"
        self.write_fixture()

    def tearDown(self):
        self.temp.cleanup()

    def write_fixture(self):
        suffix = ".dll" if self.platform == "windows" else ".so"
        double = ".double" if self.precision == "double" else ""
        self.libraries = {}
        lines = []
        for mode in ("debug", "release"):
            library = self.addon / "bin" / self.platform / f"gde-glaze.{self.platform}.template_{mode}{double}.{self.arch}{suffix}"
            library.parent.mkdir(parents=True, exist_ok=True)
            library.write_bytes((mode + self.platform + self.precision).encode())
            self.libraries[mode] = library
            lines.append(f'{self.platform}.{mode}{double}.{self.arch} = "res://{library.relative_to(self.prefix).as_posix()}"')
        self.manifest.write_text('[configuration]\nentry_symbol = "gde_glaze_init"\ncompatibility_minimum = "4.8"\n[libraries]\n' + "\n".join(lines) + '\n[dependencies]\nwindows.x86_64 = { "res://addons/vendor.dll": "" }\n')
        self.seal()

    def seal(self):
        files = {p.relative_to(self.prefix).as_posix(): projection.digest(p)
                 for p in [self.manifest, *self.libraries.values()] if p.exists()}
        self.receipt.write_text(json.dumps({"platform": self.platform, "arch": self.arch,
                                           "precision": self.precision, "mode": "release", "files": files}))

    def plan(self, mode="release", **kwargs):
        return projection.plan(self.prefix, [self.manifest], mode,
                               kwargs.get("platform", self.platform), kwargs.get("arch", self.arch),
                               kwargs.get("precision", self.precision))

    def test_supported_modes_platforms_precision_and_prefix_preservation(self):
        for platform in ("linux", "windows"):
            for precision in ("single", "double"):
                self.platform, self.precision = platform, precision
                self.write_fixture()
                before = self.manifest.read_bytes(), self.receipt.read_bytes()
                for mode in ("debug", "release"):
                    with self.subTest(platform=platform, precision=precision, mode=mode):
                        result = self.plan(mode)
                        scratch = self.root / f"scratch-{platform}-{precision}-{mode}"
                        shutil.copytree(self.prefix, scratch)
                        projection.apply(self.prefix, scratch, result)
                        row = result["manifests"][0]
                        config = configparser.ConfigParser(interpolation=None)
                        config.read(scratch / row["manifest"])
                        self.assertEqual(list(config["libraries"]), [row["scratch_selector"]])
                        self.assertIn(f"template_{mode}", config["libraries"][row["scratch_selector"]])
                        self.assertEqual(config["configuration"]["entry_symbol"], '"gde_glaze_init"')
                        self.assertIn("windows.x86_64", config["dependencies"])
                        self.assertEqual(before, (self.manifest.read_bytes(), self.receipt.read_bytes()))
                        self.assertEqual(projection.digest(scratch / row["library"]), row["library_sha256"])

    def test_x64_alias(self):
        self.assertEqual(self.plan(arch="x64")["arch"], "x86_64")

    def test_missing_selected_mode(self):
        self.manifest.write_text(self.manifest.read_text().replace("linux.release.x86_64", "linux.x86_64"))
        self.seal()
        with self.assertRaisesRegex(ValueError, "Missing genuine"):
            self.plan()

    def test_conflicting_reordered_selector(self):
        self.manifest.write_text(self.manifest.read_text().replace("[dependencies]", 'linux.x86_64.release = "res://wrong.so"\n[dependencies]'))
        self.seal()
        with self.assertRaisesRegex(ValueError, "Conflicting native-mode"):
            self.plan()

    def test_release_cannot_alias_debug_bytes(self):
        text = self.manifest.read_text()
        text = text.replace(self.libraries["release"].name, self.libraries["debug"].name)
        self.manifest.write_text(text)
        self.seal()
        with self.assertRaisesRegex(ValueError, "filename"):
            self.plan()

    def test_missing_library(self):
        self.libraries["release"].unlink()
        with self.assertRaisesRegex(ValueError, "Missing/escaping"):
            self.plan()

    def test_stale_library_hash(self):
        self.libraries["release"].write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "library is not bound"):
            self.plan()

    def test_stale_manifest_hash(self):
        self.manifest.write_text(self.manifest.read_text() + "\n# changed\n")
        with self.assertRaisesRegex(ValueError, "descriptor is not bound"):
            self.plan()

    def test_missing_producer_receipt(self):
        self.receipt.unlink()
        with self.assertRaises(FileNotFoundError):
            self.plan()

    def test_conflicting_receipt_separator_alias(self):
        receipt = json.loads(self.receipt.read_text())
        key = self.libraries["release"].relative_to(self.prefix).as_posix()
        receipt["files"][key.replace("/", "\\")] = "wrong-hash"
        self.receipt.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(ValueError, "Conflicting producer file hashes"):
            self.plan()

    def test_wrong_producer_abi(self):
        with self.assertRaisesRegex(ValueError, "ABI conflicts"):
            self.plan(precision="double")

    def test_parent_escape(self):
        self.manifest.write_text(self.manifest.read_text().replace('res://addons/gde_glaze/bin/linux/' + self.libraries["release"].name,
                                                                'res://../' + self.libraries["release"].name))
        self.seal()
        with self.assertRaisesRegex(ValueError, "escapes project"):
            self.plan()

    def junction_outside(self, folder):
        """Windows: move a folder outside the prefix and leave a directory junction to it, which needs no
        privilege (a symbolic link does, and the build environments do not grant it)."""
        outside = self.root / ("outside-" + folder.name)
        shutil.move(str(folder), str(outside))
        subprocess.run(["cmd", "/c", "mklink", "/J", str(folder), str(outside)], check=True, capture_output=True)
        self.assertTrue(folder.resolve() == outside.resolve() and not folder.resolve().is_relative_to(self.prefix.resolve()))

    def test_library_symlink_escape(self):
        if os.name == "nt":
            # The library's folder is a junction to a copy outside the prefix.
            self.junction_outside(self.libraries["release"].parent)
        else:
            outside = self.root / self.libraries["release"].name
            outside.write_bytes(self.libraries["release"].read_bytes())
            self.libraries["release"].unlink()
            self.libraries["release"].symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "Missing/escaping"):
            self.plan()

    def test_receipt_symlink_escape(self):
        if os.name == "nt":
            # A junction can only redirect the receipt's folder, which also holds the descriptor's folder, so
            # the descriptor check refuses first: nothing outside the prefix is read either way.
            self.junction_outside(self.addon)
            with self.assertRaisesRegex(ValueError, "escapes prefix"):
                self.plan()
            return
        outside = self.root / "receipt.json"
        outside.write_bytes(self.receipt.read_bytes())
        self.receipt.unlink()
        self.receipt.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "receipt escapes"):
            self.plan()

    def test_descriptor_defaults_rejected(self):
        self.manifest.write_text('[DEFAULT]\nlinux.debug.x86_64="foreign"\n' + self.manifest.read_text())
        self.seal()
        with self.assertRaisesRegex(ValueError, "defaults"):
            self.plan()

    def test_copied_binary_changed(self):
        result = self.plan()
        scratch = self.root / "scratch"
        shutil.copytree(self.prefix, scratch)
        row = result["manifests"][0]
        before = (scratch / row["manifest"]).read_bytes()
        (scratch / row["library"]).write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Scratch library differs"):
            projection.apply(self.prefix, scratch, result)
        self.assertEqual((scratch / row["manifest"]).read_bytes(), before)

    def test_install_changed_between_plan_and_copy(self):
        result = self.plan()
        scratch = self.root / "scratch"
        shutil.copytree(self.prefix, scratch)
        self.receipt.write_text(self.receipt.read_text() + " ")
        with self.assertRaisesRegex(ValueError, "inputs changed"):
            projection.apply(self.prefix, scratch, result)

    def test_projection_cannot_mutate_prefix(self):
        with self.assertRaisesRegex(ValueError, "disjoint"):
            projection.apply(self.prefix, self.prefix, self.plan())

    def test_readonly_descriptors_atomic_projection_and_retry(self):
        for path in [self.manifest, self.receipt, *self.libraries.values()]:
            path.chmod(0o444)
        before = {str(p): (p.read_bytes(), stat.S_IMODE(p.stat().st_mode))
                  for p in [self.manifest, self.receipt, *self.libraries.values()]}
        result = self.plan()
        scratch = self.root / "scratch"
        projection.stage(self.prefix, scratch)
        row = result["manifests"][0]
        target = scratch / row["manifest"]
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o444)
        if os.name == "posix" and os.geteuid() != 0:
            # Actual predecessor failure: direct truncating write is denied.
            with self.assertRaises(PermissionError):
                target.write_bytes(b"must not modify")
        projection.apply(self.prefix, scratch, result)
        self.assertEqual(projection.digest(target), row["scratch_sha256"])
        self.assertTrue(target.stat().st_mode & stat.S_IWUSR)
        # Same-key failed runtime retries must also replace readonly copied binaries/receipts.
        projection.stage(self.prefix, scratch)
        projection.apply(self.prefix, scratch, result)
        self.assertEqual(before, {str(p): (p.read_bytes(), stat.S_IMODE(p.stat().st_mode))
                                  for p in [self.manifest, self.receipt, *self.libraries.values()]})
        self.assertEqual(list(scratch.rglob(".binding-*")), [])

    def test_atomic_manifest_replace_failure_preserves_predecessor(self):
        result = self.plan()
        scratch = self.root / "scratch"
        projection.stage(self.prefix, scratch)
        target = scratch / result["manifests"][0]["manifest"]
        target.chmod(0o444)
        before = target.read_bytes(), target.stat().st_mode
        with patch.object(projection.os, "replace", side_effect=OSError("controlled replacement failure")):
            with self.assertRaisesRegex(OSError, "controlled replacement"):
                projection.apply(self.prefix, scratch, result)
        self.assertEqual((target.read_bytes(), target.stat().st_mode), before)
        self.assertEqual(list(scratch.rglob(".binding-*")), [])

    def test_atomic_staging_failure_preserves_existing_file(self):
        scratch = self.root / "scratch"
        projection.stage(self.prefix, scratch)
        before = {p.relative_to(scratch).as_posix(): p.read_bytes()
                  for p in scratch.rglob("*") if p.is_file()}
        with patch.object(projection.os, "replace", side_effect=OSError("controlled staging failure")):
            with self.assertRaises(shutil.Error):
                projection.stage(self.prefix, scratch)
        self.assertEqual(before, {p.relative_to(scratch).as_posix(): p.read_bytes()
                                  for p in scratch.rglob("*") if p.is_file()})
        self.assertEqual(list(scratch.rglob(".binding-*")), [])

    def test_staging_carries_debug_pdb_and_drops_loader_copies(self):
        library = self.libraries["debug"]
        pdb = library.with_suffix(".pdb")
        pdb.write_bytes(b"pdb")
        (library.parent / ("~" + library.name)).write_bytes(b"loader copy")
        (library.parent / (library.stem + ".ilk")).write_bytes(b"ilk")
        scratch = self.root / ".egp-data/scratch/projection"
        scratch.mkdir(parents=True)
        projection.stage(self.prefix, scratch)
        copied = scratch / pdb.relative_to(self.prefix)
        self.assertEqual(copied.read_bytes(), b"pdb")
        names = {p.name for p in copied.parent.iterdir()}
        self.assertNotIn("~" + library.name, names)
        self.assertNotIn(library.stem + ".ilk", names)

    def test_staging_refuses_installed_prefix(self):
        before = self.manifest.read_bytes(), self.receipt.read_bytes()
        with self.assertRaisesRegex(ValueError, "disjoint"):
            projection.stage(self.prefix, self.prefix)
        self.assertEqual(before, (self.manifest.read_bytes(), self.receipt.read_bytes()))

    def test_windows_readonly_attribute_failure_restores_scratch_mode(self):
        result = self.plan()
        scratch = self.root / "scratch"
        projection.stage(self.prefix, scratch)
        target = scratch / result["manifests"][0]["manifest"]
        target.chmod(0o444)
        before = target.read_bytes(), stat.S_IMODE(target.stat().st_mode)
        with patch.object(projection, "_WINDOWS", True), patch.object(projection.os, "replace", side_effect=OSError("controlled Windows replacement failure")):
            with self.assertRaisesRegex(OSError, "controlled Windows"):
                projection.apply(self.prefix, scratch, result)
        self.assertEqual((target.read_bytes(), stat.S_IMODE(target.stat().st_mode)), before)
        self.assertEqual(list(scratch.rglob(".binding-*")), [])

    def test_windows_replacement_refuses_shared_inode(self):
        result = self.plan()
        scratch = self.root / "scratch"
        projection.stage(self.prefix, scratch)
        target = scratch / result["manifests"][0]["manifest"]
        target.unlink()
        os.link(self.manifest, target)
        before = self.manifest.read_bytes(), self.manifest.stat().st_mode
        with patch.object(projection, "_WINDOWS", True):
            with self.assertRaisesRegex(ValueError, "linked destination"):
                projection.apply(self.prefix, scratch, result)
        self.assertEqual((self.manifest.read_bytes(), self.manifest.stat().st_mode), before)

    def test_all_predecessors_checked_before_scratch_mutation(self):
        other = self.prefix / "addons/gde_other"
        shutil.copytree(self.addon, other)
        manifest = other / "bin/gde_glaze.gdextension"
        receipt = json.loads((other / "xmake-install-receipt.json").read_text())
        receipt["files"][manifest.relative_to(self.prefix).as_posix()] = projection.digest(manifest)
        (other / "xmake-install-receipt.json").write_text(json.dumps(receipt))
        result = projection.plan(self.prefix, [self.manifest, manifest], "release", "linux", "x86_64", "single")
        scratch = self.root / "scratch"
        shutil.copytree(self.prefix, scratch)
        first = scratch / result["manifests"][0]["manifest"]
        before = first.read_bytes()
        (scratch / result["manifests"][1]["manifest"]).write_text("changed")
        with self.assertRaisesRegex(ValueError, "Scratch descriptor differs"):
            projection.apply(self.prefix, scratch, result)
        self.assertEqual(first.read_bytes(), before)

    def test_windows_native_receipt_separators(self):
        self.platform = "windows"
        self.write_fixture()
        receipt = json.loads(self.receipt.read_text())
        receipt["files"] = {key.replace("/", "\\"): value for key, value in receipt["files"].items()}
        self.receipt.write_text(json.dumps(receipt))
        self.assertEqual(self.plan()["platform"], "windows")

    def test_public_callback_cache_modes_and_runtime_checks(self):
        editor, generator = self.root / "editor", self.root / "generator.dll"
        editor.write_bytes(b"immutable-editor")
        generator.write_bytes(b"immutable-generator")
        output = self.prefix / "addons/gde_shared/csharp/GdeGenerated.cs"
        output.parent.mkdir(parents=True)
        argv = ["bindings.py", "--root", str(self.root), "--prefix", str(self.prefix),
                "--editor", str(editor), "--generator", str(generator), "--output", str(output),
                "--platform", "linux", "--arch", "x86_64", "--precision", "single"]
        before = self.manifest.read_bytes(), self.receipt.read_bytes()
        def simulate(command, cwd, env, stdout, stderr):
            if command[0] == str(editor):
                (Path(cwd) / "extension_api.json").write_text(json.dumps({"classes": [{"name": "GlazeJSON", "api_type": "extension"}]}))
            else:
                Path(command[-1]).write_text("// generated bindings\n")
            return types.SimpleNamespace(returncode=0)
        with patch.object(bindings.subprocess, "run", side_effect=simulate) as run:
            for mode in ("release", "debug", "release"):
                with patch.object(sys, "argv", argv + ["--mode", mode]):
                    bindings.main()
            self.assertEqual(run.call_count, 4)  # Third invocation reuses only its own mode cache.
        receipts = list((self.root / ".egp-data/logs/xmake/bindings").rglob("receipt.json"))
        self.assertEqual(len(receipts), 2)
        self.assertEqual({json.loads(p.read_text())["projection"]["mode"] for p in receipts}, {"debug", "release"})
        self.assertEqual(before, (self.manifest.read_bytes(), self.receipt.read_bytes()))


if __name__ == "__main__":
    unittest.main()
