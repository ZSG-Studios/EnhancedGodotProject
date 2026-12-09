"""Run the frozen BoxLN exact-tick predecessor/successor case on dev-server Fedora."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess
import sys


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--inputs', required=True, type=Path)
    p.add_argument('--native-project', required=True, type=Path)
    p.add_argument('--editor', required=True, type=Path)
    p.add_argument('--feed', required=True, type=Path)
    p.add_argument('--dotnet', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    args = p.parse_args()
    if sys.platform != 'linux' or os.getuid() != 1000 or not str(args.output.resolve()).startswith(os.environ.get('EGP_VALIDATION_LINUX_ROOT', '/srv/devbuild/egp').rstrip('/') + '/'):
        raise ValueError('This maintained producer runs only as devbuild on dev-server Fedora; no local fallback.')
    source = args.inputs.resolve()
    manifest = json.loads((source / 'inputs.json').read_text())
    for name, expected in manifest['files'].items():
        if sha(source / name) != expected:
            raise ValueError('Frozen input changed: ' + name)
    if sha(args.editor) != manifest['editor_sha256']:
        raise ValueError('Editor mismatch')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ)
    env.update(USER=pwd.getpwuid(os.getuid()).pw_name, LOGNAME=pwd.getpwuid(os.getuid()).pw_name,
               GODOT_EDITOR_NO_IPC='1', GODOT_EDITOR_NO_FOCUS='1',
               DOTNET_EnableDiagnostics='0', DOTNET_EnableDiagnostics_IPC='0',
               COMPlus_EnableDiagnostics='0', COMPlus_EnableDiagnostics_IPC='0')
    for key, leaf in [('XDG_RUNTIME_DIR', 'runtime'), ('XDG_DATA_HOME', 'data'),
                      ('XDG_CONFIG_HOME', 'config'), ('XDG_CACHE_HOME', 'cache'),
                      ('DOTNET_CLI_HOME', 'dotnet-home'), ('NUGET_PACKAGES', 'packages'),
                      ('TMPDIR', 'temp')]:
        directory = output / leaf
        directory.mkdir(mode=0o700)
        env[key] = str(directory)
    private_feed = output / 'feed'
    private_feed.mkdir()
    feed_inputs = []
    for package in sorted(args.feed.glob('*.nupkg')):
        target = private_feed / package.name
        shutil.copy2(package, target)
        feed_inputs.append(dict(path=str(package), sha256=sha(package)))
    if len(feed_inputs) < 4:
        raise ValueError('Expected the qualified SDK11 four-package feed')
    native = args.native_project / 'addons/gde_box2d'
    receipt = native / 'xmake-install-receipt.json'
    if sha(receipt) != manifest['native_receipt_sha256']:
        raise ValueError('Native receipt mismatch')
    native_receipt = json.loads(receipt.read_text())
    native_inputs = []
    for rel, expected in native_receipt['files'].items():
        file = args.native_project / rel
        if sha(file) != expected:
            raise ValueError('Native prefix changed: ' + rel)
        native_inputs.append(dict(path=str(file), sha256=expected))
    native_binary = next(row for row in native_inputs if row['path'].endswith('.so'))
    if native_binary['sha256'] != manifest['native_sha256']:
        raise ValueError('Native Box2D binary mismatch')
    spec = importlib.util.spec_from_file_location('rollback_socket_guard', source / 'compatibility.py')
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    phases, results = [], []

    def run(name, argv, cwd, filtered=False):
        with (output / (name + '.stdout.log')).open('w') as out, (output / (name + '.stderr.log')).open('w') as err:
            child = subprocess.Popen(argv, cwd=cwd, env=env, stdout=out, stderr=err,
                                     preexec_fn=guard.socket_filter if filtered else None)
            row = dict(name=name, argv=[str(x) for x in argv], pid=child.pid,
                       exit=child.wait(), socket_filter=filtered)
        phases.append(row)
        (output / 'phases.json').write_text(json.dumps(phases, indent=2) + '\n')
        print(json.dumps(row), flush=True)
        return row['exit']

    for mode in ('before', 'after'):
        project = output / mode
        project.mkdir()
        shutil.copytree(native, project / 'addons/gde_box2d')
        for name in ('RollbackCases.cs', 'GdeObject.cs', 'Box2DRollbackApi.cs'):
            shutil.copy2(source / name, project / name)
        shutil.copy2(source / ('BoxLNRollback.' + mode + '.cs'), project / 'BoxLNRollback.cs')
        (project / 'RollbackDriver.cs').write_text('''using System;
using System.Text.Json;
using Godot;
public partial class RollbackDriver : Node {
 private int passed, failed;
 private void Check(string name, bool ok) { if(ok) passed++; else failed++; GD.Print($"ROLLBACK_CHECK|{name}|{(ok ? 1 : 0)}"); }
 public override void _Ready() {
  try { QualityAddons.RollbackCases.Run(Check); }
  catch(Exception error) { GD.Print("ROLLBACK_UNEXPECTED "+error); Check("unexpected-exception",false); }
  GD.Print("ROLLBACK_RESULT "+JsonSerializer.Serialize(new { passed,failed }));
  GetTree().Quit(failed==0 ? 0 : 1);
 }
}
''')
        (project / 'RollbackDriver.csproj').write_text('''<Project Sdk="Godot.NET.Sdk/4.8.0-rc"><PropertyGroup><TargetFramework>net11.0</TargetFramework><EnableDynamicLoading>true</EnableDynamicLoading><EnableDefaultCompileItems>false</EnableDefaultCompileItems><Nullable>enable</Nullable><RuntimeFrameworkVersion>11.0.1</RuntimeFrameworkVersion><RollForward>LatestPatch</RollForward><TargetLatestRuntimePatch>false</TargetLatestRuntimePatch></PropertyGroup><ItemGroup><Compile Include="RollbackDriver.cs;RollbackCases.cs;BoxLNRollback.cs;Box2DRollbackApi.cs;GdeObject.cs" /></ItemGroup></Project>''')
        (project / 'NuGet.Config').write_text('<configuration><packageSources><clear/><add key="frozen-sdk11" value="' + str(private_feed) + '"/></packageSources></configuration>')
        (project / 'global.json').write_text('{"sdk":{"version":"11.0.101","rollForward":"disable"}}')
        (project / 'project.godot').write_text('config_version=5\n[application]\nconfig/name="RollbackDriver"\nrun/main_scene="res://probe.tscn"\n[dotnet]\nproject/assembly_name="RollbackDriver"\n[physics]\n2d/physics_engine="Box2D"\n3d/physics_engine="Dummy"\n')
        (project / 'probe.tscn').write_text('[gd_scene load_steps=2 format=3]\n[ext_resource type="Script" path="res://RollbackDriver.cs" id="1"]\n[node name="RollbackDriver" type="Node"]\nscript=ExtResource("1")\n')
        (project / '.godot').mkdir()
        (project / '.godot/extension_list.cfg').write_text('res://addons/gde_box2d/bin/gde_box2d.gdextension\n')
        build = [str(args.dotnet), 'build', str(project / 'RollbackDriver.csproj'), '--nologo',
                 '--disable-build-servers', '-m:32', '-p:UseSharedCompilation=false', '-p:NuGetAudit=false',
                 '-p:RestoreConfigFile=' + str(project / 'NuGet.Config')]
        if run(mode + '-build', build, project):
            raise RuntimeError('Focused compile failed: ' + mode)
        common = [str(args.editor), '--headless', '--rendering-method', 'dummy', '--rendering-driver',
                  'dummy', '--audio-driver', 'Dummy', '--path', str(project), '--verbose']
        if run(mode + '-import', common + ['--editor', '--import'], project):
            raise RuntimeError('Focused import failed: ' + mode)
        exit_code = run(mode + '-runtime', common, project, True)
        text = (output / (mode + '-runtime.stdout.log')).read_text()
        checks = re.findall(r'ROLLBACK_CHECK\|([^|]+)\|([01])', text)
        markers = [json.loads(line[len('ROLLBACK_RESULT '):]) for line in text.splitlines()
                   if line.startswith('ROLLBACK_RESULT ')]
        expected_failed = manifest['expected_before_failed'] if mode == 'before' else 0
        if len(markers) != 1 or len(checks) != manifest['assertions']:
            raise ValueError('Incomplete actual assertions: ' + mode)
        marker = markers[0]
        accepted = (marker['failed'] == expected_failed and marker['passed'] + marker['failed'] == manifest['assertions']
                    and exit_code == (1 if expected_failed else 0))
        life = 'Unloading: Finished disposing tracked instances.' in text
        errors = [line for line in ((output / (mode + '-runtime.stderr.log')).read_text() + '\n' + text).splitlines()
                  if re.match(r'^\s*(?:ERROR:|SCRIPT ERROR:|Orphan StringName:|StringName: [1-9])', line)]
        row = dict(mode=mode, accepted=accepted and life and not errors, exit=exit_code,
                   marker=marker, checks=checks, lifecycle=life, unexpected_diagnostics=errors,
                   assembly_sha256=sha(project / '.godot/mono/temp/bin/Debug/RollbackDriver.dll'))
        results.append(row)
        if not row['accepted']:
            raise ValueError('Focused expected result failed: ' + mode + ': ' + json.dumps(row))
    for item in native_inputs + feed_inputs:
        if sha(Path(item['path'])) != item['sha256']:
            raise ValueError('Borrowed input changed during check: ' + item['path'])
    receipt = dict(state='PASS_BOX_LN_EXACT_TICK_PREDECESSOR_SUCCESSOR', results=results, phases=phases,
                   source_manifest=manifest, native_inputs=native_inputs, feed_inputs=feed_inputs)
    (output / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(receipt), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
