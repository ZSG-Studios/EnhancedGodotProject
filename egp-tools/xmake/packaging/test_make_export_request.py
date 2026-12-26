#!/usr/bin/env python3
import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import make_export_request

SOURCE = "source: root " + "a" * 40 + " engine " + "b" * 40 + " gde " + "c" * 40 + "\n"


class MakeExportRequest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.files = {}
        for name, data in {"bin/godot": b"editor", "tpl/linux_debug.x86_64": b"tdebug", "tpl/linux_release.x86_64": b"trelease",
                           "addons/gde_fastnoise2/bin/linux/libgde-fastnoise2.so": b"native", "addons/gde_fastnoise2/plugin.cfg": b"cfg",
                           "feed/GodotSharp.4.9.0-dev.nupkg": b"nupkg", "packs/runtime.nupkg": b"pack",
                           "project/project.godot": b"[application]\n", "sdk/dotnet": b"dotnet"}.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            self.files[name] = path

    def tearDown(self):
        self.temp.cleanup()

    def receipt(self, name, bound, source=SOURCE, result="OK"):
        lines = ["EGP full build receipt\n", source, f"result: {result}\n"]
        lines += [f"{hashlib.sha256(self.files[n].read_bytes()).hexdigest()}  /work/out/x/{n}\n" for n in bound]
        path = self.root / name
        path.write_text("".join(lines), encoding="utf-8")
        return path

    def run_main(self, argv):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = make_export_request.main(argv)
        return code, output.getvalue().splitlines()

    def write_args(self, receipts, out="request.json"):
        args = ["write"] + [a for r in receipts for a in ("--receipt", str(r))]
        args += ["--platform", "linux", "--mode", "release", "--editor", str(self.files["bin/godot"]),
                 "--template-debug", str(self.files["tpl/linux_debug.x86_64"]), "--template-release", str(self.files["tpl/linux_release.x86_64"]),
                 "--addons", str(self.root / "addons"), "--feed", str(self.root / "feed"), "--runtime-packs", str(self.root / "packs"),
                 "--project", str(self.root / "project"), "--dotnet", str(self.files["sdk/dotnet"]), "--out", str(self.root / out)]
        return args

    def test_bound_inputs_write_a_request_that_checks_ok(self):
        everything = ["bin/godot", "tpl/linux_debug.x86_64", "tpl/linux_release.x86_64",
                      "addons/gde_fastnoise2/bin/linux/libgde-fastnoise2.so", "feed/GodotSharp.4.9.0-dev.nupkg"]
        code, lines = self.run_main(self.write_args([self.receipt("full.receipt.txt", everything)]))
        self.assertEqual(code, 0, lines)
        data = (self.root / "request.json").read_bytes()
        self.assertEqual(lines[-1], f"EXPORT REQUEST {self.root / 'request.json'} sha256 {hashlib.sha256(data).hexdigest()}")
        request = json.loads(data)
        self.assertEqual(request["source"]["root"], "a" * 40)
        self.assertNotIn("addon_mode", request)
        code, lines = self.run_main(["check", "--request", str(self.root / "request.json")])
        self.assertEqual((code, lines[-1]), (0, "EXPORT REQUEST CHECK: OK"))
        self.files["addons/gde_fastnoise2/plugin.cfg"].write_bytes(b"changed")
        code, lines = self.run_main(["check", "--request", str(self.root / "request.json")])
        self.assertEqual(code, 1)
        self.assertIn("addons: changed gde_fastnoise2/plugin.cfg", lines)

    def test_unbound_files_and_mixed_sources_are_refused(self):
        partial = self.receipt("full.receipt.txt", ["bin/godot", "tpl/linux_debug.x86_64", "tpl/linux_release.x86_64"])
        other = self.receipt("other.receipt.txt", [], source=SOURCE.replace("a" * 40, "d" * 40))
        code, lines = self.run_main(self.write_args([partial, other]))
        self.assertEqual(code, 1)
        text = "\n".join(lines)
        self.assertIn("different sources", text)
        self.assertIn("addons: gde_fastnoise2/bin/linux/libgde-fastnoise2.so", text)
        self.assertIn("feed: GodotSharp.4.9.0-dev.nupkg", text)
        self.assertFalse((self.root / "request.json").exists())

    def test_addon_zip_and_manifest_are_bound_and_windows_needs_the_console(self):
        for name in ("zips/EGP-0.1.0-addons-linux-x86_64.zip", "zips/EGP-0.1.0-addons-linux-x86_64.zip.manifest.json"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(name.encode())
            self.files[name] = path
        everything = ["bin/godot", "tpl/linux_debug.x86_64", "tpl/linux_release.x86_64",
                      "addons/gde_fastnoise2/bin/linux/libgde-fastnoise2.so", "feed/GodotSharp.4.9.0-dev.nupkg",
                      "zips/EGP-0.1.0-addons-linux-x86_64.zip"]
        receipt = self.receipt("full.receipt.txt", everything)
        zip_args = ["--addon-zip", str(self.files["zips/EGP-0.1.0-addons-linux-x86_64.zip"])]
        code, lines = self.run_main(self.write_args([receipt]) + zip_args)
        self.assertEqual(code, 1)
        self.assertIn("addon zip manifest: EGP-0.1.0-addons-linux-x86_64.zip.manifest.json sha256", "\n".join(lines))
        receipt = self.receipt("full2.receipt.txt", everything + ["zips/EGP-0.1.0-addons-linux-x86_64.zip.manifest.json"])
        code, lines = self.run_main(self.write_args([receipt]) + zip_args)
        self.assertEqual(code, 0, lines)
        request = json.loads((self.root / "request.json").read_text(encoding="utf-8"))
        self.assertEqual(len(request["addon_zips"]), 1)
        args = self.write_args([receipt], out="windows.json")
        args[args.index("linux")] = "windows"
        code, lines = self.run_main(args)
        self.assertEqual(code, 1)
        self.assertTrue(any("a Windows export needs --console" in line for line in lines))

    def test_a_failed_receipt_is_refused(self):
        everything = ["bin/godot", "tpl/linux_debug.x86_64", "tpl/linux_release.x86_64",
                      "addons/gde_fastnoise2/bin/linux/libgde-fastnoise2.so", "feed/GodotSharp.4.9.0-dev.nupkg"]
        code, lines = self.run_main(self.write_args([self.receipt("full.receipt.txt", everything, result="FAILED")]))
        self.assertEqual(code, 1)
        self.assertTrue(any("has result FAILED" in line for line in lines))


if __name__ == "__main__":
    unittest.main()
