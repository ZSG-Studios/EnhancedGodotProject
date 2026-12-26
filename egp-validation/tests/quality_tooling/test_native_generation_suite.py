"""Opt-in offline native generation suite, separate from N0 and native source checks."""

from collections import Counter
import ctypes
import os
import shutil
import subprocess
import sys
import unittest

from test_native_source_suite import iter_cases, load_module_suite, load_sibling


MODULES = (
    "test_native_wayland_inputs",
    "test_native_wayland_helper",
    "test_native_shader_inputs",
    "test_native_shader_generation",
    "test_native_shader_profile",
    "test_native_compression_inputs",
    "test_native_full_generation",
    "test_native_manifest",
)


def manifest_receipt_case():
    # Keep this executable Lua fixture on the explicit suite path.
    class ManifestReceiptTest(unittest.TestCase):
        def test_isolated_lua_receipt(self):
            library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
            executable = shutil.which("lua") or shutil.which("luajit")
            if not library and not executable:
                self.skipTest("No local Lua CLI or EGP_TEST_LUA51_LIBRARY for manifest receipt")
            manifest = load_sibling("test_native_manifest")
            program = manifest.lua_receipt_regression()
            if library:
                wayland = load_sibling("test_native_wayland_helper")
                wayland.run_lua51(ctypes.CDLL(library), program)
            else:
                result = subprocess.run([executable, "-"], input=program, text=True, encoding="utf-8",
                                        capture_output=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("native manifest receipt: PASS", result.stdout)

    return ManifestReceiptTest("test_isolated_lua_receipt")


def collect_suite():
    if not MODULES or len(MODULES) != len(set(MODULES)):
        raise ValueError("generation suite requires a nonempty list of distinct modules")

    n0 = load_sibling("test_n0_suite")
    native = load_sibling("test_native_source_suite")
    owned_elsewhere = set(n0.INTENDED_MODULES) | {module for module, _, _ in n0.REGISTERED} | set(native.MODULES)
    overlap = set(MODULES) & owned_elsewhere
    if overlap:
        raise ValueError(f"generation suite overlaps N0 or native source: {', '.join(sorted(overlap))}")

    suite = unittest.TestSuite()
    for module in MODULES:
        try:
            suite.addTest(load_module_suite(module))
        except Exception as error:
            raise RuntimeError(f"{module}: {error}") from error
    suite.addTest(manifest_receipt_case())
    expected = Counter(case.id() for case in iter_cases(suite))
    if any(count != 1 for count in expected.values()):
        raise ValueError("duplicate generation test ID")
    return suite, expected


class TrackedResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.started = Counter()

    def startTest(self, test):
        super().startTest(test)
        self.started[test.id()] += 1


def main():
    sys.dont_write_bytecode = True
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    try:
        suite, expected = collect_suite()
    except Exception as error:
        print(f"Native generation suite: PREFLIGHT ERROR ({type(error).__name__}: {error}); "
              "0 cases started", file=sys.stderr)
        return 1

    result = unittest.TextTestRunner(verbosity=2, resultclass=TrackedResult).run(suite)
    matched = result.started == expected and result.testsRun == len(expected)
    if not matched:
        print(f"Execution counts differ: missing={list((expected - result.started).elements())}, "
              f"unexpected={list((result.started - expected).elements())}", file=sys.stderr)
    passed = matched and result.wasSuccessful() and not result.skipped and not result.expectedFailures
    print(f"Native generation suite: {'PASS' if passed else 'INCOMPLETE OR FAILED'}, "
          f"{result.testsRun}/{len(expected)} cases started, {len(result.skipped)} skipped", file=sys.stderr)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
