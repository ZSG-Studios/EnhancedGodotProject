#!/usr/bin/env python3
"""Tests for the quit-crash check's verdict on one run. They start no editor."""
import importlib.util
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('quit_crash_run', HERE / 'run.py')
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)

READY = 'EGP_QUIT_CHECK_READY mode=%s held=4000\n'
LEAK = 'ERROR: Leaked unsafe reference to object: ():<Gradient#-9223371738471973637>\n   at: finalize (modules/mono/csharp_script.cpp:187)\n'


class Verdict(unittest.TestCase):
    def test_clean_run_passes(self):
        text = 'WARNING: dummy physics\n' + READY % 'collect'
        self.assertEqual(run.reasons('collect', 0, text), [])

    def test_one_leaked_reference_fails_a_clean_mode(self):
        self.assertEqual(run.reasons('latenative', 0, READY % 'latenative' + LEAK), ['1 ERROR line(s)'])

    def test_any_other_error_line_fails_every_mode(self):
        other = 'ERROR: Condition "x" is true.\n'
        for mode in run.MODES + run.MEASURING_MODES:
            self.assertEqual(run.reasons(mode, 0, READY % mode + other), ['1 ERROR line(s)'], mode)

    def test_measuring_mode_counts_but_does_not_judge_leaked_references(self):
        mode = run.MEASURING_MODES[0]
        self.assertEqual(run.reasons(mode, 0, READY % mode + LEAK * 9000), [])
        self.assertEqual(run.reasons(mode, 0, READY % mode + LEAK + 'ERROR: something else\n'), ['1 ERROR line(s)'])

    def test_exit_code_crash_line_and_missing_ready_line_fail(self):
        self.assertEqual(run.reasons('collect', 3, READY % 'collect'), ['exit 3'])
        self.assertEqual(run.reasons('collect', 0, READY % 'collect' + 'FATAL: Condition "!rc_owner" is true.\n'), ['crash or binding-lifetime line'])
        self.assertEqual(run.reasons('collect', 0, READY % 'dispose'), ['ready line missing'])
        mode = run.MEASURING_MODES[0]
        self.assertEqual(run.reasons(mode, 0, READY % mode + LEAK + 'Program crashed with signal 11\n'), ['crash or binding-lifetime line'])

    def test_word_error_inside_a_line_is_not_an_error_line(self):
        self.assertEqual(run.reasons('collect', 0, 'Build succeeded. 0 Error(s)\nno ERROR here: text\n' + READY % 'collect'), [])


if __name__ == '__main__':
    result = unittest.main(exit=False, verbosity=0).result
    print('QUIT_CRASH_VERDICT_TEST %s (%d run, %d failed)' % ('PASS' if result.wasSuccessful() else 'FAIL', result.testsRun, len(result.failures) + len(result.errors)))
    sys.exit(0 if result.wasSuccessful() else 1)
