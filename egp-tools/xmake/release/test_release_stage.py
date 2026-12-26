"""Unit tests for the release staging stage and the symbol rule of its checks.

Run from this folder: python -B -m unittest test_release_stage -v
No build output is needed: release_stage.py runs against stub staging tools in a temporary folder, and
stage_assets.py / check_stage.py are fed a few made-up files.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest
import zipfile

HERE = Path(__file__).resolve().parent
ROOT, ENGINE, GDE = "1" * 40, "2" * 40, "3" * 40
PLATFORM_ASSETS = {
    "linux": ["EGP-0.1.0-editor-linux-x86_64.tar.xz", "EGP-0.1.0-sdk-nuget-linux-x86_64.zip",
              "EGP-0.1.0-addons-linux-x86_64.zip"],
    "windows": ["EGP-0.1.0-editor-windows-x86_64.zip", "EGP-0.1.0-sdk-nuget-windows-x86_64.zip",
                "EGP-0.1.0-addons-windows-x86_64.zip"],
}
STEPS = ["collect", "combine", "notices", "seal", "assets", "check-stage", "sha256sums", "provenance",
         "nupkg-linux", "nupkg-windows"]

# Each stub appends its name and argv to calls.jsonl beside it, then does the least its real tool does
# for the next step to have its input. A file named FAIL-<stub> beside the stubs makes that stub exit 3.
STUB = textwrap.dedent('''\
    import hashlib, json, sys
    from pathlib import Path
    here = Path(__file__).resolve().parent
    name = Path(__file__).stem
    argv = sys.argv[1:]
    with open(here / "calls.jsonl", "a", encoding="utf-8") as log:
        log.write(json.dumps([name] + argv) + "\\n")
    if (here / ("FAIL-" + name)).exists():
        print("stub failure in " + name)
        sys.exit(3)
    def value(flag):
        return Path(argv[argv.index(flag) + 1])
    if name == "stage_build" and argv[0] == "combine":
        value("--stage").joinpath("EGP-0.1.0-export-templates.tpz").write_bytes(b"templates")
        value("--out-meta").joinpath("provenance.json").write_text("{}")
    elif name == "stage_build" and argv[0] == "seal":
        value("--out-meta").joinpath("expected.json").write_text("{}")
    elif name == "build_notices":
        Path(argv[3]).write_text("notices")
    elif name == "stage_assets":
        stage = Path(argv[0])
        rows = [hashlib.sha256(p.read_bytes()).hexdigest() + "  " + p.name for p in sorted(stage.iterdir())]
        (stage / "SHA256SUMS").write_bytes(("\\n".join(rows) + "\\n").encode())
    print("stub ok")
''')


def load(name):
    spec = importlib.util.spec_from_file_location("release_" + name.replace("-", "_"), HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReleaseStageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="egp-release-stage-")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.tools = self.base / "tools"
        self.tools.mkdir()
        for stub in ("stage_build", "build_notices", "stage_assets", "check_stage", "check_provenance", "check_nupkg_payload"):
            (self.tools / (stub + ".py")).write_text(STUB, encoding="utf-8")
        for data in ("editor-tooling-licenses.json", "upstream-licenses.json"):
            (self.tools / data).write_text("{}")
        self.args = ["--tools", str(self.tools), "--src", str(self.base / "src"), "--templates-version", "4.9.dev.mono",
                     "--private-patterns", str(self.base / "private.txt")]
        (self.base / "private.txt").write_text("# none\n")
        for platform, assets in PLATFORM_ASSETS.items():
            stage, meta, feed = (self.base / platform / part for part in ("stage", "meta", "feed"))
            for folder in (stage, meta, feed):
                folder.mkdir(parents=True)
            for asset in assets:
                (stage / asset).write_bytes(f"{platform} {asset}".encode())
            for kind in ("cold", "templates"):
                (self.base / platform / f"{kind}.receipt.txt").write_text(
                    f"EGP receipt\nsource: root {ROOT} engine {ENGINE} gde {GDE}\nresult: OK\n")
            (self.base / platform / "bundle-receipt.json").write_text("{}")
            self.args += ["--platform-stage", f"{platform}={stage}", "--platform-meta", f"{platform}={meta}",
                          "--cold-receipt", f"{platform}={self.base / platform / 'cold.receipt.txt'}",
                          "--templates-receipt", f"{platform}={self.base / platform / 'templates.receipt.txt'}",
                          "--bundle-receipt", f"{platform}={self.base / platform / 'bundle-receipt.json'}",
                          "--cold-feed", f"{platform}={feed}"]
        self.out = self.base / "out"

    def run_stage(self, *extra):
        process = subprocess.run([sys.executable, "-B", str(HERE / "release_stage.py"), "--out", str(self.out), *self.args, *extra],
                                 capture_output=True, text=True, timeout=120)
        return process

    def calls(self):
        path = self.tools / "calls.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def receipt(self):
        return (self.out / "release-stage.receipt.txt").read_text(encoding="utf-8").splitlines()

    def test_all_steps_ok_writes_receipt_with_ten_hashes(self):
        process = self.run_stage()
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        lines = process.stdout.splitlines()
        self.assertEqual(lines[:10], [f"step {n} {name}: OK" for n, name in enumerate(STEPS, 1)])
        self.assertTrue(lines[-1].startswith("RELEASE STAGE: OK receipt "))
        receipt = self.receipt()
        self.assertIn(f"source: root {ROOT} engine {ENGINE} gde {GDE}", receipt)
        self.assertIn("result: OK", receipt)
        hashes = {}
        for line in receipt:
            digest, sep, path = line.partition("  ")
            if sep and len(digest) == 64:
                hashes[Path(path).name] = digest
        # Eight assets, SHA256SUMS and provenance.json, each with its real hash.
        self.assertEqual(len(hashes), 10, hashes)
        for name in ("SHA256SUMS", "EGP-0.1.0-export-templates.tpz", "EGP-0.1.0-THIRD-PARTY-NOTICES.txt", *sum(PLATFORM_ASSETS.values(), [])):
            self.assertEqual(hashes[name], hashlib.sha256((self.out / "stage" / name).read_bytes()).hexdigest(), name)
        self.assertEqual(hashes["provenance.json"], hashlib.sha256((self.out / "meta" / "provenance.json").read_bytes()).hexdigest())
        self.assertFalse((self.out / "release-stage.failed.txt").exists())
        called = [row[0] for row in self.calls()]
        self.assertEqual(called, ["stage_build", "build_notices", "stage_build", "stage_assets", "check_stage",
                                  "check_provenance", "check_nupkg_payload", "check_nupkg_payload"])
        provenance = next(row for row in self.calls() if row[0] == "check_provenance")
        for flag, value in (("--engine-root", ROOT), ("--engine", ENGINE), ("--addon-gde", GDE)):
            self.assertEqual(provenance[provenance.index(flag) + 1], value)
        assets = next(row for row in self.calls() if row[0] == "stage_assets")
        self.assertEqual(assets[assets.index("--extra-file") + 1], str(self.base / "private.txt"))

    def test_failing_step_stops_the_stage_and_writes_the_failure_file(self):
        (self.tools / "FAIL-check_stage").write_text("")
        process = self.run_stage()
        self.assertEqual(process.returncode, 1)
        lines = process.stdout.splitlines()
        self.assertEqual(lines[:5], [f"step {n} {name}: OK" for n, name in enumerate(STEPS[:5], 1)])
        self.assertTrue(lines[5].startswith("step 6 check-stage: FAILED (exit 3), see "), lines[5])
        self.assertTrue(lines[-1].startswith("RELEASE STAGE: FAILED receipt "))
        called = [row[0] for row in self.calls()]
        self.assertEqual(called[-1], "check_stage")
        self.assertNotIn("check_provenance", called)
        receipt = self.receipt()
        self.assertIn("result: FAILED", receipt)
        self.assertFalse([line for line in receipt if len(line.partition("  ")[0]) == 64])
        failed = (self.out / "release-stage.failed.txt").read_text(encoding="utf-8")
        self.assertIn("failed step: 6 check-stage", failed)
        self.assertIn("stub failure in check_stage", failed)

    def test_collect_refuses_a_missing_platform_asset(self):
        (self.base / "windows" / "stage" / "EGP-0.1.0-editor-windows-x86_64.zip").unlink()
        process = self.run_stage()
        self.assertEqual(process.returncode, 1)
        self.assertTrue(process.stdout.splitlines()[0].startswith("step 1 collect: FAILED"))
        self.assertEqual(self.calls(), [])
        self.assertIn("expected six platform assets, found 5", (self.out / "release-stage.failed.txt").read_text(encoding="utf-8"))

    def test_existing_out_folder_is_refused(self):
        self.out.mkdir()
        process = self.run_stage()
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("exists", process.stderr)
        self.assertEqual(self.calls(), [])

    def test_receipts_from_different_sources_are_refused(self):
        (self.base / "windows" / "cold.receipt.txt").write_text(f"source: root {'4' * 40} engine {ENGINE} gde {GDE}\n")
        process = self.run_stage()
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("different sources", process.stderr)
        self.assertFalse(self.out.exists())

    def test_private_patterns_are_required(self):
        at = self.args.index("--private-patterns")
        del self.args[at:at + 2]
        process = self.run_stage()
        self.assertEqual(process.returncode, 2)
        self.assertIn("--private-patterns", process.stderr)


class ShippedSymbolTests(unittest.TestCase):
    WINDOWS = "EGP-0.1.0-addons-windows-x86_64.zip"
    LINUX = "EGP-0.1.0-addons-linux-x86_64.zip"
    PDB = "addons/gde_fastnoise2/bin/windows/gde-fastnoise2.windows.template_debug.x86_64.pdb"
    RELEASE_PDB = "addons/gde_fastnoise2/bin/windows/gde-fastnoise2.windows.template_release.x86_64.pdb"

    def stage_assets(self, asset, members, private=None):
        temp = tempfile.TemporaryDirectory(prefix="egp-stage-assets-")
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        stage = base / "stage"
        stage.mkdir()
        with zipfile.ZipFile(stage / asset, "w") as archive:
            for name, data in members.items():
                archive.writestr(name, data)
        expected = base / "expected.json"
        expected.write_text(json.dumps({"assets": {asset: hashlib.sha256((stage / asset).read_bytes()).hexdigest()}}))
        argv = [sys.executable, "-B", str(HERE / "stage_assets.py"), str(stage), str(expected)]
        if private:
            (base / "private.txt").write_text(private)
            argv += ["--extra-file", str(base / "private.txt")]
        return subprocess.run(argv, capture_output=True, text=True, timeout=60), stage

    def test_debug_dll_pdb_ships_in_the_windows_zip(self):
        process, stage = self.stage_assets(self.WINDOWS, {self.PDB: b"made-up symbols"})
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertTrue((stage / "SHA256SUMS").exists())

    def test_other_pdbs_are_refused(self):
        for asset, member in ((self.WINDOWS, self.RELEASE_PDB), (self.LINUX, self.PDB),
                              (self.WINDOWS, "addons/gde_fastnoise2/csharp/FastNoise2.pdb")):
            process, _ = self.stage_assets(asset, {member: b"made-up symbols"})
            self.assertEqual(process.returncode, 1, member)
            self.assertIn("symbol file", process.stdout)

    def test_shipped_pdb_is_still_scanned_for_host_paths(self):
        process, _ = self.stage_assets(self.WINDOWS, {self.PDB: b"xx C:\\o\\ad\\gde\\fastnoise2.obj xx"})
        self.assertEqual(process.returncode, 1)
        self.assertIn("private host path", process.stdout)

    def test_private_pattern_file_is_applied(self):
        process, _ = self.stage_assets(self.LINUX, {"addons/a/readme.txt": b"made by someprivatename here"},
                                       private="# private names\nsomeprivatename\n")
        self.assertEqual(process.returncode, 1)
        self.assertIn("someprivatename", process.stdout)

    def test_check_stage_symbol_rule(self):
        module = load("check_stage")
        module.errors.clear()
        module.common(self.WINDOWS, [self.PDB])
        self.assertEqual(module.errors, [])
        module.common(self.LINUX, [self.PDB])
        module.common(self.WINDOWS, [self.RELEASE_PDB])
        module.common(self.WINDOWS, ["addons/gde_fastnoise2/csharp/FastNoise2.pdb"])
        self.assertEqual(len(module.errors), 3, module.errors)


class AddonZipLayoutTests(unittest.TestCase):
    """check_stage.py and stage_build.py on a made-up one-zip-per-platform layout."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="egp-addon-layout-")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.check = load("check_stage")
        self.build = load("stage_build")

    def members(self, platform="linux"):
        out = {"THIRD-PARTY-NOTICES.md": b"n", "LICENSES/LGPL-3.0.txt": b"l", "LICENSES/GPL-3.0.txt": b"g",
               "addons/gde_shared/csharp/GdeGenerated.cs": b"c", "addons/gde_joltln-compat/csharp/JoltLNSession.cs": b"c",
               "addons/limboai/icons/A.svg": b"s", "addons/gde_litenet/licenses/K4os.Compression.LZ4-LICENSE.txt": b"k",
               "addons/gde_litenet/managed/LiteNetLib.dll": b"same in both builds"}
        for directory in self.check.CPP_LICENSE_DIRS:
            out[f"addons/{directory}/licenses/godot-cpp-LICENSE.md"] = b"MIT"
        for addon in self.check.NATIVE_ADDONS:
            directory, lines = "gde_" + addon.replace("-", "_"), "[libraries]\n"
            for mode in ("debug", "release"):
                member = f"addons/{directory}/bin/{platform}/{self.check.NATIVE_NAME[platform].format(addon, mode)}"
                out[member] = f"{addon} {mode}".encode()
                lines += f'{platform}.{mode}.x86_64 = "res://{member}"\n'
            out[f"addons/{directory}/bin/{directory}.gdextension"] = lines.encode()
        for dll in self.check.PER_MODE_DLLS:
            out[f"addons/{dll}"] = f"{dll} release".encode()
            out["addons/" + dll.replace("/managed/", "/managed/debug/")] = f"{dll} debug".encode()
        return out

    def write(self, members):
        path = self.base / self.check.ADDONS["linux"]
        with zipfile.ZipFile(path, "w") as archive:
            for name, data in members.items():
                archive.writestr(name, data)
        return path

    def problems(self, members):
        self.write(members)
        self.check.errors.clear()
        self.check.check_addons(self.base, "linux", 6)
        return "\n".join(self.check.errors)

    def test_check_stage_takes_the_whole_layout_and_names_each_gap(self):
        good = self.members()
        self.assertEqual(self.problems(good), "")
        bridge = "addons/gde_joltln-compat/csharp/JoltLNSession.cs"
        without_bridge = dict(good)
        del without_bridge[bridge]
        self.assertIn(f"{bridge} is missing", self.problems(without_bridge))
        retired = "addons/gde_boxln-compat/csharp/BoxLNSession.cs"
        self.assertIn(f"removed addon content {retired}", self.problems({**good, retired: b"old"}))

        native = "addons/gde_fastnoise2/bin/linux/libgde-fastnoise2.linux.template_{}.x86_64.so"
        descriptor = "addons/gde_fastnoise2/bin/gde_fastnoise2.gdextension"
        without = dict(good)
        del without[native.format("release")]
        self.assertIn("no release native library for fastnoise2", self.problems(without))
        swapped = good[descriptor].decode().replace("template_release", "X").replace("template_debug", "template_release").replace("X", "template_debug")
        self.assertIn("gde_fastnoise2.gdextension linux.release.x86_64 names", self.problems({**good, descriptor: swapped.encode()}))
        one_line = good[descriptor].decode().rsplit("linux.release", 1)[0]
        self.assertIn("has 1 library lines, expected 2", self.problems({**good, descriptor: one_line.encode()}))
        missing = dict(good)
        del missing["addons/gde_litenet/managed/debug/GodotLiteNet.dll"]
        self.assertIn("managed/debug/GodotLiteNet.dll is missing", self.problems(missing))
        twin = {**good, "addons/gde_litenet/managed/debug/GodotLiteNet.dll": good["addons/gde_litenet/managed/GodotLiteNet.dll"]}
        self.assertIn("are the same file", self.problems(twin))

    def receipts(self, members):
        """Full-build receipts of both modes as stage_build reads them, matching `members`."""
        full = {}
        for mode in ("debug", "release"):
            hashes = {}
            for name, data in members.items():
                if not name.endswith((".dll", ".so")):
                    continue
                other = "release" if mode == "debug" else "debug"
                if f".template_{other}." in name or ("/managed/debug/" in name) == (mode == "release") and (
                        "/managed/debug/" in name or name[len("addons/"):] in self.check.PER_MODE_DLLS):
                    continue
                hashes[f"/o/{mode}/install/project/" + name.replace("/managed/debug/", "/managed/")] = hashlib.sha256(data).hexdigest()
            full[mode] = dict(path=mode + ".receipt.txt", hashes=hashes)
        return full

    def test_stage_build_binds_each_library_to_the_receipt_of_its_mode(self):
        good = self.members()
        full = self.receipts(good)
        found = self.build.check_addon_libraries(self.write(good), full, "linux", 6)
        self.assertEqual(found, dict(libraries_checked=12 + 8 + 1, natives={"debug": 6, "release": 6}))
        dll = "addons/gde_litenet/managed/GodotLiteNet.dll"
        debug_dll = dll.replace("/managed/", "/managed/debug/")
        missing = dict(good)
        del missing[debug_dll]
        native = "addons/gde_fastnoise2/bin/linux/libgde-fastnoise2.linux.template_release.x86_64.so"
        short = dict(good)
        del short[native]
        for message, members in (("no managed/debug/ copy", missing),
                                 ("is not what release.receipt.txt recorded", {**good, dll: good[debug_dll]}),
                                 ("is not what debug.receipt.txt recorded", {**good, debug_dll: good[dll]}),
                                 ("is not what release.receipt.txt recorded", {**good, native: b"other"}),
                                 ("5 release native addon libraries, expected 6", short)):
            with self.subTest(message), self.assertRaises(SystemExit) as refused:
                self.build.check_addon_libraries(self.write(members), full, "linux", 6)
            self.assertIn(message, str(refused.exception))


if __name__ == "__main__":
    unittest.main()
