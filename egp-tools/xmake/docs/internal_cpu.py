"""Explicit Linux internal-test CPU subset; inherited socket denial, no full suite."""
import argparse
import ctypes.util
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

LIGHTMAP_FILTER = '[LightmapGI] Probe data survives a headless text-to-binary round trip'
ALLOWED_FILTERS = ('[Vector2]*', '[AABB]*', '[Math]*', LIGHTMAP_FILTER)
EXPECTED_CASE_COUNTS = {LIGHTMAP_FILTER: 1}


def suite_manifest(filters=()):
    """Describe the maintained runner's bounded scope, never binary contents."""
    selected = list(filters)
    if selected:
        selected_filters(','.join(selected))
    return {'schema': 1, 'suite': 'internal-cpu-bounded-subsets',
            'platform': 'linux', 'architecture': 'x86_64',
            'allowed_filters': list(ALLOWED_FILTERS), 'selected_filters': selected,
            'exact_case_counts': dict(EXPECTED_CASE_COUNTS),
            'full_suite_executed': False, 'runtime_executed': False,
            'coverage': 'Only the selected doctest name filters; not the complete engine internal suite.',
            'runtime_counts': 'Recorded in the terminal receipt after execution; not inferred from source.',
            'contract_checks': {'path': 'egp-tools/xmake/docs/test_internal_cpu.py',
                                'command': 'python3 -B egp-tools/xmake/docs/test_internal_cpu.py',
                                'host': 'dev-server', 'product_launches': 0}}


def selected_filters(value):
    items = value.split(',') if value else []
    if not items or len(set(items)) != len(items) or any(item not in ALLOWED_FILTERS for item in items):
        raise ValueError('Select explicit comma-separated CPU filters from ' + ','.join(ALLOWED_FILTERS) + '; no full suite')
    if len(items) != 1 and any(item in EXPECTED_CASE_COUNTS for item in items):
        raise ValueError('Run each exact-count persistence case separately from wildcard suites')
    return items


