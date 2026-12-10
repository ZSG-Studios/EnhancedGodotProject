#!/usr/bin/env python3
"""Tests for the include-coupling runner's command rewriting. They start no compiler."""
import importlib.util
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('include_coupling_run', HERE / 'run.py')
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)


class Rewrite(unittest.TestCase):
    def test_gcc_command(self):
        argv = run.split('/usr/bin/g++ -c -I. -DX=1 -o build/a/display_server_include_check.cpp.o source/servers/display/display_server_include_check.cpp')
        out = run.rewrite(argv, '/v/violation.cpp', '/o/violation.o')
        self.assertEqual(out[-1], '/v/violation.cpp')
        self.assertEqual(out[out.index('-o') + 1], '/o/violation.o')
        self.assertEqual(out[:4], ['/usr/bin/g++', '-c', '-I.', '-DX=1'])

    def test_msvc_command(self):
        argv = run.split(r'C:\BT\cl.exe -c /nologo -Isrc /Fobuild\x.obj src\servers\display\display_server_include_check.cpp')
        out = run.rewrite(argv, r'C:\v\violation.cpp', r'C:\o\violation.obj')
        self.assertIn(r'/FoC:\o\violation.obj', out)
        self.assertEqual(out[-1], r'C:\v\violation.cpp')

    def test_refuses_other_or_unplaceable_commands(self):
        with self.assertRaises(ValueError):
            run.rewrite(run.split('g++ -c -o a.o other.cpp'), 'v.cpp', 'o')
        with self.assertRaises(ValueError):
            run.rewrite(run.split('g++ -c servers/display/display_server_include_check.cpp'), 'v.cpp', 'o')

    def test_violation_defines_input_before_the_check(self):
        text = (HERE / 'violation.cpp').read_text(encoding='utf-8')
        self.assertLess(text.index('#include "core/input/input.h"'), text.index('STATIC_ASSERT_INCOMPLETE_TYPE(class, Input);'))


if __name__ == '__main__':
    unittest.main()
