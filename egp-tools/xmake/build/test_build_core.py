"""Tests for the parts of the build driver that need no build: python -B egp-tools/xmake/build/test_build_core.py"""
import json
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import core  # noqa: E402
import platform_linux  # noqa: E402
import platform_windows  # noqa: E402
import receipts  # noqa: E402

ADAPTER_NAMES = ["NAME", "ARCH", "XMAKE_GLOBAL_DIR", "DOTNET_HOME_DIR", "MAX_OUTPUT_ROOT_LENGTH",
                 "NATIVE_LIBRARY_SUFFIXES", "compiler_env", "process_env", "configure_flags", "editor_files",
                 "bundle_arguments", "test_binaries", "link_test_data", "tool_versions", "xmake_compiler", "memory_bytes",
                 "extra_stages"]


def settings(tmp, **more):
    values = dict(src=str(tmp / "src"), logs=str(tmp / "logs"), out_release=str(tmp / "r"), out_debug=str(tmp / "d"),
                  jobs=None, path_prepend=None, dotnet_root=None, vcvars=None, git="git", preflight=None,
                  ignore_dirty=None, warnings_target=None, pkg=None, release_tools=None, release_version=None, peer_package=None, private_patterns=None, incremental=False, keep_going=False, fbx2gltf_cache=None, name="t")
    values.update(more)
    return types.SimpleNamespace(**values)


class FakePlatform:
    NAME, ARCH = "linux", "x86_64"

    def __init__(self, memory):
        self.memory = memory

    def memory_bytes(self):
        return self.memory


class AdapterTests(unittest.TestCase):
    def test_the_bundle_is_the_one_bundle_py_reports(self):
        # A cached build whose editor did not change can leave two bundles with the same editor bytes;
        # the driver takes the editor path from bundle.py's last JSON line, not the only matching bundle.
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "stage.log"
            log.write_text('$ bundle.py\n{"bundle": "/o/a", "editor": "/o/a/bin/godot"}\nnoise\n'
                           '{"bundle": "/o/b", "editor": "/o/b/bin/godot", "receipt": "/o/b/r"}\nbundle done\n',
                           encoding="utf-8")
            self.assertEqual(core.Build.reported_bundle(log), Path("/o/b/bin/godot"))
            log.write_text("$ bundle.py\nTraceback\n", encoding="utf-8")
            self.assertIsNone(core.Build.reported_bundle(log))

    def test_both_adapters_provide_the_same_interface(self):
        for module in (platform_linux, platform_windows):
            for name in ADAPTER_NAMES:
                self.assertTrue(hasattr(module, name), f"{module.__name__} lacks {name}")
            public = sorted(n for n in vars(module) if not n.startswith("_") and n in ADAPTER_NAMES)
            self.assertEqual(public, sorted(ADAPTER_NAMES))

    def test_tool_output_that_is_not_text_does_not_stop_the_driver(self):
        # Without a console some tools print bytes that are no valid text; the version line must still be a string.
        command = [sys.executable, "-c", r"import sys; sys.stdout.buffer.write(b'tool \x81\xff v1\n')"]
        for module in (platform_linux, platform_windows):
            self.assertTrue(module.first_line(command, None).startswith("tool "))

    def test_editor_files_start_with_the_file_that_is_run(self):
        self.assertEqual(platform_linux.editor_files(Path("bin"))[0].name, "godot")
        self.assertEqual([p.name for p in platform_windows.editor_files(Path("bin"))], ["godot.exe", "godot.console.exe"])


