#!/usr/bin/env python3
"""Run the actual Array scene on immutable bundle derivatives; dev-server Fedora only.
Never builds an SDK or changes a supplied bundle. See README.md for request schema.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import signal
import subprocess
import sys
import time
import traceback
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
import host_identity


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def rel(value):
    require(isinstance(value, str) and value and '\\' not in value and ':' not in value
            and not value.startswith('/') and all(x not in ('', '.', '..') for x in value.split('/')),
            'Unsafe relative input: ' + str(value))
    return Path(*PurePosixPath(value).parts)


def artifact(row):
    path = Path(row['path'])
    require(path.is_absolute() and path.is_file() and not path.is_symlink(), 'Physical absolute artifact required: ' + str(path))
    require(re.fullmatch(r'[0-9a-f]{64}', row['sha256']) and sha(path) == row['sha256'], 'Artifact hash differs: ' + str(path))
    return path


def copy_rows(root, rows, dest):
    seen = set()
    require(isinstance(rows, list) and rows, 'Nonempty frozen file closure required')
    for row in rows:
        name = rel(row['path'])
        require(name.as_posix() not in seen, 'Duplicate input member')
        seen.add(name.as_posix())
        source = artifact(dict(path=str(root/name), sha256=row['sha256']))
        target = dest/name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        target.chmod(source.stat().st_mode & 0o777)
        require(sha(target) == row['sha256'], 'Input changed during copy')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--request', type=Path, required=True)
    parser.add_argument('--request-sha256', help='Independent reviewed hash; registry/broker may instead pin this request artifact externally')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--host', type=Path, required=True, help='host.json of this build home')
    args = parser.parse_args()
    require(sys.platform == 'linux', 'This runner stops a timed-out child by process group; Windows execution is not implemented yet')
    require(args.request.is_absolute() and args.output.is_absolute(), 'Absolute request/output required')
    host_identity.admit(args.host, [args.request, args.output])
    require('.egp-data' in args.output.parts and not args.output.exists(), 'Fresh output under the build home .egp-data required')
    raw = args.request.read_bytes()
    request_hash = hashlib.sha256(raw).hexdigest()
    if args.request_sha256:
        require(args.request_sha256 == request_hash, 'Reviewed request hash differs')
    request = json.loads(raw)
    require(type(request.get('schema')) is int and request['schema'] == 1
            and request.get('kind') == 'egp-array-dispose-probe', 'Unknown request schema/kind')
    require(isinstance(request.get('owner'), str) and request['owner'], 'Named run owner required')
    probe = artifact(request['probe'])
    dotnet = artifact(request['dotnet'])
    sdk_version = request['sdk_version']
    require(re.fullmatch(r'11\.0\.1[0-9]{2}', sdk_version), 'Stable SDK11.0.1xx required')
    cohorts = request['cohorts']
    require(isinstance(cohorts, list) and cohorts and len({x['name'] for x in cohorts}) == len(cohorts), 'Explicit unique cohorts required')
    for cohort in cohorts:
        require(re.fullmatch(r'[a-z][a-z0-9_-]*', cohort['name']), 'Unsafe cohort name')
        require(type(cohort['expected_failures']) is int and 0 <= cohort['expected_failures'] <= 14
                and cohort['expected_exit'] == (1 if cohort['expected_failures'] else 0), 'Expected scene disposition differs')
        require(len(cohort['expected_failed_cases']) == cohort['expected_failures'], 'Expected named failures required')
    out = args.output
    out.mkdir(parents=True)
    work = out/'work'
    work.mkdir()
    state = dict(schema=1, owner=request['owner'], pid=os.getpid(), state='PREPARING',
                 request_sha256=request_hash, runner_sha256=sha(__file__), probe=request['probe'], phases=[], cohorts=[],
                 scope='Actual sequential Array lifetime; received bundle/API derivative, no SDK/native producer qualification')
    def save():
        (out/'result.json').write_text(json.dumps(state, indent=2)+'\n')
    env = dict(os.environ, DOTNET_ROOT=str(dotnet.parent), DOTNET_ROOT_X64=str(dotnet.parent),
               DOTNET_MULTILEVEL_LOOKUP='0', DOTNET_ROLL_FORWARD='LatestPatch', DOTNET_CLI_TELEMETRY_OPTOUT='1',
               DOTNET_EnableDiagnostics='0', DOTNET_GENERATE_ASPNET_CERTIFICATE='false',
               DOTNET_CLI_USE_MSBUILD_SERVER='0', MSBUILDDISABLENODEREUSE='1',
               GODOT_EDITOR_NO_IPC='1', GODOT_EDITOR_NO_FOCUS='1')
    for key, name in [('HOME','home'),('TMPDIR','tmp'),('XDG_CACHE_HOME','cache'),('XDG_CONFIG_HOME','config'),
                      ('XDG_DATA_HOME','userdata'),('XDG_RUNTIME_DIR','runtime'),('DOTNET_CLI_HOME','dotnet-home'),('NUGET_PACKAGES','packages')]:
        folder = work/name
        folder.mkdir(mode=0o700)
        env[key] = str(folder)
    env['PATH'] = str(dotnet.parent)+os.pathsep+env.get('PATH', '')
    def run(label, command, cwd, expected=0, timeout=180):
        stdout, stderr = work/(label+'.stdout.log'), work/(label+'.stderr.log')
        row = dict(label=label, command=list(map(str, command)), cwd=str(cwd), stdout=str(stdout), stderr=str(stderr), start=time.time())
        state['phases'].append(row)
        with stdout.open('wb') as stream, stderr.open('wb') as errors:
            child = subprocess.Popen(row['command'], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                     stdout=stream, stderr=errors, start_new_session=True)
            row['pid'] = child.pid
            save()
            try:
                code = child.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                row['timed_out'] = True
                os.killpg(child.pid, signal.SIGKILL)
                code = child.wait()
        row.update(exit=code, end=time.time())
        save()
        require(not row.get('timed_out') and code == expected, label+' unexpected terminal; inspect owned logs')
        return stdout.read_text(errors='replace'), stderr.read_text(errors='replace')
    try:
        save()
        version, _ = run('sdk-version', [dotnet, '--version'], work)
        require(version.strip() == sdk_version, 'Selected SDK differs from reviewed version')
        project = work/'project'
        project.mkdir()
        if request.get('prepared_project'):
            prepared = request['prepared_project']
            copy_rows(Path(prepared['root']), prepared['files'], project)
            state['probe_build'] = dict(kind='reused-explicit-hash-closure', inputs=prepared)
        else:
            feed = work/'feed'
            feed.mkdir()
            copy_rows(Path(request['feed']['root']), request['feed']['files'], feed)
            require(all(p.suffix == '.nupkg' for p in feed.iterdir()), 'Offline feed requires only flat nupkg files')
            package_version = request['package_version']
            require(re.fullmatch(r'[0-9A-Za-z.+-]+', package_version), 'Unsafe Godot SDK package version')
            shutil.copyfile(probe, project/'ArrayDisposeProbe.cs')
            (project/'global.json').write_text(json.dumps({'sdk':{'version':sdk_version,'rollForward':'latestPatch','allowPrerelease':False}}))
            (project/'Probe.csproj').write_text('<Project Sdk="Godot.NET.Sdk/'+package_version+'"><PropertyGroup><TargetFramework>net11.0</TargetFramework><RuntimeFrameworkVersion>11.0.1</RuntimeFrameworkVersion><RollForward>LatestPatch</RollForward><AssemblyName>ArrayDisposeProbe</AssemblyName><EnableDynamicLoading>true</EnableDynamicLoading><LangVersion>14</LangVersion></PropertyGroup></Project>')
            (project/'project.godot').write_text('config_version=5\n[application]\nconfig/name="Array Dispose Regression"\nrun/main_scene="res://main.tscn"\n[dotnet]\nproject/assembly_name="ArrayDisposeProbe"\n[physics]\n2d/physics_engine="Dummy"\n3d/physics_engine="Dummy"\n')
            (project/'main.tscn').write_text('[gd_scene load_steps=2 format=3]\n[ext_resource type="Script" path="res://ArrayDisposeProbe.cs" id="1"]\n[node name="ArrayDisposeProbe" type="Node"]\nscript = ExtResource("1")\n')
            config = work/'NuGet.Config'
            config.write_text('<configuration><packageSources><clear/><add key="frozen" value="'+escape(str(feed),{'"':'&quot;'})+'"/></packageSources></configuration>')
            run('probe-build', [dotnet,'build',project/'Probe.csproj','--nologo','--disable-build-servers','-m:32','-nr:false','-c','Debug','-p:UseSharedCompilation=false','-p:NuGetAudit=false','-p:RestoreConfigFile='+str(config),
                                     '-p:Deterministic=true','-p:ContinuousIntegrationBuild=true','-p:PathMap='+str(work.resolve())+'=/_/'], work, timeout=600)
            state['probe_build'] = dict(kind='compiled-once', feed=request['feed'], package_version=package_version)
        require(sha(project/'ArrayDisposeProbe.cs') == request['probe']['sha256'], 'Prepared project probe source differs')
        probe_bin = rel(request.get('probe_bin', '.godot/mono/temp/bin/Debug'))
        require((project/probe_bin/'ArrayDisposeProbe.dll').is_file(), 'Actual compiled probe DLL absent')
        for cohort in cohorts:
            bundle = cohort['bundle']
            root = Path(bundle['root'])
            receipt_path = artifact(bundle['receipt'])
            require(receipt_path.is_relative_to(root), 'Bundle receipt must belong to declared root')
            receipt = json.loads(receipt_path.read_text())
            runtime = work/('runtime-'+cohort['name'])
            runtime.mkdir()
            copy_rows(root, receipt['artifacts'], runtime)
            shutil.copyfile(receipt_path, runtime/'input-bundle-receipt.json')
            editor = runtime/rel(receipt['editor'])
            require(sha(editor) == receipt['editor_sha256'], 'Bundle editor differs from receipt')
            api_dir = runtime/rel(cohort.get('api_directory', 'bin/GodotSharp/Api/Debug'))
            if cohort.get('api_overlay'):
                overlay = cohort['api_overlay']
                artifact(overlay['source'])
                artifact(overlay['producer_receipt'])
                require(any(row['path'] == 'GodotSharp.dll' for row in overlay['files']), 'Overlay must pin GodotSharp.dll')
                for row in overlay['files']:
                    require(row['path'] in ('GodotSharp.dll','GodotSharp.pdb','GodotSharp.xml'), 'Only exact core API overlay members supported')
                    target = api_dir/row['path']
                    source = artifact(row['artifact'])
                    if target.exists(): target.chmod(target.stat().st_mode | 0o200)
                    shutil.copyfile(source, target)
                state['scope'] = 'Actual Array scene using explicitly pinned isolated API derivative; original bundle receipt does not qualify overlay producer provenance'
            expected_api = cohort['expected_api_sha256']
            require(sha(api_dir/'GodotSharp.dll') == expected_api, 'Selected runtime API differs from expected cohort')
            selected_project = work/('project-'+cohort['name'])
            shutil.copytree(project, selected_project)
            # Always set the actual selected runtime DLL, including baseline.
            # Feed/compiler reference DLL is not assumed byte-identical to it.
            selected_api = selected_project/probe_bin/'GodotSharp.dll'
            if selected_api.exists(): selected_api.chmod(selected_api.stat().st_mode | 0o200)
            shutil.copyfile(api_dir/'GodotSharp.dll', selected_api)
            require(sha(selected_api) == expected_api, 'Probe selected API copy differs')
            (runtime/'runtime-derivative.json').write_text(json.dumps(dict(input_bundle=bundle, api_overlay=cohort.get('api_overlay'), selected_api_sha256=expected_api, scope=state['scope']),indent=2)+'\n')
            text, errors = run('runtime-'+cohort['name'], [editor,'--headless','--rendering-method','dummy','--rendering-driver','dummy','--audio-driver','Dummy','--verbose','--path',selected_project,'--log-file',work/('runtime-'+cohort['name']+'.engine.log')], selected_project, cohort['expected_exit'])
            lines = [line for line in text.splitlines() if line.startswith('ARRAY_DISPOSE_RESULT ')]
            require(len(lines) == 1, 'Exactly one physical probe result required')
            result = json.loads(lines[0].split(' ',1)[1])
            require(result['tests'] == result['expected'] == 14 and result['failures'] == cohort['expected_failures'], 'Probe control count/disposition differs')
            require(result['status'] == ('failed' if cohort['expected_failures'] else 'passed'), 'Probe status differs')
            require(len(result['cases']) == 14 and len({row['name'] for row in result['cases']}) == 14
                    and all(row['status'] in ('PASS','FAIL') for row in result['cases']), 'Malformed scene control list')
            failed = [row['name'] for row in result['cases'] if row['status'] == 'FAIL']
            require(sorted(failed) == sorted(cohort['expected_failed_cases']), 'Unexpected failed scene controls')
            require(result['godotSharpSha256'] == expected_api and sha(result['godotSharpLocation']) == expected_api, 'Actually loaded GodotSharp API differs')
            loaded_api = Path(result['godotSharpLocation']).resolve(strict=True)
            require(loaded_api.is_relative_to(runtime.resolve()) or loaded_api.is_relative_to(selected_project.resolve()),
                    'Loaded API must belong to this owned runtime/project derivative')
            require(not any(marker in text+errors for marker in ('ERROR:','Unhandled exception','WARNING: ObjectDB instances leaked','Orphan StringName')), 'Runtime product/teardown errors observed')
            # Recheck all physical inputs after each terminal; never mutate them.
            require(sha(receipt_path) == bundle['receipt']['sha256'], 'Input bundle receipt changed')
            for row in receipt['artifacts']: artifact(dict(path=str(root/rel(row['path'])),sha256=row['sha256']))
            if cohort.get('api_overlay'):
                for row in cohort['api_overlay']['files']: artifact(row['artifact'])
                artifact(cohort['api_overlay']['source']); artifact(cohort['api_overlay']['producer_receipt'])
            state['cohorts'].append(dict(name=cohort['name'], result=result, runtime=str(runtime), project=str(selected_project), api_sha256=expected_api, expected_exit=cohort['expected_exit']))
            save()
        if request.get('prepared_project'):
            prepared = request['prepared_project']
            for row in prepared['files']: artifact(dict(path=str(Path(prepared['root'])/rel(row['path'])),sha256=row['sha256']))
        else:
            for row in request['feed']['files']: artifact(dict(path=str(Path(request['feed']['root'])/rel(row['path'])),sha256=row['sha256']))
        artifact(request['probe']); artifact(request['dotnet'])
        require(args.request.read_bytes() == raw, 'Request changed during execution')
        state.update(state='PASS_EXPECTED_SCENE_OUTCOMES', end=time.time())
        save()
        return 0
    except Exception as error:
        state.update(state='FAILED', error=str(error), traceback=traceback.format_exc(), end=time.time())
        save()
        raise


if __name__ == '__main__':
    raise SystemExit(main())
