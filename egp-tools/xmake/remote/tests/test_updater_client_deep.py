#!/usr/bin/env python3
"""Native server caller/helper/worker controls with an explicit local transport."""
import argparse
import ast
import base64
import ctypes
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

REAL_RUN = subprocess.run
REAL_POPEN = subprocess.Popen
PS = 'C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe'


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LocalTransport:
    """Only replaces SSH/SCP transport; never synthesizes worker/caller output."""
    def __init__(self, root, stage):
        self.root, self.stage = root, stage
        self.rows, self.workers = [], []
        self.timeout_next_stage = False
        self.native = ctypes.WinDLL('ntdll')
        self.native.NtSuspendProcess.argtypes = [ctypes.c_void_p]
        self.native.NtResumeProcess.argtypes = [ctypes.c_void_p]

    def owned(self, value):
        path = Path(value)
        assert path.is_absolute() and '..' not in path.parts
        assert path.is_relative_to(self.root), ('outside test root', str(path))
        for part in (path, *path.parents):
            if part.exists():
                info = part.lstat()
                assert not part.is_symlink() and not getattr(info, 'st_file_attributes', 0) & 0x400
        return path

    def record(self, row):
        self.rows.append(row)
        save(self.root / 'transport.json', self.rows)

    def worker(self, argv, script, match, kwargs):
        helper, request_path = map(self.owned, match.groups())
        prefix = script[:match.start()] + "; Write-Output 'VERIFIED_TRANSPORT_INPUTS'"
        encoded = base64.b64encode(prefix.encode('utf-16le')).decode()
        checked = REAL_RUN([PS, '-NoProfile', '-NonInteractive', '-EncodedCommand', encoded],
                           capture_output=True, text=True, timeout=30)
        self.record(dict(kind='actual-powershell-hash-checks', original_argv=argv,
                         exit=checked.returncode, stdout=checked.stdout, stderr=checked.stderr))
        if checked.returncode:
            return subprocess.CompletedProcess(argv, checked.returncode, checked.stdout, checked.stderr)
        request = json.loads(request_path.read_bytes())
        number = len(self.workers) + 1
        stdout = self.root / ('worker-%02d.stdout.log' % number)
        stderr = self.root / ('worker-%02d.stderr.log' % number)
        command = [sys.executable, '-I', '-B', str(helper), '--worker-file', str(request_path)]
        with stdout.open('xb') as out, stderr.open('xb') as err:
            process = REAL_POPEN(command, stdout=out, stderr=err, stdin=subprocess.DEVNULL)
        row = dict(pid=process.pid, action=request['action'], request=str(request_path),
                   request_sha256=sha(request_path), helper=str(helper), helper_sha256=sha(helper),
                   argv=command, stdout=str(stdout), stderr=str(stderr), state='WORKING')
        self.workers.append(row)
        save(self.root / 'workers.json', self.workers)
        caught = None
        if self.timeout_next_stage and request['action'] == 'update-stage':
            self.timeout_next_stage = False
            suspended = False
            handle = ctypes.c_void_p(int(process._handle))
            try:
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline and process.poll() is None:
                    if list((self.stage / 'objects/sha256').glob('.partial-*')):
                        assert self.native.NtSuspendProcess(handle) == 0
                        suspended = True
                        row['partial_observed'] = True
                        break
                    time.sleep(.001)
                assert suspended, 'Missed partial; retain this attempt, choose changed fixture input'
                try:
                    process.wait(timeout=.15)
                except subprocess.TimeoutExpired as error:
                    caught = error
                    row['timeout'] = dict(seconds=error.timeout, remote_work_cancelled=False,
                                          retained_popen_handle=True, injected_after_actual_partial=True)
                    save(self.root / 'workers.json', self.workers)
                else:
                    raise AssertionError('Suspended worker unexpectedly exited')
            finally:
                if suspended:
                    status = self.native.NtResumeProcess(handle)
                    row['resume_ntstatus'] = status
                    save(self.root / 'workers.json', self.workers)
                    assert status == 0, 'Retain exact suspended process custody; do not resubmit'
                # Popen owns its exact handle; never reopen by PID or close it here.
        code = process.wait(timeout=150)
        text = stdout.read_text(encoding='utf-8-sig')
        errors = stderr.read_text(encoding='utf-8-sig')
        row.update(state='TERMINAL', exit=code, late_completion_after_timeout=caught is not None,
                   stdout_sha256=sha(stdout), stderr_sha256=sha(stderr))
        if code == 0:
            row['actual_receipt'] = json.loads(text)
            assert row['actual_receipt']['applied'] is False
        save(self.root / 'workers.json', self.workers)
        self.record(dict(kind='actual-worker-terminal', pid=process.pid, exit=code,
                         action=request['action'], original_argv=argv, late=caught is not None))
        if caught is not None:
            # Re-raise the original wait exception; production run_update and
            # update_command/automatic_updates must preserve its uncertainty.
            raise caught
        return subprocess.CompletedProcess(argv, code, text, errors)

    def run(self, argv, *args, **kwargs):
        if not isinstance(argv, list) or not argv:
            return REAL_RUN(argv, *args, **kwargs)
        if argv[0] == 'scp':
            assert argv[1] == '-F' and 'StrictHostKeyChecking=yes' in argv
            source = self.owned(argv[-2])
            assert argv[-1].startswith('dev-server:')
            destination = self.owned(argv[-1][len('dev-server:'):])
            assert destination.is_relative_to(self.stage / 'controls') and not destination.exists()
            shutil.copyfile(source, destination)
            self.record(dict(kind='actual-native-copy', original_argv=argv, source=str(source),
                             destination=str(destination), source_sha256=sha(source),
                             destination_sha256=sha(destination)))
            assert sha(source) == sha(destination)
            return subprocess.CompletedProcess(argv, 0, '', '')
        if argv[0] != 'ssh':
            return REAL_RUN(argv, *args, **kwargs)
        assert argv[-2] == 'dev-server' and 'StrictHostKeyChecking=yes' in argv
        encoded = argv[-1].split('-EncodedCommand ', 1)[1]
        script = base64.b64decode(encoded).decode('utf-16le')
        match = re.search(r"; & 'C:/EGPTools/python/python.exe' -B '([^']+)' --worker-file '([^']+)'; exit \$LASTEXITCODE$", script)
        if match:
            return self.worker(argv, script, match, kwargs)
        create = re.search(r"New-Item -ItemType Directory -Path '([^']+)' -ErrorAction Stop \| Out-Null$", script)
        assert create is not None, 'Adapter accepts only exact production create/hash/worker protocol'
        destination = self.owned(create.group(1))
        assert destination.is_relative_to(self.stage / 'controls') and not destination.exists()
        result = REAL_RUN([PS, '-NoProfile', '-NonInteractive', '-EncodedCommand', encoded],
                          capture_output=True, text=True, timeout=30)
        self.record(dict(kind='actual-powershell-create', original_argv=argv,
                         exit=result.returncode, stdout=result.stdout, stderr=result.stderr))
        return subprocess.CompletedProcess(argv, result.returncode, result.stdout, result.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--client', type=Path, required=True)
    parser.add_argument('--client-sha256', required=True)
    parser.add_argument('--helper', type=Path, required=True)
    parser.add_argument('--helper-sha256', required=True)
    parser.add_argument('--scratch', type=Path, required=True)
    args = parser.parse_args()
    if os.name != 'nt' or os.environ.get('COMPUTERNAME', '').lower() != 'dev-server-win':
        parser.error('Native dev-server only')
    root = args.scratch.absolute()
    boundary = Path('C:/DevBuild/egp/audit-pipeline-deep')
    assert root.is_relative_to(boundary) and root.name.startswith('updater-client-')
    assert '..' not in root.parts and not root.exists()
    assert sha(args.client) == args.client_sha256 and sha(args.helper) == args.helper_sha256
    declared = [ast.literal_eval(node.value) for node in ast.parse(args.helper.read_bytes()).body
                if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'ROOT' for t in node.targets)]
    stage = root / 'update-staging'
    assert declared == [str(stage).replace('\\', '/')]
    root.mkdir()
    temp = root / 'temp'
    temp.mkdir()
    tempfile.tempdir = str(temp)
    fixture_paths = []
    for index, chunk in enumerate((bytes(range(256)) * 4096, b'U' * (1024 * 1024))):
        path = root / ('fixture-%d.bin' % index)
        with path.open('xb') as stream:
            for _ in range(32):
                stream.write(chunk)
        fixture_paths.append(path)
    packages = []
    for fixture in fixture_paths:
        packages.append(dict(id='dotnet-runtime-windows-x64', version='11.0.1', platform='windows-x64',
            url='https://builds.dotnet.microsoft.com/dotnet/Runtime/11.0.1/dotnet-runtime-11.0.1-win-x64.zip',
            officialOrigin='https://builds.dotnet.microsoft.com', size=fixture.stat().st_size,
            expectedSHA256=sha(fixture), existingArchive=str(fixture),
            provenance='Synthetic boundary payload only; never official or installed'))
    packages.append(dict(packages[0], expectedSHA256='0' * 64))
    cases = []
    sources = {}
    for name, package in zip(('positive', 'timeout', 'error'), packages):
        folder = root / name
        folder.mkdir()
        client, helper = folder / 'server_pipeline.py', folder / 'update_helper.py'
        shutil.copyfile(args.client, client)
        shutil.copyfile(args.helper, helper)
        manifest = folder / 'update-packages.json'
        save(manifest, {'schema': 1, 'packages': [package]})
        workspace = folder / 'workspace'
        cache = workspace / '.egp-data/cache/server-pipeline'
        cache.mkdir(parents=True)
        defaults = cache / 'defaults.json'
        save(defaults, dict(schema='egp-server-defaults-1', updates=dict(
            helper_sha256=sha(helper), manifest_sha256=sha(manifest))))
        config = folder / 'transport-only.config'
        config.write_text('# Native transport adapter; contains no SSH keys\n')
        cases.append((name, client, workspace, config))
        for path in (client, helper, manifest, defaults):
            sources[str(path)] = sha(path)
    save(root / 'source-freeze.json', sources)
    adapter = LocalTransport(root, stage)
    previous = subprocess.run
    results = []
    try:
        subprocess.run = adapter.run
        for name, path, workspace, config in cases:
            client = load(path, 'updater_caller_' + name)
            os.environ['EGP_WORKSPACE_ROOT'] = str(workspace)
            if name == 'positive':
                call_args = argparse.Namespace(command='update-stage', manifest=None, manifest_sha256=None,
                    ssh_config=str(config), receipts=str(workspace / '.egp-data/receipts'), existing_archive=None)
                for expected_reuse in (False, True):
                    receipt = client.update_command(call_args)
                    assert receipt['staged'][0]['reused'] is expected_reuse
                results.append(dict(case=name, stage_and_reuse=True))
                continue
            before = {str(p.relative_to(stage)): sha(p) for p in (stage / 'objects').rglob('*') if p.is_file()}
            adapter.timeout_next_stage = name == 'timeout'
            client.automatic_updates(argparse.Namespace(ssh_config=str(config)))
            advisory = json.loads((workspace / '.egp-data/cache/server-pipeline/last-update.json').read_bytes())
            assert advisory['applied'] is False and advisory['complete'] is False
            check, failure = advisory['actions']
            assert check['action'] == 'update-check' and 'receipt' in check
            assert check['receipt']['applied'] is False
            assert failure['action'] == 'update-stage' and failure['state'] == 'FAILED_ADVISORY'
            if name == 'timeout':
                assert failure['error_type'] == 'TimeoutExpired'
                assert failure['remote_state'] == 'UNKNOWN_UPDATE_CONTROL' and failure['remote_work_cancelled'] is False
                assert Path(failure['remote_namespace']).is_relative_to(stage / 'controls')
                timed = json.loads(Path(failure['failure_receipt']).read_bytes())
                assert timed['state'] == 'FAILED_ADVISORY' and timed['remote_state'] == 'UNKNOWN_UPDATE_CONTROL'
                assert timed['remote_namespace'] == failure['remote_namespace'] and timed['applied'] is False
                late = [row for row in adapter.workers if row.get('late_completion_after_timeout')]
                assert len(late) == 1 and late[0]['exit'] == 0
            else:
                assert failure['error_type'] == 'RuntimeError' and 'Payload digest mismatch' in failure['error']
                after = {str(p.relative_to(stage)): sha(p) for p in (stage / 'objects').rglob('*') if p.is_file()}
                assert before == after, 'Failed stage changed published objects'
            results.append(dict(case=name, advisory=advisory))
    finally:
        subprocess.run = previous
    assert all(row['state'] == 'TERMINAL' for row in adapter.workers)
    assert sources == {path: sha(path) for path in sources}, 'Frozen client/helper/manifest/defaults changed'
    assert not list(stage.rglob('.partial-*'))
    result = dict(state='PASS_ACTUAL_CALLER_HELPER_WORKER', cases=results, workers=adapter.workers,
        source_hashes=sources, sources_stable=True, all_owned_workers_terminal=True,
        transport='Native copies/PowerShell hash/create operations plus actual Popen worker; no SSH network',
        metadata='Actual update-check public metadata fetch; not package download/install',
        scope='ROOT-only derived helper and unchanged client APIs; no deployed route/pin activation')
    save(root / 'result.json', result)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