class JobTests(unittest.TestCase):
    def jobs(self, memory_gb, mode, cpus=32, **more):
        with tempfile.TemporaryDirectory() as tmp:
            build = core.Build(settings(Path(tmp), **more), FakePlatform(memory_gb << 30))
            real, core.os.cpu_count = core.os.cpu_count, lambda: cpus
            try:
                return build.jobs(mode)[0]
            finally:
                core.os.cpu_count = real

    def test_formula(self):
        self.assertEqual(self.jobs(64, "release"), 32)
        self.assertEqual(self.jobs(64, "debug"), 25)
        self.assertEqual(self.jobs(96, "debug"), 32)
        self.assertEqual(self.jobs(190, "debug"), 32)
        self.assertEqual(self.jobs(1, "debug"), 1)

    def test_unknown_memory_and_override(self):
        self.assertEqual(self.jobs(0, "debug"), 32)
        self.assertEqual(self.jobs(64, "debug", jobs=7), 7)


class ReceiptTests(unittest.TestCase):
    def test_receipt_lines_and_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            receipt = receipts.Receipt(tmp / "full-release-1.receipt.txt", tmp / "full-release-1.log")
            data = tmp / "file.bin"
            data.write_bytes(b"abc")
            receipt.add("EGP full build receipt", "platform: linux x86_64   mode: release   cold: yes",
                        f"output: {tmp / 'r'}   log: x", "sha256:", *receipts.hash_lines([data]))
            self.assertFalse(receipts.is_ok(receipt.path))
            self.assertFalse(core.Build.is_receipt_of(receipt.path, tmp / "r", cold="yes"))
            receipt.add("result: OK")
            self.assertTrue(receipts.is_ok(receipt.path))
            self.assertTrue(core.Build.is_receipt_of(receipt.path, tmp / "r", cold="yes"))
            self.assertFalse(core.Build.is_receipt_of(receipt.path, tmp / "r", cold="addons-rerun"))
            self.assertFalse(core.Build.is_receipt_of(receipt.path, tmp / "other", cold="yes"))
            recorded = receipts.recorded_hashes(receipt.path)
            self.assertEqual(recorded[str(data).replace("\\", "/").lower()],
                             "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")

    def test_failed_step_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            receipt = receipts.Receipt(tmp / "a.receipt.txt", tmp / "a.log")
            receipt.fail("sdk")
            text = receipt.path.read_text()
            self.assertIn("step sdk: FAILED", text)
            self.assertIn("result: FAILED at sdk", text)
            self.assertFalse(receipts.is_ok(receipt.path))

    def test_errors_file_keeps_the_lines_after_a_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "x.log"
            log.write_text("fine\nerror: Traceback (most recent call last):\n  File a\n    cause line\nUnicodeDecodeError: bad\n"
                           "error: one\nerror: one\n")
            lines = receipts.write_errors(log).read_text().splitlines()
            self.assertEqual(lines[0], "error: Traceback (most recent call last):")
            self.assertIn("    cause line", lines)
            self.assertEqual(lines.count("error: one"), 0)  # inside the ten lines kept after the traceback
            self.assertEqual(receipts.write_errors(Path(tmp) / "none.log").read_text().startswith("no error line"), True)