def run(args):
    filters = selected_filters(args.filters)
    if sys.platform != 'linux' or not ctypes.util.find_library('seccomp'):
        raise ValueError('Linux libseccomp is required; no unguarded or Windows execution')
    root = Path(args.workspace).resolve()
    data = root / '.egp-data'
    binary, source, output = (Path(getattr(args, key)).resolve() for key in ('binary', 'source', 'output'))
    if not all(path.is_relative_to(data) for path in (binary, source, output)):
        raise ValueError('Binary, generated source and evidence must stay under selected workspace .egp-data')
    if source != binary.parent.parent / 'source' or output.is_relative_to(source) or source.is_relative_to(output):
        raise ValueError('Require the matching engine-tests source; evidence cannot overlap source')
    if binary.name != 'godot-tests' or not binary.is_file() or not (source / 'tests/data').is_dir():
        raise ValueError('Require actual godot-tests and its generated engine-tests source with tests/data')
    if not 1 <= args.timeout <= 120:
        raise ValueError('CPU timeout must be 1..120 seconds')
    shared = root / 'egp-tools/xmake/validation/compatibility.py'
    spec = importlib.util.spec_from_file_location('egp_socket_guard', shared)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    output.mkdir(parents=True, exist_ok=False)
    userdata = output / 'userdata'
    env = dict(os.environ, DOTNET_EnableDiagnostics='0', DOTNET_CLI_TELEMETRY_OPTOUT='1')
    for key, name in [('XDG_CACHE_HOME', 'cache'), ('XDG_CONFIG_HOME', 'config'),
                      ('XDG_DATA_HOME', 'data'), ('DOTNET_CLI_HOME', 'dotnet'),
                      ('APPDATA', 'roaming'), ('LOCALAPPDATA', 'local')]:
        path = userdata / name
        path.mkdir(parents=True)
        env[key] = str(path)
    # TestUtils creates cache/godot_test nonrecursively, so its parents exist now.
    command = [str(binary), '--test', '--headless', '--rendering-method', 'dummy',
               '--rendering-driver', 'dummy', '--test-case=' + ','.join(filters), '--no-colors=true']
    receipt = {'schema': 1, 'filters': filters, 'suite_manifest': suite_manifest(filters),
               'command': command, 'cwd': str(source),
               'binary_sha256': hashlib.sha256(binary.read_bytes()).hexdigest(),
               'guard_source': str(shared), 'guard_sha256': hashlib.sha256(shared.read_bytes()).hexdigest(),
               'socket_free': True, 'full_suite_executed': False,
               'expected_case_count': sum(EXPECTED_CASE_COUNTS[f] for f in filters)
                    if all(f in EXPECTED_CASE_COUNTS for f in filters) else None, 'environment': {key: env[key] for key in env if key.startswith('XDG_') and key.endswith('_HOME') or key in ('DOTNET_EnableDiagnostics', 'DOTNET_CLI_TELEMETRY_OPTOUT', 'DOTNET_CLI_HOME', 'APPDATA', 'LOCALAPPDATA')},
               'state': 'WORKING', 'started': time.time()}

    def save():
        (output / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')

    save()
    # Fail closed if the inherited filter cannot actually deny socket creation.
    probe = ('import socket,sys\ntry:\n s=socket.socket()\nexcept PermissionError:\n sys.exit(0)\n'
             'else:\n s.close();sys.exit(1)\n')
    try:
        checked = subprocess.run([sys.executable, '-c', probe], env=env, cwd=source,
                                 preexec_fn=module.socket_filter, text=True, capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError) as error:
        receipt.update(state='FAILED', reason='socket-denial probe could not complete: '+str(error))
        save()
        raise
    receipt['guard_probe'] = {'exit': checked.returncode, 'stdout': checked.stdout, 'stderr': checked.stderr}
    if checked.returncode or checked.stderr:
        receipt.update(state='FAILED', reason='inherited socket-denial probe failed')
        save()
        return 1
    try:
        child = subprocess.Popen(command, cwd=source, env=env, preexec_fn=module.socket_filter,
                                 text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except (OSError, subprocess.SubprocessError) as error:
        receipt.update(state='FAILED', reason='guarded test child could not start: '+str(error))
        save()
        raise
    receipt['pid'] = child.pid
    receipt['suite_manifest']['runtime_executed'] = True
    save()
    try:
        stdout, stderr = child.communicate(timeout=args.timeout)
    except subprocess.TimeoutExpired:
        child.kill()
        stdout, stderr = child.communicate()
        receipt['timed_out'] = True
    (output / 'stdout.log').write_text(stdout)
    (output / 'stderr.log').write_text(stderr)
    cases = re.search(r'\[doctest\] test cases:\s*(\d+)\s*\|\s*(\d+) passed\s*\|\s*(\d+) failed\s*\|\s*(\d+) skipped', stdout)
    assertions = re.search(r'\[doctest\] assertions:\s*(\d+)\s*\|\s*(\d+) passed\s*\|\s*(\d+) failed', stdout)
    accepted = (child.returncode == 0 and not receipt.get('timed_out') and not stderr.strip()
                and cases is not None and assertions is not None and '[doctest] Status: SUCCESS!' in stdout
                and not re.search(r'(?m)^(?:ERROR:|SCRIPT ERROR:)', stdout))
    if cases and assertions:
        values = tuple(map(int, cases.groups()))
        asserts = tuple(map(int, assertions.groups()))
        receipt['cases'] = dict(zip(('total', 'passed', 'failed', 'unrun'), values))
        receipt['assertions'] = dict(zip(('total', 'passed', 'failed'), asserts))
        accepted = accepted and values[0] > 0 and values[0] == values[1] and values[2] == 0 and asserts[0] > 0 and asserts[0] == asserts[1] and asserts[2] == 0
    receipt['binary_unchanged'] = hashlib.sha256(binary.read_bytes()).hexdigest() == receipt['binary_sha256']
    if receipt['expected_case_count'] is not None:
        accepted = accepted and cases is not None and int(cases.group(1)) == receipt['expected_case_count']
    accepted = accepted and receipt['binary_unchanged']
    receipt.update(exit=child.returncode, state='DONE' if accepted else 'FAILED', finished=time.time())
    save()
    print('Internal CPU receipt: ' + str(output / 'receipt.json'))
    return 0 if accepted else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--list-suites', action='store_true',
                        help='Print the bounded runner/filter manifest without launching a product or guard')
    for key in ('workspace', 'binary', 'source', 'filters', 'output'):
        parser.add_argument('--' + key)
    parser.add_argument('--timeout', type=int, default=120)
    args = parser.parse_args()
    if args.list_suites:
        if any(getattr(args, key) is not None for key in ('workspace', 'binary', 'source', 'filters', 'output')):
            parser.error('--list-suites cannot be combined with execution arguments')
        print(json.dumps(suite_manifest(), indent=2))
        return 0
    missing = [key for key in ('workspace', 'binary', 'source', 'filters', 'output')
               if getattr(args, key) is None]
    if missing:
        parser.error('execution requires ' + ', '.join('--' + key for key in missing))
    try:
        return run(args)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print('Internal CPU guard/prerequisite: ' + str(error), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
