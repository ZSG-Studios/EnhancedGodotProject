#!/usr/bin/env python3
"""export_game.py with synthetic inputs: the request comes from make_export_request.py; only the processes
(dotnet, editor) and, for Windows, the Windows API probe are replaced. Run: python -B -m unittest test_export_game"""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import export_game
import make_export_request

SOURCE = "source: root " + "a" * 40 + " engine " + "b" * 40 + " gde " + "c" * 40 + "\n"
GDEXTENSION = ('[configuration]\nentry_symbol="init"\n\n[libraries]\n'
               'linux.debug.x86_64 = "res://addons/gde_fastnoise2/bin/linux/libgde-fastnoise2.debug.so"\n'
               'linux.release.x86_64 = "res://addons/gde_fastnoise2/bin/linux/libgde-fastnoise2.so"\n'
               'windows.release.x86_64 = "res://addons/gde_fastnoise2/bin/windows/gde-fastnoise2.dll"\n')
RUNTIMECONFIG = json.dumps({"runtimeOptions": {"tfm": "net11.0", "includedFrameworks": [{"name": "Microsoft.NETCore.App", "version": "11.0.1"}]}})


class ExportGame(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.files = {}
        for name, data in {"bin/godot": b"editor", "tpl/debug": b"tdebug", "tpl/release": b"trelease", "tpl/console.exe": b"console",
                           "addons/gde_fastnoise2/bin/linux/libgde-fastnoise2.so": b"native", "addons/gde_fastnoise2/bin/linux/libgde-fastnoise2.debug.so": b"dnative",
                           "addons/gde_fastnoise2/bin/windows/gde-fastnoise2.dll": b"wnative",
                           "addons/gde_fastnoise2/fastnoise2.gdextension": GDEXTENSION.encode(), "addons/gde_fastnoise2/LICENSE.md": b"MIT",
                           "feed/GodotSharp.4.9.0-dev.nupkg": b"nupkg", "packs/runtime.nupkg": b"pack", "sdk/dotnet": b"dotnet",
                           "project/project.godot": b'config_version=5\n\n[dotnet]\n\nproject/assembly_name="Game"\n',
                           "project/Game.csproj": b"<Project/>", "project/main.tscn": b"scene"}.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            self.files[name] = path
        bound = ["bin/godot", "tpl/debug", "tpl/release", "tpl/console.exe", "addons/gde_fastnoise2/bin/linux/libgde-fastnoise2.so",
                 "addons/gde_fastnoise2/bin/linux/libgde-fastnoise2.debug.so", "addons/gde_fastnoise2/bin/windows/gde-fastnoise2.dll", "feed/GodotSharp.4.9.0-dev.nupkg"]
        lines = ["EGP full build receipt\n", SOURCE, "result: OK\n"]
        lines += [f"{hashlib.sha256(self.files[n].read_bytes()).hexdigest()}  /work/out/x/{n}\n" for n in bound]
        self.receipt = self.root / "full.receipt.txt"
        self.receipt.write_text("".join(lines), encoding="utf-8")
        self.export_bytes = None

    def tearDown(self):
        self.temp.cleanup()

    def request(self, platform="linux", mode="release", extra=()):
        args = ["write", "--receipt", str(self.receipt), "--platform", platform, "--mode", mode, "--editor", str(self.files["bin/godot"]),
                "--template-debug", str(self.files["tpl/debug"]), "--template-release", str(self.files["tpl/release"]),
                "--addons", str(self.root / "addons"), "--feed", str(self.root / "feed"), "--runtime-packs", str(self.root / "packs"),
                "--project", str(self.root / "project"), "--dotnet", str(self.files["sdk/dotnet"]),
                "--out", str(self.root / f"request-{platform}-{mode}.json"), "--no-focus"] + list(extra)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(make_export_request.main(args), 0, out.getvalue())
        return self.root / f"request-{platform}-{mode}.json"

    def fake_run(self, platform):
        """Stand-in for dotnet and the editor: writes what the real ones write."""
        def run(args, cwd, env, stdout, stderr, timeout):
            if args[1] == "--version":
                stdout.write(b"11.0.101\n")
            elif args[1] == "--list-runtimes":
                stdout.write(b"Microsoft.NETCore.App 11.0.1 [/usr/lib/dotnet/shared/Microsoft.NETCore.App]\n")
            elif any(a.startswith("--export-") for a in args):
                exe = Path(args[-1])
                mode = next(a for a in args if a.startswith("--export-"))[len("--export-"):]
                exe.write_bytes(self.export_bytes if self.export_bytes is not None else self.files["tpl/" + mode].read_bytes())
                exe.with_suffix(".pck").write_bytes(b"pck")
                data = exe.parent / "data_Game_x86_64"
                data.mkdir()
                for name, body in (("GodotSharp.dll", b"gs"), ("Game.dll", b"game"), ("Game.runtimeconfig.json", RUNTIMECONFIG.encode())):
                    (data / name).write_bytes(body)
                native = {"linux": {"release": "libgde-fastnoise2.so", "debug": "libgde-fastnoise2.debug.so"}, "windows": {"release": "gde-fastnoise2.dll"}}[platform][mode]
                folder = "linux" if platform == "linux" else "windows"
                (exe.parent / native).write_bytes((self.root / "addons/gde_fastnoise2/bin" / folder / native).read_bytes())
            return subprocess.CompletedProcess(args, 0)
        return run

    def execute(self, request, platform="linux", work="work"):
        output = io.StringIO()
        with mock.patch.object(export_game, "host_platform", return_value=platform), \
                mock.patch.object(export_game.subprocess, "run", side_effect=self.fake_run(platform)), \
                contextlib.redirect_stdout(output):
            code = export_game.main(["execute", "--request", str(request), "--work", str(self.root / work)])
        return code, output.getvalue().splitlines()

    def test_linux_release_export_writes_package_archive_and_receipt(self):
        code, lines = self.execute(self.request())
        self.assertEqual(code, 0, lines[-3:])
        self.assertRegex(lines[-1], r"^EXPORTED GAME .*package\.zip sha256 [0-9a-f]{64} receipt .*package-receipt\.json$")
        receipt = json.loads((self.root / "work/package-receipt.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt["state"], "EXPORTED_RUNTIME_PENDING")
        self.assertEqual(receipt["names"]["executable"], "game.x86_64")
        self.assertEqual(receipt["names"]["pck"], "game.pck")
        self.assertEqual(sorted(receipt["natives"]), ["gde_fastnoise2/bin/linux/libgde-fastnoise2.so"])
        self.assertIn("licenses/addons/gde_fastnoise2/LICENSE.md", {f["path"] for f in receipt["files"]})
        self.assertIn("window/size/no_focus=true", (self.root / "work/project/project.godot").read_text())
        self.assertNotIn("no_focus", self.files["project/project.godot"].read_text())
        self.assertEqual([c["stage"] for c in receipt["commands"]], ["dotnet-version", "dotnet-runtimes", "dotnet-build", "import", "export"])
        self.assertIn("ExportRelease", receipt["commands"][2]["command"])
        self.assertEqual(receipt["archive_sha256"], hashlib.sha256((self.root / "work/package.zip").read_bytes()).hexdigest())

    def test_debug_export_selects_the_debug_library(self):
        code, lines = self.execute(self.request(mode="debug"))
        self.assertEqual(code, 0, lines[-3:])
        receipt = json.loads((self.root / "work/package-receipt.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(receipt["natives"]), ["gde_fastnoise2/bin/linux/libgde-fastnoise2.debug.so"])

    def test_an_input_changed_after_the_request_is_refused_before_anything_runs(self):
        request = self.request()
        self.files["project/main.tscn"].write_bytes(b"changed")
        code, lines = self.execute(request)
        self.assertEqual(code, 1)
        self.assertIn("project: changed main.tscn", lines[-1])
        self.assertFalse((self.root / "work").exists())

    def test_an_executable_other_than_the_template_is_refused(self):
        self.export_bytes = b"patched"
        code, lines = self.execute(self.request())
        self.assertEqual(code, 1)
        self.assertIn("differs from the request's release template", lines[-1])
        self.assertFalse((self.root / "work/package.zip").exists())

    def test_an_existing_work_folder_is_never_reused(self):
        (self.root / "work").mkdir()
        code, lines = self.execute(self.request())
        self.assertEqual(code, 1)
        self.assertIn("never reuses", lines[-1])

    def test_an_error_line_fails_the_export(self):
        request = self.request()
        real = self.fake_run("linux")

        def run(args, cwd, env, stdout, stderr, timeout):
            if "--import" in args:
                stderr.write(b"ERROR: Cannot load GDExtension\n")
            return real(args, cwd, env, stdout, stderr, timeout)
        with mock.patch.object(export_game, "host_platform", return_value="linux"), \
                mock.patch.object(export_game.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()) as out:
            code = export_game.main(["execute", "--request", str(request), "--work", str(self.root / "work")])
        self.assertEqual(code, 1)
        self.assertIn("import failed (exit 0); ERROR: Cannot load GDExtension", out.getvalue().splitlines()[-1])

    def test_a_linux_request_does_not_run_on_windows(self):
        code, lines = self.execute(self.request(), platform="windows")
        self.assertEqual(code, 1)
        self.assertIn("a linux export runs only on linux", lines[-1])

    def windows(self, product_type):
        request = self.request("windows", extra=["--console", str(self.files["tpl/console.exe"]), "--expected-host", "BUILD-SERVER"])
        reader, digest = export_game.eligibility_reader()
        probe = {"computer_name": "BUILD-SERVER", "product_type": product_type, "major": 10, "minor": 0, "build": 26100}
        with mock.patch.object(export_game, "eligibility_reader", return_value=(reader, digest)), \
                mock.patch.object(reader, "windows_identity", return_value=probe), mock.patch.object(reader.sys, "platform", "win32"):
            return self.execute(request, platform="windows")

    def test_windows_server_is_admitted_and_the_console_is_shipped(self):
        code, lines = self.windows(3)
        self.assertEqual(code, 0, lines[-3:])
        receipt = json.loads((self.root / "work/package-receipt.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt["host"]["observed"]["product_type"], 3)
        self.assertEqual({f["path"] for f in receipt["files"]} >= {"game.exe", "game.pck", "game.console.exe"}, True)

    def test_windows_desktop_is_refused(self):
        code, lines = self.windows(1)
        self.assertEqual(code, 1)
        self.assertIn("Windows host refused", lines[-1])
        self.assertFalse((self.root / "work").exists())


class ProjectSettingsTests(unittest.TestCase):
    def test_assembly_name_beside_multiline_values(self):
        settings = ('config_version=5\n\n[dotnet]\n\nproject/assembly_name="Game"\n\n[input]\n\n'
                    'jump={\n"deadzone": 0.2,\n"events": [Object(InputEventKey,"keycode":32)\n]\n}\n')
        self.assertEqual(export_game.assembly_name(settings), "Game")
        self.assertEqual(export_game.assembly_name(settings.replace("[dotnet]", "[other]")), "")


if __name__ == "__main__":
    unittest.main()
