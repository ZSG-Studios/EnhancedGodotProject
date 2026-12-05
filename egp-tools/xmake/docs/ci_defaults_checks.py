"""Focused default-routing and prerequisite checks; no build or hosted dispatch."""
import argparse
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest import mock
import yaml

sys.dont_write_bytecode = True


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', required=True)
    a = p.parse_args()
    root = Path(__file__).resolve().parents[3]
    output = Path(a.output).resolve()
    if not output.is_relative_to(root/'.egp-data'):
        p.error('output must be isolated workspace .egp-data')
    output.mkdir(parents=True, exist_ok=False)
    checks = []
    profiles = root/'egp-engine/.github/actions/godot-build/profiles.py'
    source = json.loads(profiles.with_suffix('.json').read_text())
    snapshot = root/'.egp-data/archive/xmake-migration/EGP-WORKER-6/full-acceptance-ci-defaults'
    # BaseLoader avoids YAML1.1 treating the GitHub `on` key as a boolean.
    runner = yaml.load((root/'egp-engine/.github/workflows/runner.yml').read_text(), Loader=yaml.BaseLoader)

    def check(name, passed, **evidence):
        checks.append(dict(name=name, passed=bool(passed), **evidence))

    for platform, count in [('linux', 4), ('windows', 3)]:
        workflow = yaml.load((root/f'egp-engine/.github/workflows/{platform}_builds.yml').read_text(), Loader=yaml.BaseLoader)
        before = yaml.safe_load((snapshot/f'egp-engine/.github/workflows/{platform}_builds.yml').read_text())
        check(platform+' original rows preserved exactly', [r for r in source['platforms'][platform] if '-mono-template-' not in r.get('xmake-profile','')] == before['jobs'][f'build-{platform}']['strategy']['matrix']['include'])
        check(platform+' event/reusable defaults and pre-expansion producer wired',
              all(workflow['on'][event]['inputs']['egp_ci_scope']['default'] == 'supported' for event in ['workflow_call', 'workflow_dispatch']) and
              workflow['jobs'][f'build-{platform}']['needs'] == 'profiles' and
              workflow['jobs'][f'build-{platform}']['strategy']['matrix'] == '${{ fromJSON(needs.profiles.outputs.matrix) }}' and
              workflow['jobs']['profiles']['steps'][1]['env']['EGP_CI_SCOPE'] == "${{ inputs.egp_ci_scope || 'supported' }}")
        for event, scope in [('push/no-input', None), ('pull_request/no-input', ''), ('merge_group/no-input', None), ('default-dispatch', 'supported'), ('explicit-all', 'all')]:
            argv = [sys.executable, str(profiles), '--platform', platform]
            if scope is not None:
                argv += ['--scope', scope]
            child = subprocess.run(argv, capture_output=True, text=True)
            rows = json.loads(child.stdout)['include'] if child.returncode == 0 else []
            expected = source['platforms'][platform] if scope == 'all' else [r for r in source['platforms'][platform] if r.get('xmake-profile') in source['supported_profiles']]
            check(platform+' '+event+' real matrix CLI', child.returncode == 0 and rows == expected and (scope == 'all' or len(rows) == count),
                  command=argv, exit=child.returncode, selected=[r['cache-name'] for r in rows], stdout=child.stdout, stderr=child.stderr)
        for scope in ['bogus', 'ALL']:
            argv = [sys.executable, str(profiles), '--platform', platform, '--scope', scope]
            child = subprocess.run(argv, capture_output=True, text=True)
            check(platform+' rejects '+scope, child.returncode == 2 and not child.stdout, command=argv, exit=child.returncode, stderr=child.stderr)
        steps = workflow['jobs'][f'build-{platform}']['steps']
        guard = next(s for s in steps if s['name'] == 'Reject explicitly requested unported capability')
        child = subprocess.run(['bash', '-c', guard['run']], env=dict(os.environ, EGP_LEGACY_NAME='preserved legacy requirement', EGP_LEGACY_TARGET='template_release', EGP_LEGACY_OPTIONS='use_mingw=yes'), capture_output=True, text=True)
        check(platform+' explicit unsupported action fails before provisioning', child.returncode == 2 and 'use_mingw=yes' in child.stdout,
              command=['bash', '-c', guard['run']], exit=child.returncode, stdout=child.stdout)
        installer_steps = [s for s in steps if s['name'] in ['Download Direct3D 12 SDK components', 'Download pre-built AccessKit']]
        check(platform+' supported rows never run bulk host installers', all(s['if'] == '${{ !matrix.xmake-profile }}' for s in installer_steps))
    check('runner push/default dispatch routes supported and macOS explicit all only',
          runner['on']['workflow_dispatch']['inputs']['egp_ci_scope']['default'] == 'supported' and
          all(runner['jobs'][job]['with']['egp_ci_scope'] == "${{ inputs.egp_ci_scope || 'supported' }}" for job in ['linux-build','windows-build']) and
          runner['jobs']['macos-build']['if'].startswith("(inputs.egp_ci_scope == 'all')"))
    action = yaml.load((root/'egp-engine/.github/actions/godot-build/action.yml').read_text(), Loader=yaml.BaseLoader)
    stages = action['runs']['steps']
    provision = next(s for s in stages if s['name'] == 'Provision exact clean-runner inputs')
    check('provision failure is required before native build', stages.index(provision) < next(i for i,s in enumerate(stages) if s['name'] == 'Compile requested native profile') and 'continue-on-error' not in provision and '|| true' not in provision['run'])
    helper = root/'egp-tools/xmake/docs/ci_prerequisites.py'
    spec = importlib.util.spec_from_file_location('ci_prerequisites', helper)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    metadata = json.loads((root/'egp-tools/xmake/dependencies/mesa-nir.json').read_text())
    archive = root/metadata['local_cache']/Path(metadata['url']).name
    # Real fresh extraction of the already qualified pinned archive; no new acquisition.
    fresh = output/'mesa-fresh'
    fresh.mkdir()
    receipt = module.acquire_mesa(fresh, metadata, str(archive))
    check('real pinned Mesa fresh extraction and version/library', len(receipt['files']) == 410 and receipt['source_version'] == metadata['source_version'] and (Path(receipt['destination'])/metadata['library']).is_file(),
          archive_sha256=receipt['archive_sha256'], files=len(receipt['files']), receipt=receipt)
    prior = {r['path']: module.digest(Path(receipt['destination'])/r['path']) for r in receipt['files']}
    module.acquire_mesa(fresh, metadata, str(archive))
    check('existing exact Mesa cache reused unchanged', all(module.digest(Path(receipt['destination'])/p) == h for p,h in prior.items()))
    bad = output/'bad.zip'
    bad.write_bytes(b'not the pinned archive')
    try:
        module.acquire_mesa(fresh, metadata, str(bad))
        rejected = False
    except ValueError:
        rejected = True
    check('bad archive rejects and preserves accepted Mesa', rejected and all(module.digest(Path(receipt['destination'])/p) == h for p,h in prior.items()))
    download_root = output/'mesa-mocked-download'
    download_root.mkdir()
    with mock.patch('urllib.request.urlopen', return_value=io.BytesIO(archive.read_bytes())) as opener:
        # Pass opener explicitly; default binding remains the real production URL opener.
        acquired = module.acquire_mesa(download_root, metadata, opener=opener)
        check('mocked exact HTTPS download publishes only verified archive', opener.call_count == 1 and len(acquired['files']) == 410,
              mocked=True, requested_url=opener.call_args.args[0])
    offline = output/'mesa-offline'
    offline.mkdir()
    with mock.patch('urllib.request.urlopen', side_effect=OSError('offline fixture')) as opener:
        try:
            module.acquire_mesa(offline, metadata, opener=opener)
            failed = False
        except OSError:
            failed = True
        check('download failure propagates without extraction/accepted receipt', failed and not (offline/metadata['local_cache']/metadata['extract_subdir']).exists(), mocked=True)
    plan_root = output/'plan-root'
    plan_root.mkdir()
    argv = [sys.executable, str(helper), '--workspace', str(plan_root), '--engine-source', str(root/'egp-engine'), '--platform', 'windows', '--profile', 'windows-mono-editor', '--workspace-ref', '8d4aaa8f613e95f4ead8af1301babc3155b9b401', '--engine-ref', '277de86547d2db2477cf1c3bc4135c801bb064d0', '--plan']
    child = subprocess.run(argv, capture_output=True, text=True)
    check('real clean Windows prerequisite CLI plan no acquisition/build', child.returncode == 0 and json.loads(child.stdout)['state'] == 'PLAN_ONLY', command=argv, exit=child.returncode, stdout=child.stdout, stderr=child.stderr)
    # Whole entrypoint failure test: no real Git/SDK/network changes or process builds.
    failure_root = output/'preflight-failure'
    failure_root.mkdir()
    refs = ['8d4aaa8f613e95f4ead8af1301babc3155b9b401', '277de86547d2db2477cf1c3bc4135c801bb064d0']
    mocked_calls = []
    def process(argv, **kwargs):
        mocked_calls.append(argv)
        value = refs[0] if argv[:3] == ['git', '-C', str(failure_root)] and 'rev-parse' in argv else refs[1] if 'rev-parse' in argv else '10.0.100' if argv[0] == 'dotnet' else ''
        return subprocess.CompletedProcess(argv, 0, value, '')
    arguments = [str(helper), '--workspace', str(failure_root), '--engine-source', str(root/'egp-engine'), '--platform', 'linux', '--profile', 'linux-mono-editor', '--workspace-ref', refs[0], '--engine-ref', refs[1]]
    with mock.patch.object(sys, 'argv', arguments), mock.patch.object(module.subprocess, 'run', side_effect=process), mock.patch.object(module.urllib.request, 'urlopen', side_effect=OSError('NuGet offline fixture')):
        code = module.main()
    failure_receipt = json.loads((failure_root/'.egp-data/logs/xmake/ci/prerequisites/linux-mono-editor.json').read_text())
    check('NuGet failure fails required preflight and prevents any build', code == 2 and failure_receipt['state'] == 'FAILED' and all('build' not in argv and 'restore' not in argv for argv in mocked_calls), mocked=True, exit=code, error=failure_receipt.get('error'))
    selection = json.loads((failure_root/'.egp-data/global.json').read_text())
    product_selection = json.loads((root/'egp-engine/modules/mono/global.json').read_text())
    check('generated SDK exact version blocks newer host majors without source mutation', selection['sdk']['version'] == product_selection['sdk']['version'] and selection['sdk']['rollForward'] == 'disable' and product_selection['sdk']['rollForward'] == 'latestMajor')
    # Source gate/pins remain exact, not new graph-source acceptance.
    for row in json.loads((snapshot/'manifest.json').read_text()):
        path = root/row['path']
        if path.suffix == '.yml':
            import re
            before = (snapshot/row['path']).read_bytes()
            old_pins = set(re.findall(rb'uses: ([^\r\n]+@[^\r\n]+)', before))
            new_pins = set(re.findall(rb'uses: ([^\r\n]+@[^\r\n]+)', path.read_bytes()))
            check(row['path']+' action pins preserved', new_pins == old_pins)
    result = {'checks': checks, 'passed': sum(r['passed'] for r in checks), 'total': len(checks),
              'compiler_runs': 0, 'hosted_runs': 0, 'real_downloads': 0,
              'reused_checks': '.egp-data/logs/xmake-migration/EGP-WORKER-6/full-acceptance-ci/check1/checks.json except invalidated matrix-selection cases',
              'python': sys.version, 'yaml': yaml.__version__}
    (output/'checks.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k != 'checks'}))
    return 0 if all(row['passed'] for row in checks) else 1


if __name__ == '__main__':
    sys.exit(main())
