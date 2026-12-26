"""Run the portable native object and mirror-inventory tests."""

from collections import Counter
import ctypes
import os
import sys
import unittest

from test_native_generation_suite import TrackedResult
from test_native_source_suite import iter_cases, load_module_suite, load_sibling


MODULES = (
    "test_native_object_plan",
    "test_native_object_inputs",
    "test_native_object_commands",
    "test_native_mirror_inventory",
    "test_native_object_flow",
)


DIRECT_MODULES = ("test_native_mirror_headers",)


def load_mirror_headers_suite():
    emitter = load_sibling(DIRECT_MODULES[0])
    lua_helper = load_sibling("test_native_wayland_helper")

    class MirrorHeaderLuaCase(unittest.TestCase):
        def test_mirror_headers(self):
            library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
            if not library:
                self.skipTest("Requires the existing in-process EGP_TEST_LUA51_LIBRARY")
            lua_helper.run_lua51(ctypes.CDLL(library), emitter.lua_program())

    return unittest.TestSuite([MirrorHeaderLuaCase("test_mirror_headers")])


def collect_suite():
    all_modules = (*MODULES, *DIRECT_MODULES)
    if not MODULES or len(all_modules) != len(set(all_modules)):
        raise ValueError("native object suite requires distinct modules")

    n0 = load_sibling("test_n0_suite")
    source = load_sibling("test_native_source_suite")
    generation = load_sibling("test_native_generation_suite")
    product = load_sibling("test_native_product_suite")
    other = (
        set(n0.INTENDED_MODULES) | {module for module, _, _ in n0.REGISTERED}
        | set(source.MODULES) | set(generation.MODULES)
        | set(product.MODULES) | set(product.DIRECT_MODULES)
    )
    if overlap := set(all_modules) & other:
        raise ValueError(f"native object suite overlaps existing suites: {', '.join(sorted(overlap))}")

    suite = unittest.TestSuite(load_module_suite(module) for module in MODULES)
    suite.addTest(load_mirror_headers_suite())
    expected = Counter(case.id() for case in iter_cases(suite))
    if not expected or any(count != 1 for count in expected.values()):
        raise ValueError("native object suite requires distinct, nonempty test IDs")
    return suite, expected


def main():
    sys.dont_write_bytecode = True
    try:
        suite, expected = collect_suite()
    except Exception as error:
        print(f"Native object suite: PREFLIGHT ERROR ({type(error).__name__}: {error}); "
              "0 cases started", file=sys.stderr)
        return 1

    result = unittest.TextTestRunner(verbosity=2, resultclass=TrackedResult).run(suite)
    matched = result.testsRun == len(expected) and result.started == expected
    if not matched:
        print(f"Execution counts differ: missing={list((expected - result.started).elements())}, "
              f"unexpected={list((result.started - expected).elements())}", file=sys.stderr)

    passed = matched and result.wasSuccessful() and not result.skipped and not result.expectedFailures
    print(f"Native object suite: {'PASS' if passed else 'INCOMPLETE OR FAILED'}, "
          f"{result.testsRun}/{len(expected)} cases started, {len(result.skipped)} skipped",
          file=sys.stderr)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
