"""Server-only collection migration checks over immutable historical receipt copies.

The transport adapter copies only the frozen allowlisted receipts; it never
submits a broker job, contacts SSH, or changes a deployed authority/default.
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
import unittest
from unittest.mock import patch


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


FUTURE = ('C:/DevBuild/pipeline/collection-test-future/server_run.py', 'a' * 64)


def future_binding(module):
    original = module.broker_binding

    def choose(request):
        original(request)  # Preserve actual request project/platform validation.
        return FUTURE if module.project_binding(request['owner'], request.get('project')) == 'egp' else original(request)
    return patch.object(module, 'broker_binding', side_effect=choose)


def adapter(module, platform, label, inputs=None):
    class ReceiptCopies(module.Client):
        def __init__(self):
            self.folder = SCRATCH / label
            self.folder.mkdir()
            self.options = []
            self.inputs = inputs or ARTIFACTS / platform
            self.calls = []
            shutil.copyfile(self.inputs / 'request.json', self.folder / 'request.json')

        def collect_linux_logs(self, remote, request):
            # Already frozen Linux per-run logs are part of this immutable set.
            # No new stage/job is executed by this server-local adapter.
            self.calls.append('frozen-linux-log-copies')

        def ps(self, script, label):
            self.calls.append(label)
            if label != 'collection-manifest':
                raise AssertionError('Unexpected remote operation: ' + label)
            rows = [{'name': p.name, 'sha256': module.file_sha(p)}
                    for p in sorted((self.inputs / 'received').iterdir())
                    if p.is_file() and p.name in module.FILES]
            (self.folder / (label + '.stdout.log')).write_text(json.dumps(rows))
            return 0

        def command(self, argv, label):
            self.calls.append(label)
            name = label.removeprefix('collect-')
            if name not in module.FILES or argv[0] != 'scp':
                raise AssertionError('Unallowlisted receipt operation')
            meta = json.loads((self.inputs / 'client.json').read_bytes())
            expected = 'dev-server:' + module.ROOT + meta['submission_id'] + '/' + name
            if argv[-2] != expected or Path(argv[-1]) != self.folder / 'received' / name:
                raise AssertionError('Adapter source/destination identity mismatch')
            shutil.copyfile(self.inputs / 'received' / name, Path(argv[-1]))
            return 0
    return ReceiptCopies()


def metadata(platform):
    return json.loads((ARTIFACTS / platform / 'client.json').read_bytes())


def request(platform):
    return json.loads((ARTIFACTS / platform / 'request.json').read_bytes())


class CollectionRoutes(unittest.TestCase):
    def test_01_predecessor_rejects_released_authority_after_default_change(self):
        for platform in ('windows', 'linux'):
            client = adapter(OLD, platform, 'predecessor-' + platform)
            with future_binding(OLD), self.assertRaisesRegex(ValueError, 'owner-bound route'):
                client.collect(metadata(platform))
            self.assertEqual(client.calls, [], 'Predecessor unexpectedly reached transport')

    def test_02_fixed_collects_exact_original_raw_receipts(self):
        for platform in ('windows', 'linux'):
            for explicit in (False, True):
                client = adapter(NEW, platform, 'fixed-' + platform + '-' + str(explicit))
                meta = metadata(platform)
                if explicit:
                    meta['broker_path'] = NEW.EGP_SOURCE10_COLLECTION[platform][0]
                with future_binding(NEW), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(client.collect(meta), 0)
                terminal = json.loads((client.folder / 'client.json').read_bytes())
                self.assertEqual(terminal['state'], 'DONE')
                self.assertEqual(terminal['remote_exit'], 0)
                self.assertIn('collection-manifest', client.calls)
                RESULTS.append({'platform': platform, 'explicit_path': explicit,
                                'state_machine_exit': 0, 'folder': str(client.folder)})

    def test_03_mixed_unknown_and_unrecorded_routes_refused_before_transport(self):
        for platform in ('windows', 'linux'):
            legacy = NEW.EGP_SOURCE10_COLLECTION[platform]
            other = NEW.EGP_SOURCE10_COLLECTION['linux' if platform == 'windows' else 'windows']
            variants = [dict(broker_path=FUTURE[0], broker_sha256=legacy[1]),
                dict(broker_path=legacy[0], broker_sha256=FUTURE[1]),
                dict(broker_path=other[0], broker_sha256=other[1]),
                dict(broker_path='C:/untrusted/server_run.py', broker_sha256='b' * 64),
                dict(broker_path=[], broker_sha256=legacy[1]),
                dict(broker_path=None, broker_sha256=legacy[1]),
                dict(schema=2), dict(broker_sha256=FUTURE[1])]
            for index, changes in enumerate(variants):
                client = adapter(NEW, platform, 'bad-route-' + platform + '-' + str(index))
                meta = metadata(platform)
                meta.update(changes)
                with future_binding(NEW), self.assertRaises(ValueError):
                    client.collect(meta)
                self.assertEqual(client.calls, [])

    def test_04_owner_project_platform_bound_before_transport(self):
        for changes in ({'owner': 'OTHER-lane'}, {'project': 'DWP'}, {'platform': 'macos'}):
            r = request('windows')
            r.update(changes)
            with future_binding(NEW), self.assertRaises(ValueError):
                NEW.collection_broker_binding(r, metadata('windows'))
        client = adapter(NEW, 'windows', 'bad-owner-metadata')
        meta = metadata('windows')
        meta['owner'] = 'EGP-other-owner'
        with future_binding(NEW), self.assertRaisesRegex(ValueError, 'metadata/request identity'):
            client.collect(meta)
        self.assertEqual(client.calls, [])

    def test_05_terminal_path_exit_and_natural_cleanup_joins_stay_strict(self):
        for platform in ('windows', 'linux'):
            for change in ('path', 'exit', 'cleanup'):
                copies = SCRATCH / ('mutated-input-' + platform + '-' + change)
                shutil.copytree(ARTIFACTS / platform, copies)
                state_path = copies / 'received/state.json'
                state = json.loads(state_path.read_bytes())
                if change == 'path':
                    state['broker_path'] = 'C:/untrusted/server_run.py'
                elif change == 'exit':
                    state['exit'] = 7
                elif platform == 'windows':
                    state['job_cleanup_proof']['forced_termination'] = True
                else:
                    state['linux_terminal']['children_absent'] = False
                state_path.chmod(0o644)
                state_path.write_text(json.dumps(state))
                client = adapter(NEW, platform, 'bad-join-' + platform + '-' + change, copies)
                with future_binding(NEW), self.assertRaises((ValueError, RuntimeError)):
                    client.collect(metadata(platform))

    def test_06_dwp_authority_and_terminal_verifier_unchanged(self):
        for platform in ('windows', 'linux'):
            r = request(platform)
            r.update(owner='DWP-PRIMARY', project='DWP')
            original = OLD.broker_binding(r)
            with future_binding(NEW):
                self.assertEqual(NEW.broker_binding(r), original)
                self.assertEqual(NEW.collection_broker_binding(r, {'broker_path': original[0], 'broker_sha256': original[1]}), original)
                self.assertEqual(NEW.collection_broker_binding(r, {'broker_sha256': original[1]}), original)
                with self.assertRaises(ValueError):
                    legacy = NEW.EGP_SOURCE10_COLLECTION[platform]
                    NEW.collection_broker_binding(r, {'broker_path': legacy[0], 'broker_sha256': legacy[1]})
                if platform == 'windows':
                    meta = metadata(platform)
                    self.assertEqual(NEW.terminal_verifier_argv(r, meta, '1' * 32), OLD.terminal_verifier_argv(r, meta, '1' * 32))

    def test_07_new_submit_selects_only_current_default(self):
        for platform in ('windows', 'linux'):
            r = request(platform)
            raw = (ARTIFACTS / platform / 'request.json').read_bytes()
            receipts = SCRATCH / ('submit-' + platform)
            args = argparse.Namespace(receipts=str(receipts), ssh_config='never-read')
            with future_binding(NEW), patch.object(NEW, 'prepare', return_value=(r, raw)), patch.object(NEW, 'Client') as constructor:
                constructor.return_value.ps.return_value = 1  # Refuse before any launch/upload.
                with self.assertRaisesRegex(RuntimeError, 'Cannot create new owned submission'):
                    NEW.submit(args)
            created = list(receipts.glob('*/client.json'))
            self.assertEqual(len(created), 1)
            meta = json.loads(created[0].read_bytes())
            self.assertEqual((meta['broker_path'], meta['broker_sha256']), FUTURE)
            self.assertEqual(meta['state'], 'FAILED_BEFORE_LAUNCH')

    def test_08_current_route_and_missing_state_prelaunch_semantics(self):
        for platform in ('windows', 'linux'):
            with future_binding(NEW):
                self.assertEqual(NEW.collection_broker_binding(request(platform),
                    {'broker_path': FUTURE[0], 'broker_sha256': FUTURE[1]}), FUTURE)
            for kind in ('success', 'admitted-failure', 'prelaunch-rejection'):
                with self.subTest(platform=platform, kind=kind):
                    self.check_missing_state_control(platform, kind)

    def check_missing_state_control(self, platform, kind):
        copies = SCRATCH / ('no-state-input-' + platform + '-' + kind)
        shutil.copytree(ARTIFACTS / platform, copies)
        (copies / 'received/state.json').chmod(0o644)
        (copies / 'received/state.json').unlink()
        result_path = copies / 'received/result.json'
        result = json.loads(result_path.read_bytes())
        result.update(exit=0 if kind == 'success' else 23,
                      rejected_before_run=kind == 'prelaunch-rejection')
        result_path.chmod(0o644)
        result_path.write_text(json.dumps(result))
        client = adapter(NEW, platform, 'no-state-' + platform + '-' + kind, copies)
        evidence = {'platform': platform, 'case': kind, 'expected_exit': 23 if kind == 'prelaunch-rejection' else None}
        BRANCH_EVIDENCE.append(evidence)
        if kind == 'prelaunch-rejection':
            # A genuine pre-run refusal has no admitted WORKING ack.
            log = copies / 'received/broker.stdout.log'
            log.chmod(0o644)
            log.write_text('Frozen pre-launch rejection control\n')
            try:
                with future_binding(NEW), contextlib.redirect_stdout(io.StringIO()):
                    code = client.collect(metadata(platform))
            except RuntimeError as error:
                evidence.update(state='TRUE_PRELAUNCH_BLOCKED', error=str(error))
                self.fail('True prelaunch rejection exit23 was blocked: ' + str(error))
            evidence.update(state='TRUE_PRELAUNCH_RETURNED', observed_exit=code)
            self.assertEqual(code, 23)
            self.assertEqual(json.loads((client.folder / 'client.json').read_bytes())['state'], 'FAILED')
        else:
            with future_binding(NEW), self.assertRaisesRegex(RuntimeError, 'broker terminal state') as caught:
                client.collect(metadata(platform))
            evidence.update(state='MISSING_TERMINAL_REFUSED', error=str(caught.exception))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('client', 'predecessor', 'artifacts', 'scratch'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    native = os.name == 'nt' and os.environ.get('COMPUTERNAME', '').lower() == 'dev-server-win'
    fedora = os.name != 'nt' and os.environ.get('WSL_DISTRO_NAME') == 'DevBuild-Fedora-45' and os.getuid() == 1000
    if not (native or fedora):
        parser.error('Native dev-server Windows or Fedora only')
    SCRATCH = args.scratch.absolute()
    SCRATCH.mkdir(exist_ok=False)
    ARTIFACTS = args.artifacts.absolute()
    manifest = json.loads((ARTIFACTS / 'manifest.json').read_bytes())
    before = {row['path']: hashlib.sha256((ARTIFACTS / row['path']).read_bytes()).hexdigest() for row in manifest}
    assert all(before[row['path']] == row['sha256'] for row in manifest)
    OLD = load('collect_predecessor', args.predecessor)
    NEW = load('collect_fixed', args.client)
    RESULTS = []
    BRANCH_EVIDENCE = []
    run = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(CollectionRoutes))
    assert before == {row['path']: hashlib.sha256((ARTIFACTS / row['path']).read_bytes()).hexdigest() for row in manifest}, 'Immutable receipt inputs changed'
    report = {'state': 'PASS' if run.wasSuccessful() else 'FAIL', 'tests': run.testsRun,
        'failures': len(run.failures), 'errors': len(run.errors), 'pid': os.getpid(),
        'platform': 'windows' if native else 'linux', 'scratch': str(SCRATCH),
        'actual_collections': RESULTS, 'missing_state_branches': BRANCH_EVIDENCE, 'immutable_inputs_unchanged': True,
        'transport': 'Explicit server-local allowlisted raw receipt copy adapter; no broker rerun or network',
        'inputs': {name: {'path': str(getattr(args, name)), 'sha256': hashlib.sha256(getattr(args, name).read_bytes()).hexdigest()}
                   for name in ('client', 'predecessor')}}
    (SCRATCH / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report))
    raise SystemExit(0 if run.wasSuccessful() else 1)
