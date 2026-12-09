#!/usr/bin/env python3
"""Frozen server-only updater custody controls; transports are explicit doubles."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class ControlCases(unittest.TestCase):
    def exercise(self, phase=None, kind=None):
        with tempfile.TemporaryDirectory(prefix='control-', dir=SCRATCH) as name:
            root = Path(name)
            manifest = {'schema': 1, 'packages': [{
                'id': 'dotnet-runtime-windows-x64', 'version': '11.0.1', 'platform': 'windows-x64',
                'url': 'https://builds.dotnet.microsoft.com/dotnet/Runtime/11.0.1/dotnet-runtime-11.0.1-win-x64.zip',
                'officialOrigin': 'https://builds.dotnet.microsoft.com', 'size': 1,
                'provenance': 'Synthetic protocol control; no worker or archive is used',
                'expectedSHA256': 'a' * 64}]}
            path = root / 'manifest.json'
            path.write_text(json.dumps(manifest), encoding='utf-8')
            config = root / 'ssh_config'
            config.write_text('# Explicit test doubles; no SSH keys or network\n')
            canonical = json.dumps(manifest, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()
            expected = dict(manifestSHA256=digest(path), helperSHA256=digest(HELPER),
                canonicalManifestSHA256=hashlib.sha256(canonical).hexdigest(),
                pinnedPackages=manifest['packages'], host='dev-server', action='update-stage', applied=False)
            trace = []
            original_error = None
            if kind == 'timeout':
                original_error = subprocess.TimeoutExpired(['explicit-transport-double', phase], .05)
            elif kind == 'interrupt':
                original_error = KeyboardInterrupt('control interruption')
            elif kind == 'system-exit':
                original_error = SystemExit(17)

            def operation(label, argv):
                trace.append(label)
                if label == phase and original_error is not None:
                    raise original_error
                if label == phase and kind in ('ssh255', 'nonzero'):
                    code = 255 if kind == 'ssh255' else 1
                    return subprocess.CompletedProcess(argv, code, '', 'Connection reset' if code == 255 else 'Unverified control failure')
                text = json.dumps(expected)
                if label == 'WORKER_DISPATCH':
                    if kind == 'bad-json':
                        text = '{'
                    elif kind == 'bad-identity':
                        text = json.dumps(dict(expected, helperSHA256='0' * 64))
                    elif kind == 'missing-field':
                        text = '{}'
                    elif kind == 'wrong-root':
                        text = '[]'
                return subprocess.CompletedProcess(argv, 0, text, '')

            ps_count, scp_count = 0, 0
            def ps(script, supplied_config):
                nonlocal ps_count
                self.assertEqual(supplied_config, config.resolve())
                ps_count += 1
                self.assertLessEqual(ps_count, 2, 'Unexpected control retry')
                label = 'NAMESPACE_CREATE' if ps_count == 1 else 'WORKER_DISPATCH'
                return operation(label, ['explicit-ps-double', script])

            def scp(argv, **kwargs):
                nonlocal scp_count
                self.assertEqual(argv[0], 'scp', 'A real subprocess would violate this frozen control')
                scp_count += 1
                self.assertLessEqual(scp_count, 2, 'Unexpected upload retry')
                label = 'HELPER_UPLOAD' if scp_count == 1 else 'REQUEST_UPLOAD'
                return operation(label, argv)

            error, receipt = None, None
            with patch.object(MODULE, 'ps', side_effect=ps), patch.object(MODULE.subprocess, 'run', side_effect=scp):
                try:
                    receipt = MODULE.run_update('update-stage', path, digest(path), ssh_config=config)
                except BaseException as caught:
                    error = caught
            row = dict(phase=phase, kind=kind, operations=trace,
                       exception_type=type(error).__name__ if error else None,
                       message=str(error) if error else None,
                       attributes={key: getattr(error, key, None) for key in ATTRIBUTES})
            OBSERVED.append(row)
            return error, original_error, receipt, expected, trace

    def custody(self, error, phase, attempted, code):
        self.assertIsNotNone(error)
        self.assertEqual(getattr(error, 'remote_state', None), 'UNKNOWN_UPDATE_CONTROL')
        self.assertRegex(getattr(error, 'remote_namespace', ''), r'^C:/DevBuild/egp/update-staging/controls/[0-9a-f]{32}$')
        self.assertEqual(getattr(error, 'control_phase', None), phase)
        self.assertIs(getattr(error, 'worker_submission_attempted', None), attempted)
        self.assertEqual(getattr(error, 'control_returncode', 'missing'), code)
        self.assertIs(getattr(error, 'remote_work_cancelled', None), False)
        self.assertIsInstance(getattr(error, 'recovery_action', None), str)
        self.assertIn('before resubmission', error.recovery_action)

    def test_post_upload_ssh255_retains_exact_unknown_custody(self):
        error, _, _, _, trace = self.exercise('WORKER_DISPATCH', 'ssh255')
        self.assertIs(type(error), RuntimeError)
        self.assertEqual(str(error), 'Connection reset')
        self.assertEqual(trace, PHASES)
        self.custody(error, 'WORKER_DISPATCH', True, 255)

    def test_final_timeout_preserves_object_and_resets_previous_returncode(self):
        error, original, _, _, trace = self.exercise('WORKER_DISPATCH', 'timeout')
        self.assertIs(error, original)
        self.assertEqual(trace, PHASES)
        self.custody(error, 'WORKER_DISPATCH', True, None)

    def test_unverified_nonzero_is_not_claimed_as_worker_terminal(self):
        error, _, _, _, _ = self.exercise('WORKER_DISPATCH', 'nonzero')
        self.assertIs(type(error), RuntimeError)
        self.custody(error, 'WORKER_DISPATCH', True, 1)

    def test_interrupts_propagate_original_control_flow_with_custody(self):
        for kind in ('interrupt', 'system-exit'):
            with self.subTest(kind=kind):
                error, original, _, _, _ = self.exercise('WORKER_DISPATCH', kind)
                self.assertIs(error, original)
                self.custody(error, 'WORKER_DISPATCH', True, None)

    def test_malformed_and_identity_invalid_receipts_remain_unknown(self):
        for kind, expected_type in (('bad-json', json.JSONDecodeError), ('bad-identity', ValueError),
                                    ('missing-field', KeyError), ('wrong-root', TypeError)):
            with self.subTest(kind=kind):
                error, _, _, _, trace = self.exercise('WORKER_RECEIPT', kind)
                self.assertIs(type(error), expected_type)
                self.assertEqual(trace, PHASES)
                self.custody(error, 'WORKER_RECEIPT', True, 0)

    def test_creation_and_upload_errors_keep_phase_and_no_submission(self):
        for index, phase in enumerate(PHASES[:3]):
            for kind in ('nonzero', 'timeout'):
                with self.subTest(phase=phase, kind=kind):
                    error, original, _, _, trace = self.exercise(phase, kind)
                    self.assertEqual(trace, PHASES[:index + 1])
                    if original is not None:
                        self.assertIs(error, original)
                    self.custody(error, phase, False, None if kind == 'timeout' else 1)

    def test_verified_complete_receipt_keeps_original_success(self):
        error, _, receipt, expected, trace = self.exercise()
        self.assertIsNone(error)
        self.assertEqual(receipt, expected)
        self.assertEqual(trace, PHASES)

    def test_required_manifest_failure_is_not_annotated_as_remote_submission(self):
        with tempfile.TemporaryDirectory(dir=SCRATCH) as name:
            missing = Path(name) / 'missing.json'
            with patch.object(MODULE, 'ps', side_effect=AssertionError('transport must not run')) as transport:
                with self.assertRaises(FileNotFoundError) as caught:
                    MODULE.run_update('update-stage', missing, '0' * 64)
            self.assertFalse(hasattr(caught.exception, 'remote_namespace'))
            transport.assert_not_called()


PHASES = ['NAMESPACE_CREATE', 'HELPER_UPLOAD', 'REQUEST_UPLOAD', 'WORKER_DISPATCH']
ATTRIBUTES = ['remote_namespace', 'remote_state', 'control_phase', 'worker_submission_attempted',
              'control_returncode', 'remote_work_cancelled', 'recovery_action']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--helper', type=Path, required=True)
    parser.add_argument('--helper-sha256', required=True)
    parser.add_argument('--scratch', type=Path, required=True)
    parser.add_argument('--expect-predecessor-failure', action='store_true')
    args = parser.parse_args()
    native = os.name == 'nt' and os.environ.get('COMPUTERNAME', '').lower() == 'dev-server-win'
    fedora = os.name != 'nt' and os.environ.get('WSL_DISTRO_NAME') == 'DevBuild-Fedora-45' and os.getuid() == 1000
    if not (native or fedora):
        parser.error('Frozen controls execute only on native dev-server or Fedora')
    HELPER = args.helper.resolve()
    assert digest(HELPER) == args.helper_sha256
    SCRATCH = args.scratch.absolute()
    boundary = Path('C:/DevBuild/egp/audit-pipeline-deep') if native else Path('/srv/devbuild/egp/audit-pipeline-repairs')
    assert SCRATCH.is_relative_to(boundary) and '..' not in SCRATCH.parts and not SCRATCH.exists()
    SCRATCH.mkdir()
    tempfile.tempdir = str(SCRATCH)
    spec = importlib.util.spec_from_file_location('frozen_control_helper', HELPER)
    MODULE = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(MODULE)
    OBSERVED = []
    run = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ControlCases))
    assert digest(HELPER) == args.helper_sha256
    expected = (len(run.failures) > 0 and not run.errors and not run.skipped) if args.expect_predecessor_failure else run.wasSuccessful()
    report = dict(state='EXPECTED_PREDECESSOR_FAILURE' if args.expect_predecessor_failure and expected else 'PASS' if expected else 'FAIL',
        tests=run.testsRun, failures=len(run.failures), errors=len(run.errors), skipped=len(run.skipped),
        helper=str(HELPER), helper_sha256=args.helper_sha256, source_stable=True, pid=os.getpid(),
        observations=OBSERVED, real_subprocesses=0,
        scope='Actual helper run_update with explicit transport/receipt doubles; no network/worker/producer launch')
    (SCRATCH / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report))
    raise SystemExit(0 if expected else 1)
