"""Provision clean CI inputs only, from existing source/SDK manifests.

No compiler/build, host installer, pin upgrade or live project mutation. The
managed graph retains restore/build sequencing and emits its actual receipts.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "managed"))
import dotnet_contract
import re
import shutil
import subprocess
import tempfile
import urllib.request


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def generated(root, candidate):
    data = (root / '.egp-data').resolve()
    p = Path(candidate).resolve()
    if not p.is_relative_to(data) or p == data:
        raise ValueError('CI prerequisite output escapes generated root: ' + str(p))
    return p


def acquire_nuget(root, manifest, feed, opener=urllib.request.urlopen):
    feed = generated(root, feed)
    feed.mkdir(parents=True, exist_ok=True)
    rows = []
    for row in manifest['packages']:
        identity, version = row['id'].lower(), row['version'].lower()
        filename = f'{identity}.{version}.nupkg'
        url = f'https://api.nuget.org/v3-flatcontainer/{identity}/{version}/{filename}'
        if row['url'] != url or Path(row['filename']).name != row['filename'] or row['filename'].lower() != filename:
            raise ValueError('NuGet input URL/name mismatch')
        destination = generated(root, feed/filename)
        def verify(path):
            b = path.read_bytes()
            return (len(b) == row['bytes'] and hashlib.sha256(b).hexdigest() == row['sha256'] and
                    base64.b64encode(hashlib.sha512(b).digest()).decode() == row['sha512'])
        if destination.exists():
            if not verify(destination):
                raise ValueError('existing NuGet input diverged; preserve owner cache: ' + filename)
        else:
            with tempfile.NamedTemporaryFile(dir=feed, suffix='.download', delete=False) as stream:
                temporary = Path(stream.name)
            try:
                with temporary.open('wb') as stream, opener(url, timeout=120) as response:
                    shutil.copyfileobj(response, stream)
                if not verify(temporary):
                    raise ValueError('NuGet archive SHA256/SHA512/size mismatch: ' + filename)
                os.replace(temporary, destination)
            finally:
                temporary.unlink(missing_ok=True)
        rows.append(dict(row, destination=str(destination)))
    return rows


def plan(root, engine, platform, profile, mode='debug'):
    if platform not in ('linux', 'windows') or profile not in ('linux-mono-editor', 'windows-mono-editor', 'linux-mono-internal-tests', 'linux-mono-template-debug', 'linux-mono-template-release', 'windows-mono-template-debug', 'windows-mono-template-release'):
        raise ValueError('prerequisites accept only explicit supported profiles')
    if profile.startswith('windows') != (platform == 'windows'):
        raise ValueError('prerequisite platform/profile mismatch')
    if '-template-' in profile and mode != profile.rsplit('-',1)[1]:
        raise ValueError('template prerequisite profile/mode mismatch')
    arch = 'x64' if platform == 'windows' else 'x86_64'
    managed = root/'.egp-data/build/xmake'/platform/arch/mode/'managed'
    product = engine/'modules/mono'
    projects = ['glue/GodotSharp/GodotSharpEditor/GodotSharpEditor.csproj',
                'glue/GodotSharp/GodotPlugins/GodotPlugins.csproj',
                'editor/GodotTools/GodotTools/GodotTools.csproj',
                'editor/GodotTools/GodotTools.IdeMessaging.CLI/GodotTools.IdeMessaging.CLI.csproj',
                'editor/Godot.NET.Sdk/Godot.NET.Sdk/Godot.NET.Sdk.csproj',
                'editor/Godot.NET.Sdk/Godot.SourceGenerators/Godot.SourceGenerators.csproj']
    if platform == 'windows':
        projects.append('editor/GodotTools/GodotTools.OpenVisualStudio/GodotTools.OpenVisualStudio.csproj')
    elif profile != 'linux-mono-internal-tests':
        projects.append('editor/Godot.NET.Sdk/Godot.SourceGenerators.Tests/Godot.SourceGenerators.Tests.csproj')
    rows = [{'path': str(product/p), 'sha256': digest(product/p)} for p in projects]
    return {'platform': platform, 'profile': profile, 'architecture': arch,
            'mode':mode, 'managed_required': profile in ('linux-mono-editor','windows-mono-editor'),
            'source_policy': 'exact reviewed integration Git checkout and recursively pinned gitlinks; explicit current engine checkout override',
            'xmake': 'existing hash-pinned godot-deps/bootstrap.py, no system install',
            'compiler': 'Visual Studio x64 + Windows SDK discovered by xmake' if platform == 'windows' else 'host C++ toolchain and wayland-scanner',
            'managed': {'sdk': '11.0.100 stable (generated CI rollForward=disable; product latestPatch; no major10 fallback)',
                        'global_json_sha256': digest(product/'global.json'),
                        'feed': str(managed/'feed'), 'packages': str(managed/'nuget-packages'),
                        'consumer_packages': str(managed/'consumer-packages/<generated-feed-digest>'),
                        'source': 'https://api.nuget.org/v3/index.json',
                        'config': str(managed/'NuGet.Config'),
                        'acquisition': 'production xmake metadata.py nuget + run: generated config clears inherited sources, adds generated feed and nuget.org; dotnet build restores exact authored PackageReferences into isolated cache, no --no-restore; generated SDK packages copied to same feed; actual package identities/sha512 recorded in assets/package metadata',
                        'projects': rows,
                        'external_sdk_manifest': str(Path(__file__).with_name('ci-nuget-inputs.json')),
                        'external_sdk_manifest_sha256': digest(Path(__file__).with_name('ci-nuget-inputs.json')),
                        'external_sdk_inputs': 72,
                        'external_sdk_acquisition': 'exact HTTPS flatcontainer URL plus raw SHA256/SHA512/size, isolated managed/feed; supplemental test dependencies retain authored versions and explicit nuget.org restore',
                        'limitation': 'This preflight verifies SDK/feed availability; real restore/compile is hosted execution, not claimed by a plan.'},
            'graphics': 'vulkan'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workspace', required=True)
    p.add_argument('--engine-source', required=True)
    p.add_argument('--platform', required=True, choices=['linux', 'windows'])
    p.add_argument('--profile', required=True)
    p.add_argument('--mode', default='debug', choices=['debug','release'])
    p.add_argument('--workspace-ref', required=True)
    p.add_argument('--engine-ref', required=True)
    p.add_argument('--plan', action='store_true')
    a = p.parse_args()
    root = Path(a.workspace).resolve()
    record = generated(root, root/'.egp-data/logs/xmake/ci/prerequisites'/f'{a.profile}.json')
    record.parent.mkdir(parents=True, exist_ok=True)
    result = {'state': 'FAILED', 'commands': [], 'build_executed': False}
    try:
        for value in (a.workspace_ref, a.engine_ref):
            if not re.fullmatch(r'[0-9a-fA-F]{40}', value):
                raise ValueError('prerequisites require genuine reviewed full40hex source inputs; no fallback')
        engine = Path(a.engine_source).resolve()
        result.update(plan(root, engine, a.platform, a.profile, a.mode))
        result.update(workspace_ref=a.workspace_ref, engine_ref=a.engine_ref)
        if a.plan:
            result['state'] = 'PLAN_ONLY'
        else:
            def command(argv):
                child = subprocess.run(argv, cwd=root, capture_output=True, text=True)
                result['commands'].append({'command': argv, 'exit': child.returncode, 'stdout': child.stdout, 'stderr': child.stderr})
                if child.returncode:
                    raise ValueError('CI prerequisite command failed: ' + str(argv))
                return child.stdout.strip()
            if command(['git', '-C', str(root), 'rev-parse', 'HEAD']).lower() != a.workspace_ref.lower():
                raise ValueError('integration commit identity mismatch')
            if command(['git', '-C', str(engine), 'rev-parse', 'HEAD']).lower() != a.engine_ref.lower():
                raise ValueError('current engine override commit identity mismatch')
            links = command(['git', '-C', str(root), 'submodule', 'status', '--recursive'])
            for line in links.splitlines():
                if line[:1] in ('-', 'U') or (line[:1] == '+' and line.split()[1] != 'egp-engine'):
                    raise ValueError('missing/diverged pinned gitlink: ' + line)
            if a.platform == 'linux':
                command(['c++', '--version'])
                command(['wayland-scanner', '--version'])
            if result['managed_required']:
                # Product SDK selection must apply to generated producer cwd too,
                # including Windows hosts with newer SDKs already installed.
                sdk_pin = generated(root, root/'.egp-data/global.json')
                product_selection = json.loads((engine/'modules/mono/global.json').read_text())
                # Product permits stable11 latestPatch; CI pins its exact baseline.
                if product_selection['sdk'] != dotnet_contract.SDK_POLICY['sdk']:
                    raise ValueError('Engine SDK policy must be stable11.0.100/latestPatch, no major fallback')
                product_selection['sdk']['rollForward'] = 'disable'
                product_pin = (json.dumps(product_selection, indent=2) + '\n').encode()
                if sdk_pin.exists() and sdk_pin.read_bytes() != product_pin:
                    raise ValueError('generated SDK selection differs; preserve owner input')
                sdk_pin.write_bytes(product_pin)
                child = subprocess.run(['dotnet', '--version'], cwd=sdk_pin.parent, capture_output=True, text=True)
                result['commands'].append({'command': ['dotnet', '--version'], 'cwd': str(sdk_pin.parent),
                                           'exit': child.returncode, 'stdout': child.stdout, 'stderr': child.stderr})
                if child.returncode:
                    raise ValueError('matching product SDK selection failed')
                version = dotnet_contract.sdk_version(child.stdout)
                result['managed']['generated_global_json'] = str(sdk_pin)
                if version != product_selection['sdk']['version'] or not version.startswith('11.'):
                    raise ValueError('matching configured .NET SDK11 version is required')
                with urllib.request.urlopen(result['managed']['source'], timeout=60) as response:
                    feed = json.load(response)
                if not any(str(r.get('@type', '')).startswith('PackageBaseAddress/') for r in feed.get('resources', [])):
                    raise ValueError('nuget.org PackageBaseAddress resource missing')
                result['managed']['service_index_checked'] = True
                nuget_inputs = json.loads(Path(result['managed']['external_sdk_manifest']).read_text())
                result['managed']['external_sdk_packages'] = acquire_nuget(root, nuget_inputs, Path(result['managed']['feed']))
            result['state'] = 'INPUTS_PROVISIONED_NO_BUILD'
        record.write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps({'state': result['state'], 'receipt': str(record)}))
        return 0
    except (OSError, ValueError, KeyError) as error:
        result['error'] = str(error)
        record.write_text(json.dumps(result, indent=2) + '\n')
        print('CI prerequisites failed: ' + str(error), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
