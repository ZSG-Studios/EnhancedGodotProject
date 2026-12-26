"""Run the explicitly scoped native source regressions without native tools."""

from importlib import import_module
from importlib.util import find_spec
import os
from pathlib import Path
import sys
import unittest


HERE = Path(__file__).resolve().parent
MODULES = (
    "test_native_world_graph",
    "test_world_driver_contracts",
    "test_world_receipts",
    "test_shader_capture_cases",
    "test_render_passes",
    "test_shadow_scene",
    "test_scroll_continuity",
    "test_native_generate",
    "test_native_profiles",
    "test_native_core_inputs",
)


def iter_cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from iter_cases(item)
        else:
            yield item


def load_sibling(name):
    source = HERE / f"{name}.py"
    if not source.is_file():
        raise FileNotFoundError(f"required source test file is missing: {source.name}")
    spec = find_spec(name)
    if spec is None or spec.origin is None or Path(spec.origin).resolve() != source:
        raise ImportError(f"{name} did not resolve to its expected sibling file")

    return import_module(name)


def load_module_suite(name):
    module = load_sibling(name)
    loader = unittest.TestLoader()
    discovered = loader.loadTestsFromModule(module)
    if loader.errors:
        raise RuntimeError("\n".join(loader.errors))
    # unittest also discovers TestCase classes imported from other modules.
    cases = [case for case in iter_cases(discovered) if type(case).__module__ == name]
    if not cases:
        raise RuntimeError("no test cases defined by this module")
    ids = {case.id() for case in cases}
    if len(ids) != len(cases):
        raise RuntimeError("duplicate test IDs in this module")
    return unittest.TestSuite(cases)


def main():
    sys.dont_write_bytecode = True
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    if not MODULES or len(MODULES) != len(set(MODULES)):
        print("Native source suite requires a nonempty list of distinct modules", file=sys.stderr)
        return 1

    try:
        n0_modules = load_sibling("test_n0_suite").INTENDED_MODULES
    except Exception as error:
        print(f"Native source suite: PREFLIGHT ERROR checking N0 membership "
              f"({type(error).__name__}: {error}); 0 cases started", file=sys.stderr)
        return 1

    overlap = set(MODULES).intersection(n0_modules)
    if overlap:
        print(f"Native source suite overlaps N0: {', '.join(sorted(overlap))}", file=sys.stderr)
        return 1

    started = 0
    passed_modules = 0
    preflight_errors = 0
    for name in MODULES:
        try:
            suite = load_module_suite(name)
        except Exception as error:
            preflight_errors += 1
            print(f"{name}: PREFLIGHT ERROR ({type(error).__name__}: {error}); "
                  "0 cases started", file=sys.stderr)
            continue

        expected = suite.countTestCases()
        print(f"\n{name}", file=sys.stderr)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        started += result.testsRun
        passed = (result.wasSuccessful() and result.testsRun == expected
                  and not result.skipped and not result.expectedFailures)
        if passed:
            passed_modules += 1
        status = "PASS" if passed else "INCOMPLETE OR FAILED"
        print(f"{name}: {status}, {result.testsRun}/{expected} cases started", file=sys.stderr)

    print(f"\nNative source suite: {passed_modules}/{len(MODULES)} modules passed, "
          f"{started} cases started, {preflight_errors} module preflight errors", file=sys.stderr)
    return 0 if passed_modules == len(MODULES) else 1


if __name__ == "__main__":
    raise SystemExit(main())
