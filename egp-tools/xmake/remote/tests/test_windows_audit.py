"""Legacy route retirement controls; run on dev-server, without compilers or SSH."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

REMOTE = Path(os.environ.get('EGP_WINDOWS_AUDIT_REMOTE', Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(REMOTE))
spec = importlib.util.spec_from_file_location('audit_windows_controller', REMOTE / 'windows.py')
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)


class WindowsRetirementTests(unittest.TestCase):
    def test_programmatic_build_refuses_before_input_or_lease_writes(self):
        for configure in (False, True):
            r = object.__new__(w.Remote)
            r.ssh_host = 'dev-server'
            r.args = argparse.Namespace(engine_target='editor', engine_tests=False,
                mode='debug', target='egp-engine', memory_admission=True, jobs='auto')
            r.check_job_capacity = Mock(return_value={'effective_jobs': 32})
            r.staged = Mock(return_value={'verified_engine_files': 1})
            r.project = Mock(side_effect=AssertionError('competing writer reached shared graph'))
            r.resource_setup = Mock(side_effect=AssertionError('competing writer reached capped wrappers'))
            with self.subTest(configure=configure), self.assertRaisesRegex(ValueError, 'retired'):
                r.compile(configure)
            r.check_job_capacity.assert_not_called()
            r.staged.assert_not_called()
            r.project.assert_not_called()
            r.resource_setup.assert_not_called()

    def test_cli_legacy_compile_refuses_without_creating_receipts(self):
        for action in ('configure', 'build'):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as root:
                env = dict(os.environ, PATH='')  # even the predecessor cannot find SSH
                bootstrap = "import runpy,sys;sys.path.insert(0," + repr(str(REMOTE)) + ");sys.argv=sys.argv[1:];runpy.run_path(sys.argv[0],run_name='__main__')"
                result = subprocess.run([sys.executable, '-I', '-B', '-c', bootstrap, str(REMOTE / 'windows.py'),
                    action, '--root', root, '--remote-workspace', 'C:/isolated-audit-source',
                    '--ssh-host', 'dev-laptop-win', '--ssh-config', str(Path(root) / 'absent-config')],
                    env=env, capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn('retired', result.stderr)
                self.assertNotIn('Traceback', result.stderr)
                self.assertEqual(list(Path(root).iterdir()), [], 'refused CLI created mutable receipts')

    def test_laptop_mutable_staging_refused_before_any_write(self):
        for action in ('bootstrap', 'stage', 'stage-duckdb'):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as root:
                args = argparse.Namespace(action=action, owner='EGP-AUDIT-PIPELINE',
                    ssh_host='dev-laptop-win', ssh_config=Path(root) / 'absent', root=Path(root),
                    remote_workspace='C:/isolated-audit-source', output_root=None)
                with self.assertRaisesRegex(ValueError, 'GPU-only'):
                    w.Remote(args)
                self.assertEqual(list(Path(root).iterdir()), [])

    def test_capped_helper_cli_init_refused_without_run_directory(self):
        with tempfile.TemporaryDirectory() as root:
            run = Path(root) / 'new-run'
            result = subprocess.run([sys.executable, '-I', '-B', str(REMOTE / 'windows_resource.py'),
                'init', '--run', str(run)], capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 125, result.stderr)
            self.assertIn('retired', result.stderr)
            self.assertFalse(run.exists())

    def test_existing_helper_finish_is_readonly(self):
        with tempfile.TemporaryDirectory() as root:
            run = Path(root)
            raw = json.dumps({'active': {}, 'ready': False, 'receipts': []})
            state = run / 'state.json'
            state.write_text(raw)
            before = state.stat().st_mtime_ns
            result = subprocess.run([sys.executable, '-I', '-B', str(REMOTE / 'windows_resource.py'),
                'finish', '--run', str(run)], capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)['receipts'], [])
            self.assertEqual(state.read_text(), raw)
            self.assertEqual(state.stat().st_mtime_ns, before)


if __name__ == '__main__':
    unittest.main()
