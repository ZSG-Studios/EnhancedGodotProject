#!/usr/bin/env python3
"""Tests for the project C# comparison. Temporary folders only."""
import contextlib
import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('project_cs_run', HERE / 'run.py')
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)


class Compare(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.prefix, self.project = Path(temp.name) / 'prefix', Path(temp.name) / 'project'
        for i in range(run.expected_count()):
            for root in (self.prefix, self.project):
                self.write(root, 'addons/a/csharp/F%d.cs' % i, b'class F;\n')

    def write(self, root, name, data):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(data)

    def check(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = run.main(['--prefix', str(self.prefix), '--project', str(self.project)])
        return code, out.getvalue()

    def assert_fails(self, text):
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn(text, out)

    def test_equal_trees_pass_and_other_files_are_ignored(self):
        self.write(self.project, 'addons/a/csharp/F0.cs.uid', b'uid://x\n')
        n = run.expected_count()
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn('%d of %d passed' % (n, n), out)

    def test_changed_line_end_fails(self):
        self.write(self.project, 'addons/a/csharp/F0.cs', b'class F;\r\n')
        self.assert_fails('F0.cs: bytes differ')

    def test_file_missing_on_either_side_fails(self):
        (self.project / 'addons/a/csharp/F1.cs').unlink()
        self.assert_fails('F1.cs: missing from the project')
        (self.prefix / 'addons/a/csharp/F1.cs').unlink()
        self.assert_fails('files, %d expected' % run.expected_count())
        self.write(self.project, 'addons/a/csharp/Old.cs', b'x')
        self.assert_fails('Old.cs: not in the install prefix')


if __name__ == '__main__':
    result = unittest.main(exit=False, verbosity=0).result
    print('PROJECT_CS_EQUAL_TEST %s (%d run, %d failed)' % ('PASS' if result.wasSuccessful() else 'FAIL', result.testsRun, len(result.failures) + len(result.errors)))
    sys.exit(0 if result.wasSuccessful() else 1)
