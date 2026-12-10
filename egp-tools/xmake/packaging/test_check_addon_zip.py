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
    "schema": 1, "files_per_zip": 6, "natives_per_zip": 1,
    "native_name": {"linux": "libgde-<mod>.linux.template_<mode>.x86_64.so", "windows": "gde-<mod>.windows.template_<mode>.x86_64.dll"},
    "differs_by_mode": ["addons/gde_*/bin/<plat>/<native:*>", "addons/gde_*/bin/gde_*.gdextension", "addons/gde_shared/csharp/GdeGenerated.cs"],
    "differs_by_platform": ["addons/gde_*/bin/<plat>/<native:*>", "addons/gde_*/bin/gde_*.gdextension"],
    "files": ["LICENSES/GPL-3.0.txt", "addons/gde_box2d/bin/<plat>/<native:box2d>", "addons/gde_box2d/bin/gde_box2d.gdextension",
              "addons/gde_box2d/licenses/godot-cpp-LICENSE.md",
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
        descriptor = f"[configuration]\nentry_symbol = \"x\"\n[libraries]\n{platform}.{mode}.x86_64 = \"res://addons/gde_box2d/bin/{platform}/{native}\"\n"
        members = {"LICENSES/GPL-3.0.txt": b"license\n", f"addons/gde_box2d/bin/{platform}/{native}": (platform + mode).encode(),
                   "addons/gde_shared/csharp/GdeGenerated.cs": mode.encode(), "addons/gde_shared/csharp/GdeObject.cs": b"class GdeObject {}\n",
                   "addons/gde_box2d/bin/gde_box2d.gdextension": descriptor.encode(), "addons/gde_box2d/licenses/godot-cpp-LICENSE.md": b"MIT\n"}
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

    def test_four_equal_zips_pass_sixteen_results(self):
        code, lines = self.run_check([self.make(p, m) for p in ("linux", "windows") for m in ("debug", "release")])
        self.assertEqual((code, lines[-1]), (0, "ADDON ZIP CHECK: 16 of 16"))

    def test_a_missing_pair_is_not_a_pass(self):
        code, lines = self.run_check([self.make("linux", "debug"), self.make("linux", "release")])
        self.assertEqual((code, lines[-1]), (1, "ADDON ZIP CHECK: 7 of 10"))
        self.assertEqual(sum("NOT RUN" in line for line in lines), 3)

    def test_differences_are_named_with_both_hashes(self):
        crlf = {"addons/gde_shared/csharp/GdeObject.cs": b"class GdeObject {}\r\n"}
        zips = [self.make("linux", "debug"), self.make("linux", "release"), self.make("windows", "debug", changed=crlf),
                self.make("windows", "release", manifest_changed={"LICENSES/GPL-3.0.txt": b"other\n"})]
        code, lines = self.run_check(zips)
        self.assertEqual((code, lines[-1]), (1, "ADDON ZIP CHECK: 11 of 16"))
        text = "\n".join(lines)
        for digest in (hashlib.sha256(b"class GdeObject {}\n").hexdigest(), hashlib.sha256(crlf["addons/gde_shared/csharp/GdeObject.cs"]).hexdigest()):
            self.assertIn(digest, text)
        self.assertIn("FAIL a addons-windows-release.zip", text)
        self.assertNotIn("GdeGenerated.cs", text)
        self.assertIn("line endings: addons/gde_shared/csharp/GdeObject.cs contains a CR byte", text)

    def test_descriptor_must_name_its_own_native_for_the_mode(self):
        wrong = b"[libraries]\nlinux.release.x86_64 = \"res://addons/gde_box2d/bin/linux/libgde-box2d.linux.template_release.x86_64.so\"\n"
        code, lines = self.run_check([self.make("linux", "debug", changed={"addons/gde_box2d/bin/gde_box2d.gdextension": wrong})])
        self.assertEqual(code, 1)
        self.assertTrue(any(line.startswith("FAIL d addons-linux-debug.zip") for line in lines))
        self.assertEqual(sum("descriptor:" in line for line in lines), 2)

    def test_missing_and_extra_paths_fail_b(self):
        code, lines = self.run_check([self.make("linux", "debug", changed={"addons/extra.txt": b"x"})])
        self.assertEqual(code, 1)
        self.assertTrue(any(line.strip() == "extra: addons/extra.txt" for line in lines))

    def test_assemblies_built_per_mode_must_match_the_zip_mode(self):
        dll = "addons/gde_shared/csharp/GdeObject.cs"  # any listed path serves as the assembly in this small list
        self.expected.write_text(json.dumps(dict(EXPECTED, built_per_mode={
            "configuration": {"debug": "Debug", "release": "Release"}, "assemblies": [dll]})), encoding="utf-8")
        blob = lambda modes: b"MZ\x00" + b"\x08\x01\x00" + modes.to_bytes(4, "little") + b"\x00\x00" + b"\x08\x01\x00\x03\x00\x00\x00\x00\x00"
        debug_dll, release_dll = blob(0x107), blob(0x2)
        code, lines = self.run_check([self.make("linux", "debug", changed={dll: debug_dll}),
                                      self.make("linux", "release", changed={dll: debug_dll})])
        self.assertIn("     d linux debug GdeObject.cs Debug OK", lines)
        self.assertIn("     d linux release GdeObject.cs Debug FAIL, expected Release", lines)
        self.assertTrue(any(line.startswith("FAIL d addons-linux-release.zip") for line in lines))
        self.assertTrue(any(line.startswith("ok   d addons-linux-debug.zip") for line in lines))
        self.assertEqual(check_addon_zip.built_configuration(release_dll), "Release")
        self.assertEqual(check_addon_zip.built_configuration(debug_dll + release_dll), "UNKNOWN")
        self.assertEqual(check_addon_zip.built_configuration(b"\x08\x01\x00\x03\x00\x00\x00\x00\x00"), "UNKNOWN")

    def pe_with_codeview(self, pdb_path):
        """A minimal PE32+ image whose debug directory holds one CodeView RSDS record naming pdb_path."""
        import struct
        data = bytearray(0x300)
        data[0:2] = b"MZ"
        struct.pack_into("<I", data, 0x3C, 0x40)
        data[0x40:0x44] = b"PE\0\0"
        struct.pack_into("<HH", data, 0x44, 0x8664, 1)          # machine, one section
        struct.pack_into("<H", data, 0x54, 240)                 # size of the optional header
        struct.pack_into("<H", data, 0x58, 0x20B)               # PE32+
        struct.pack_into("<II", data, 0x58 + 112 + 6 * 8, 0x1000, 28)   # debug directory
        struct.pack_into("<IIII", data, 0x58 + 240 + 8, 0x100, 0x1000, 0x100, 0x200)  # section: size, rva, raw size, raw pointer
        struct.pack_into("<IIII", data, 0x200 + 12, 2, 24 + len(pdb_path) + 1, 0, 0x220)  # type 2 = CodeView
        record = b"RSDS" + bytes(16) + struct.pack("<I", 1) + pdb_path.encode() + b"\0"
        data[0x220:0x220 + len(record)] = record
        return bytes(data)

    def symbols_case(self, named="gde-box2d.windows.template_debug.x86_64.pdb", linux_release_extra=None):
        pdb = "addons/gde_box2d/bin/windows/gde-box2d.windows.template_debug.x86_64.pdb"
        dll = "addons/gde_box2d/bin/windows/gde-box2d.windows.template_debug.x86_64.dll"
        self.expected.write_text(json.dumps(dict(EXPECTED, symbols={"only_in": ["windows-debug"], "must_match_codeview": True, "files": [pdb]})),
                                 encoding="utf-8")
        zips = [self.make("linux", "debug"), self.make("linux", "release", changed=linux_release_extra),
                self.make("windows", "debug", changed={dll: self.pe_with_codeview("C:\\b\\out\\" + named), pdb: b"pdb"}),
                self.make("windows", "release")]
        return self.run_check(zips)

    def test_symbols_ship_only_in_the_windows_debug_zip_and_match_codeview(self):
        code, lines = self.symbols_case()
        self.assertEqual((code, lines[-1]), (0, "ADDON ZIP CHECK: 16 of 16"), lines)
        self.assertIn("     d windows debug gde-box2d.windows.template_debug.x86_64.dll codeview gde-box2d.windows.template_debug.x86_64.pdb OK", lines)
        self.assertTrue(any(line.startswith("ok   b addons-windows-debug.zip: 7 paths, 7 expected (windows debug, 6 + 1 symbol files)") for line in lines))

    def test_a_dll_naming_another_pdb_fails_d(self):
        code, lines = self.symbols_case(named="other.pdb")
        self.assertEqual(code, 1)
        self.assertTrue(any(line.startswith("FAIL d addons-windows-debug.zip") for line in lines))
        self.assertIn("     d windows debug gde-box2d.windows.template_debug.x86_64.dll codeview other.pdb FAIL, listed "
                      "gde-box2d.windows.template_debug.x86_64.pdb", lines)

    def test_a_symbol_file_in_another_zip_is_named(self):
        code, lines = self.symbols_case(linux_release_extra={"addons/gde_box2d/bin/linux/x.debug": b"sym"})
        self.assertEqual(code, 1)
        self.assertTrue(any(line.strip() == "extra: addons/gde_box2d/bin/linux/x.debug (symbol file; symbols ship only in windows-debug)" for line in lines))
        self.assertTrue(any(line.strip() == "dropped: addons/gde_box2d/bin/linux/x.debug must not ship (symbol file)" for line in lines))
        self.assertEqual(check_addon_zip.codeview_pdb(b"MZ" + bytes(100))[0], None)


if __name__ == "__main__":
    unittest.main()
