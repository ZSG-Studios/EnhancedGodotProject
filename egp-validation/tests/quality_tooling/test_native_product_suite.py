"""Explicit offline verification of the native product adapters."""

from collections import Counter
from contextlib import redirect_stdout
import ctypes
from io import StringIO
import os
import shutil
import subprocess
import sys
import unittest

from test_native_generation_suite import TrackedResult
from test_native_source_suite import iter_cases, load_module_suite, load_sibling


MODULES = (
    "test_native_product_sources",
    "test_native_product_platform",
    "test_native_product_plan",
    "test_native_product_command",
    "test_native_product_identity",
    "test_native_product_compile",
)
DIRECT_MODULES = ("test_native_product_vendors",)


def direct_suite(library, executable):
    sources = load_sibling("test_native_product_sources")
    vendors = load_sibling("test_native_product_vendors")
    lua_helper = load_sibling("test_native_wayland_helper")

    # Nested so ordinary unittest discovery does not run these opt-in entries.
    class ProductLuaCases(unittest.TestCase):
        def test_source_adapter(self):
            sources.run_direct()

        def test_vendor_adapter(self):
            with redirect_stdout(StringIO()) as out:
                vendors.emit()
            program = out.getvalue()
            if library:
                lua_helper.run_lua51(library, program)
            else:
                result = subprocess.run([executable, "-"], input=program, text=True, encoding="utf-8",
                                        capture_output=True, cwd=vendors.ROOT, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("native product vendor adapter: PASS", result.stdout)

    return unittest.TestLoader().loadTestsFromTestCase(ProductLuaCases)


def collect_suite():
    all_modules = (*MODULES, *DIRECT_MODULES)
    if len(all_modules) != len(set(all_modules)) or not MODULES:
        raise ValueError("native product suite requires distinct modules")
    n0 = load_sibling("test_n0_suite")
    source = load_sibling("test_native_source_suite")
    generation = load_sibling("test_native_generation_suite")
    other = (set(n0.INTENDED_MODULES) | {module for module, _, _ in n0.REGISTERED}
             | set(source.MODULES) | set(generation.MODULES))
    if overlap := set(all_modules) & other:
        raise ValueError(f"native product suite overlaps existing suites: {', '.join(sorted(overlap))}")

    provider = os.environ.get("EGP_TEST_LUA51_LIBRARY")
    executable = shutil.which("lua") or shutil.which("luajit")
    if not provider and not executable:
        raise RuntimeError("unavailable Lua provider: configure EGP_TEST_LUA51_LIBRARY or local lua/luajit")
    library = ctypes.CDLL(provider) if provider else None
    if library:
        load_sibling("test_native_wayland_helper").run_lua51(library, "assert(_VERSION == 'Lua 5.1')")
    else:
        subprocess.run([executable, "-"], input="assert(type(load) == 'function')\n",
                       text=True, encoding="utf-8", check=True, timeout=15)

    suite = unittest.TestSuite(load_module_suite(module) for module in MODULES)
    suite.addTest(direct_suite(library, executable))
    expected = Counter(case.id() for case in iter_cases(suite))
    if any(count != 1 for count in expected.values()):
        raise ValueError("duplicate native product test ID")
    return suite, expected


def main():
    sys.dont_write_bytecode = True
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    try:
        suite, expected = collect_suite()
    except Exception as error:
        print(f"Native product suite: PREFLIGHT ERROR ({type(error).__name__}: {error}); "
              "0 cases started", file=sys.stderr)
        return 1
    result = unittest.TextTestRunner(verbosity=2, resultclass=TrackedResult).run(suite)
    matched = result.started == expected and result.testsRun == len(expected)
    if not matched:
        print(f"Execution counts differ: missing={list((expected - result.started).elements())}, "
              f"unexpected={list((result.started - expected).elements())}", file=sys.stderr)
    passed = matched and result.wasSuccessful() and not result.skipped and not result.expectedFailures
    print(f"Native product suite: {'PASS' if passed else 'INCOMPLETE OR FAILED'}, "
          f"{result.testsRun}/{len(expected)} cases started, {len(result.skipped)} skipped", file=sys.stderr)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