class CompilerRecordTests(unittest.TestCase):
    def make_records(self, tmp):
        conf = tmp / "config" / ".xmake" / "linux" / "x86_64"
        conf.mkdir(parents=True)
        (conf / "xmake.conf").write_text('{\n    ar = "ar",\n    cc = "gcc",\n    cxx = "g++",\n    ld = "g++",\n'
                                         '    mode = "release",\n    plat = "linux"\n}\n')
        vendor = tmp / ".egp-data" / "build" / "xmake" / "linux" / "x86_64" / "release" / "vendors" / "fastnoise2" / "abc" / "build" / "CMakeFiles" / "4.3.0"
        vendor.mkdir(parents=True)
        (vendor / "CMakeCXXCompiler.cmake").write_text('set(CMAKE_CXX_COMPILER "/usr/bin/clang++")\n'
                                                       'set(CMAKE_CXX_COMPILER_ID "Clang")\nset(CMAKE_CXX_COMPILER_VERSION "23.1.6")\n'
                                                       'set(CMAKE_CXX_COMPILER_FRONTEND_VARIANT "GNU")\n')
        (vendor / "CMakeCCompiler.cmake").write_text('set(CMAKE_C_COMPILER "/usr/bin/cc")\nset(CMAKE_C_COMPILER_ID "GNU")\n'
                                                     'set(CMAKE_C_COMPILER_VERSION "16.2.1")\n')
        (vendor / "CMakeRCCompiler.cmake").write_text('set(CMAKE_RC_COMPILER "rc")\n')
        loose = tmp / "other" / "build" / "CMakeFiles" / "4.3.0"
        loose.mkdir(parents=True)
        (loose / "CMakeCCompiler.cmake").write_text('set(CMAKE_C_COMPILER "cl.exe")\nset(CMAKE_C_COMPILER_ID "MSVC")\n'
                                                    'set(CMAKE_C_COMPILER_VERSION "19.52")\n')

    def test_records_are_read_per_component(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            self.make_records(tmp)
            self.assertEqual(receipts.xmake_toolchain(tmp / "config", "linux", "x86_64"),
                             {"ar": "ar", "cc": "gcc", "cxx": "g++", "ld": "g++"})
            self.assertEqual(receipts.xmake_toolchain(tmp / "none", "linux", "x86_64"), {})
            found = receipts.cmake_compilers(tmp)
            self.assertEqual(found["fastnoise2"], ["C GNU 16.2.1 /usr/bin/cc",
                                                   "CXX Clang 23.1.6 (GNU front end) /usr/bin/clang++"])
            self.assertEqual(found["other/build"], ["C MSVC 19.52 cl.exe"])
            self.assertEqual(sorted(found), ["fastnoise2", "other/build"])

    def test_receipt_lines_name_every_component(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            self.make_records(tmp)

            class Platform(FakePlatform):
                @staticmethod
                def xmake_compiler(env, tool, saved):
                    return "g++ (GCC) 16.2.1 from " + saved["cxx"]

            lines = core.Build(settings(tmp), Platform(0)).compiler_lines({}, tmp)
            self.assertEqual(lines[0], "compilers:")
            self.assertEqual(lines[1], "    engine and addons (xmake: cc=gcc cxx=g++ ld=g++ ar=ar): g++ (GCC) 16.2.1 from g++")
            self.assertEqual(lines[2], "    vendor fastnoise2 (cmake): C GNU 16.2.1 /usr/bin/cc; "
                                       "CXX Clang 23.1.6 (GNU front end) /usr/bin/clang++")
            self.assertEqual(len(lines), 4)


class PreflightTests(unittest.TestCase):
    def test_a_failed_preflight_is_named_in_the_errors_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "logs").mkdir()
            check = tmp / "check.py"
            check.write_text("import sys\nprint('    PASS tools: found')\nprint('    FAIL output location writable: /x')\nsys.exit(1)\n")
            build = core.Build(settings(tmp, preflight=str(check)), FakePlatform(0))
            receipt = receipts.Receipt(tmp / "logs" / "s.receipt.txt", tmp / "logs" / "s.log")
            with self.assertRaises(receipts.StepFailed):
                build.preflight(receipt, None, tmp / "r")
            self.assertEqual(receipts.write_errors(receipt.log).read_text().splitlines(),
                             ["FAIL output location writable: /x"])


class TemporaryFolderTests(unittest.TestCase):
    def test_temporary_files_stay_in_the_output_root_and_are_made_on_first_use(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            build = core.Build(settings(tmp), platform_linux)
            env = build.env(tmp / "r")
            for key in ("TEMP", "TMP", "TMPDIR"):
                self.assertEqual(env[key], str(tmp / "r" / "tmp"))
            self.assertFalse((tmp / "r").exists())   # a cold root stays absent until a tool runs
            build.spawn(env)
            self.assertTrue((tmp / "r" / "tmp").is_dir())

    def test_the_preflight_is_told_every_folder_the_stage_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "logs").mkdir()
            seen = tmp / "args.txt"
            script = tmp / "pf.py"
            script.write_text("import json, os, sys\njson.dump([sys.argv[1:], os.environ['TMPDIR']], open(%r, 'w'))\n" % str(seen))
            build = core.Build(settings(tmp, preflight=str(script), pkg=str(tmp / "pkg")), platform_linux)
            receipt = receipts.Receipt(tmp / "logs" / "x.receipt.txt", tmp / "logs" / "x.log")
            build.preflight(receipt, None, tmp / "r")
            args, temp = json.loads(seen.read_text())
            pairs = list(zip(args, args[1:]))
            self.assertIn(("--write", str(tmp / "logs")), pairs)
            self.assertIn(("--write", str(tmp / "pkg")), pairs)
            self.assertEqual(temp, str(tmp / "logs" / "tmp-preflight"))
            self.assertFalse((tmp / "r").exists())


class SummaryTests(unittest.TestCase):
    def test_refused_stage_writes_a_failed_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "logs").mkdir()
            (tmp / "r").mkdir()
            (tmp / "r" / "left-over").write_text("x")  # the release root holds something: refused before anything runs
            build = core.Build(settings(tmp), platform_linux)
            summary = tmp / "logs" / "s.txt"
            self.assertEqual(core.run_stage(build, "release", summary), 1)
            lines = summary.read_text().splitlines()
            self.assertTrue(lines[0].startswith("== release: started"))
            self.assertTrue(lines[-1].startswith("STAGE RELEASE FAILED not started: cold build refused"))

    def test_fbx2gltf_names_every_archive_missing_or_not_of_its_pinned_hash(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            (tmp / "src" / "egp-tools" / "fbx2gltf").mkdir(parents=True)
            good, bad = b"good archive", b"changed archive"
            import hashlib
            rows = [{"archive": "a.tar.gz", "sha256": hashlib.sha256(good).hexdigest()},
                    {"archive": "b.tar.gz", "sha256": hashlib.sha256(good).hexdigest()},
                    {"archive": "c.tar.gz", "sha256": hashlib.sha256(good).hexdigest()}]
            (tmp / "src" / "egp-tools" / "fbx2gltf" / "dependencies.json").write_text(json.dumps({"dependencies": rows}))
            cache = tmp / "cache"
            cache.mkdir()
            (cache / "a.tar.gz").write_bytes(good)
            (cache / "b.tar.gz").write_bytes(bad)
            build = core.Build(settings(tmp), platform_windows)
            self.assertEqual(build.fbx2gltf_missing(cache), (["b.tar.gz", "c.tar.gz"], 3))
            self.assertEqual(sorted(platform_windows.extra_stages()), ["debug-fbx2gltf", "release-fbx2gltf"])
            self.assertEqual(platform_linux.extra_stages(), {})

    def test_keep_going_splits_the_engine_into_vendor_targets_and_source_folders(self):
        shown = ("\x1b[1mdeps:\x1b[0m\n  -> egp-engine-generated -> ./egp-engine/xmake.lua:101\n"
                 "  -> \x1b[2megp-engine-vendor-sdl\x1b[0m\n  -> egp-engine-vendor-basis-universal\n"
                 "  -> egp-engine-vendor-sdl\n")
        self.assertEqual(core.Build.vendor_targets(shown), ["egp-engine-vendor-basis-universal", "egp-engine-vendor-sdl"])
        with tempfile.TemporaryDirectory() as t:
            source = Path(t)
            for name in ("main/main.cpp", "core/math/aabb.cpp", "core/io/zip/x.c", "core/io/y.cpp", "core/z.h",
                         "editor/icons/a.svg", "thirdparty/sdl/s.c", "modules/jolt/j.cpp"):
                (source / name).parent.mkdir(parents=True, exist_ok=True)
                (source / name).write_text("")
            self.assertEqual(core.Build.source_parts(source), [
                ("core/io/**", ["core/io/**.c", "core/io/**.cpp"]),
                ("core/math/**", ["core/math/**.cpp"]),
                ("main/*", ["main/*.cpp"]),
                ("modules/jolt/**", ["modules/jolt/**.cpp"])])

    def test_a_used_root_is_reused_only_with_incremental(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "logs").mkdir()
            (tmp / "r").mkdir()
            build = core.Build(settings(tmp), platform_linux)
            with self.assertRaises(SystemExit):
                build.cold_or_incremental(tmp / "r", True)
            self.assertEqual(build.cold_or_incremental(tmp / "r", False), "yes")
            build = core.Build(settings(tmp, incremental=True), platform_linux)
            self.assertEqual(build.cold_or_incremental(tmp / "r", True), "incremental")
            earlier = tmp / "logs" / "full-release-20261210-100000.receipt.txt"
            earlier.write_text(f"output: {tmp / 'r'}   log: x\n   cold: yes\nresult: OK\n", encoding="utf-8")
            receipt = receipts.Receipt(tmp / "logs" / "full-release-20261210-110000.receipt.txt", tmp / "logs" / "x.log")
            receipt.add(f"output: {tmp / 'r'}   log: x", "platform: linux x86_64   mode: release   cold: incremental", "result: OK")
            build.note_base(receipt, "incremental", "full-release-*.receipt.txt", tmp / "r")
            self.assertIn(f"its receipt here: {earlier}", receipt.path.read_text(encoding="utf-8"))
            self.assertEqual(build.cold_receipt("release"), receipt.path)   # the newest full build is the base now

    def test_the_bundle_of_this_build_is_found_by_its_editor_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            build = core.Build(settings(tmp), platform_linux)
            out = tmp / "r"
            native = build.engine_bin(out, "debug") / "godot"
            native.parent.mkdir(parents=True)
            native.write_bytes(b"new editor")
            for name, data in (("aaa", b"old editor"), ("bbb", b"new editor")):
                editor = build.managed(out, "debug") / "editor" / name / "bin" / "godot"
                editor.parent.mkdir(parents=True)
                editor.write_bytes(data)
            self.assertEqual(len(build.bundles(out, "debug")), 2)
            self.assertEqual([p.parent.parent.name for p in build.current_bundles(out, "debug")], ["bbb"])

    def test_a_stage_left_open_is_marked_interrupted_at_the_next_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = Path(tmp) / "s.txt"
            summary.write_text("BUILD linux t stage all started x\n== release: started 10:00:00\nSTAGE RELEASE DONE r\n"
                               "== release-addons: started 10:05:00\n", encoding="utf-8")
            self.assertEqual(core.close_open_stage(summary), "release-addons")
            last = summary.read_text(encoding="utf-8").splitlines()[-1]
            self.assertTrue(last.startswith("STAGE RELEASE ADDONS INTERRUPTED (found open at "))
            self.assertIsNone(core.close_open_stage(summary))   # closed once: nothing more is written

    def test_a_stopped_stage_writes_interrupted(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "logs").mkdir()
            build = core.Build(settings(tmp), platform_linux)
            summary = tmp / "logs" / "s.txt"

            def stopped(_name):
                raise KeyboardInterrupt
            build.stage = stopped
            with self.assertRaises(KeyboardInterrupt):
                core.run_stage(build, "release", summary)
            self.assertTrue(summary.read_text().splitlines()[-1].startswith("STAGE RELEASE INTERRUPTED"))


class VersionCheckTests(unittest.TestCase):
    MARKER = b"hostfxr_initialize_for_runtime_config"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        self.engine = self.tmp / "src" / "egp-engine"
        self.engine.mkdir(parents=True)
        (self.engine / "version.py").write_text('name = "Enhanced Godot Project"\n', encoding="utf-8")
        self.build = core.Build(settings(self.tmp), FakePlatform(0))

    def commit(self):
        def git(*args):
            command = ["git", "-C", str(self.engine.parent), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                       "-c", "commit.gpgsign=false", *args]
            return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()
        git("init", "-q")
        git("add", "egp-engine/version.py")
        git("commit", "-q", "-m", "a")
        return git("rev-parse", "HEAD")

    def binary(self, data):
        path = self.tmp / "godot"
        path.write_bytes(data)
        return path

    def test_only_the_name_and_the_source_commit_pass(self):
        head = self.commit()
        csharp = self.binary(b"x" + self.MARKER + b"y")
        good = f"Enhanced Godot Project {head[:9]}"
        self.assertTrue(self.build.version_ok(good, csharp))
        for wrong in ("", "Enhanced Godot Project ", "Enhanced Godot Project 000000000", good[:-1],
                      f"Enhanced Godot Project {head}", "4.9.dev.mono.custom_build"):
            self.assertFalse(self.build.version_ok(wrong, csharp), wrong)

    def test_a_source_without_a_commit_passes_nothing(self):
        self.assertIsNone(self.build.expected_version())
        self.assertFalse(self.build.version_ok("Enhanced Godot Project ", self.binary(self.MARKER)))

    def test_a_build_without_csharp_fails(self):
        head = self.commit()
        self.assertFalse(self.build.version_ok(f"Enhanced Godot Project {head[:9]}", self.binary(b"no host")))

    def test_the_csharp_marker_is_found_across_read_blocks(self):
        self.assertTrue(core.Build.csharp_build(self.binary(bytes((1 << 20) - 5) + self.MARKER)))


class WarningTests(unittest.TestCase):
    def test_distinct_warnings_are_counted_with_roots_cut(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "x.log"
            log.write_text("\n".join([
                "/work/src-r2/EGP/egp-gde/a.cpp:48:39: warning: ignoring returned value [-Wunused-result]",
                "/other/tree/egp-gde/a.cpp:48:39: warning: ignoring returned value [-Wunused-result]",
                "C:\\e\\src\\egp-gde\\a.cpp(102): warning C4834: discarding return value",
                "/work/out/r2c-debug/build/linux/x86_64/debug/engine/source/./core/a.h:1:2: warning: x",
                "C:\\x\\App.cs(3,4): warning CS8618: field [C:\\x\\App.csproj]",
                "   WARN  output location",
                "\x1b[33mwarning: add -v for getting more warnings ..\x1b[0m",
                "PREFLIGHT OK (0 failed, 1 warnings)",
                "cc -Wall -Wno-unused -c a.cpp",
                ]) + "\n", encoding="utf-8")
            counts = receipts.warning_lines(log, ["/work/src-r2/EGP", "/other/tree", "C:\\e\\src", "C:\\x"])
            self.assertEqual(counts["egp-gde/a.cpp:48:39: warning: ignoring returned value [-Wunused-result]"], 2)
            self.assertIn("egp-gde/a.cpp(102): warning C4834: discarding return value", counts)
            self.assertIn("egp-engine/core/a.h:1:2: warning: x", counts)
            self.assertIn("App.cs(3,4): warning CS8618: field", counts)
            self.assertEqual(len(counts), 6)
            distinct, listing = receipts.write_warnings(log, ["/work/src-r2/EGP", "/other/tree"])
            self.assertEqual(distinct, len(receipts.warning_lines(log, ["/work/src-r2/EGP", "/other/tree"])))
            self.assertTrue(listing.read_text(encoding="utf-8").startswith("     2  egp-gde/a.cpp:48:39"))

    def test_tool_logs_inside_the_output_root_are_counted_per_stage(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "logs").mkdir()
            build = core.Build(settings(tmp), platform_linux)
            managed = Path(build.roots["release"]) / ".egp-data/build/xmake/linux/x86_64/release/managed/logs"
            managed.mkdir(parents=True)
            old = managed / "20261210T100000-111111-GodotTools.log"
            old.write_text("Peer.cs(1,1): warning CS8602: old\n", encoding="utf-8")
            # written by an earlier run: present before the stage starts, so not this stage's
            summary = tmp / "logs" / "s.txt"

            def stage(_name):
                (managed / "20261210T110000-222222-mono-glue.log").write_text(
                    "WARNING: Method 'a' conflicts with an already existing method in type 'B' and has been ignored.\n"
                    "Peer.cs(22,59): warning CS8602: Dereference of a possibly null reference. [/x/P.csproj]\n"
                    "Peer.cs(22,59): warning CS8602: Dereference of a possibly null reference. [/x/P.csproj]\n",
                    encoding="utf-8")
                return "proof"
            build.stage = stage
            self.assertEqual(core.run_stage(build, "release", summary), 0)
            self.assertEqual(build.warnings, 2)
            line = next(l for l in summary.read_text().splitlines() if "TOOL LOGS" in l)
            self.assertTrue(line.startswith("WARNINGS RELEASE TOOL LOGS 2 distinct in 1 logs: "))
            listing = Path(line.split(": ", 1)[1]).read_text(encoding="utf-8")
            self.assertIn("     2  mono-glue: Peer.cs(22,59): warning CS8602", listing)
            self.assertNotIn("old", listing)

    def test_xmake_is_asked_for_every_warning(self):
        self.assertEqual(core.Build.SHOW_ALL_WARNINGS, ("-v", "-D"))


class TransportTests(unittest.TestCase):
    def test_a_transport_round_trip_and_its_refusals(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "w" / "stage").mkdir(parents=True)
            (tmp / "w" / "meta" / "templates-windows").mkdir(parents=True)
            (tmp / "w" / "stage" / "a.zip").write_bytes(b"a")
            (tmp / "w" / "meta" / "templates-windows" / "t.exe").write_bytes(b"t")
            (tmp / "r.txt").write_text("result: OK\n")
            tar = tmp / "w.tar"
            names = receipts.write_transport(tar, tmp / "w", ("stage", "meta"), {"receipts/r.txt": tmp / "r.txt"})
            self.assertEqual(names, ["meta/templates-windows/t.exe", "receipts/r.txt", "stage/a.zip"])
            with self.assertRaises(SystemExit):
                receipts.write_transport(tar, tmp / "w", ("stage",), {})   # never over an existing file
            self.assertEqual(receipts.read_transport(tar, tmp / "in"), names)
            self.assertEqual((tmp / "in" / "stage" / "a.zip").read_bytes(), b"a")
            import tarfile
            hand = tmp / "hand.tar"   # made by hand: folder entries, then files
            with tarfile.open(hand, "w") as archive:
                archive.add(str(tmp / "w" / "stage"), arcname="stage")
            Path(f"{hand}.sha256.txt").write_text(f"{receipts.sha256(hand)}  hand.tar\n")
            self.assertEqual(receipts.read_transport(hand, tmp / "hand"), ["stage/a.zip"])
            link = tmp / "link.tar"
            with tarfile.open(link, "w") as archive:
                entry = tarfile.TarInfo("stage/evil")
                entry.type, entry.linkname = tarfile.SYMTYPE, "/etc/passwd"
                archive.addfile(entry)
            Path(f"{link}.sha256.txt").write_text(f"{receipts.sha256(link)}  link.tar\n")
            with self.assertRaises(ValueError):
                receipts.read_transport(link, tmp / "link")
            Path(f"{tar}.sha256.txt").write_text("0" * 64 + "  w.tar\n")
            with self.assertRaises(ValueError):
                receipts.read_transport(tar, tmp / "in2")

    def test_release_set_refuses_without_its_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "logs").mkdir()
            build = core.Build(settings(tmp), platform_linux)
            summary = tmp / "logs" / "s.txt"
            self.assertEqual(core.run_stage(build, "release-set", summary), 1)
            self.assertIn("STAGE RELEASE SET FAILED not started: release-set needs", summary.read_text())


if __name__ == "__main__":
    unittest.main()
