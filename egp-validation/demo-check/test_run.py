#!/usr/bin/env python3
"""Tests for the demo check's verdict on one role and its staging of the smoke code. They start no editor."""
import importlib.util
import sys
import tempfile
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('demo_check_run', HERE / 'run.py')
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)


def log(row, checks, status='passed', role=None):
    lines = ['[PASS] check %d' % i for i in range(checks)]
    lines.append('EGP_DEMO_RESULT {"status":"%s","role":"%s"}' % (status, role or run.ROLES[row]))
    return '\n'.join(lines) + '\n'


class Verdict(unittest.TestCase):
    def test_counts_come_from_the_data_file(self):
        self.assertEqual(run.expected_counts(), {'demo-solo': 22, 'demo-dedicated': 6, 'demo-client': 15})

    def test_clean_role_passes(self):
        for row, n in run.expected_counts().items():
            self.assertEqual(run.judge(row, 0, log(row, n), n), (n, []))

    def test_each_broken_thing_fails(self):
        good = log('demo-client', 15)
        for code, text in (
                (1, good), (124, good),
                (0, log('demo-client', 14)), (0, log('demo-client', 16)),
                (0, log('demo-client', 15, status='failed')),
                (0, log('demo-client', 15, role='authority')),
                (0, good + 'ERROR: something\n'), (0, good + 'SCRIPT ERROR: something\n'),
                (0, good + '[PASS] check 0\n'),
                (0, good.split('EGP_DEMO_RESULT')[0])):
            self.assertTrue(run.judge('demo-client', code, text, 15)[1], (code, text[-80:]))


class Stage(unittest.TestCase):
    def test_wiring_applies_to_the_committed_demo_even_inside_a_repository(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / 'project'
            project.mkdir()
            self.assertEqual(run.stage(types.SimpleNamespace(project=project)), '')
            self.assertIn('StartConfiguredSmoke();', (project / 'demos/egp_demo/EgpDemo.cs').read_text(encoding='utf-8'))

    def test_missing_wiring_is_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / 'project'
            project.mkdir()
            real = run.subprocess.run
            self.addCleanup(setattr, run.subprocess, 'run', real)
            run.subprocess.run = lambda *a, **k: types.SimpleNamespace(returncode=0, stderr='Skipped patch')
            self.assertIn('smoke wiring not applied', run.stage(types.SimpleNamespace(project=project)))


if __name__ == '__main__':
    result = unittest.main(exit=False, verbosity=0).result
    print('DEMO_CHECK_VERDICT_TEST %s (%d run, %d failed)' % ('PASS' if result.wasSuccessful() else 'FAIL', result.testsRun, len(result.failures) + len(result.errors)))
    sys.exit(0 if result.wasSuccessful() else 1)
