"""Artifact identity/containment regression checks; no compiler/runtime launches."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from bundle import sha, stage, sdk_inputs

ROOT = Path(__file__).resolve().parents[3]
SCRATCH = ROOT / ".egp-data/tests/xmake-packaging"

class BundleChecks(unittest.TestCase):
    def setUp(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=SCRATCH)
        self.root = Path(self.temp.name)
        self.editor = self.root / "native/godot"
        self.editor.parent.mkdir()
        self.editor.write_bytes(b"unit-fixture-editor")
        self.editor.chmod(0o755)
        self.managed = self.root / "managed"
        self.managed.mkdir()
        names = [f"sdk/GodotSharp/Api/{mode}/{name}.dll"
                 for mode in ("Debug", "Release") for name in ("GodotSharp", "GodotSharpEditor", "GodotPlugins")]
        names += [f"sdk/GodotSharp/Tools/nupkgs/{name}.4.9.0-dev.nupkg"
                  for name in ("GodotSharp", "GodotSharpEditor", "Godot.NET.Sdk", "Godot.SourceGenerators")]
        names += [f"sdk/GodotSharp/Api/{mode}/GodotPlugins.runtimeconfig.json" for mode in ("Debug", "Release")]
        self.rows = []
        for name in names:
            p = self.managed / name
            p.parent.mkdir(parents=True, exist_ok=True)
            if name.endswith(".runtimeconfig.json"):
                p.write_text(json.dumps({"runtimeOptions": {"tfm": "net11.0", "framework": {"name": "Microsoft.NETCore.App", "version": "11.0.1"}, "rollForward": "LatestPatch"}}))
            else:
                p.write_bytes(("unit-fixture:" + name).encode())
            self.rows.append({"path": name, "sha256": sha(p)})
        self.receipt = {"dotnet_contract": {"framework": "net11.0", "sdk_baseline": "11.0.101", "runtime_baseline": "11.0.1"}, "version": "4.9.0-dev", "editor_sha256": sha(self.editor),
                        "native_xmake_provenance": True, "artifacts": self.rows}
        self.write_receipt()
    def tearDown(self):
        self.temp.cleanup()
    def write_receipt(self):
        (self.managed / "sdk-receipt.json").write_text(json.dumps(self.receipt))
    def bundle(self, allow=False):
        with contextlib.redirect_stdout(io.StringIO()):
            return stage(self.root, self.editor, self.managed, "linux", "x86_64", "debug", allow)
    def test_old_runtime_receipt_rejected_without_staging(self):
        self.receipt["dotnet_contract"]["framework"] = "net10.0"
        self.write_receipt()
        with self.assertRaisesRegex(ValueError, "NET 11"):
            self.bundle()
        self.assertFalse((self.root / ".egp-data/build").exists())

    def console(self, content=b"unit-fixture-console"):
        console = self.root / "native/godot.console.exe"
        console.write_bytes(content)
        return console

    def test_windows_bundle_executable(self):
        console = self.console()
        with contextlib.redirect_stdout(io.StringIO()):
            result = stage(self.root, self.editor, self.managed, "windows", "x86_64", "debug", console=console)
        self.assertEqual(Path(result["editor"]).name, "godot.exe")
        self.assertEqual(sha(result["editor"]), sha(self.editor))
        staged = Path(result["bundle"]) / "bin/godot.console.exe"
        self.assertEqual(sha(staged), sha(console))
        receipt = json.loads(Path(result["receipt"]).read_text())
        self.assertEqual(receipt["console"], "bin/godot.console.exe")
        self.assertEqual(receipt["console_sha256"], sha(console))
        self.assertIn({"path": "bin/godot.console.exe", "sha256": sha(console)}, receipt["artifacts"])
        # A different launcher is a different bundle; the first one is not rewritten.
        with contextlib.redirect_stdout(io.StringIO()):
            other = stage(self.root, self.editor, self.managed, "windows", "x86_64", "debug", console=self.console(b"other-console"))
        self.assertNotEqual(other["bundle"], result["bundle"])
        self.assertEqual(staged.read_bytes(), b"unit-fixture-console")

    def test_windows_bundle_requires_separate_console_launcher(self):
        with self.assertRaisesRegex(ValueError, "requires the console launcher"):
            stage(self.root, self.editor, self.managed, "windows", "x86_64", "debug")
        with self.assertRaisesRegex(ValueError, "Console launcher is missing"):
            stage(self.root, self.editor, self.managed, "windows", "x86_64", "debug", console=self.root / "native/absent.exe")
        with self.assertRaisesRegex(ValueError, "not a copy of the editor"):
            stage(self.root, self.editor, self.managed, "windows", "x86_64", "debug", console=self.console(self.editor.read_bytes()))
        self.assertFalse((self.root / ".egp-data/build").exists())

    def test_linux_bundle_has_no_console_launcher(self):
        with self.assertRaisesRegex(ValueError, "Only the Windows editor bundle"):
            stage(self.root, self.editor, self.managed, "linux", "x86_64", "debug", console=self.console())
        first = self.bundle()
        receipt = json.loads(Path(first["receipt"]).read_text())
        self.assertIsNone(receipt["console"])
        self.assertEqual([row["path"] for row in receipt["artifacts"]][0], "bin/godot")
        self.assertFalse((Path(first["bundle"]) / "bin/godot.console.exe").exists())

    def test_removed_platform_rejected_before_inputs_or_output(self):
        for platform in ("macosx", "darwin", "osx"):
            with self.assertRaisesRegex(ValueError, "Linux and Windows"):
                stage(self.root, self.root / "absent-editor", self.root / "absent-sdk", platform, "arm64", "debug")
        self.assertFalse((self.root / ".egp-data").exists())

    def test_separate_generated_root(self):
        data = self.root / "isolated-output/.egp-data"
        with contextlib.redirect_stdout(io.StringIO()):
            result = stage(self.root, self.editor, self.managed, "linux", "x86_64", "debug", data_root=data)
        self.assertTrue(Path(result["bundle"]).is_relative_to(data))
        self.assertFalse((self.root / ".egp-data/build").exists())
        from bundle import generated_root
        for invalid in ("relative/.egp-data", str(self.root / "arbitrary"), "/.egp-data"):
            with self.assertRaises(ValueError):
                generated_root(self.root, invalid)

    def test_matching_bundle_and_noop_preserve_executable(self):
        first = self.bundle()
        executable = Path(first["editor"])
        self.assertEqual(sha(executable), sha(self.editor))
        if os.name != "nt":  # Windows file modes have no execute bit, so chmod above cannot set one
            self.assertTrue(executable.stat().st_mode & 0o111)
        timestamp = executable.stat().st_mtime_ns
        self.assertEqual(self.bundle(), first)
        self.assertEqual(executable.stat().st_mtime_ns, timestamp)
    def test_editor_sdk_mismatch_rejected(self):
        self.editor.write_bytes(b"different-editor")
        with self.assertRaisesRegex(ValueError, "Editor hash"):
            self.bundle()
        self.assertFalse((self.root / ".egp-data/build").exists())
    def test_corrupted_sdk_rejected(self):
        (self.managed / self.rows[0]["path"]).write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError, "corrupted SDK"):
            self.bundle()
    def test_artifact_traversal_rejected(self):
        self.receipt["artifacts"].append({"path": "../outside", "sha256": "0" * 64})
        self.write_receipt()
        with self.assertRaisesRegex(ValueError, "Invalid SDK artifact"):
            self.bundle()
    def test_baseline_requires_explicit_engineering_override(self):
        self.receipt["native_xmake_provenance"] = False
        self.write_receipt()
        with self.assertRaisesRegex(ValueError, "baseline editor"):
            self.bundle()
        result = self.bundle(True)
        self.assertFalse(result["native_xmake_provenance"])
        pointer_dir = Path(result["bundle"]).parent
        self.assertTrue((pointer_dir / "engineering.json").is_file())
        self.assertFalse((pointer_dir / "current.json").exists())
    def test_corrupted_existing_bundle_not_overwritten(self):
        first = self.bundle()
        p = Path(first["editor"])
        p.write_bytes(b"preserve-for-investigation")
        with self.assertRaisesRegex(ValueError, "Bundle verification failed"):
            self.bundle()
        self.assertEqual(p.read_bytes(), b"preserve-for-investigation")

if __name__ == "__main__":
    unittest.main()
