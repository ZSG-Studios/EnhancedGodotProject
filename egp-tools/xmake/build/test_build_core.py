"""Tests for the parts of the build driver that need no build: python -B egp-tools/xmake/build/test_build_core.py"""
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
                 "bundle_arguments", "test_binaries", "link_test_data", "tool_versions", "memory_bytes",
                 "extra_stages"]


def settings(tmp, **more):
    values = dict(src=str(tmp / "src"), logs=str(tmp / "logs"), out_release=str(tmp / "r"), out_debug=str(tmp / "d"),
                  jobs=None, path_prepend=None, dotnet_root=None, vcvars=None, git="git", preflight=None,
                  ignore_dirty=None, warnings_target=None, pkg=None, release_tools=None, release_version=None, name="t")
    values.update(more)
    return types.SimpleNamespace(**values)


class FakePlatform:
    NAME, ARCH = "linux", "x86_64"

    def __init__(self, memory):
        self.memory = memory

    def memory_bytes(self):
        return self.memory


class AdapterTests(unittest.TestCase):
    def test_both_adapters_provide_the_same_interface(self):
        for module in (platform_linux, platform_windows):
            for name in ADAPTER_NAMES:
                self.assertTrue(hasattr(module, name), f"{module.__name__} lacks {name}")
            public = sorted(n for n in vars(module) if not n.startswith("_") and n in ADAPTER_NAMES)
            self.assertEqual(public, sorted(ADAPTER_NAMES))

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


class SummaryTests(unittest.TestCase):
    def test_refused_stage_writes_a_failed_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "logs").mkdir()
            (tmp / "r").mkdir()  # the release root exists, so the cold build is refused before anything runs
            build = core.Build(settings(tmp), platform_linux)
            summary = tmp / "logs" / "s.txt"
            self.assertEqual(core.run_stage(build, "release", summary), 1)
            lines = summary.read_text().splitlines()
            self.assertTrue(lines[0].startswith("== release: started"))
            self.assertTrue(lines[-1].startswith("STAGE RELEASE FAILED not started: cold build refused"))


if __name__ == "__main__":
    unittest.main()
