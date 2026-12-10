"""quality_tooling takes its PowerShell only from the caller: no built-in default path, no PATH fallback."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
TOOLING = HERE / 'quality_tooling'
sys.path.insert(0, str(TOOLING))
sys.path.insert(0, str(HERE))


class PowerShellIsRequired(unittest.TestCase):
    def test_run_refuses_without_pwsh(self):
        with tempfile.TemporaryDirectory() as scratch:
            result = subprocess.run([sys.executable, '-B', str(TOOLING / 'run.py'), '--workspace', scratch,
                                     '--output', str(Path(scratch) / 'out'), '--host', str(Path(scratch) / 'host.json')],
                                    capture_output=True, text=True)
            self.assertFalse((Path(scratch) / 'out').exists())
        self.assertEqual(result.returncode, 2)
        self.assertIn('--pwsh', result.stderr)

    def test_sources_name_no_default_powershell(self):
        for name in ('run.py', 'quality_fixtures.py'):
            text = (TOOLING / name).read_text(encoding='utf-8')
            self.assertNotIn('pwsh.exe', text, name)
            self.assertNotIn('C:/EGP', text, name)

    def test_harness_refuses_without_variable(self):
        import quality_fixtures
        with tempfile.TemporaryDirectory() as scratch, mock.patch.object(quality_fixtures, 'require_server', return_value=None), \
                mock.patch.dict(os.environ, {'EGP_QUALITY_WORKSPACE': scratch, 'EGP_QUALITY_OUTPUT': str(Path(scratch) / 'out')}, clear=False):
            os.environ.pop('EGP_QUALITY_PWSH', None)
            with self.assertRaisesRegex(RuntimeError, 'EGP_QUALITY_PWSH is required'):
                quality_fixtures.Harness()

    def test_harness_refuses_relative_path(self):
        import quality_fixtures
        with tempfile.TemporaryDirectory() as scratch, mock.patch.object(quality_fixtures, 'require_server', return_value=None), \
                mock.patch.dict(os.environ, {'EGP_QUALITY_WORKSPACE': scratch, 'EGP_QUALITY_OUTPUT': str(Path(scratch) / 'out'),
                                             'EGP_QUALITY_PWSH': 'pwsh'}, clear=False):
            with self.assertRaisesRegex(RuntimeError, 'no PATH assumption'):
                quality_fixtures.Harness()


if __name__ == '__main__':
    unittest.main()
