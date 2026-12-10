#!/usr/bin/env python3
"""Tests for the jolt-determinism verdict on one start and the per-step compare. They start no editor."""
import importlib.util
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run = load('jolt_determinism_run', 'run.py')
compare = load('jolt_determinism_compare', 'compare.py')

SCENES = ['2d-stack', '2d-joints', '2d-areas', '3d-stack', '3d-joints', '3d-areas']


def hashes(steps=3, seed=1729, change=None):
    """A well-formed file; change=(step, name, value) puts one other value in."""
    lines = ['EGP_JOLT_DET_FILE version=1 seed=%d steps=%d scenes=%s' % (seed, steps, ','.join(SCENES))]
    for step in range(steps + 1):
        values = {'all': '%016x' % (step + 1)}
        for i, scene in enumerate(SCENES):
            values[scene] = '%016x' % (step * 100 + i)
            values[scene + '-jolt'] = '%016x' % (step * 1000 + i)
        if change and change[0] == step:
            values[change[1]] = change[2]
        lines.append('step=%d ' % step + ' '.join('%s=%s' % kv for kv in values.items()))
    return '\n'.join(lines) + '\n'


GOOD_LOG = 'Godot Engine\nEGP_JOLT_DET seed=1729 steps=600 scenes=6 chain=0123456789abcdef\n'


class Verdict(unittest.TestCase):
    def test_good_run_passes(self):
        self.assertEqual(run.reasons(0, GOOD_LOG, run=True, seed=1729, steps=600), [])

    def test_import_needs_no_result_line(self):
        self.assertEqual(run.reasons(0, '', run=False), [])

    def test_any_error_line_fails(self):
        self.assertEqual(run.reasons(0, GOOD_LOG + 'ERROR: something\n', run=True, seed=1729, steps=600), ['1 ERROR line(s)'])

    def test_fixture_failure_and_wrong_arguments_fail(self):
        failed = 'EGP_JOLT_DET FAIL space_step refused in 3d-joints at step 7\n'
        self.assertEqual(run.reasons(1, failed, run=True, seed=1729, steps=600),
                         ['exit 1', 'FAIL space_step refused in 3d-joints at step 7', 'result line missing'])
        self.assertEqual(run.reasons(0, GOOD_LOG, run=True, seed=1729, steps=300), ['result line missing'])

    def test_fallback_fails(self):
        text = GOOD_LOG + 'WARNING: Falling back to dummy PhysicsServer3D\n'
        self.assertEqual(run.reasons(0, text, run=True, seed=1729, steps=600), ['1 fallback line(s)'])


class Compare(unittest.TestCase):
    def test_equal_files_pass(self):
        ok, line = compare.compare(hashes(), hashes())
        self.assertTrue(ok, line)
        self.assertEqual(line, 'JOLT_DET PASS seed=1729 steps=3 scenes=%s final=%016x' % (','.join(SCENES), 4))

    def test_first_differing_step_is_named(self):
        later = hashes(change=(3, '3d-areas', 'ffffffffffffffff'))
        earlier = hashes(change=(2, '2d-joints-jolt', 'eeeeeeeeeeeeeeee'))
        ok, line = compare.compare(hashes(), later)
        self.assertFalse(ok)
        self.assertEqual(line, 'JOLT_DET FAIL first difference at step 3 of 3: 3d-areas linux=%016x windows=ffffffffffffffff' % 305)
        ok, line = compare.compare(later, earlier)
        self.assertFalse(ok)
        self.assertIn('first difference at step 2 of 3: 2d-joints-jolt', line)

    def test_only_the_combined_hash_differs(self):
        ok, line = compare.compare(hashes(), hashes(change=(0, 'all', 'aaaaaaaaaaaaaaaa')))
        self.assertFalse(ok)
        self.assertIn('first difference at step 0 of 3: all linux=0000000000000001 windows=aaaaaaaaaaaaaaaa', line)

    def test_header_must_match(self):
        ok, line = compare.compare(hashes(seed=1729), hashes(seed=1730))
        self.assertFalse(ok)
        self.assertIn('headers differ', line)
        ok, line = compare.compare(hashes(steps=3), hashes(steps=4))
        self.assertFalse(ok)
        self.assertIn('headers differ', line)

    def test_truncated_or_malformed_file_fails(self):
        short = '\n'.join(hashes().split('\n')[:-2]) + '\n'
        ok, line = compare.compare(hashes(), short)
        self.assertFalse(ok)
        self.assertEqual(line, 'JOLT_DET FAIL windows has 3 step lines, its header says 4 (steps 0 to 3)')
        ok, line = compare.compare(hashes().replace('step=2 ', 'step=5 '), hashes())
        self.assertFalse(ok)
        self.assertIn('linux line 4: expected step 2', line)
        ok, line = compare.compare(hashes(), hashes().replace(' 3d-areas-jolt=', ' 3d-areas-jolt=x'))
        self.assertFalse(ok)
        self.assertIn('windows line 2 is malformed', line)
        ok, line = compare.compare('', hashes())
        self.assertEqual(line, 'JOLT_DET FAIL linux is empty')

    def test_missing_scene_fails(self):
        dropped = '\n'.join(' '.join(w for w in l.split(' ') if not w.startswith('3d-areas-jolt=')) for l in hashes().split('\n'))
        ok, line = compare.compare(hashes(), dropped)
        self.assertFalse(ok)
        self.assertIn('windows line 2: expected step 0 with all', line)


if __name__ == '__main__':
    unittest.main()
