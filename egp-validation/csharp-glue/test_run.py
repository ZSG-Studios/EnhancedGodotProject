#!/usr/bin/env python3
"""Tests for the csharp-glue verdicts on one start. They start no editor."""
import importlib.util
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

spec = importlib.util.spec_from_file_location('csharp_glue_run', HERE / 'run.py')
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)


def log(failed=(), missing=(), count=True):
    """A run's output: every check passes except those named in failed; missing ones print nothing."""
    lines = ['Godot Engine', 'EGP_GLUE culture en-US']
    for name in run.CHECKS:
        if name in missing:
            continue
        lines.append('EGP_GLUE FAIL %s: InvalidOperationException: expected 1, got -1' % name if name in failed
                     else 'EGP_GLUE PASS %s' % name)
    if count:
        lines.append('EGP_GLUE checks=%d failed=%d' % (len(run.CHECKS), len(failed)))
    return '\n'.join(lines) + '\n'


class Verdict(unittest.TestCase):
    def clean(self, code, text):
        return run.run_problems(code, text, run.results(text))

    def test_every_check_passes(self):
        self.assertEqual([k for k, v in run.results(log()).items() if v], [])
        self.assertEqual(self.clean(0, log()), [])

    def test_failed_check_is_named_with_its_reason(self):
        verdicts = run.results(log(failed=('casecmp-engine-tr-TR',)))
        self.assertEqual(verdicts['casecmp-engine-tr-TR'], 'InvalidOperationException: expected 1, got -1')
        self.assertEqual([k for k, v in verdicts.items() if v], ['casecmp-engine-tr-TR'])

    def test_failed_check_expects_exit_1(self):
        text = log(failed=('md5-abc',))
        self.assertEqual(self.clean(1, text), [])
        self.assertEqual(self.clean(0, text), ['exit 0, expected 1'])

    def test_missing_line_fails_that_check(self):
        verdicts = run.results(log(missing=('dictionary-derived-dispose',)))
        self.assertEqual(verdicts['dictionary-derived-dispose'], 'no result line')

    def test_missing_count_line_fails_only_the_clean_exit(self):
        text = log(count=False)
        self.assertEqual([k for k, v in run.results(text).items() if v], [])
        self.assertEqual(self.clean(0, text), ['count line missing, expected checks=%d failed=0' % len(run.CHECKS)])

    def test_wrong_count_line_fails_the_clean_exit(self):
        text = log().replace('failed=0', 'failed=2')
        self.assertEqual(self.clean(0, text), ['count line checks=%d failed=2, expected checks=%d failed=0'
                                               % (len(run.CHECKS), len(run.CHECKS))])

    def test_error_line_fails_the_start(self):
        self.assertEqual(self.clean(0, log() + 'ERROR: something\n'), ['1 ERROR line(s)'])

    def test_unknown_names_are_ignored(self):
        verdicts = run.results(log() + 'EGP_GLUE FAIL not-a-check: x\n')
        self.assertNotIn('not-a-check', verdicts)
        self.assertEqual([k for k, v in verdicts.items() if v], [])


if __name__ == '__main__':
    unittest.main()
