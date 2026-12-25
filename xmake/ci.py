"""Compile-only EGP-CPP CI against an explicit qualified integration workspace/API."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workspace', required=True)
    p.add_argument('--checkout', required=True)
    p.add_argument('--api', required=True)
    p.add_argument('--api-sha256', required=True)
    p.add_argument('--xmake', required=True)
    p.add_argument('--run-id', required=True)
    p.add_argument('--preflight-only', action='store_true')
    a = p.parse_args()
    root, checkout, api, xmake = [Path(s).resolve() for s in (a.workspace, a.checkout, a.api, a.xmake)]
    if not (root / 'xmake.lua').is_file() or not xmake.is_file() or not api.is_file():
        raise ValueError('Qualified integration workspace, xmake executable and matching engine API are required')
    if len(a.api_sha256) != 64 or sha(api) != a.api_sha256:
        raise ValueError('Engine API SHA256 does not match the supplied qualification input')
    header = json.loads(api.read_text())['header']
    if (header.get('version_major'), header.get('version_minor')) != (4, 9):
        raise ValueError('This EGP fork requires its matching 4.9 API; older upstream test profiles are unsupported')
    if not a.run_id or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for c in a.run_id):
        raise ValueError('run-id must be a single safe output component')
    authored = root / 'egp-gde/godot-cpp'
    identity = {}
    for folder in ('src', 'include', 'test/src', 'test/doc_classes'):
        for source in sorted((checkout / folder).rglob('*')):
            if source.is_file():
                relative = source.relative_to(checkout)
                other = authored / relative
                if not other.is_file() or sha(other) != sha(source):
                    raise ValueError('Integration CPP input differs from checked-out candidate: ' + str(relative))
                identity[str(relative)] = sha(source)
    for name in ('binding_generator.py', 'build_profile.py', 'make_interface_header.py',
                 'doc_source_generator.py', 'gdextension/gdextension_interface.json', 'test/build_profile.json'):
        left, right = checkout / name, authored / name
        if not left.is_file() or not right.is_file() or sha(left) != sha(right):
            raise ValueError('Integration CPP generator/profile differs from checkout: ' + name)
        identity[name] = sha(left)
    if not identity:
        raise ValueError('Checked-out CPP source inventory is empty')
    base = root / '.egp-data/tests/ci-cpp' / a.run_id
    base.mkdir(parents=True, exist_ok=True)
    plat, arch = ('windows', 'x64') if sys.platform == 'win32' else ('linux', 'x86_64') if sys.platform == 'linux' else (None, None)
    if not plat:
        raise ValueError('This compile-only CI currently supports Linux x64 and Windows x64; macOS runner acceptance remains open')
    result = {'source_identity': identity, 'api': str(api), 'api_sha256': sha(api),
              'xmake': str(xmake), 'xmake_sha256': sha(xmake), 'plat': plat, 'arch': arch,
              'runtime_tests': False, 'preflight_only': a.preflight_only, 'commands': []}
    receipt = base / 'ci-receipt.json'
    env = dict(os.environ, XMAKE_CONFIGDIR=str(base / 'config'),
               XMAKE_GLOBALDIR=str(base / 'global'), XMAKE_ROOT='y', XMAKE_COLORTERM='nocolor')
    if not a.preflight_only:
        for mode in ('debug', 'release'):
            commands = [[str(xmake), 'f', '-y', '-p', plat, '-a', arch, '-m', mode,
                         '--egp_generated_root=' + str(base / '.egp-data'), '--egp_api=' + str(api)],
                        [str(xmake), 'build', '-j2', 'egp-cpp-tests']]
            for index, cmd in enumerate(commands):
                log = base / (mode + '-' + str(index) + '.log')
                with log.open('w') as f:
                    child = subprocess.run(cmd, cwd=root, env=env, stdout=f, stderr=subprocess.STDOUT)
                result['commands'].append({'command': cmd, 'cwd': str(root), 'exit': child.returncode, 'log': str(log)})
                receipt.write_text(json.dumps(result, indent=2) + '\n')
                if child.returncode:
                    return child.returncode
    receipt.write_text(json.dumps(result, indent=2) + '\n')
    print(receipt)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
