"""Addon packager checks on a synthetic install prefix and feed; no compiler or runtime launches."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import package_addons
from package_addons import PackagingError, package

ROOT = Path(__file__).resolve().parents[3]
SCRATCH = ROOT / ".egp-data/tests/xmake-packaging"
NUSPEC = ('<?xml version="1.0" encoding="utf-8"?>\n<package xmlns="http://schemas.microsoft.com/packaging/2013/05/nuspec.xsd"><metadata>'
          '<id>{id}</id><version>{version}</version><license type="expression">{license}</license>'
          '<copyright>Copyright {id} authors</copyright><projectUrl>https://example.invalid/{id}</projectUrl></metadata></package>')
LIBRARY = '[configuration]\n\n[libraries]\nlinux.{mode}.x86_64 = "res://addons/gde_fastnoise2/bin/linux/libgde-fastnoise2.linux.template_{mode}.x86_64.so"\n'
GENERATED = '[typeof(FastNoise2Thing)] = "FastNoise2Thing",\n'
PROVENANCE = "gde_friflo_ecs/managed/friflo-provenance.json"


class PackageAddonsChecks(unittest.TestCase):
    def setUp(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=SCRATCH)
        self.root = Path(self.temp.name)
        self.prefix = self.root / "install/project"
        self.feed = self.root / "feed"
        self.feed.mkdir()
        license_hash = hashlib.sha256(b"LiteNetLib license text\n").hexdigest()
        license_pin = patch.object(package_addons, "LITENET_LICENSE_SHA", license_hash)
        license_pin.start()
        self.addCleanup(license_pin.stop)
        friflo = b"fixture:Friflo.Json.Burst.dll"
        files = {
            "gde_fastnoise2/bin/gde_fastnoise2.gdextension": LIBRARY.format(mode="release").encode(),
            "gde_shared/csharp/GdeGenerated.cs": GENERATED.encode(),
            "gde_friflo_ecs/managed/Friflo.Engine.ECS.dll": b"fixture:ecs-release",
            "gde_friflo_ecs/managed/Friflo.Engine.ECS.LICENSE.txt": b"MIT\n",
            "gde_fastnoise2/bin/linux/libgde-fastnoise2.linux.template_release.x86_64.so": b"fixture:native-fastnoise2",
            "gde_fastnoise2/bin/linux/libgde-fastnoise2.linux.template_release.x86_64.so.debug": b"fixture:symbols",
            "gde_fastnoise2/bin/linux/libgde-fastnoise2.linux.template_release.x86_64.dbg": b"fixture:symbols",
            "gde_fastnoise2/licenses/FastNoise2-LICENSE.txt": b"fastnoise2 license text\n",
            "gde_fastnoise2/xmake-install-receipt.json": b"{}",
            "gde_fastnoise2/fastnoise2-composed-profile.json": b"{}",
            "gde_shared/csharp/GdeObject.cs": b"// shared\n",
            "gde_shared/xmake-shared-receipt.json": b"{}",
            "gde_litenet/bin/linux/libgde-litenet.linux.template_release.x86_64.so": b"fixture:native-litenet",
            "gde_litenet/managed/GodotLiteNet.dll": b"fixture:GodotLiteNet.dll",
            "gde_litenet/managed/GodotLiteNet.pdb": b"fixture:symbols",
            "gde_litenet/managed/litenetlib-provenance.json": json.dumps({
                "revision": package_addons.LITENET_REV, "license_sha256": license_hash,
                "sha256": hashlib.sha256(b"fixture:LiteNetLib.dll").hexdigest()}).encode(),
            "gde_litenet/managed/LiteNetLib.dll": b"fixture:LiteNetLib.dll",
            "gde_litenet/managed/LiteNetLib.snupkg": b"fixture:symbols",
            "gde_litenet/licenses/LiteNetLib.txt": b"LiteNetLib license text\n",
            "gde_friflo_ecs/managed/Friflo.Json.Burst.dll": friflo,
            "gde_friflo_ecs/managed/NOTICE.txt": b"Friflo.Json notice\n",
            "gde_friflo_ecs/managed/friflo-provenance.json": json.dumps({
                "assemblies": [{"file": "Friflo.Json.Burst.dll", "sha256": hashlib.sha256(friflo).hexdigest()},
                               {"file": "Friflo.Engine.ECS.dll", "sha256": hashlib.sha256(b"fixture:ecs-release").hexdigest()}],
                "runtimePackages": [{"idAndVersion": "Friflo.Json.Burst/1.0.4", "nugetSha512": "sha512-fixture"}],
                "revision": "0123456789abcdef0123456789abcdef01234567", "upstream": "https://example.invalid/friflo.git",
                "sourceReceipt": str(self.root / "build/friflo-qualified-input.json")}).encode(),
        }
        for name, data in files.items():
            p = self.prefix / "addons" / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        with zipfile.ZipFile(self.feed / "litenetlib.2.0.1.nupkg", "w") as z:
            z.writestr("LiteNetLib.nuspec", NUSPEC.format(id="LiteNetLib", version="2.0.1", license="MIT"))
            z.writestr("lib/net8.0/LiteNetLib.dll", b"restore-only")
        self.count = 0

    def tearDown(self):
        self.temp.cleanup()

    def debug_prefix(self, platform="linux"):
        """The debug install prefix that matches the release one as it is now."""
        target = Path(tempfile.mkdtemp(dir=self.root)) / "project"
        shutil.copytree(self.prefix, target)
        addons = target / "addons"
        for p in sorted(addons.rglob("*.template_release.*")):
            p.rename(p.with_name(p.name.replace("template_release", "template_debug")))
        for name, data in (("gde_fastnoise2/bin/gde_fastnoise2.gdextension", LIBRARY.format(mode="debug").replace("linux", platform)),
                           ("gde_shared/csharp/GdeGenerated.cs", GENERATED + '[typeof(DebugView)] = "DebugView",\n'),
                           ("gde_litenet/managed/GodotLiteNet.dll", "fixture:GodotLiteNet.dll debug"),
                           ("gde_friflo_ecs/managed/Friflo.Engine.ECS.dll", "fixture:ecs-debug")):
            if (addons / name).is_file():
                (addons / name).write_bytes(data.encode())
        if (addons / PROVENANCE).is_file():
            provenance = json.loads((addons / PROVENANCE).read_text(encoding="utf-8"))
            provenance["assemblies"][1]["sha256"] = hashlib.sha256(b"fixture:ecs-debug").hexdigest()
            (addons / PROVENANCE).write_text(json.dumps(provenance), encoding="utf-8")
        return target

    def run_package(self, expect=2, mutate=None, **overrides):
        self.count += 1
        out = self.root / f"out-{self.count}.zip"
        platform = overrides.get("platform", "linux")
        debug = self.debug_prefix(platform)
        if mutate:
            mutate(debug / "addons")
        args = {"prefix_release": self.prefix, "prefix_debug": debug, "feed": self.feed, "platform": platform,
                "expect_natives": expect, "out": out}
        args.update(overrides)
        return package(**args), out

    def test_receipts_manifests_and_symbols_are_excluded(self):
        summary, out = self.run_package()
        with zipfile.ZipFile(out) as z:
            self.assertIsNone(z.testzip())
            names = z.namelist()
            content = {n: z.read(n) for n in names}
        self.assertEqual(names, sorted(names))
        self.assertEqual(set(names), {
            "LICENSES/GPL-3.0.txt", "LICENSES/LGPL-3.0.txt", "THIRD-PARTY-NOTICES.md",
            "addons/gde_fastnoise2/bin/gde_fastnoise2.gdextension", "addons/gde_fastnoise2/bin/linux/libgde-fastnoise2.linux.template_release.x86_64.so",
            "addons/gde_fastnoise2/bin/linux/libgde-fastnoise2.linux.template_debug.x86_64.so",
            "addons/gde_fastnoise2/licenses/FastNoise2-LICENSE.txt", "addons/gde_shared/csharp/GdeObject.cs", "addons/gde_shared/csharp/GdeGenerated.cs",
            "addons/gde_litenet/bin/linux/libgde-litenet.linux.template_release.x86_64.so",
            "addons/gde_litenet/bin/linux/libgde-litenet.linux.template_debug.x86_64.so",
            "addons/gde_litenet/managed/GodotLiteNet.dll", "addons/gde_litenet/managed/debug/GodotLiteNet.dll",
            "addons/gde_litenet/managed/LiteNetLib.dll", "addons/gde_litenet/licenses/LiteNetLib.txt",
            "addons/gde_friflo_ecs/managed/Friflo.Engine.ECS.dll", "addons/gde_friflo_ecs/managed/debug/Friflo.Engine.ECS.dll",
            "addons/gde_friflo_ecs/managed/Friflo.Engine.ECS.LICENSE.txt",
            "addons/gde_friflo_ecs/managed/Friflo.Json.Burst.dll", "addons/gde_friflo_ecs/managed/NOTICE.txt"})
        self.assertEqual(content["addons/gde_litenet/managed/GodotLiteNet.dll"], b"fixture:GodotLiteNet.dll")
        self.assertEqual(content["addons/gde_litenet/managed/debug/GodotLiteNet.dll"], b"fixture:GodotLiteNet.dll debug")
        self.assertEqual(content["addons/gde_friflo_ecs/managed/debug/Friflo.Engine.ECS.dll"], b"fixture:ecs-debug")
        self.assertIn(b"DebugView", content["addons/gde_shared/csharp/GdeGenerated.cs"])
        descriptor = content["addons/gde_fastnoise2/bin/gde_fastnoise2.gdextension"].decode()
        self.assertEqual(descriptor, "[configuration]\n\n[libraries]\n"
                         + LIBRARY.format(mode="debug").splitlines()[-1] + "\n" + LIBRARY.format(mode="release").splitlines()[-1] + "\n")
        self.assertEqual(summary["entries"], len(names))
        self.assertEqual(len(summary["dropped"]), 18)
        self.assertEqual(summary["sha256"], hashlib.sha256(out.read_bytes()).hexdigest())
        self.assertEqual(len(summary["natives"]), 4)
        for name, (_, digest) in package_addons.GNU.items():
            self.assertEqual(hashlib.sha256(content[name]).hexdigest(), digest)
        notices = content["THIRD-PARTY-NOTICES.md"].decode()
        self.assertIn("| LiteNetLib.dll | LiteNetLib | 2.1.6 | MIT | Copyright (c) 2025 Ruslan Pyrch | addons/gde_litenet/licenses/LiteNetLib.txt |", notices)
        self.assertIn("| Friflo.Json.Burst.dll | Friflo.Json.Burst | 1.0.4 | LGPL-3.0-only |", notices)
        self.assertIn(package_addons.LITENET_REV, notices)
        self.assertIn(package_addons.FRIFLO_APPROVAL, notices)
        self.assertIn("- addons/gde_fastnoise2/licenses/FastNoise2-LICENSE.txt", notices)
        self.assertIn("(EGP-0.1.0-addons-linux-x86_64)", notices)
        # The notices name the package by its release asset name, which says x86_64 on Windows too.
        self.assertEqual(package_addons.asset_name("0.1.0", "linux"), "EGP-0.1.0-addons-linux-x86_64.zip")
        self.assertEqual(package_addons.asset_name("0.1.0", "windows"), "EGP-0.1.0-addons-windows-x86_64.zip")
        # Neither the archive nor the summary may name the build location.
        self.assertNotIn(str(self.root).encode(), out.read_bytes() + b"".join(content.values()))
        self.assertNotIn(str(self.root), json.dumps(summary))

    def test_windows_keeps_the_pdb_beside_each_debug_dll_only(self):
        for name in ("gde_fastnoise2/bin/windows/gde-fastnoise2.windows.template_release.x86_64.dll",
                     "gde_fastnoise2/bin/windows/gde-fastnoise2.windows.template_release.x86_64.pdb",
                     "gde_litenet/bin/windows/gde-litenet.windows.template_release.x86_64.dll",
                     "gde_litenet/bin/windows/gde-litenet.windows.template_release.x86_64.pdb"):
            p = self.prefix / "addons" / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"fixture:" + name.encode())
        for p in list((self.prefix / "addons").rglob("*.so*")) + list((self.prefix / "addons").rglob("*.dbg")):
            p.unlink(missing_ok=True)
        (self.prefix / "addons/gde_fastnoise2/bin/gde_fastnoise2.gdextension").write_bytes(LIBRARY.format(mode="release").replace("linux", "windows").encode())
        summary, out = self.run_package(platform="windows")
        with zipfile.ZipFile(out) as z:
            names = set(z.namelist())
        self.assertEqual(summary["symbols"], ["gde-fastnoise2.windows.template_debug.x86_64.pdb", "gde-litenet.windows.template_debug.x86_64.pdb"])
        self.assertIn("addons/gde_fastnoise2/bin/windows/gde-fastnoise2.windows.template_debug.x86_64.pdb", names)
        self.assertNotIn("addons/gde_fastnoise2/bin/windows/gde-fastnoise2.windows.template_release.x86_64.pdb", names)
        self.assertNotIn("addons/gde_litenet/managed/GodotLiteNet.pdb", names)
        self.assertIn("release:addons/gde_litenet/managed/GodotLiteNet.pdb", summary["dropped"])

    def test_native_count_is_asserted_for_each_prefix(self):
        with self.assertRaisesRegex(PackagingError, "release native count 2 != expected 3"):
            self.run_package(expect=3)
        with self.assertRaisesRegex(PackagingError, "release native count 0 != expected 2"):
            self.run_package(platform="windows")
        with self.assertRaisesRegex(PackagingError, "debug native count 1 != expected 2"):
            self.run_package(mutate=lambda a: next(a.rglob("libgde-fastnoise2*.so")).unlink())
        with self.assertRaisesRegex(PackagingError, "natives of the debug prefix are not debug builds"):
            self.run_package(prefix_debug=self.prefix)
        self.assertEqual(list(self.root.glob("*.zip")), [])

    def test_prefixes_may_differ_only_where_the_modes_do(self):
        cases = [
            ("differs between the release and the debug prefix",
             lambda a: (a / "gde_shared/csharp/GdeObject.cs").write_bytes(b"// other\n")),
            ("is in the debug prefix only", lambda a: (a / "gde_shared/csharp/Extra.cs").write_bytes(b"x")),
            ("is the same in both prefixes",
             lambda a: (a / "gde_litenet/managed/GodotLiteNet.dll").write_bytes(b"fixture:GodotLiteNet.dll")),
            ("lacks wrappers of the release one",
             lambda a: (a / "gde_shared/csharp/GdeGenerated.cs").write_bytes(b'[typeof(Other)] = "Other",\n')),
            ("no wrapper entry found in the debug", lambda a: (a / "gde_shared/csharp/GdeGenerated.cs").write_bytes(b"// none\n")),
            ("needs exactly the line linux.debug.x86_64",
             lambda a: (a / "gde_fastnoise2/bin/gde_fastnoise2.gdextension").write_bytes(b"[configuration]\n\n[libraries]\n")),
            ("outside its \\[libraries\\] lines",
             lambda a: (a / "gde_fastnoise2/bin/gde_fastnoise2.gdextension").write_bytes(
                 LIBRARY.format(mode="debug").replace("[configuration]", "[configuration]\nreloadable = true").encode())),
            ("does not match the debug Friflo provenance",
             lambda a: (a / "gde_friflo_ecs/managed/Friflo.Engine.ECS.dll").write_bytes(b"replaced")),
        ]
        for message, mutate in cases:
            with self.subTest(message), self.assertRaisesRegex(PackagingError, message):
                self.run_package(mutate=mutate)
        self.assertEqual(list(self.root.glob("*.zip")), [])

    def test_missing_license_fails(self):
        (self.prefix / "addons/gde_litenet/licenses/LiteNetLib.txt").unlink()
        with self.assertRaisesRegex(PackagingError, "no license file in the prefix for LiteNetLib.dll"):
            self.run_package()
        self.assertEqual(list(self.root.glob("*.zip")), [])

    def test_missing_lgpl_notice_or_feed_package_fails(self):
        (self.prefix / "addons/gde_friflo_ecs/managed/NOTICE.txt").unlink()
        with self.assertRaisesRegex(PackagingError, "no license file in the prefix for Friflo.Json.Burst.dll"):
            self.run_package()
        (self.prefix / "addons/gde_friflo_ecs/managed/NOTICE.txt").write_bytes(b"Friflo.Json notice\n")
        (self.prefix / "addons/gde_litenet/managed/Other.dll").write_bytes(b"unaccounted")
        with self.assertRaisesRegex(PackagingError, "no package in the managed feed contains Other.dll"):
            self.run_package()

    def test_transport_requires_both_source_receipts_and_matching_bytes(self):
        with self.assertRaisesRegex(PackagingError, "LiteNetLib source provenance"):
            self.run_package(mutate=lambda addons: (addons / "gde_litenet/managed/litenetlib-provenance.json").unlink())
        (self.prefix / "addons/gde_litenet/managed/LiteNetLib.dll").write_bytes(b"restore-only")
        with self.assertRaisesRegex(PackagingError, "LiteNetLib source provenance"):
            self.run_package()

    def test_license_check_requires_gnu_texts_and_notices(self):
        members = {"addons/gde_friflo_ecs/managed/Friflo.Json.Burst.dll": b"x", "addons/gde_friflo_ecs/managed/NOTICE.txt": b"friflo.json"}
        self.assertEqual(package_addons.license_check(members)["missing"],
                         ["LGPL-requirements:Friflo.Json.Burst.dll", "THIRD-PARTY-NOTICES.md"])
        members = {"addons/gde_x/managed/Orphan.dll": b"x", "THIRD-PARTY-NOTICES.md": b"# nothing relevant\n"}
        self.assertEqual(package_addons.license_check(members)["missing"], ["Orphan.dll"])

    def test_friflo_assembly_must_match_provenance(self):
        (self.prefix / "addons/gde_friflo_ecs/managed/Friflo.Json.Burst.dll").write_bytes(b"replaced")
        with self.assertRaisesRegex(PackagingError, "does not match the Friflo provenance"):
            self.run_package()

    def test_output_is_deterministic_and_never_overwritten(self):
        first, a = self.run_package()
        second, b = self.run_package()
        self.assertEqual(a.read_bytes(), b.read_bytes())
        self.assertEqual(first["sha256"], second["sha256"])
        with self.assertRaisesRegex(PackagingError, "refusing to overwrite"):
            package(self.prefix, self.debug_prefix(), self.feed, "linux", 2, a)

    def test_manifest_beside_the_zip_lists_every_file(self):
        summary, out = self.run_package()
        listing = out.with_name(out.name + ".manifest.json")
        self.assertEqual(summary["manifest"], listing.name)
        raw = listing.read_bytes()
        self.assertNotIn(b"\r", raw)
        data = json.loads(raw)
        self.assertEqual((data["schema"], data["zip"], data["platform"]), (2, out.name, "linux"))
        with zipfile.ZipFile(out) as z:
            want = [{"path": n, "size": len(z.read(n)), "sha256": hashlib.sha256(z.read(n)).hexdigest()} for n in z.namelist()]
        self.assertEqual(data["files"], want)
        self.assertNotIn(listing.name, [f["path"] for f in data["files"]])
        out.unlink()
        with self.assertRaisesRegex(PackagingError, "refusing to overwrite"):
            package(self.prefix, self.debug_prefix(), self.feed, "linux", 2, out)
        self.assertFalse(out.exists())

    def test_command_line(self):
        out = self.root / "cli.zip"
        argv = ["--prefix-release", str(self.prefix), "--prefix-debug", str(self.debug_prefix()), "--feed", str(self.feed),
                "--platform", "linux", "--out", str(out)]
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            self.assertEqual(package_addons.main(argv + ["--expect-natives", "2"]), 0)
            self.assertEqual(package_addons.main(argv + ["--expect-natives", "2"]), 1)
        self.assertEqual(json.loads(stdout.getvalue())["sha256"], hashlib.sha256(out.read_bytes()).hexdigest())
        self.assertIn("refusing to overwrite cli.zip", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
