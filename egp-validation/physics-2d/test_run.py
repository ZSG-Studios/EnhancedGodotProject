#!/usr/bin/env python3
"""Tests for the physics-2d check's verdict on one start and the cross-platform hash compare. They start no editor."""
import importlib.util
import re
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run = load('physics_2d_run', 'run.py')
compare = load('physics_2d_compare', 'compare_hash.py')

HASH_LINE = 'EGP_PHYSICS_2D_STATE_HASH steps=300 hash=0123456789abcdef\n'
EXPECTED = ''.join('ERROR: %s\n   at: somewhere\n' % m for m in run.EXPECTED_ERRORS)
GOOD = 'PHYS2D_CHECK P1-character flat-floor-on-floor pass\n' + EXPECTED + HASH_LINE + run.SENTINEL + '\n'


class Verdict(unittest.TestCase):
    def test_good_run_passes(self):
        self.assertEqual(run.reasons(0, GOOD, run=True), [])
        self.assertEqual(run.state_hash(GOOD), '0123456789abcdef')

    def test_import_needs_no_expected_errors(self):
        self.assertEqual(run.reasons(0, '', run=False), [])
        self.assertEqual(run.reasons(0, EXPECTED, run=False), ['2 ERROR line(s)'])

    def test_missing_or_extra_expected_error_fails(self):
        first = next(iter(run.EXPECTED_ERRORS))
        self.assertIn('expected ERROR count wrong: ' + first, run.reasons(0, GOOD.replace('ERROR: ' + first, 'x'), run=True))
        doubled = GOOD + 'ERROR: %s\n' % first
        self.assertTrue(any(r.startswith('expected ERROR count wrong') for r in run.reasons(0, doubled, run=True)))

    def test_other_error_fails(self):
        self.assertEqual(run.reasons(0, GOOD + 'ERROR: something else\n', run=True), ['1 ERROR line(s)'])

    def test_failed_check_and_fallback_fail(self):
        text = GOOD.replace(run.SENTINEL, 'EGP_PHYSICS_2D passed=117 failed=1 cases=12') + 'PHYS2D_CHECK P5-ray-and-shape-cast circle-ray-hits FAIL\n'
        self.assertEqual(run.reasons(1, text, run=True), ['exit 1', '1 check(s) failed: P5-ray-and-shape-cast circle-ray-hits',
                                                          'result line missing or not all %d checks passed' % run.CHECKS])
        fallback = 'WARNING: Falling back to dummy PhysicsServer2D; 2D physics functionality will be disabled.\n'
        self.assertIn('1 fallback line(s)', run.reasons(0, fallback + GOOD, run=True))

    def test_missing_hash_fails(self):
        self.assertEqual(run.reasons(0, GOOD.replace(HASH_LINE, ''), run=True), ['state hash line missing'])

    def test_counts_match_the_script(self):
        script = (HERE / 'Physics2DFixture.cs').read_text(encoding='utf-8')
        fixed = len(re.findall(r'\bCheck\("', script)) - 1  # less the unexpected-exception check
        looped = len(re.findall(r'\bCheck\(name \+ ', script))
        shapes = len(re.findall(r'^\s*\("[a-z-]+", (?:Circle|Rect|new \w+Shape2D)', script, re.M))
        self.assertEqual(fixed + looped * shapes, run.CHECKS)
        self.assertEqual(len(re.findall(r'^\s*\("(?:P\d+|T-DET)[^"]*", \w+Case\),', script, re.M)), run.CASES)
        self.assertIn('EGP_PHYSICS_2D passed={passed} failed={failed} cases={cases}', script)
        self.assertIn('EGP_PHYSICS_2D_STATE_HASH steps=300 hash={hash:x16}', script)
        for message in run.EXPECTED_ERRORS:
            self.assertIn('"%s"' % message, script)


class Compare(unittest.TestCase):
    def check(self, linux, windows):
        with tempfile.TemporaryDirectory() as folder:
            a, b = Path(folder) / 'linux.txt', Path(folder) / 'windows.txt'
            a.write_text(linux, encoding='utf-8')
            b.write_text(windows, encoding='utf-8')
            return compare.read_hash(a) is not None and compare.read_hash(a) == compare.read_hash(b)

    def test_equal_and_different(self):
        line = 'EGP_PHYSICS_2D_STATE_HASH 0123456789abcdef\n'
        self.assertTrue(self.check(line, line))
        self.assertFalse(self.check(line, line.replace('f\n', 'e\n')))
        self.assertFalse(self.check('', ''))


if __name__ == '__main__':
    result = unittest.main(exit=False, verbosity=0).result
    print('PHYSICS_2D_VERDICT_TEST %s (%d run, %d failed)' % ('PASS' if result.wasSuccessful() else 'FAIL', result.testsRun, len(result.failures) + len(result.errors)))
