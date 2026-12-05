"""Provision clean CI inputs only, from existing source/SDK manifests.

No compiler/build, host installer, pin upgrade or live project mutation. The
managed graph retains restore/build sequencing and emits its actual receipts.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.request
import zipfile


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def generated(root, candidate):
    data = (root / '.egp-data').resolve()
    p = Path(candidate).resolve()
    if not p.is_relative_to(data) or p == data:
        raise ValueError('CI prerequisite output escapes generated root: ' + str(p))
    return p


def acquire_mesa(root, metadata, archive=None, opener=urllib.request.urlopen):
    """Hash-gated, atomic new cache; existing valid files are reused, never reset."""
    cache = generated(root, root / metadata['local_cache'])
    dest = generated(root, cache / metadata['extract_subdir'])
    cache.mkdir(parents=True, exist_ok=True)
    source = Path(archive).resolve() if archive else cache / Path(metadata['url']).name
    expected = metadata['archive_sha256']
    if not re.fullmatch(r'[0-9a-f]{64}', expected):
        raise ValueError('Mesa manifest lacks exact SHA256')
    if not source.is_file():
        if archive:
            raise ValueError('explicit Mesa archive missing')
        if not metadata['url'].startswith('https://github.com/godotengine/godot-nir-static/releases/download/'):
            raise ValueError('Mesa acquisition requires existing pinned release HTTPS URL')
        with tempfile.NamedTemporaryFile(dir=cache, suffix='.download', delete=False) as stream:
            download = Path(stream.name)
        try:
            with download.open('wb') as stream, opener(metadata['url'], timeout=120) as response:
                shutil.copyfileobj(response, stream)
            if digest(download) != expected or download.stat().st_size != metadata['archive_bytes']:
                raise ValueError('downloaded Mesa archive SHA256/size mismatch')
            os.replace(download, source)
        finally:
            download.unlink(missing_ok=True)
    if digest(source) != expected or source.stat().st_size != metadata['archive_bytes']:
        raise ValueError('Mesa archive SHA256/size mismatch')
    receipt_path = cache / 'ci-receipt.json'
    rows = []
    with zipfile.ZipFile(source) as archive_file:
        for entry in archive_file.infolist():
            rel = PurePosixPath(entry.filename.replace('\\', '/'))
            mode = entry.external_attr >> 16
            if '\\' in entry.filename or rel.is_absolute() or '..' in rel.parts or ':' in str(rel) or stat.S_ISLNK(mode):
                raise ValueError('unsafe Mesa archive path: ' + entry.filename)
            if entry.is_dir():
                continue
            b = archive_file.read(entry)
            rows.append({'path': str(rel), 'sha256': hashlib.sha256(b).hexdigest(), 'bytes': len(b)})
        if not rows or len({r['path'] for r in rows}) != len(rows):
            raise ValueError('empty/duplicate Mesa archive')
        version = archive_file.read('godot-mesa/VERSION.info').decode().strip()
        if version != metadata['source_version'] or metadata['library'] not in {r['path'] for r in rows}:
            raise ValueError('Mesa source version/library contract mismatch')
        for directory in metadata['private_includedirs']:
            if not any(r['path'].startswith(directory + '/') for r in rows):
                raise ValueError('Mesa private/generated include missing: ' + directory)
        if dest.exists():
            if not dest.is_dir() or any(not generated(root, dest/r['path']).is_file() or digest(generated(root, dest/r['path'])) != r['sha256'] for r in rows):
                raise ValueError('existing Mesa cache diverged; preserve it for owning handoff')
        else:
            stage = Path(tempfile.mkdtemp(prefix='ci-extract-', dir=cache))
            try:
                for row in rows:
                    p = generated(root, stage/row['path'])
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(archive_file.read(row['path']))
                os.replace(stage, dest)
            finally:
                if stage.exists():
                    shutil.rmtree(stage)
    receipt = {'schema': 1, 'url': metadata['url'], 'archive_sha256': expected,
               'archive': str(source), 'destination': str(dest), 'source_version': version,
               'files': rows, 'pix_enabled': False, 'agility_enabled': False}
    receipt_path.write_text(json.dumps(receipt, indent=2) + '\n')
    return receipt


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
            'managed': {'sdk': '10.0.100 (existing setup-dotnet input; generated CI rollForward=disable; product metadata unchanged)',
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
            'mesa_manifest': str(root/'egp-tools/xmake/dependencies/mesa-nir.json') if platform == 'windows' else None}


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
    p.add_argument('--mesa-archive')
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
            else:
                manifest = json.loads(Path(result['mesa_manifest']).read_text())
                result['mesa'] = acquire_mesa(root, manifest, a.mesa_archive)
            if result['managed_required']:
                # Product SDK selection must apply to generated producer cwd too,
                # including Windows hosts with newer SDKs already installed.
                sdk_pin = generated(root, root/'.egp-data/global.json')
                product_selection = json.loads((engine/'modules/mono/global.json').read_text())
                # Product allows latestMajor for downstream use; CI must select
                # the already configured SDK version, not a newer host major.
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
                version = child.stdout.strip()
                result['managed']['generated_global_json'] = str(sdk_pin)
                if version != product_selection['sdk']['version'] or not version.startswith('10.'):
                    raise ValueError('matching configured .NET SDK10 version is required')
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
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        result['error'] = str(error)
        record.write_text(json.dumps(result, indent=2) + '\n')
        print('CI prerequisites failed: ' + str(error), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
