"""Small server-side custody regressions; no production broker/host changes.

Reachable with unittest discovery in this directory. Run on dev-server only;
actual process/Job controls are the separately frozen audit probe driver.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

REMOTE = Path(__file__).resolve().parents[1]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


broker = module('audit_broker', REMOTE / 'server_run.py')
adapter = module('audit_fedora_adapter', REMOTE / 'fedora_wsl.py')
linux = module('audit_linux_resource', REMOTE / 'linux_resource.py') if sys.platform == 'linux' else None


class OutputIdentityTests(unittest.TestCase):
    def row(self, path, platform='linux'):
        return {'platform': platform, 'output': path}

    def test_linux_alias_overlap_both_orders(self):
        parent = self.row('/srv/devbuild/egp/output/A')
        for name in ('/srv/devbuild/egp/output//A/child', '/srv/devbuild/egp/output/./A/child',
                     '/srv/devbuild/egp/output/A/', '/srv/devbuild/egp/output//A'):
            with self.subTest(name=name):
                child = self.row(name)
                self.assertTrue(broker.outputs_overlap(parent, child))
                self.assertTrue(broker.outputs_overlap(child, parent))

    def test_windows_alias_overlap_both_orders(self):
        parent = self.row('C:/DevBuild/EGP/output/A', 'windows')
        for name in ('c:\\devbuild\\egp\\output\\a\\child',
                     'C:/DevBuild/egp/output//A/child', 'C:/DevBuild/egp/output/./A/'):
            with self.subTest(name=name):
                child = self.row(name, 'windows')
                self.assertTrue(broker.outputs_overlap(parent, child))
                self.assertTrue(broker.outputs_overlap(child, parent))

    def test_sibling_prefix_and_platform_controls(self):
        parent = self.row('/srv/devbuild/egp/output/A')
        self.assertFalse(broker.outputs_overlap(parent, self.row('/srv/devbuild/egp/output/AB')))
        self.assertFalse(broker.outputs_overlap(parent, self.row('/srv/devbuild/egp/output/B')))
        self.assertFalse(broker.outputs_overlap(parent, self.row('/srv/devbuild/egp/output/A', 'windows')))

    def test_existing_windows_ledger_win32_aliases_conflict(self):
        parent = self.row('C:/DevBuild/egp/output/A', 'windows')
        for name in ('C:/DevBuild/egp/output/A./child', 'C:/DevBuild/egp/output/A /child',
                     'C:/DevBuild/egp/output/A. /child'):
            with self.subTest(name=name):
                child = self.row(name, 'windows')
                self.assertTrue(broker.outputs_overlap(parent, child))
                self.assertTrue(broker.outputs_overlap(child, parent))

    def test_new_windows_source_output_win32_aliases_reject(self):
        with tempfile.TemporaryDirectory(prefix='egp-win32-request-') as name:
            path = Path(name) / 'request.json'
            request = dict(schema=1, platform='windows', kind='headless', owner='EGP-AUDIT-PIPELINE',
                           candidate='frozen-control', source_receipt_sha256='1' * 64,
                           source='C:/DevBuild/egp/source', output='C:/DevBuild/egp/output/A',
                           argv=['python', '--version'])
            for field in ('source', 'output'):
                for suffix in ('.', ' ', '. '):
                    with self.subTest(field=field, suffix=suffix):
                        row = dict(request)
                        row[field] += suffix
                        path.write_text(json.dumps(row))
                        with self.assertRaisesRegex(ValueError, 'Win32 alias'):
                            broker.request_file(path)
            path.write_text(json.dumps(request))
            self.assertEqual(broker.request_file(path)[0], request)

    def test_dead_linux_controller_retains_allocation(self):
        row = dict(run_id='a' * 32, state='WORKING', platform='linux', controller={'pid': 101})
        data = {'runs': {row['run_id']: row}}
        with patch.object(broker, 'process_identity', return_value=None):
            self.assertEqual(broker.live_rows(data), [row])
        self.assertEqual(row['state'], 'CUSTODY_UNKNOWN')

    def test_unproven_windows_job_retains_allocation(self):
        row = dict(run_id='b' * 32, state='WORKING', platform='windows',
                   controller={'pid': 102}, job_assigned=True)
        data = {'runs': {row['run_id']: row}}
        with patch.object(broker, 'process_identity', return_value=None), \
             patch.object(broker, 'dead_job_proof', return_value=None):
            self.assertEqual(broker.live_rows(data), [row])
        self.assertEqual(row['state'], 'CUSTODY_UNKNOWN')


@unittest.skipUnless(linux is not None, 'Linux ext4 server boundary')
class LinuxStateTests(unittest.TestCase):
    def test_sequential_cli_admission_reuses_output_without_rebinding_old_state(self):
        # Exercise main -> run -> prepare -> bind with real ext4 state files.
        # The external broker trust and scope launch are explicit test doubles;
        # this checks controller state admission, not a signed runtime release.
        scratch = os.environ.get('EGP_CUSTODY_TEST_TMPDIR')
        if not scratch:
            self.skipTest('set EGP_CUSTODY_TEST_TMPDIR to the assigned ext4 scratch directory')
        with tempfile.TemporaryDirectory(prefix='egp-cli-custody-', dir=scratch) as name:
            root = Path(name)
            source = root / 'source'
            source.mkdir()
            output = root / 'output'
            request_file = root / 'request.json'
            request_file.write_text('{}')
            request = dict(source=str(source), output=str(output), owner='EGP-AUDIT-PIPELINE',
                           candidate='frozen-control', kind='headless', argv=['/usr/bin/true'],
                           linux={'uid': os.getuid()})
            first_state = None
            for index in (1, 2):
                permit = {'run_id': str(index) * 32}
                permit_path = 'C:/DevBuild/pipeline/runs/' + permit['run_id'] + '/permit.json'
                arguments = ['linux_resource.py', 'run', '--request', str(request_file), '--permit', permit_path]
                with patch.object(linux, 'REQUEST_ROOT', root), \
                     patch.object(linux, 'load_request', return_value=(request, 'a' * 64)), \
                     patch.object(linux, 'verify_permit', return_value=(permit, {'trust': {}})), \
                     patch.object(linux, 'linux_facts', return_value={}), \
                     patch.object(linux, 'privileged_tool', return_value='/usr/bin/systemd-run'), \
                     patch.object(linux.subprocess, 'call', return_value=0), \
                     patch.object(sys, 'argv', arguments):
                    self.assertEqual(linux.main(), 0)
                states = sorted(output.glob('.linux-resource/**/state.json'))
                self.assertEqual(len(states), index)
                if first_state is None:
                    first_state = (states[0], states[0].read_bytes())
                else:
                    self.assertEqual(first_state[0].read_bytes(), first_state[1])

    def test_sequential_runs_preserve_each_state(self):
        with tempfile.TemporaryDirectory(prefix='egp-linux-custody-') as name:
            root = Path(name)
            output = root / 'output'
            request = {'output': str(output), 'owner': 'EGP-AUDIT-PIPELINE'}
            with patch.object(linux, 'REQUEST_ROOT', root):
                first = linux.default_state(request, 'C:/DevBuild/pipeline/runs/' + '1' * 32 + '/permit.json')
                second = linux.default_state(request, 'C:/DevBuild/pipeline/runs/' + '2' * 32 + '/permit.json')
                first.mkdir(parents=True)
                marker = first / 'state.json'
                marker.write_text('{"active":false,"permit_run_id":"first"}\n')
                before = marker.read_bytes()
                second.mkdir(parents=True)
                (second / 'state.json').write_text('{"active":false,"permit_run_id":"second"}\n')
                self.assertNotEqual(first, second)
                self.assertEqual(marker.read_bytes(), before)
                self.assertEqual(first.parents[2], output)

    def test_default_state_rejects_non_run_permit(self):
        request = {'output': '/srv/devbuild/egp/output/one'}
        for name in ('C:/elsewhere/' + '1' * 32 + '/permit.json',
                     'C:/DevBuild/pipeline/runs/not-a-run/permit.json',
                     'C:/DevBuild/pipeline/runs/' + '1' * 32 + '/other.json'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                linux.default_state(request, name)


class AdapterTransportTests(unittest.TestCase):
    def test_interrupt_preserves_unknown_custody_and_pid(self):
        with tempfile.TemporaryDirectory(prefix='egp-adapter-custody-') as name:
            obj = object.__new__(adapter.FedoraWSL)
            obj.config = Path(name) / 'ssh_config'
            obj.output = Path(name)
            obj.run_id = 'interrupt'
            obj.records = []
            class Process:
                pid = 12345
                def wait(self, timeout=None):
                    raise KeyboardInterrupt()
            with patch.object(adapter.subprocess, 'Popen', return_value=Process()), self.assertRaises(KeyboardInterrupt):
                obj.ps('exit 0', 'run')
            row = json.loads((obj.output / 'interrupt-run.json').read_bytes())
            self.assertEqual(row['state'], 'REMOTE_STATE_UNKNOWN')
            self.assertEqual(row['ssh_pid'], 12345)
            self.assertEqual(row['control_error'], 'KeyboardInterrupt')


if __name__ == '__main__':
    unittest.main()
