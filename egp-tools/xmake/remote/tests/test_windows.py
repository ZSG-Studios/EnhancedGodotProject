"""Offline parser/capacity/command checks; no SSH or compiler is launched."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

REMOTE = Path(__file__).resolve().parents[1]
ROOT = REMOTE.parents[2]
sys.path.insert(0, str(REMOTE))
spec = importlib.util.spec_from_file_location('remote_controller_under_test', REMOTE / 'windows.py')
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)

def parsed(extra=()):
    class Stop(Exception): pass
    seen = {}
    def capture(args):
        seen['args'] = args
        raise Stop()
    argv = ['windows.py', 'configure', '--remote-workspace', r'C:\isolated', '--ssh-host', 'test-alias', '--ssh-config', '/not-read/config', *extra]
    with patch.object(sys, 'argv', argv), patch.object(w, 'Remote', side_effect=capture), contextlib.redirect_stderr(io.StringIO()):
        try: w.main()
        except Stop: return seen['args']
    raise AssertionError('parser did not stop before Remote construction')

def remote(jobs, identity):
    r = object.__new__(w.Remote)
    r.args = parsed(['--jobs', str(jobs)])
    r.ssh_host = 'dev-server'
    r.ps = Mock(return_value=json.dumps(identity))
    return r

class RemoteTests(unittest.TestCase):
    def test_default_and_explicit_auto(self):
        self.assertEqual(parsed().jobs, 'auto')
        self.assertEqual(parsed(['--jobs', 'auto']).jobs, 'auto')
    def test_explicit_count_range(self):
        for jobs in range(1, 33):
            with self.subTest(jobs=jobs): self.assertEqual(parsed(['--jobs', str(jobs)]).jobs, jobs)
    def test_invalid_cli_counts(self):
        for jobs in ('0', '33', '-1', '1.5', 'AUTO', 'bad', ''):
            with self.subTest(jobs=jobs), self.assertRaises(SystemExit) as error: parsed(['--jobs', jobs])
            self.assertEqual(error.exception.code, 2)
    def test_readonly_native_capacity_resolution(self):
        # A capacity observation does not authorize desktop compilation or CPU tests.
        for cores, product in ((16, 1), (32, 2), (32, 3)):
            with self.subTest(cores=cores, product=product):
                r = remote('auto', dict(product_type=product, logical_processors=cores))
                self.assertEqual(r.check_job_capacity()['effective_jobs'], cores)
                r.ps.assert_called_once()
    def test_small_explicit_counts_need_no_extended_probe(self):
        for jobs in (1, 16):
            r = remote(jobs, None)
            self.assertFalse(r.check_job_capacity()['extended_server_check'])
            r.ps.assert_not_called()
    def test_invalid_auto_rejected_before_side_effects(self):
        invalid = [dict(product_type=1, logical_processors=32), dict(product_type=3, logical_processors=64), dict(product_type=3, logical_processors=0), dict(product_type=0, logical_processors=16), dict(product_type='3', logical_processors=16), dict(product_type=3, logical_processors='16'), dict(product_type=3, logical_processors=True), dict(product_type=True, logical_processors=16), {}, None, []]
        for identity in invalid:
            for configure in (False, True):
                with self.subTest(identity=identity, configure=configure):
                    r = remote('auto', identity)
                    r.project = Mock(side_effect=AssertionError('project mutation'))
                    r.resource_setup = Mock(side_effect=AssertionError('resource mutation'))
                    r.staged = Mock(side_effect=AssertionError('source access'))
                    with self.assertRaises(ValueError): r.compile(configure)
                    r.project.assert_not_called(); r.resource_setup.assert_not_called(); r.staged.assert_not_called()
    def test_invalid_extended_explicit_capacity(self):
        for identity in (dict(product_type=1, logical_processors=64), dict(product_type=3, logical_processors=31)):
            with self.subTest(identity=identity), self.assertRaises(ValueError): remote(32, identity).check_job_capacity()
    def test_malformed_native_response(self):
        for value in ('', 'broken-json', 'null', '{"product_type":3}'):
            r = remote('auto', None); r.ps.return_value = value
            with self.subTest(value=value), self.assertRaises(ValueError): r.check_job_capacity()
    def test_generated_build_uses_resolved_jobs_and_resource_wrapper(self):
        data = ROOT / '.egp-data/tests/remote-controller-tests'; data.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=data) as tmp:
            r = remote('auto', dict(product_type=3, logical_processors=32)); r.args.memory_admission = True
            r.output_data = r'C:\owned\.egp-data'; r.data = r.output_data; r.run = 'offline-test'; r.owner = 'test-owner'
            r.tool = r'C:\tools\xmake.exe'; r.configdir = r'C:\owned\.egp-data\config'; r.project_file = r'C:\source\xmake.lua'; r.logs = Path(tmp)
            r.staged = Mock(return_value=dict(verified_engine_files=1, snapshot_root=r'C:\source'))
            r.project = Mock(return_value=r'C:\source')
            r.resource_setup = Mock(return_value=(r'C:\owned\.egp-data\resource', r'C:\owned\.egp-data\resource\helper.py'))
            captured = {}; r.transfer = lambda path, destination, label: captured.update({label: path.read_bytes()})
            with patch.object(w.subprocess, 'run', side_effect=AssertionError('external process forbidden')), patch.object(w.urllib.request, 'urlopen', side_effect=AssertionError('network forbidden')): r.compile(False)
            command = captured['command'].decode()
            self.assertIn('"-j32" "--linkjobs=1"', command)
            self.assertIn('helper.py" init --run', command); self.assertIn('helper.py" top --run', command)
            self.assertEqual(r.args.jobs, 32); r.resource_setup.assert_called_once()

if __name__ == '__main__': unittest.main()
