"""Focused CI routing/guard checks; no compiler or engine runtime is launched.

Run from the owning workspace: python egp-tools/xmake/docs/ci_checks.py
--output <isolated .egp-data directory> [--accepted-linux-root <frozen producer>].
PyYAML is used only to read workflow declarations, not by the build helper.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import yaml


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    parser.add_argument('--accepted-linux-root')
    args = parser.parse_args()
    workspace = Path(__file__).resolve().parents[3]
    output = Path(args.output).resolve()
    if not output.is_relative_to(workspace / '.egp-data'):
        parser.error('checks must write beneath workspace .egp-data')
    output.mkdir(parents=True, exist_ok=False)
    graph = output / 'plan-workspace'
    graph.mkdir()
    (graph / 'xmake.lua').write_bytes((workspace / 'xmake.lua').read_bytes())
    helper = workspace / 'egp-tools/xmake/docs/ci.py'
    rows = []

    def command(name, argv, expected, inspect=None):
        result = subprocess.run([sys.executable, str(helper)] + argv, text=True, capture_output=True,
                                env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
        good = result.returncode == expected
        if good and inspect:
            good = bool(inspect(result))
        row = dict(name=name, command=[sys.executable, str(helper)] + argv,
                   cwd=str(Path.cwd()), expected_exit=expected, exit=result.returncode,
                   passed=good, stdout=result.stdout, stderr=result.stderr)
        rows.append(row)

    for ref in ['', 'main', 'a' * 39, 'z' * 40]:
        command('reject ref ' + repr(ref), ['validate-ref', '--ref', ref], 2)
    # Syntax acceptance only: this placeholder is never published/used as a revision.
    command('accept 40hex syntax only', ['validate-ref', '--ref', 'a' * 40], 0)
    common = ['--workspace', str(graph), '--xmake', str(workspace / '.egp-data/cache/xmake/tool/xmake-bundle-v3.1.3.linux.x86_64')]
    for profile, plat, arch, target in [('linux-mono-editor', 'linux', 'x86_64', 'egp-editor'),
                                       ('windows-mono-editor', 'windows', 'x64', 'egp-editor'),
                                       ('linux-mono-internal-tests', 'linux', 'x86_64', 'egp-engine')]:
        command(profile + ' real CLI plan', ['native', *common, '--platform', plat, '--profile', profile, '--plan'], 0,
                lambda r, a=arch, t=target: (lambda d: d['architecture'] == a and d['target'] == t and
                d['state'] == 'PLAN_ONLY' and d['commands'][0][d['commands'][0].index('-a') + 1] == a)(json.loads(r.stdout)))
    command('Windows SDK canonical x64', ['target', *common, '--platform', 'windows', '--target', 'egp-sdk', '--plan'], 0,
            lambda r: json.loads(r.stdout)['architecture'] == 'x64')
    command('unsupported architecture', ['native', *common, '--platform', 'windows', '--profile', 'windows-mono-editor', '--arch', 'arm64', '--plan'], 2)
    command('unported legacy requirements', ['native', *common, '--options', 'dev_mode=yes compiledb=yes', '--plan'], 2)
    command('unsupported template', ['native', *common, '--target', 'template_release', '--plan'], 2)
    command('SDK override forbidden', ['target', *common, '--target', 'egp-sdk', '--editor', '/unaccepted/editor', '--plan'], 2)
    command('SDK setting override forbidden', ['target', *common, '--target', 'egp-sdk', '--setting', 'egp_editor=/unaccepted/editor', '--plan'], 2)
    command('native runtime forbidden', ['native', *common, '--run', '--plan'], 2)
    command('Windows internal route forbidden', ['verify-artifact', '--workspace', str(graph), '--platform', 'windows', '--internal'], 2)
    command('missing bundle fails closed', ['verify-artifact', '--workspace', str(graph), '--platform', 'windows'], 2)
    # Exercise the actual process/error path using a failing stand-in process,
    # not a compiler mock that pretends to produce an accepted build.
    failer = output / 'fail-process'
    failer.write_text('#!/bin/sh\nexit 23\n')
    failer.chmod(0o700)
    command('configure exit23 propagates without build', ['target', '--workspace', str(graph), '--target', 'egp-sdk', '--xmake', str(failer)], 23)
    failed_receipts = [json.loads(p.read_text()) for p in
                       (graph / '.egp-data/logs/xmake/ci/tools/egp-sdk').glob('*/egp-sdk.json')
                       if json.loads(p.read_text()).get('state') == 'FAILED_COMMAND']
    if len(failed_receipts) != 1:
        raise ValueError('Expected one invocation-specific failed configure receipt')
    receipt = failed_receipts[0]
    rows.append(dict(name='failed configure executes only first process', passed=len(receipt['results']) == 1 and receipt['results'][0]['exit'] == 23))
    for plat, supported in [('linux', 4), ('windows', 3)]:
        p = workspace / f'egp-engine/.github/workflows/{plat}_builds.yml'
        data = yaml.safe_load(p.read_bytes())
        matrix = json.loads((workspace / 'egp-engine/.github/actions/godot-build/profiles.json').read_text())
        included = matrix['platforms'][plat]
        active = [row for row in included if row.get('xmake-profile') in matrix['supported_profiles']]
        excluded = [row for row in included if row not in active]
        steps = data['jobs'][f'build-{plat}']['steps']
        text = p.read_text()
        rows.append(dict(name=plat + ' scoped supported matrix retains all legacy rows',
                         passed=len(active) == supported and all('xmake-profile' in r for r in active) and
                         len(excluded) + len(active) == len(included),
                         supported=[r['cache-name'] for r in active], legacy_retained=len(excluded)))
        rows.append(dict(name=plat + ' bundle receipt upload and no duplicate SDK producers',
                         passed='${{ env.EGP_CI_ARTIFACT_DIR }}/bundle-receipt.json' in text and
                         '--target egp-sdk\n' not in text and '--target egp-engine-glue' not in text))
        action = next(s for s in steps if s.get('uses') == './.github/actions/godot-build')
        rows.append(dict(name=plat + ' explicit integration pin wiring', passed=action['with']['egp_workspace_ref'] == '${{ inputs.egp_workspace_ref }}'))
    if args.accepted_linux_root:
        command('actual frozen Linux bundle read-only verification', ['verify-artifact', '--workspace', args.accepted_linux_root, '--platform', 'linux'], 0,
                lambda r: (lambda d: d['bundle_artifacts_verified'] == 79 and d['editor_sha256'] ==
                '1bf6603f600b9cd62e1301931e48dc60cc61473ecf5f1e7500306474ab01f99c' and
                d['build_executed'] is False and d['runtime_executed'] is False)(json.loads(r.stdout)))
    invocation_command = [sys.executable, '-B', '-m', 'unittest', 'discover', '-s',
                          str(workspace / 'egp-tools/xmake/docs/tests'), '-p', 'test_ci_invocation.py', '-v']
    invocation = subprocess.run(invocation_command, capture_output=True, text=True,
                                env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
    rows.append(dict(name='per-invocation evidence regression', command=invocation_command,
                     exit=invocation.returncode, expected_exit=0, passed=invocation.returncode == 0,
                     stdout=invocation.stdout, stderr=invocation.stderr))
    result = dict(passed=sum(r['passed'] for r in rows), total=len(rows), checks=rows,
                  compiler_runs=0, engine_runtime_runs=0, hosted_execution=False,
                  helper_sha256=hashlib.sha256(helper.read_bytes()).hexdigest(),
                  python=sys.version, yaml_version=yaml.__version__)
    (output / 'checks.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({k: v for k, v in result.items() if k != 'checks'}))
    return 0 if all(r['passed'] for r in rows) else 1


if __name__ == '__main__':
    sys.exit(main())
