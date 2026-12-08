"""Frozen server updater cache/custody caller checks; no network or build.

Place the exact coalesced update_helper.py/update-packages.json beside --client.
Transport results are injected at subprocess.run; actual caller/helper code runs.
"""
import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import unittest
from unittest.mock import Mock, patch


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReachedDefaultRequest(Exception):
    pass


class UpdaterCacheControls(unittest.TestCase):
    def root(self, label):
        folder = SCRATCH / label
        folder.mkdir()
        (folder / '.egp-data/cache/server-pipeline').mkdir(parents=True)
        return folder

    def cache(self, folder):
        return folder / '.egp-data/cache/server-pipeline/last-update.json'

    def prepare(self, module, folder, update=None, defaults=None):
        args = argparse.Namespace(request=None, profile=None, command='xmake',
            argv=['--', 'egp-help'], platform='windows', ssh_config='never-used')
        errors = io.StringIO()
        with patch.object(module, 'workspace_root', return_value=folder), \
                patch.object(module, 'load_defaults', return_value=defaults or {'updates': {'pin': 'fixture'}}), \
                patch.object(module, 'update_command', update or Mock(return_value={'applied': False})), \
                patch.object(module, 'default_request', side_effect=ReachedDefaultRequest) as sentinel, \
                patch.dict(os.environ), contextlib.redirect_stderr(errors):
            os.environ.pop('EGP_SERVER_PROFILE', None)
            with self.assertRaises(ReachedDefaultRequest):
                module.prepare(args)
            sentinel.assert_called_once_with(args)
        return errors.getvalue()

    def test_01_predecessor_corrupt_optional_cache_blocks_prepare(self):
        variants = [b'{', b'[]', json.dumps({'pins': {'pin': 'fixture'}, 'complete': True, 'time': 'bad'}).encode()]
        for index, data in enumerate(variants):
            root = self.root('before-cache-' + str(index))
            self.cache(root).write_bytes(data)
            with self.assertRaises((ValueError, AttributeError, TypeError)):
                self.prepare(OLD, root)

    def test_02_successor_invalid_cache_is_diagnostic_miss(self):
        variants = [b'{', b'[]', b'null', b'42', b'"scalar"', b'\xff']
        for timestamp in ('bad', True, None, float('nan'), float('inf'), time.time() + 600, 10 ** 1000):
            variants.append(json.dumps({'pins': {'pin': 'fixture'}, 'complete': True, 'time': timestamp}).encode())
        for index, data in enumerate(variants):
            with self.subTest(index=index):
                root = self.root('after-cache-' + str(index))
                self.cache(root).write_bytes(data)
                diagnostic = self.prepare(NEW, root)
                row = json.loads(self.cache(root).read_bytes())
                self.assertEqual(row['cache_diagnostics'][0]['state'], 'OPTIONAL_CACHE_MISS')
                self.assertEqual(row['cache_diagnostics'][0]['cache_sha256'], hashlib.sha256(data).hexdigest())
                self.assertIn('cache unavailable', diagnostic)

    def test_03_unreadable_cache_is_optional(self):
        root = self.root('unreadable')
        target = self.cache(root)
        target.write_text('{}')
        read = Path.read_bytes
        def unavailable(path):
            if path == target:
                raise PermissionError('injected unreadable optional cache')
            return read(path)
        with patch.object(Path, 'read_bytes', unavailable):
            errors = self.prepare(NEW, root)
        self.assertIn('PermissionError', errors)
        self.assertEqual(json.loads(target.read_bytes())['cache_diagnostics'][0]['error_type'], 'PermissionError')

    def test_04_predecessor_publication_failure_blocks_prepare(self):
        root = self.root('before-publication')
        with patch.object(OLD, 'write_json', side_effect=PermissionError('injected cache publication')):
            with self.assertRaises(PermissionError):
                self.prepare(OLD, root)

    def test_05_successor_publication_failure_preserves_inline_and_durable_diagnostics(self):
        root = self.root('after-publication')
        target = self.cache(root)
        target.write_bytes(b'{')
        foreign = root / 'foreign.tmp'
        foreign.write_text('another owner')
        write = NEW.write_json
        def unavailable(path, value):
            if path == target:
                raise PermissionError('injected cache publication')
            return write(path, value)
        with patch.object(NEW, 'write_json', side_effect=unavailable):
            errors = self.prepare(NEW, root)
        self.assertEqual(target.read_bytes(), b'{')
        self.assertEqual(foreign.read_text(), 'another owner')
        records = list((root / '.egp-data/remote/updates').glob('*/update-cache-diagnostic.json'))
        self.assertEqual(len(records), 1)
        self.assertIn('publication_error', json.loads(records[0].read_bytes()))
        self.assertIn('publication unavailable', errors)

    def test_06_cache_and_diagnostic_publication_failure_still_reaches_default(self):
        root = self.root('both-publication-failures')
        with patch.object(NEW, 'write_json', side_effect=PermissionError('injected all diagnostics unwritable')):
            errors = self.prepare(NEW, root)
        self.assertIn('publication_error', errors)
        self.assertIn('diagnostic unavailable', errors)

    def test_07_valid_cache_reuse_skips_optional_work(self):
        root = self.root('valid-reuse')
        data = json.dumps({'pins': {'pin': 'fixture'}, 'complete': True, 'time': time.time() - 1}).encode()
        self.cache(root).write_bytes(data)
        update = Mock(side_effect=AssertionError('qualified cache should skip updater'))
        with patch.object(NEW, 'write_json', side_effect=AssertionError('reuse must not publish')):
            self.prepare(NEW, root, update=update)
        update.assert_not_called()
        self.assertEqual(self.cache(root).read_bytes(), data)

    def test_08_required_defaults_and_source_failure_remain_strict(self):
        args = argparse.Namespace(request=None, profile=None, command='xmake', argv=['--', 'egp-help'], platform='windows')
        for label, value in [('absent', None), ('bad-json', b'{'), ('wrong-schema', b'{}'),
                             ('missing-required-updates', b'{"schema":"egp-server-defaults-1"}')]:
            root = self.root('required-' + label)
            if value is not None:
                (self.cache(root).parent / 'defaults.json').write_bytes(value)
            self.cache(root).write_bytes(b'{')
            with patch.object(NEW, 'workspace_root', return_value=root), patch.dict(os.environ), \
                    patch.object(NEW, 'default_request') as sentinel:
                os.environ.pop('EGP_SERVER_PROFILE', None)
                with self.assertRaises((ValueError, KeyError)):
                    NEW.prepare(args)
                sentinel.assert_not_called()
        root = self.root('required-source')
        self.cache(root).write_text(json.dumps({'pins': {'pin': 'fixture'}, 'complete': True, 'time': time.time()}))
        with patch.object(NEW, 'workspace_root', return_value=root), patch.object(NEW, 'load_defaults', return_value={'updates': {'pin': 'fixture'}}), \
                patch.object(NEW, 'default_request', side_effect=ValueError('required source validation')), patch.dict(os.environ):
            os.environ.pop('EGP_SERVER_PROFILE', None)
            with self.assertRaisesRegex(ValueError, 'required source validation'):
                NEW.prepare(args)

    def helper_case(self, module, label, variant, diagnostic_failure=False):
        root = self.root(label)
        config = root / 'unused-config'
        config.write_text('# transport adapter; never executed')
        helper_path = Path(module.__file__).with_name('update_helper.py')
        manifest_path = helper_path.with_name('update-packages.json')
        manifest = json.loads(manifest_path.read_bytes())
        manifest_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        helper_sha = hashlib.sha256(helper_path.read_bytes()).hexdigest()
        receipt = {'manifestSHA256': manifest_sha, 'helperSHA256': helper_sha,
            'canonicalManifestSHA256': hashlib.sha256(json.dumps(manifest, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()).hexdigest(),
            'pinnedPackages': manifest['packages'], 'host': 'dev-server', 'action': 'update-check', 'applied': False}
        final = subprocess.CompletedProcess(['transport-adapter'], 0, json.dumps(receipt), '')
        if variant == 'ssh255':
            final = subprocess.CompletedProcess(['transport-adapter'], 255, '', 'Connection reset')
        elif variant == 'timeout':
            final = subprocess.TimeoutExpired(['transport-adapter'], 0.1)
        elif variant == 'malformed':
            final = subprocess.CompletedProcess(['transport-adapter'], 0, '{', '')
        elif variant == 'identity':
            final = subprocess.CompletedProcess(['transport-adapter'], 0, json.dumps(dict(receipt, host='wrong-host')), '')
        elif variant == 'interrupt':
            final = KeyboardInterrupt('injected owned control interrupt')
        elif variant == 'system-exit':
            final = SystemExit(17)
        zero = subprocess.CompletedProcess(['transport-adapter'], 0, '', '')
        settings = {'updates': {'helper_sha256': helper_sha, 'manifest_sha256': manifest_sha}}
        args = argparse.Namespace(command='update-check', manifest=None, manifest_sha256=None,
            receipts=str(root / 'receipts'), ssh_config=str(config), existing_archive=None)
        errors = io.StringIO()
        writer = patch.object(module, 'write_json', side_effect=PermissionError('injected diagnostic failure')) if diagnostic_failure else contextlib.nullcontext()
        with patch.object(module, 'load_defaults', return_value=settings), \
                patch.object(subprocess, 'run', side_effect=[zero, zero, zero, final]) as transport, \
                writer, contextlib.redirect_stderr(errors), contextlib.redirect_stdout(io.StringIO()):
            try:
                value = module.update_command(args, automatic=True)
            except BaseException as error:
                value = error
        self.assertEqual(transport.call_count, 4, 'namespace/uploads must precede worker response')
        return root, value, errors.getvalue()

    def test_09_predecessor_drops_generic_helper_custody_receipt(self):
        root, error, _ = self.helper_case(OLD, 'before-generic', 'ssh255')
        self.assertIsInstance(error, RuntimeError)
        self.assertEqual(str(error), 'Connection reset')
        self.assertTrue(error.worker_submission_attempted)
        self.assertFalse(hasattr(error, 'failure_receipt'))
        self.assertEqual(list((root / 'receipts').glob('*/update-control-failure.json')), [])

    def test_10_generic_timeout_and_bad_receipts_persist_exact_custody(self):
        types = {'ssh255': RuntimeError, 'timeout': subprocess.TimeoutExpired,
                 'malformed': json.JSONDecodeError, 'identity': ValueError}
        for variant, expected_type in types.items():
            with self.subTest(variant=variant):
                root, error, _ = self.helper_case(NEW, 'after-generic-' + variant, variant)
                self.assertIsInstance(error, expected_type)
                row = json.loads(Path(error.failure_receipt).read_bytes())
                self.assertEqual(row['error'], str(error))
                self.assertEqual(row['remote_namespace'], error.remote_namespace)
                self.assertEqual(row['remote_state'], 'UNKNOWN_UPDATE_CONTROL')
                self.assertTrue(row['worker_submission_attempted'])
                self.assertFalse(row['remote_work_cancelled'])
                self.assertEqual(row['control_phase'], 'WORKER_RECEIPT' if variant in ('malformed', 'identity') else 'WORKER_DISPATCH')
                self.assertEqual(row['control_returncode'], 255 if variant == 'ssh255' else None if variant == 'timeout' else 0)
                self.assertTrue(row['recovery_action'])
                self.assertEqual(Path(error.failure_receipt).name, 'update-timeout.json' if variant == 'timeout' else 'update-control-failure.json')
                EVIDENCE.append({'case': variant, 'failure': row})

    def test_11_positive_verified_receipt_remains_normal(self):
        root, receipt, _ = self.helper_case(NEW, 'verified-positive', 'positive')
        self.assertIsInstance(receipt, dict)
        self.assertFalse(receipt['applied'])
        self.assertEqual(len(list((root / 'receipts').glob('*/update-receipt.json'))), 1)
        self.assertEqual(list((root / 'receipts').glob('*/update-control-failure.json')), [])

    def test_12_failure_diagnostic_cannot_hide_original_error(self):
        _, error, warning = self.helper_case(NEW, 'diagnostic-failure', 'ssh255', diagnostic_failure=True)
        self.assertIsInstance(error, RuntimeError)
        self.assertEqual(str(error), 'Connection reset')
        self.assertEqual(error.control_failure['remote_namespace'], error.remote_namespace)
        self.assertIn('injected diagnostic failure', error.diagnostic_error)
        self.assertFalse(hasattr(error, 'failure_receipt'))
        self.assertIn('UNKNOWN_UPDATE_CONTROL', warning)

    def test_13_interrupt_custody_persisted_then_propagated(self):
        for variant, expected in (('interrupt', KeyboardInterrupt), ('system-exit', SystemExit)):
            _, error, _ = self.helper_case(NEW, 'propagate-' + variant, variant)
            self.assertIsInstance(error, expected)
            self.assertTrue(Path(error.failure_receipt).is_file())
            root = self.root('automatic-' + variant)
            with patch.object(NEW, 'workspace_root', return_value=root), \
                    patch.object(NEW, 'load_defaults', return_value={'updates': {}}), \
                    patch.object(NEW, 'update_command', side_effect=error):
                with self.assertRaises(expected):
                    NEW.automatic_updates(argparse.Namespace(ssh_config='unused'))
            self.assertFalse(self.cache(root).exists())

    def test_14_generic_advisory_rows_retain_all_shared_fields(self):
        root = self.root('advisory-error-rows')
        config = root / 'unused-config'
        config.write_text('# no SSH execution')
        helper = Path(NEW.__file__).with_name('update_helper.py')
        manifest = helper.with_name('update-packages.json')
        settings = {'updates': {'helper_sha256': hashlib.sha256(helper.read_bytes()).hexdigest(),
                    'manifest_sha256': hashlib.sha256(manifest.read_bytes()).hexdigest()}}
        args = argparse.Namespace(request=None, profile=None, command='xmake',
            argv=['--', 'egp-help'], platform='windows', ssh_config=str(config))
        zero = subprocess.CompletedProcess(['transport-adapter'], 0, '', '')
        failed = subprocess.CompletedProcess(['transport-adapter'], 255, '', 'Connection reset')
        with patch.object(NEW, 'workspace_root', return_value=root), \
                patch.object(NEW, 'load_defaults', return_value=settings), \
                patch.object(NEW, 'default_request', side_effect=ReachedDefaultRequest), \
                patch.object(subprocess, 'run', side_effect=[zero, zero, zero, failed] * 2) as transport, \
                patch.dict(os.environ), contextlib.redirect_stderr(io.StringIO()):
            os.environ.pop('EGP_SERVER_PROFILE', None)
            with self.assertRaises(ReachedDefaultRequest):
                NEW.prepare(args)
        self.assertEqual(transport.call_count, 8)
        rows = json.loads(self.cache(root).read_bytes())['actions']
        self.assertEqual(len(rows), 2)
        self.assertEqual(len({row['remote_namespace'] for row in rows}), 2)
        for row in rows:
            receipt = json.loads(Path(row['failure_receipt']).read_bytes())
            for name in ('remote_namespace', 'remote_state', 'control_phase', 'worker_submission_attempted',
                         'control_returncode', 'remote_work_cancelled', 'recovery_action'):
                self.assertEqual(row[name], receipt[name])
            self.assertEqual(row['action'], receipt['action'])
            self.assertEqual(row['control_failure'], receipt)
            self.assertEqual(row['control_phase'], 'WORKER_DISPATCH')
            self.assertEqual(row['control_returncode'], 255)
            self.assertFalse(row['remote_work_cancelled'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('client', 'predecessor', 'scratch'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    native = os.name == 'nt' and os.environ.get('COMPUTERNAME', '').lower() == 'dev-server-win'
    fedora = os.name != 'nt' and os.environ.get('WSL_DISTRO_NAME') == 'DevBuild-Fedora-45' and os.getuid() == 1000
    if not (native or fedora):
        parser.error('Frozen dev-server Windows or Fedora only')
    SCRATCH = args.scratch.absolute()
    SCRATCH.mkdir(exist_ok=False)
    OLD = load('cache_before', args.predecessor)
    NEW = load('cache_after', args.client)
    EVIDENCE = []
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(UpdaterCacheControls))
    report = {'state': 'PASS' if result.wasSuccessful() else 'FAIL', 'tests': result.testsRun,
        'failures': len(result.failures), 'errors': len(result.errors), 'pid': os.getpid(),
        'platform': 'windows' if native else 'linux', 'scratch': str(SCRATCH), 'custody_evidence': EVIDENCE,
        'inputs': {name: {'path': str(getattr(args, name)), 'sha256': hashlib.sha256(getattr(args, name).read_bytes()).hexdigest()}
                   for name in ('client', 'predecessor')},
        'helper_sha256': hashlib.sha256(args.client.with_name('update_helper.py').read_bytes()).hexdigest(),
        'transport': 'Injected CompletedProcess/TimeoutExpired after successful namespace/uploads; no SSH/network or live worker'}
    (SCRATCH / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report))
    raise SystemExit(0 if result.wasSuccessful() else 1)
