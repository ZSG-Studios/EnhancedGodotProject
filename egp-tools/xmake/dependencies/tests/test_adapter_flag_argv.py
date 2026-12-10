"""Real adapter.arguments -> real runner.main argparse; no vendor/backend execution.

Server: python -B THIS --xmake PINNED_XMAKE [--adapter FROZEN_ADAPTER]
--runner FROZEN_RUNNER [--support-dir RUNNER_IMPORTS] -v
Use the same maintained test against before/fixed adapter files. The predecessor
must fail leading-dash and option-like values; clean/malformed controls stay valid.
Discovery requires EGP_TEST_XMAKE and otherwise skips without launching anything.
"""
import argparse
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
OPTIONS = None


def configuration():
    if OPTIONS is not None:
        return OPTIONS
    return argparse.Namespace(xmake=os.environ.get('EGP_TEST_XMAKE'),
        adapter=Path(os.environ.get('EGP_ADAPTER_SOURCE', HERE.parent / 'adapter.lua')),
        runner=Path(os.environ.get('EGP_VENDOR_RUNNER', HERE.parent / 'runner.py')),
        support_dir=None)


class AdapterFlagArgvTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings = configuration()
        if not cls.settings.xmake:
            raise unittest.SkipTest('Explicit pinned server xmake required; set EGP_TEST_XMAKE or --xmake')
        cls.support = (cls.settings.support_dir or cls.settings.runner.parent).resolve()
        sys.path.insert(0, str(cls.support))
        cls.addClassCleanup(sys.path.remove, str(cls.support))
        spec = importlib.util.spec_from_file_location('flag_argv_runner', cls.settings.runner.resolve())
        cls.runner = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.runner)
        cls.temp = tempfile.TemporaryDirectory(prefix='egp-adapter-flag-argv-')
        cls.addClassCleanup(cls.temp.cleanup)
        argv_file = Path(cls.temp.name) / 'actual-argv.json'
        process = subprocess.run([cls.settings.xmake, 'lua', str(HERE / 'test_adapter_flag_argv.lua'),
            str(cls.settings.adapter.resolve()), str(argv_file)], capture_output=True, text=True, timeout=60)
        if process.returncode:
            cls.temp.cleanup()
            raise AssertionError('Lua adapter argument collection failed: ' + process.stdout + process.stderr)
        cls.rows = json.loads(argv_file.read_text(encoding='utf-8-sig'))
        if len(cls.rows) != 20:
            raise AssertionError('Expected ten actual argument scenarios per supported target platform')

    def parse(self, row):
        captured = []
        stderr = io.StringIO()
        # Execute is the single production side-effect boundary. Everything
        # before it, including argparse and arch/runtime normalization, is real.
        with patch.object(self.runner, 'execute', side_effect=lambda args: captured.append(vars(args).copy())), \
             patch.object(sys, 'argv', [str(self.settings.runner), *row['argv'][1:]]), \
             contextlib.redirect_stderr(stderr):
            try:
                code = self.runner.main()
            except SystemExit as error:
                code = error.code
        return code, captured, stderr.getvalue()

    def assert_valid(self, row):
        code, captured, stderr = self.parse(row)
        self.assertEqual(code, 0, stderr)
        self.assertEqual(len(captured), 1)
        namespace = captured[0]
        self.assertEqual(namespace['library'], 'box2d')
        self.assertEqual(namespace['plat'], row['platform'])
        self.assertEqual(namespace['arch'], 'x86_64')
        self.assertEqual(namespace['root'], '/parser-fixture')
        self.assertEqual(namespace['jobs'], 32)
        self.assertTrue(namespace['plan'])
        self.assertEqual(namespace['runtime'], 'MultiThreaded' if row['platform'] == 'windows'
                         else 'MultiThreaded$<$<CONFIG:Debug>:Debug>')
        for key in ('cflags', 'cxxflags'):
            self.assertEqual(namespace[key], (row['options'] or {}).get(key), 'flag bytes changed across Lua/argparse')
        # The engine's warning set reaches every vendor build, read from egp-engine/xmake/warnings.lua.
        if row['platform'] == 'windows':
            self.assertEqual((namespace['warning_c'], namespace['warning_cxx']), (['/W4'], ['/W4']))
        else:
            for key, only in (('warning_c', '-Wenum-conversion'), ('warning_cxx', '-Wnon-virtual-dtor')):
                self.assertIn('-Wall', namespace[key])
                self.assertIn('-Wextra', namespace[key])
                self.assertIn(only, namespace[key])
            self.assertNotIn('-Wenum-conversion', namespace['warning_cxx'])
        for flags in (namespace['warning_c'], namespace['warning_cxx']):
            self.assertFalse([f for f in flags if f in ('-w', '/w', '/W0') or f.startswith(('-Wno-', '/wd'))])

    def test_clean_and_slash_controls(self):
        for row in self.rows:
            if row['id'] in ('clean', 'slash_flags'):
                with self.subTest(platform=row['platform'], scenario=row['id']):
                    self.assert_valid(row)

    def test_leading_dash_and_option_like_values(self):
        for row in self.rows:
            if row['id'] in ('cflag', 'cxxflag', 'both', 'option_like_values'):
                with self.subTest(platform=row['platform'], scenario=row['id']):
                    self.assert_valid(row)

    def test_spaces_quotes_and_empty_values(self):
        for row in self.rows:
            if row['id'] in ('quoted_space', 'empty'):
                with self.subTest(platform=row['platform'], scenario=row['id']):
                    self.assert_valid(row)

    def test_malformed_options_reject_before_execute(self):
        for row in self.rows:
            if row['reject']:
                with self.subTest(platform=row['platform'], scenario=row['id']):
                    code, captured, stderr = self.parse(row)
                    self.assertEqual(code, 2)
                    self.assertEqual(captured, [])
                    self.assertIn('error:', stderr)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--xmake', required=True)
    parser.add_argument('--adapter', type=Path, default=HERE.parent / 'adapter.lua')
    parser.add_argument('--runner', type=Path, default=HERE.parent / 'runner.py')
    parser.add_argument('--support-dir', type=Path)
    OPTIONS, remaining = parser.parse_known_args()
    unittest.main(argv=[sys.argv[0], *remaining])
