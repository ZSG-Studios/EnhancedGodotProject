"""Focused default-routing and prerequisite checks; no build or hosted dispatch."""
import argparse
import ast
import hashlib
import importlib.util
import io
import json
import os
import re
from types import SimpleNamespace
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
    def committed(relative):
        return subprocess.check_output(['git', '-C', str(root/'egp-engine'), 'show', 'HEAD:'+relative], text=True)

    baseline_profiles = json.loads(committed('.github/actions/godot-build/profiles.json'))
    def unchanged_profile_fields(rows):
        result = json.loads(json.dumps(rows))
        for row in result:
            for field in ('profile-options', 'legacy-options'):
                if field in row:
                    row[field] = ' '.join(token for token in row[field].split() if not token.startswith(('d3d12=', 'vulkan=')))
        return result
    # BaseLoader avoids YAML1.1 treating the GitHub `on` key as a boolean.
    runner = yaml.load((root/'egp-engine/.github/workflows/runner.yml').read_text(), Loader=yaml.BaseLoader)

    def check(name, passed, **evidence):
        checks.append(dict(name=name, passed=bool(passed), **evidence))

    for platform, count in [('linux', 4), ('windows', 3)]:
        workflow = yaml.load((root/f'egp-engine/.github/workflows/{platform}_builds.yml').read_text(), Loader=yaml.BaseLoader)
        check(platform+' non-rendering profile fields preserved', unchanged_profile_fields(source['platforms'][platform]) == unchanged_profile_fields(baseline_profiles['platforms'][platform]))
        selected = [r for r in source['platforms'][platform] if r.get('xmake-profile') in source['supported_profiles']]
        check(platform+' supported profiles explicitly select Vulkan', all('vulkan=yes' in r.get('profile-options', '').split() and 'd3d12=yes' not in r.get('profile-options', '').split() for r in selected))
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
    check('Vulkan prerequisites expose no obsolete archive acquisition API', not hasattr(module, 'acquire_mesa'))
    check('obsolete Windows shader archive manifest retired', not (root/'egp-tools/xmake/dependencies/mesa-nir.json').exists())
    remote_dir = root/'egp-tools/xmake/remote'
    sys.path.insert(0, str(remote_dir))
    remote_spec = importlib.util.spec_from_file_location('windows_remote_vulkan_checks', remote_dir/'windows.py')
    remote_module = importlib.util.module_from_spec(remote_spec)
    remote_spec.loader.exec_module(remote_module)
    remote_root = output/'remote-root'
    remote_root.mkdir()
    args = SimpleNamespace(ssh_host='dev-server', ssh_config=output/'unused-ssh-config', root=remote_root,
                           remote_workspace=r'C:\VulkanIsolated', output_root=r'C:\VulkanOutput',
                           profile='engine', mode='debug', jobs=1, target='egp-engine', arch='x64',
                           engine_target='editor', files=None, verbose=False, remote_python='python',
                           vcvars=r'C:\VS\vcvars64.bat', sdk='10.0.28000.0')
    remote = remote_module.Remote(args)
    remote.configdir = r'C:\VulkanOutput\.egp-data\config'
    remote.project_file = r'C:\VulkanOutput\.egp-data\project\xmake.lua'
    staged = dict(snapshot_root=r'C:\VulkanIsolated\snapshot', engine_root=r'C:\VulkanIsolated\engine', verified_engine_files=1)
    with mock.patch.object(remote, 'project', return_value=r'C:\VulkanOutput\.egp-data\project'), mock.patch.object(remote, 'staged', return_value=staged), mock.patch.object(remote, 'transfer'), mock.patch.object(remote, 'ps'):
        remote.compile(True)
    batch = (remote.logs/'command.cmd').read_text()
    check('actual Windows configure composition selects Vulkan without retired bootstrap arguments', '--egp_graphics=vulkan' in batch and '--egp_mesa_root' not in batch and 'd3d12' not in batch.lower(), mocked_transport=True)
    check('Windows compiler, SDK and ownership safeguards remain in generated command', args.vcvars in batch and args.sdk in batch and 'if errorlevel 1 exit /b' in batch and 'XMAKE_CONFIGDIR' in batch and 'PYTHONDONTWRITEBYTECODE=1' in batch, mocked_transport=True)
    with mock.patch.object(remote, 'invoke', return_value='') as invoke:
        remote.ps('Write-Output checked', 'source-only-check')
    ssh = invoke.call_args.args[0]
    check('strict SSH identity and batch policy preserved', ssh[0] == 'ssh' and 'StrictHostKeyChecking=yes' in ssh and 'BatchMode=yes' in ssh and str(args.ssh_config) in ssh, mocked_transport=True)
    for host in ['-oProxyCommand=bad', 'host;bad', 'host name']:
        try:
            remote_module.ssh_host(host)
            rejected = False
        except argparse.ArgumentTypeError:
            rejected = True
        check('SSH shell/option host rejected: '+host, rejected)
    with mock.patch.object(remote, 'staged', return_value={'verified_engine_files': 0}), mock.patch.object(remote, 'project') as project:
        try:
            remote.compile(False)
            rejected = False
        except ValueError:
            rejected = True
        check('engine source handoff still rejects before project/transport work', rejected and not project.called, mocked_transport=True)
    server_host = remote.ssh_host
    for host in ['dev-laptop-win', 'dev-laptop', 'localhost']:
        remote.ssh_host = host
        with mock.patch.object(remote, 'project') as project:
            try:
                remote.compile(True)
                rejected = False
            except ValueError:
                rejected = True
            check('non-server configure/build rejected before transport: '+host, rejected and not project.called, mocked_transport=True)
    remote.ssh_host = server_host
    check('Windows xmake release and hash pin unchanged', remote_module.VERSION == '3.1.3' and remote_module.WINDOWS_SHA256 == 'f8171a7132e9a7f6bf00e587fc6709266b179d3ada80a5c23a6731eee1af6974')
    snapshot_spec = importlib.util.spec_from_file_location('snapshot_vulkan_checks', remote_dir/'snapshot.py')
    snapshot_module = importlib.util.module_from_spec(snapshot_spec)
    snapshot_spec.loader.exec_module(snapshot_module)
    planned, _ = snapshot_module.source_plan(root, 'engine')
    check('real engine source profile has no retired Mesa manifest dependency', 'egp-tools/xmake/dependencies/mesa-nir.json' not in planned)
    for bad_path in ['../escape', '.egp-data/private', 'C:/escape', 'bin/output.exe']:
        try:
            snapshot_module.safe_relative(bad_path)
            rejected = False
        except ValueError:
            rejected = True
        check('source snapshot path policy preserved: '+bad_path, rejected)
    integration_ref = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip()
    engine_ref = subprocess.check_output(['git', '-C', str(root/'egp-engine'), 'rev-parse', 'HEAD'], text=True).strip()
    plan_root = output/'plan-root'
    plan_root.mkdir()
    argv = [sys.executable, str(helper), '--workspace', str(plan_root), '--engine-source', str(root/'egp-engine'), '--platform', 'windows', '--profile', 'windows-mono-editor', '--workspace-ref', integration_ref, '--engine-ref', engine_ref, '--plan']
    child = subprocess.run(argv, capture_output=True, text=True)
    check('real clean Windows prerequisite CLI plan no acquisition/build', child.returncode == 0 and json.loads(child.stdout)['state'] == 'PLAN_ONLY', command=argv, exit=child.returncode, stdout=child.stdout, stderr=child.stderr)
    planned_prerequisites = json.loads((plan_root/'.egp-data/logs/xmake/ci/prerequisites/windows-mono-editor.json').read_text())
    check('Windows prerequisite plan selects Vulkan with no retired archive requirement', planned_prerequisites['graphics'] == 'vulkan' and 'mesa_manifest' not in planned_prerequisites)
    retired_argument = subprocess.run(argv+['--mesa-archive', str(output/'unused-archive.zip')], capture_output=True, text=True)
    check('retired bootstrap CLI argument is rejected before provisioning', retired_argument.returncode == 2, command=argv+['--mesa-archive', str(output/'unused-archive.zip')], exit=retired_argument.returncode)
    # Whole entrypoint failure test: no real Git/SDK/network changes or process builds.
    failure_root = output/'preflight-failure'
    failure_root.mkdir()
    refs = [integration_ref, engine_ref]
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
    # Compare immutable committed action pins, not a machine-local historical archive.
    for relative in ['.github/workflows/linux_builds.yml', '.github/workflows/windows_builds.yml', '.github/workflows/runner.yml', '.github/actions/godot-build/action.yml']:
        before = committed(relative)
        after = (root/'egp-engine'/relative).read_text()
        check(relative+' action pins preserved', set(re.findall(r'uses: ([^\r\n]+@[^\r\n]+)', after)) == set(re.findall(r'uses: ([^\r\n]+@[^\r\n]+)', before)))
    windows_workflow = (root/'egp-engine/.github/workflows/windows_builds.yml').read_text()
    check('Windows workflow has no retired Direct3D SDK installer', 'install_d3d12_sdk_windows.py' not in windows_workflow and 'Download Direct3D 12 SDK components' not in windows_workflow)
    result = {'checks': checks, 'passed': sum(r['passed'] for r in checks), 'total': len(checks),
              'compiler_runs': 0, 'hosted_runs': 0, 'real_downloads': 0,
              'source_baseline': 'Current committed engine Git HEAD; rendering policy explicitly selects Vulkan; no historical cache/archive required',
              'python': sys.version, 'yaml': yaml.__version__}
    (output/'checks.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k != 'checks'}))
    return 0 if all(row['passed'] for row in checks) else 1


if __name__ == '__main__':
    sys.exit(main())
