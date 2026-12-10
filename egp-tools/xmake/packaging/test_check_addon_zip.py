#!/usr/bin/env python3
import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
import check_addon_zip

EXPECTED = {
    "schema": 1, "files_per_zip": 4, "natives_per_zip": 1,
    "native_name": {"linux": "libgde-<mod>.linux.template_<mode>.x86_64.so", "windows": "gde-<mod>.windows.template_<mode>.x86_64.dll"},
    "differs_by_mode": ["addons/gde_*/bin/<plat>/<native:*>", "addons/gde_shared/csharp/GdeGenerated.cs"],
    "differs_by_platform": ["addons/gde_*/bin/<plat>/<native:*>"],
    "files": ["LICENSES/GPL-3.0.txt", "addons/gde_box2d/bin/<plat>/<native:box2d>",
              "addons/gde_shared/csharp/GdeGenerated.cs", "addons/gde_shared/csharp/GdeObject.cs"],
}


class CheckAddonZip(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.expected = self.root / "expected.json"
        self.expected.write_text(json.dumps(EXPECTED), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def make(self, platform, mode, changed=None, manifest_changed=None):
        """Write one zip and its manifest; `changed` replaces file contents, `manifest_changed` only the manifest's."""
        native = EXPECTED["native_name"][platform].replace("<mod>", "box2d").replace("<mode>", mode)
        members = {"LICENSES/GPL-3.0.txt": b"license\n", f"addons/gde_box2d/bin/{platform}/{native}": (platform + mode).encode(),
                   "addons/gde_shared/csharp/GdeGenerated.cs": mode.encode(), "addons/gde_shared/csharp/GdeObject.cs": b"class GdeObject {}\n"}
        members.update(changed or {})
        out = self.root / f"addons-{platform}-{mode}.zip"
        with zipfile.ZipFile(out, "w") as z:
            for name in sorted(members):
                z.writestr(name, members[name])
        listed = dict(members, **(manifest_changed or {}))
        files = [{"path": n, "size": len(listed[n]), "sha256": hashlib.sha256(listed[n]).hexdigest()} for n in sorted(listed)]
        listing = {"schema": 1, "zip": out.name, "platform": platform, "mode": mode, "files": files}
        out.with_name(out.name + ".manifest.json").write_text(json.dumps(listing), encoding="utf-8")
        return out

    def run_check(self, zips):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = check_addon_zip.main(["--expected", str(self.expected)] + [str(z) for z in zips])
        return code, output.getvalue().splitlines()

    def test_four_equal_zips_pass_twelve_results(self):
        code, lines = self.run_check([self.make(p, m) for p in ("linux", "windows") for m in ("debug", "release")])
        self.assertEqual((code, lines[-1]), (0, "ADDON ZIP CHECK: 12 of 12"))

    def test_a_missing_pair_is_not_a_pass(self):
        code, lines = self.run_check([self.make("linux", "debug"), self.make("linux", "release")])
        self.assertEqual((code, lines[-1]), (1, "ADDON ZIP CHECK: 5 of 8"))
        self.assertEqual(sum("NOT RUN" in line for line in lines), 3)

    def test_differences_are_named_with_both_hashes(self):
        crlf = {"addons/gde_shared/csharp/GdeObject.cs": b"class GdeObject {}\r\n"}
        zips = [self.make("linux", "debug"), self.make("linux", "release"), self.make("windows", "debug", changed=crlf),
                self.make("windows", "release", manifest_changed={"LICENSES/GPL-3.0.txt": b"other\n"})]
        code, lines = self.run_check(zips)
        self.assertEqual((code, lines[-1]), (1, "ADDON ZIP CHECK: 8 of 12"))
        text = "\n".join(lines)
        for digest in (hashlib.sha256(b"class GdeObject {}\n").hexdigest(), hashlib.sha256(crlf["addons/gde_shared/csharp/GdeObject.cs"]).hexdigest()):
            self.assertIn(digest, text)
        self.assertIn("FAIL a addons-windows-release.zip", text)
        self.assertNotIn("GdeGenerated.cs", text)

    def test_missing_and_extra_paths_fail_b(self):
        code, lines = self.run_check([self.make("linux", "debug", changed={"addons/extra.txt": b"x"})])
        self.assertEqual(code, 1)
        self.assertTrue(any(line.strip() == "extra: addons/extra.txt" for line in lines))


if __name__ == "__main__":
    unittest.main()
