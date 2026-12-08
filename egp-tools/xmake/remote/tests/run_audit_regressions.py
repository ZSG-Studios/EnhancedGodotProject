#!/usr/bin/env python3
"""Maintained focused pipeline checks for a frozen dev-server candidate."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=('dispatcher', 'windows', 'linux', 'source', 'updater', 'updater-client', 'collect', 'updater-control-residual', 'updater-cache-residual', 'all'), required=True)
    parser.add_argument('--predecessor-transport', type=Path)
    parser.add_argument('--scratch', type=Path)
    parser.add_argument('--source-assembly', action='store_true', help='Requires an already isolated private-mount CAS marker')
    parser.add_argument('--updater-helper', type=Path)
    parser.add_argument('--updater-helper-sha256')
    parser.add_argument('--updater-client', type=Path)
    parser.add_argument('--updater-client-sha256')
    parser.add_argument('--collect-client', type=Path)
    parser.add_argument('--collect-predecessor', type=Path)
    parser.add_argument('--collect-artifacts', type=Path)
    parser.add_argument('--residual-predecessor', type=Path)
    args = parser.parse_args()
    windows = os.name == 'nt' and os.environ.get('COMPUTERNAME', '').lower() == 'dev-server-win'
    fedora = sys.platform == 'linux' and os.environ.get('WSL_DISTRO_NAME') == 'DevBuild-Fedora-45' and os.getuid() == 1000
    if not (windows or fedora):
        parser.error('Run frozen checks on native dev-server Windows or its Fedora ext4 workspace')
    source_case = args.case == 'source' or (args.case == 'all' and fedora)
    if source_case and (not fedora or not args.predecessor_transport):
        parser.error('Source byte-path checks need Fedora and an explicit frozen --predecessor-transport')
    if args.case == 'updater' and (not windows or not args.updater_helper or not args.updater_helper_sha256 or not args.scratch):
        parser.error('Updater case requires native Windows and explicit isolated helper/hash/new scratch')
    if args.case == 'updater-client' and (not windows or not args.updater_client or not args.updater_client_sha256 or not args.updater_helper or not args.updater_helper_sha256 or not args.scratch):
        parser.error('Updater caller case requires native Windows and frozen client/helper hashes/new scratch')
    if args.case == 'collect' and (not args.collect_predecessor or not args.collect_artifacts or not args.scratch):
        parser.error('Historical collection case requires frozen predecessor/artifacts/new scratch')
    if args.case == 'updater-control-residual' and (not args.updater_helper or not args.updater_helper_sha256 or not args.scratch):
        parser.error('Updater control residual requires frozen helper/hash/new scratch')
    if args.case == 'updater-cache-residual' and (not args.residual_predecessor or not args.scratch):
        parser.error('Updater cache residual requires frozen predecessor/new scratch')
    tests = Path(__file__).resolve().parent
    remote = tests.parent
    cases = []
    if args.case in ('dispatcher', 'all'):
        cases.append(('dispatcher', [str(tests / 'test_pipeline_audit.py'), '-v']))
    if args.case in ('windows', 'all'):
        for name in ('test_windows_audit.py', 'test_windows.py', 'test_windows_resource.py'):
            cases.append((name, [str(tests / name), '-v']))
    if args.case in ('linux', 'all'):
        cases.append(('linux', [str(tests / 'test_linux_custody_audit.py'), '-v']))
    if source_case:
        scratch = args.scratch or Path('/srv/devbuild/egp/audit-pipeline-repairs') / ('source-sync-' + uuid.uuid4().hex)
        cases.append(('source', [str(tests / 'test_source_transport_audit.py'),
            '--transport', str(remote / 'source_transport.py'),
            '--predecessor', str(args.predecessor_transport.resolve()),
            '--receiver', str(remote / 'git_sync.py'), '--scratch', str(scratch)]))
    if source_case and args.source_assembly:
        if args.scratch is None:
            parser.error('Actual assembly requires explicit scratch bound to the private CAS marker')
        cases[-1][1].append('--assembly')
    if args.case == 'updater':
        cases.append(('updater', [str(tests / 'test_updater_worker_deep.py'), '--helper', str(args.updater_helper),
            '--helper-sha256', args.updater_helper_sha256, '--scratch', str(args.scratch)]))
    if args.case == 'updater-client':
        cases.append(('updater-client', [str(tests / 'test_updater_client_deep.py'),
            '--client', str(args.updater_client), '--client-sha256', args.updater_client_sha256,
            '--helper', str(args.updater_helper), '--helper-sha256', args.updater_helper_sha256, '--scratch', str(args.scratch)]))
    if args.case == 'collect':
        cases.append(('collect', [str(tests / 'test_pipeline_collect_routes.py'),
            '--client', str(args.collect_client or remote / 'server_pipeline.py'),
            '--predecessor', str(args.collect_predecessor), '--artifacts', str(args.collect_artifacts), '--scratch', str(args.scratch)]))
    if args.case == 'updater-control-residual':
        cases.append(('updater-control-residual', [str(tests / 'test_updater_control_residuals.py'),
            '--helper', str(args.updater_helper), '--helper-sha256', args.updater_helper_sha256, '--scratch', str(args.scratch)]))
    if args.case == 'updater-cache-residual':
        cases.append(('updater-cache-residual', [str(tests / 'test_updater_cache_residuals.py'),
            '--client', str(args.updater_client or remote / 'server_pipeline.py'),
            '--predecessor', str(args.residual_predecessor), '--scratch', str(args.scratch)]))
    environment = os.environ.copy()
    scratch_root = None
    if fedora:
        boundary = Path('/srv/devbuild/egp/audit-pipeline-repairs')
        filesystem = subprocess.check_output(['/usr/bin/findmnt', '-n', '-o', 'FSTYPE', '-T', str(boundary)], text=True).strip()
        if filesystem != 'ext4' or any(path.is_symlink() for path in [boundary, *boundary.parents]):
            parser.error('Disposable tests require the owned ext4 namespace without links')
        scratch_root = tempfile.mkdtemp(prefix='audit-runner-', dir=boundary)
        environment['TMPDIR'] = scratch_root
    rows = []
    for name, argv in cases:
        result = subprocess.run([sys.executable, '-I', '-B', *argv], check=False, env=environment)
        rows.append({'case': name, 'exit': result.returncode})
    print(json.dumps({'scope': 'frozen pipeline boundary checks; no engine/game build or deployment', 'scratch': scratch_root, 'results': rows}))
    return 0 if all(row['exit'] == 0 for row in rows) else 1


if __name__ == '__main__':
    raise SystemExit(main())
