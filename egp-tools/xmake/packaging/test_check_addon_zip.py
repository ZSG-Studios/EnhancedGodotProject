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
    "schema": 2, "files_per_zip": 7, "natives_per_mode": 1,
    "native_name": {"linux": "libgde-<mod>.linux.template_<mode>.x86_64.so", "windows": "gde-<mod>.windows.template_<mode>.x86_64.dll"},
    "differs_by_platform": ["addons/gde_*/bin/<plat>/<native:*>", "addons/gde_*/bin/gde_*.gdextension"],
    "files": ["LICENSES/GPL-3.0.txt", "addons/gde_fastnoise2/bin/<plat>/<native:fastnoise2:debug>", "addons/gde_fastnoise2/bin/<plat>/<native:fastnoise2:release>",
              "addons/gde_fastnoise2/bin/gde_fastnoise2.gdextension", "addons/gde_fastnoise2/licenses/godot-cpp-LICENSE.md",
              "addons/gde_shared/csharp/GdeGenerated.cs", "addons/gde_shared/csharp/GdeObject.cs"],
}
DESCRIPTOR = "addons/gde_fastnoise2/bin/gde_fastnoise2.gdextension"


def native(platform, mode):
    return f"addons/gde_fastnoise2/bin/{platform}/" + EXPECTED["native_name"][platform].replace("<mod>", "fastnoise2").replace("<mode>", mode)


def descriptor(platform, lines=(("debug", "debug"), ("release", "release"))):
    """A .gdextension with one [libraries] line per (key mode, library mode)."""
    text = '[configuration]\nentry_symbol = "x"\n[libraries]\n'
    return (text + "".join(f'{platform}.{key}.x86_64 = "res://{native(platform, built)}"\n' for key, built in lines)).encode()


