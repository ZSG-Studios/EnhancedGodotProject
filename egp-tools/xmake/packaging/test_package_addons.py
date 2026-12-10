"""Addon packager checks on a synthetic install prefix and feed; no compiler or runtime launches."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
import package_addons
from package_addons import PackagingError, package

ROOT = Path(__file__).resolve().parents[3]
SCRATCH = ROOT / ".egp-data/tests/xmake-packaging"
NUSPEC = ('<?xml version="1.0" encoding="utf-8"?>\n<package xmlns="http://schemas.microsoft.com/packaging/2013/05/nuspec.xsd"><metadata>'
          '<id>{id}</id><version>{version}</version><license type="expression">{license}</license>'
          '<copyright>Copyright {id} authors</copyright><projectUrl>https://example.invalid/{id}</projectUrl></metadata></package>')


class PackageAddonsChecks(unittest.TestCase):
    def setUp(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=SCRATCH)
        self.root = Path(self.temp.name)
        self.prefix = self.root / "install/project"
        self.feed = self.root / "feed"
        self.feed.mkdir()
        friflo = b"fixture:Friflo.Json.Burst.dll"
        files = {
            "gde_box2d/bin/gde_box2d.gdextension": b"[configuration]\n",
            "gde_box2d/bin/linux/libgde-box2d.linux.template_release.x86_64.so": b"fixture:native-box2d",
            "gde_box2d/bin/linux/libgde-box2d.linux.template_release.x86_64.so.debug": b"fixture:symbols",
            "gde_box2d/bin/linux/libgde-box2d.linux.template_release.x86_64.dbg": b"fixture:symbols",
            "gde_box2d/licenses/box2d-LICENSE": b"box2d license text\n",
            "gde_box2d/xmake-install-receipt.json": b"{}",
            "gde_box2d/box2d-composed-profile.json": b"{}",
            "gde_shared/csharp/GdeObject.cs": b"// shared\n",
            "gde_shared/xmake-shared-receipt.json": b"{}",
            "gde_litenet/bin/linux/libgde-litenet.linux.template_release.x86_64.so": b"fixture:native-litenet",
            "gde_litenet/managed/GodotLiteNet.dll": b"fixture:GodotLiteNet.dll",
            "gde_litenet/managed/GodotLiteNet.pdb": b"fixture:symbols",
            "gde_litenet/managed/LiteNetLib.dll": b"fixture:LiteNetLib.dll",
            "gde_litenet/managed/LiteNetLib.snupkg": b"fixture:symbols",
            "gde_litenet/licenses/LiteNetLib.txt": b"LiteNetLib license text\n",
            "gde_friflo_ecs/managed/Friflo.Json.Burst.dll": friflo,
            "gde_friflo_ecs/managed/NOTICE.txt": b"Friflo.Json notice\n",
            "gde_friflo_ecs/managed/friflo-provenance.json": json.dumps({
                "assemblies": [{"file": "Friflo.Json.Burst.dll", "sha256": hashlib.sha256(friflo).hexdigest()}],
                "runtimePackages": [{"idAndVersion": "Friflo.Json.Burst/1.0.4", "nugetSha512": "sha512-fixture"}],
                "revision": "0123456789abcdef0123456789abcdef01234567", "upstream": "https://example.invalid/friflo.git",
                "sourceReceipt": str(self.root / "build/friflo-qualified-input.json")}).encode(),
        }
        for name, data in files.items():
            p = self.prefix / "addons" / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        with zipfile.ZipFile(self.feed / "litenetlib.2.1.5.nupkg", "w") as z:
            z.writestr("LiteNetLib.nuspec", NUSPEC.format(id="LiteNetLib", version="2.1.5", license="MIT"))
            z.writestr("lib/net8.0/LiteNetLib.dll", b"fixture:LiteNetLib.dll")
        self.count = 0

    def tearDown(self):
        self.temp.cleanup()

    def run_package(self, expect=2, **overrides):
        self.count += 1
        out = self.root / f"out-{self.count}.zip"
        args = {"prefix": self.prefix, "feed": self.feed, "platform": "linux", "mode": "release", "expect_natives": expect, "out": out}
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
            "addons/gde_box2d/bin/gde_box2d.gdextension", "addons/gde_box2d/bin/linux/libgde-box2d.linux.template_release.x86_64.so",
            "addons/gde_box2d/licenses/box2d-LICENSE", "addons/gde_shared/csharp/GdeObject.cs",
            "addons/gde_litenet/bin/linux/libgde-litenet.linux.template_release.x86_64.so",
            "addons/gde_litenet/managed/GodotLiteNet.dll", "addons/gde_litenet/managed/LiteNetLib.dll",
            "addons/gde_litenet/licenses/LiteNetLib.txt",
            "addons/gde_friflo_ecs/managed/Friflo.Json.Burst.dll", "addons/gde_friflo_ecs/managed/NOTICE.txt"})
        self.assertEqual(summary["entries"], len(names))
        self.assertEqual(len(summary["dropped"]), 8)
        self.assertEqual(summary["sha256"], hashlib.sha256(out.read_bytes()).hexdigest())
        self.assertEqual(len(summary["natives"]), 2)
        for name, (_, digest) in package_addons.GNU.items():
            self.assertEqual(hashlib.sha256(content[name]).hexdigest(), digest)
        notices = content["THIRD-PARTY-NOTICES.md"].decode()
        self.assertIn("| LiteNetLib.dll | LiteNetLib | 2.1.5 | MIT | Copyright LiteNetLib authors | addons/gde_litenet/licenses/LiteNetLib.txt |", notices)
        self.assertIn("| Friflo.Json.Burst.dll | Friflo.Json.Burst | 1.0.4 | LGPL-3.0-only |", notices)
        self.assertIn(package_addons.FRIFLO_APPROVAL, notices)
        self.assertIn("- addons/gde_box2d/licenses/box2d-LICENSE", notices)
        self.assertIn("(EGP-0.1.0-addons-linux-x86_64-release)", notices)
        # The notices name the package by its release asset name, which says x86_64 on Windows too.
        self.assertEqual(package_addons.asset_name("0.1.0", "linux", "release"), "EGP-0.1.0-addons-linux-x86_64-release.zip")
        self.assertEqual(package_addons.asset_name("0.1.0", "windows", "debug"), "EGP-0.1.0-addons-windows-x86_64-debug.zip")
        # Neither the archive nor the summary may name the build location.
        self.assertNotIn(str(self.root).encode(), out.read_bytes() + b"".join(content.values()))
        self.assertNotIn(str(self.root), json.dumps(summary))

    def test_windows_debug_keeps_the_pdb_beside_each_native_dll_only(self):
        for name in ("gde_box2d/bin/windows/gde-box2d.windows.template_debug.x86_64.dll", "gde_box2d/bin/windows/gde-box2d.windows.template_debug.x86_64.pdb",
                     "gde_litenet/bin/windows/gde-litenet.windows.template_debug.x86_64.dll", "gde_litenet/bin/windows/gde-litenet.windows.template_debug.x86_64.pdb"):
            p = self.prefix / "addons" / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"fixture:" + name.encode())
        summary, out = self.run_package(platform="windows", mode="debug")
        with zipfile.ZipFile(out) as z:
            names = set(z.namelist())
        self.assertEqual(summary["symbols"], ["gde-box2d.windows.template_debug.x86_64.pdb", "gde-litenet.windows.template_debug.x86_64.pdb"])
        self.assertIn("addons/gde_box2d/bin/windows/gde-box2d.windows.template_debug.x86_64.pdb", names)
        self.assertNotIn("addons/gde_litenet/managed/GodotLiteNet.pdb", names)
        self.assertIn("addons/gde_litenet/managed/GodotLiteNet.pdb", summary["dropped"])
        for name in ("gde_box2d/bin/windows/gde-box2d.windows.template_debug.x86_64.dll", "gde_litenet/bin/windows/gde-litenet.windows.template_debug.x86_64.dll"):
            (self.prefix / "addons" / name).rename(self.prefix / "addons" / name.replace("debug", "release"))
        summary, out = self.run_package(platform="windows", mode="release")
        self.assertEqual(summary["symbols"], [])
        self.assertIn("addons/gde_box2d/bin/windows/gde-box2d.windows.template_debug.x86_64.pdb", summary["dropped"])

    def test_native_count_is_asserted(self):
        with self.assertRaisesRegex(PackagingError, "native count 2 != expected 3"):
            self.run_package(expect=3)
        with self.assertRaisesRegex(PackagingError, "native count 0 != expected 2"):
            self.run_package(platform="windows")
        with self.assertRaisesRegex(PackagingError, "not debug builds"):
            self.run_package(mode="debug")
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
        (self.feed / "litenetlib.2.1.5.nupkg").unlink()
        with self.assertRaisesRegex(PackagingError, "no package in the managed feed contains LiteNetLib.dll"):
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
            package(self.prefix, self.feed, "linux", "release", 2, a)

    def test_manifest_beside_the_zip_lists_every_file(self):
        summary, out = self.run_package()
        listing = out.with_name(out.name + ".manifest.json")
        self.assertEqual(summary["manifest"], listing.name)
        raw = listing.read_bytes()
        self.assertNotIn(b"\r", raw)
        data = json.loads(raw)
        self.assertEqual((data["schema"], data["zip"], data["platform"], data["mode"]), (1, out.name, "linux", "release"))
        with zipfile.ZipFile(out) as z:
            want = [{"path": n, "size": len(z.read(n)), "sha256": hashlib.sha256(z.read(n)).hexdigest()} for n in z.namelist()]
        self.assertEqual(data["files"], want)
        self.assertNotIn(listing.name, [f["path"] for f in data["files"]])
        out.unlink()
        with self.assertRaisesRegex(PackagingError, "refusing to overwrite"):
            package(self.prefix, self.feed, "linux", "release", 2, out)
        self.assertFalse(out.exists())

    def test_command_line(self):
        out = self.root / "cli.zip"
        argv = ["--prefix", str(self.prefix), "--feed", str(self.feed), "--platform", "linux", "--mode", "release", "--out", str(out)]
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            self.assertEqual(package_addons.main(argv + ["--expect-natives", "2"]), 0)
            self.assertEqual(package_addons.main(argv + ["--expect-natives", "2"]), 1)
        self.assertEqual(json.loads(stdout.getvalue())["sha256"], hashlib.sha256(out.read_bytes()).hexdigest())
        self.assertIn("refusing to overwrite cli.zip", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
