#!/usr/bin/env python3
"""Tests for the Box default physics check's verdict on one start. They start no editor."""
import importlib.util
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('box_default_run', HERE / 'run.py')
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)

FALLBACK = 'WARNING: Falling back to dummy PhysicsServer2D; 2D physics functionality will be disabled.\n'


class Verdict(unittest.TestCase):
    def test_box_on_both_servers_passes(self):
        self.assertEqual(run.reasons(0, 'BOX_DEFAULT_CHECK x pass\n' + run.SENTINEL + '\n', run=True), [])

    def test_fallback_line_fails_import_and_run(self):
        self.assertEqual(run.reasons(0, FALLBACK, run=False), ['1 fallback line(s)'])
        self.assertIn('1 fallback line(s)', run.reasons(0, FALLBACK + run.SENTINEL, run=True))

    def test_dummy_or_missing_result_fails(self):
        dummy = 'EGP_BOX_DEFAULT_PHYSICS server2d=PhysicsServer2DDummy server3d=Box3DPhysicsServer3D passed=3 failed=1\n'
        self.assertEqual(run.reasons(1, dummy, run=True), ['exit 1', 'result line missing or not Box on both servers'])
        self.assertEqual(run.reasons(0, '', run=True), ['result line missing or not Box on both servers'])

    def test_error_line_fails(self):
        self.assertEqual(run.reasons(0, run.SENTINEL + '\nERROR: something\n', run=True), ['1 ERROR line(s)'])

    def test_sentinel_matches_the_script(self):
        script = (HERE / 'BoxDefaultPhysics.cs').read_text(encoding='utf-8')
        self.assertIn('EGP_BOX_DEFAULT_PHYSICS server2d={server2D} server3d={server3D} passed={passed} failed={failed}', script)
        self.assertEqual(script.count('Check("'), 4)


if __name__ == '__main__':
    result = unittest.main(exit=False, verbosity=0).result
    print('BOX_DEFAULT_VERDICT_TEST %s (%d run, %d failed)' % ('PASS' if result.wasSuccessful() else 'FAIL', result.testsRun, len(result.failures) + len(result.errors)))
    sys.exit(0 if result.wasSuccessful() else 1)