class CheckAddonZip(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.expected = self.root / "expected.json"
        self.expected.write_text(json.dumps(EXPECTED), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def make(self, platform, changed=None, manifest_changed=None, removed=()):
        """Write one zip and its manifest; `changed` replaces file contents, `manifest_changed` only the manifest's."""
        members = {"LICENSES/GPL-3.0.txt": b"license\n", native(platform, "debug"): (platform + "debug").encode(),
                   native(platform, "release"): (platform + "release").encode(),
                   "addons/gde_shared/csharp/GdeGenerated.cs": b"// generated\n",
                   "addons/gde_shared/csharp/GdeObject.cs": b"class GdeObject {}\n",
                   DESCRIPTOR: descriptor(platform), "addons/gde_fastnoise2/licenses/godot-cpp-LICENSE.md": b"MIT\n"}
        members.update(changed or {})
        for name in removed:
            del members[name]
        out = self.root / f"addons-{platform}.zip"
        with zipfile.ZipFile(out, "w") as z:
            for name in sorted(members):
                z.writestr(name, members[name])
        listed = dict(members, **(manifest_changed or {}))
        files = [{"path": n, "size": len(listed[n]), "sha256": hashlib.sha256(listed[n]).hexdigest()} for n in sorted(listed)]
        listing = {"schema": 2, "zip": out.name, "platform": platform, "files": files}
        out.with_name(out.name + ".manifest.json").write_text(json.dumps(listing), encoding="utf-8")
        return out

    def run_check(self, zips):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = check_addon_zip.main(["--expected", str(self.expected)] + [str(z) for z in zips])
        return code, output.getvalue().splitlines()

    def test_two_equal_zips_pass_seven_results(self):
        code, lines = self.run_check([self.make("linux"), self.make("windows")])
        self.assertEqual((code, lines[-1]), (0, "ADDON ZIP CHECK: 7 of 7"), lines)

    def test_a_missing_pair_is_not_a_pass(self):
        code, lines = self.run_check([self.make("linux")])
        self.assertEqual((code, lines[-1]), (1, "ADDON ZIP CHECK: 3 of 4"))
        self.assertEqual(sum("NOT RUN" in line for line in lines), 1)

    def test_differences_are_named_with_both_hashes(self):
        crlf = {"addons/gde_shared/csharp/GdeObject.cs": b"class GdeObject {}\r\n"}
        zips = [self.make("linux"), self.make("windows", changed=crlf, manifest_changed={"LICENSES/GPL-3.0.txt": b"other\n"})]
        code, lines = self.run_check(zips)
        self.assertEqual((code, lines[-1]), (1, "ADDON ZIP CHECK: 4 of 7"), lines)
        text = "\n".join(lines)
        for digest in (hashlib.sha256(b"class GdeObject {}\n").hexdigest(), hashlib.sha256(crlf["addons/gde_shared/csharp/GdeObject.cs"]).hexdigest()):
            self.assertIn(digest, text)
        self.assertIn("FAIL a addons-windows.zip", text)
        self.assertIn("line endings: addons/gde_shared/csharp/GdeObject.cs contains a CR byte", text)

    def descriptor_case(self, message, changed=None, removed=()):
        code, lines = self.run_check([self.make("linux", changed=changed, removed=removed), self.make("windows")])
        self.assertEqual(code, 1)
        self.assertTrue(any(line.startswith("FAIL d addons-linux.zip") for line in lines), lines)
        self.assertIn(message, "\n".join(lines))

    def test_a_descriptor_needs_both_lines(self):
        self.descriptor_case("has no linux.release.x86_64 line", {DESCRIPTOR: descriptor("linux", [("debug", "debug")])})
        self.descriptor_case("has no linux.debug.x86_64 line", {DESCRIPTOR: descriptor("linux", [("release", "release")])})

    def test_each_line_must_name_the_library_of_its_mode(self):
        swapped = descriptor("linux", [("debug", "release"), ("release", "debug")])
        self.descriptor_case("linux.release.x86_64 names res://addons/gde_fastnoise2/bin/linux/libgde-fastnoise2.linux.template_debug",
                             {DESCRIPTOR: swapped})

    def test_both_libraries_must_be_there_and_be_two_builds(self):
        self.descriptor_case("linux.release.x86_64 names a file that is not in the zip", removed=[native("linux", "release")])
        self.descriptor_case("same library bytes for debug and release", {native("linux", "release"): b"linuxdebug"})

    def test_an_old_one_mode_manifest_is_refused(self):
        out = self.make("linux")
        listing = out.with_name(out.name + ".manifest.json")
        listing.write_text(listing.read_text().replace('"schema": 2', '"schema": 1'))
        code, lines = self.run_check([out, self.make("windows")])
        self.assertEqual(code, 1)
        self.assertIn("manifest not usable: schema 1", "\n".join(lines))

    def test_missing_and_extra_paths_fail_b(self):
        code, lines = self.run_check([self.make("linux", changed={"addons/extra.txt": b"x"})])
        self.assertEqual(code, 1)
        self.assertTrue(any(line.strip() == "extra: addons/extra.txt" for line in lines))

    def test_assemblies_must_be_built_in_the_configuration_of_their_place(self):
        release = "addons/gde_shared/csharp/GdeObject.cs"  # any listed paths serve as the assemblies in this small list
        debug = "addons/gde_shared/csharp/GdeGenerated.cs"
        self.expected.write_text(json.dumps(dict(EXPECTED, built_per_mode={"debug": [debug], "release": [release]})), encoding="utf-8")
        blob = lambda modes: b"MZ\x00" + b"\x08\x01\x00" + modes.to_bytes(4, "little") + b"\x00\x00" + b"\x08\x01\x00\x03\x00\x00\x00\x00\x00"
        debug_dll, release_dll = blob(0x107), blob(0x2)
        code, lines = self.run_check([self.make("linux", changed={debug: debug_dll, release: release_dll}),
                                      self.make("windows", changed={debug: debug_dll, release: debug_dll})])
        self.assertIn("     d linux gde_shared/csharp/GdeObject.cs Release OK", lines)
        self.assertIn("     d windows gde_shared/csharp/GdeObject.cs Debug FAIL, expected Release", lines)
        self.assertTrue(any(line.startswith("ok   d addons-linux.zip") for line in lines))
        self.assertTrue(any(line.startswith("FAIL d addons-windows.zip") for line in lines))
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

    def symbols_case(self, named="gde-fastnoise2.windows.template_debug.x86_64.pdb", linux_extra=None):
        pdb = "addons/gde_fastnoise2/bin/windows/gde-fastnoise2.windows.template_debug.x86_64.pdb"
        self.expected.write_text(json.dumps(dict(EXPECTED, symbols={"only_in": ["windows"], "must_match_codeview": True, "files": [pdb]})),
                                 encoding="utf-8")
        zips = [self.make("linux", changed=linux_extra),
                self.make("windows", changed={native("windows", "debug"): self.pe_with_codeview("C:\\b\\out\\" + named), pdb: b"pdb"})]
        return self.run_check(zips)

    def test_symbols_ship_only_in_the_windows_zip_and_match_codeview(self):
        code, lines = self.symbols_case()
        self.assertEqual((code, lines[-1]), (0, "ADDON ZIP CHECK: 7 of 7"), lines)
        self.assertIn("     d windows gde-fastnoise2.windows.template_debug.x86_64.dll codeview gde-fastnoise2.windows.template_debug.x86_64.pdb OK", lines)
        self.assertTrue(any(line.startswith("ok   b addons-windows.zip: 8 paths, 8 expected (windows, 7 + 1 symbol files)") for line in lines))

    def test_a_dll_naming_another_pdb_fails_d(self):
        code, lines = self.symbols_case(named="other.pdb")
        self.assertEqual(code, 1)
        self.assertTrue(any(line.startswith("FAIL d addons-windows.zip") for line in lines))
        self.assertIn("     d windows gde-fastnoise2.windows.template_debug.x86_64.dll codeview other.pdb FAIL, listed "
                      "gde-fastnoise2.windows.template_debug.x86_64.pdb", lines)

    def test_a_symbol_file_in_the_linux_zip_is_named(self):
        code, lines = self.symbols_case(linux_extra={"addons/gde_fastnoise2/bin/linux/x.debug": b"sym"})
        self.assertEqual(code, 1)
        self.assertTrue(any(line.strip() == "extra: addons/gde_fastnoise2/bin/linux/x.debug (symbol file; symbols ship only in the windows zip)" for line in lines))
        self.assertTrue(any(line.strip() == "dropped: addons/gde_fastnoise2/bin/linux/x.debug must not ship (symbol file)" for line in lines))
        self.assertEqual(check_addon_zip.codeview_pdb(b"MZ" + bytes(100))[0], None)


if __name__ == "__main__":
    unittest.main()
