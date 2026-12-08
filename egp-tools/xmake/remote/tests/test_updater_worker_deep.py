#!/usr/bin/env python3
"""Actual native Windows updater worker qualification in a NEW isolated root."""
import argparse
import ast
import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def digest(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--helper', type=Path, required=True)
    parser.add_argument('--scratch', type=Path, required=True)
    parser.add_argument('--helper-sha256', required=True)
    args = parser.parse_args()
    if os.name != 'nt' or os.environ.get('COMPUTERNAME', '').lower() != 'dev-server-win':
        parser.error('Native dev-server Windows only')
    root = args.scratch.absolute()
    if not str(root).replace('\\', '/').lower().startswith('c:/devbuild/egp/audit-pipeline-deep/updater-') or root.exists():
        parser.error('New assigned updater scratch namespace required')
    assert digest(args.helper) == args.helper_sha256, 'Frozen helper hash mismatch'
    stage = root / 'update-staging'
    tree = ast.parse(args.helper.read_bytes())
    declared = [ast.literal_eval(node.value) for node in tree.body
                if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == 'ROOT' for target in node.targets)]
    assert len(declared) == 1 and Path(declared[0]) == stage, 'Helper must bind only this isolated stage'
    root.mkdir()
    fixture = root / 'fixture.bin'
    with fixture.open('xb') as handle:
        for _ in range(32):
            handle.write(bytes(range(256)) * 4096)
    package = {'id': 'dotnet-runtime-windows-x64', 'version': '11.0.0',
               'platform': 'windows-x64',
               'url': 'https://builds.dotnet.microsoft.com/dotnet/Runtime/11.0.0/dotnet-runtime-11.0.0-win-x64.zip',
               'officialOrigin': 'https://builds.dotnet.microsoft.com',
               'size': fixture.stat().st_size, 'expectedSHA256': digest(fixture),
               'existingArchive': str(fixture),
               'provenance': 'Synthetic boundary payload only; never install or treat as official archive'}
    rows = []
    manifest = {'schema': 1, 'packages': [package]}

    def request(label, value=manifest, canonical_sha=None):
        raw = canonical(value)
        result = {'action': 'update-stage', 'manifest': value,
                  'manifestSHA256': hashlib.sha256(raw).hexdigest(),
                  'canonicalManifestSHA256': canonical_sha or hashlib.sha256(raw).hexdigest(),
                  'existingArchive': None}
        path = root / (label + '.request.json')
        path.write_bytes(canonical(result))
        return path

    def start(label, path):
        stdout = (root / (label + '.stdout.log')).open('xb')
        stderr = (root / (label + '.stderr.log')).open('xb')
        process = subprocess.Popen([sys.executable, '-I', '-B', str(args.helper), '--worker-file', str(path)],
                                   stdout=stdout, stderr=stderr, stdin=subprocess.DEVNULL)
        stdout.close()
        stderr.close()
        (root / (label + '.running.json')).write_text(json.dumps({'pid': process.pid,
            'state': 'WORKING', 'helper': str(args.helper), 'helper_sha256': args.helper_sha256,
            'request': str(path), 'next': 'Observe owned PID/logs; resume only this PID if suspended'}) + '\n')
        return process

    def terminal(label, process, expected=0):
        code = process.wait(timeout=30)
        error = (root / (label + '.stderr.log')).read_text(errors='replace')
        assert code == expected, (label, code, error)
        row = {'case': label, 'pid': process.pid, 'exit': code, 'expected': expected}
        if not code:
            row['receipt'] = json.loads((root / (label + '.stdout.log')).read_text(encoding='utf-8-sig'))
            assert row['receipt']['applied'] is False
            assert row['receipt']['action'] == 'update-stage'
        rows.append(row)
        (root / (label + '.terminal.json')).write_text(json.dumps(row, indent=2) + '\n')
        return row

    # Suspend only this owned worker after actual staging starts. Timeout does
    # not prove remote exit; always resume it and preserve separate completion.
    label = 'worker-timeout'
    process = start(label, request(label))
    native = ctypes.WinDLL('ntdll')
    native.NtSuspendProcess.argtypes = [ctypes.c_void_p]
    native.NtResumeProcess.argtypes = [ctypes.c_void_p]
    handle = None
    suspended = False
    try:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and process.poll() is None:
            partials = list((stage / 'objects/sha256').glob('.partial-*'))
            if partials:
                # Popen retains the exact process object from CreateProcess;
                # use that handle instead of reopening a numeric PID.
                handle = ctypes.c_void_p(int(process._handle))
                assert native.NtSuspendProcess(handle) == 0
                suspended = True
                break
            time.sleep(0.001)
        assert suspended, 'Worker finished before timeout injection; retain result and choose changed input'
        try:
            process.wait(timeout=0.15)
        except subprocess.TimeoutExpired as error:
            failure = {'state': 'UNKNOWN_UPDATE_CONTROL', 'pid': process.pid,
                       'timeout_seconds': error.timeout, 'remote_work_cancelled': False,
                       'worker_started_staging': True, 'partial_stage_observed': True,
                       'helper_sha256': digest(args.helper), 'control_request': str(root / (label + '.request.json'))}
            (root / 'timeout-custody.json').write_text(json.dumps(failure, indent=2) + '\n')
        else:
            raise AssertionError('Suspended updater unexpectedly terminal')
    finally:
        if suspended:
            assert native.NtResumeProcess(handle) == 0
        # Popen owns its process handle; do not close it here.
    clean = terminal(label, process)
    assert clean['receipt']['staged'][0]['status'] == 'verified'
    assert clean['receipt']['staged'][0]['reused'] is False
    published = Path(clean['receipt']['staged'][0]['path'])
    assert digest(published) == package['expectedSHA256']
    before = {str(path.relative_to(stage)): digest(path) for path in stage.rglob('*') if path.is_file()}
    reused = terminal('reuse', start('reuse', request('reuse')))
    assert reused['receipt']['staged'][0]['reused'] is True
    bad_package = dict(package, expectedSHA256='0' * 64)
    bad = {'schema': 1, 'packages': [bad_package]}
    terminal('bad-digest', start('bad-digest', request('bad-digest', bad)), expected=1)
    assert 'Payload digest mismatch' in (root / 'bad-digest.stderr.log').read_text()
    terminal('bad-transport', start('bad-transport', request('bad-transport', canonical_sha='0' * 64)), expected=1)
    assert 'Transport manifest mismatch' in (root / 'bad-transport.stderr.log').read_text()
    after = {str(path.relative_to(stage)): digest(path) for path in stage.rglob('*') if path.is_file()}
    assert before == after, 'Error paths changed a published stage'
    assert not list(stage.rglob('.partial-*')), 'Unpublished stage leaked'
    assert json.loads((root / 'timeout-custody.json').read_text())['state'] == 'UNKNOWN_UPDATE_CONTROL'
    result = {'state': 'PASS_ACTUAL_WORKER_BOUNDARY', 'rows': rows,
              'helper': str(args.helper), 'helper_sha256': digest(args.helper),
              'fixture_sha256': package['expectedSHA256'], 'synthetic_payload_not_installed': True,
              'timeout_then_natural_completion_recorded_separately': True,
              'all_owned_worker_pids_terminal': True, 'scratch': str(root),
              'scope': 'Actual worker CLI/staging/errors and suspended live-worker timeout; not a network timeout or updater installation'}
    (root / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
