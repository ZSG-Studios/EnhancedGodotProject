"""Run the fixed portable registration and link inventory suite."""

from collections import Counter
import sys
import unittest

from test_native_generation_suite import TrackedResult
from test_native_source_suite import iter_cases, load_module_suite


MODULES = (
    ("test_native_registration_plan", 5),
    ("test_native_link_plan", 5),
    ("test_native_link_flow", 3),
    ("test_native_registration_source", 2),
)


def collect_suite():
    names = [name for name, _ in MODULES]
    if not names or len(names) != len(set(names)):
        raise ValueError("native link suite requires distinct, nonempty modules")

    suite = unittest.TestSuite()
    for name, count in MODULES:
        module_suite = load_module_suite(name)
        found = module_suite.countTestCases()
        if found != count:
            raise ValueError(f"{name} collected {found} cases, expected {count}")
        suite.addTest(module_suite)

    expected = Counter(case.id() for case in iter_cases(suite))
    if not expected or any(count != 1 for count in expected.values()):
        raise ValueError("native link suite requires distinct, nonempty test IDs")
    return suite, expected


def main():
    sys.dont_write_bytecode = True
    try:
        suite, expected = collect_suite()
    except Exception as error:
        print(f"Native link suite: PREFLIGHT ERROR ({type(error).__name__}: {error}); "
              "0 cases started", file=sys.stderr)
        return 1

    result = unittest.TextTestRunner(verbosity=2, resultclass=TrackedResult).run(suite)
    matched = result.testsRun == len(expected) and result.started == expected
    if not matched:
        print(f"Execution counts differ: missing={list((expected - result.started).elements())}, "
              f"unexpected={list((result.started - expected).elements())}", file=sys.stderr)

    passed = matched and result.wasSuccessful() and not result.skipped and not result.expectedFailures
    print(f"Native link suite: {'PASS' if passed else 'INCOMPLETE OR FAILED'}, "
          f"{result.testsRun}/{len(expected)} cases started, {len(result.skipped)} skipped",
          file=sys.stderr)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
