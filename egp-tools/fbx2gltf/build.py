"""Offline FBX build inputs/receipts. xmake owns all native compile/link tasks."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request

HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def data_root(workspace, explicit):
    data = Path(explicit).resolve() if explicit else workspace / '.egp-data'
    if data.name != '.egp-data' or data.parent == Path(data.anchor):
        raise ValueError('Generated root must be an isolated absolute .egp-data directory')
    return data


def resolve_patches(row, here=HERE):
    """The dependency's pinned patches, in order: each a file under patches/<id>/ with its SHA256 in
    dependencies.json. The folder must hold exactly the listed .patch files. Returns the rows and a digest
    that keys the patched extraction cache (None when unpatched)."""
    listed = row.get('patches', [])
    folder = here / 'patches' / row['id']
    present = sorted(x.name for x in folder.glob('*.patch')) if folder.is_dir() else []
    names = [PurePosixPath(x['file']).name for x in listed]
    if sorted(names) != present:
        raise ValueError('Patch folder ' + str(folder) + ' differs from dependencies.json for ' + row['id']
                         + ': unlisted ' + str(sorted(set(present) - set(names))) + ', missing ' + str(sorted(set(names) - set(present))))
    if names != sorted(names):
        raise ValueError('Patches for ' + row['id'] + ' must be listed in file-name order')
    rows = []
    for entry in listed:
        if PurePosixPath(entry['file']).parent != PurePosixPath('patches', row['id']):
            raise ValueError('Patch outside patches/' + row['id'] + ': ' + entry['file'])
        file = here / entry['file']
        if sha(file) != entry['sha256']:
            raise ValueError('Patch SHA256 mismatch for ' + entry['file'] + '; expected ' + entry['sha256'])
        rows.append(dict(file=str(file), name=PurePosixPath(entry['file']).as_posix(), sha256=entry['sha256']))
    digest = hashlib.sha256(json.dumps([[x['name'], x['sha256']] for x in rows]).encode()).hexdigest() if rows else None
    return rows, digest


def apply_patches(staged, patches):
    """Apply each patch with git apply in a directory outside any repository; fail if one does not apply or
    leaves a file it names unchanged."""
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(staged.parent))
    for patch in patches:
        def git(*argv):
            return subprocess.run(['git', '-c', 'core.autocrlf=false', 'apply', *argv, patch['file']],
                                  cwd=staged, env=env, capture_output=True, text=True)
        listing = git('--numstat')
        if listing.returncode:
            raise ValueError('Patch ' + patch['name'] + ' is unreadable: ' + listing.stderr.strip())
        names = [line.split('\t', 2)[2] for line in listing.stdout.splitlines() if line.count('\t') >= 2]
        if not names:
            raise ValueError('Patch ' + patch['name'] + ' names no file')
        before = {name: sha(staged / name) if (staged / name).is_file() else None for name in names}
        applied = git('--whitespace=nowarn')
        if applied.returncode:
            raise ValueError('Patch ' + patch['name'] + ' does not apply: ' + applied.stderr.strip())
        unchanged = [name for name in names
                     if before[name] == (sha(staged / name) if (staged / name).is_file() else None)]
        if unchanged:
            raise ValueError('Patch ' + patch['name'] + ' left files unchanged: ' + ', '.join(unchanged))


def plan(args):
    workspace = Path(args.workspace).resolve()
    data = data_root(workspace, args.data_root)
    spec = json.loads((HERE / 'dependencies.json').read_text())
    engine = Path(args.engine).resolve() if args.engine else workspace / 'egp-engine'
    cache = Path(args.cache).resolve() if args.cache else data / 'cache/fbx2gltf'
    base = data / 'build/xmake' / args.plat / args.arch / args.mode / 'fbx2gltf'
    prefix = Path(args.prefix).resolve() if args.prefix else base / 'install'
    if not prefix.is_relative_to(data):
        raise ValueError('FBX install prefix must remain under selected generated root')
    deps = {}
    for row in spec['dependencies']:
        patches, digest = resolve_patches(row)
        key = row['sha256'] + ('-patched-' + digest[:16] if digest else '')
        source = data / 'cache/fbx2gltf/extracted' / row['id'] / key / 'source'
        deps[row['id']] = dict(row, input_archive=str(cache / row['archive']), source=str(source),
                              receipt=str(source.parent / 'source-receipt.json'), patch_files=patches,
                              patch_digest=digest)
    return dict(workspace=str(workspace), data_root=str(data), engine=str(engine), base=str(base),
                prefix=str(prefix), dependencies=deps, spec=spec, spec_sha256=sha(HERE / 'dependencies.json'),
                helper_sha256=sha(Path(__file__)), supported=args.plat == 'windows' and args.arch in ('x64', 'x86_64'))


def extract(archive, output):
    with tarfile.open(archive, 'r:gz') as source:
        members = source.getmembers()
        roots = {PurePosixPath(x.name).parts[0] for x in members if PurePosixPath(x.name).parts}
        if len(roots) != 1:
            raise ValueError('Dependency archive must contain one top-level source directory')
        for entry in members:
            parts = PurePosixPath(entry.name).parts
            if not parts or PurePosixPath(entry.name).is_absolute() or '..' in parts or '\\' in entry.name or ':' in entry.name:
                raise ValueError('Unsafe dependency archive path: ' + entry.name)
            if entry.issym() or entry.islnk() or not (entry.isdir() or entry.isfile()):
                raise ValueError('Unsupported linked/special dependency archive entry: ' + entry.name)
            dest = output.joinpath(*parts[1:])
            if not dest.is_relative_to(output):
                raise ValueError('Dependency archive escaped output')
            if entry.isdir():
                dest.mkdir(parents=True, exist_ok=True)
            elif len(parts) > 1:
                dest.parent.mkdir(parents=True, exist_ok=True)
                with source.extractfile(entry) as inp, dest.open('wb') as out:
                    shutil.copyfileobj(inp, out)


def prepare(p, dependency):
    row = p['dependencies'][dependency]
    archive, output, receipt = [Path(row[k]) for k in ('input_archive', 'source', 'receipt')]
    if not output.resolve().is_relative_to(Path(p['data_root'])) or output.is_symlink():
        raise ValueError('Extraction cache escapes selected generated root')
    if not archive.is_file():
        raise ValueError('Missing exact offline dependency: ' + str(archive) + '; required SHA256=' + row['sha256'] + '; no download is performed')
    if sha(archive) != row['sha256']:
        raise ValueError('Dependency SHA256 mismatch for ' + dependency + '; expected ' + row['sha256'])
    if output.exists():
        if not receipt.is_file():
            raise ValueError('Unreceipted source cache exists; preserve it and choose another generated root')
        saved = json.loads(receipt.read_text())
        files = {str(x.relative_to(output)): sha(x) for x in output.rglob('*') if x.is_file()}
        recorded = [[x['name'], x['sha256']] for x in saved.get('patches', [])]
        if saved['archive_sha256'] != row['sha256'] or saved['files'] != files or \
                recorded != [[x['name'], x['sha256']] for x in row.get('patch_files', [])]:
            raise ValueError('Qualified source cache changed: ' + str(output))
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='extract-', dir=output.parent) as temporary:
        staged = Path(temporary) / 'source'
        staged.mkdir()
        extract(archive, staged)
        apply_patches(staged, row.get('patch_files', []))
        files = {str(x.relative_to(staged)): sha(x) for x in staged.rglob('*') if x.is_file()}
        for name in p['spec'].get('vendor_sources', {}).get(dependency, []):
            if not (staged / name).is_file():
                raise ValueError('Pinned dependency lacks required native source: ' + dependency + '/' + name)
        os.replace(staged, output)
    receipt.write_text(json.dumps(dict(dependency=dependency, archive=str(archive), archive_sha256=row['sha256'],
                                      patches=[dict(name=x['name'], sha256=x['sha256']) for x in row.get('patch_files', [])],
                                      source=str(output), files=files, network=False), indent=2) + '\n')


def fetch(p, dependency):
    """The one networked action: download the pinned archive from its dependencies.json URL into the archive
    cache when absent, keeping it only if its SHA256 equals the pin. Builds never call this."""
    row = p['dependencies'][dependency]
    archive = Path(row['input_archive'])
    if archive.is_file():
        if sha(archive) != row['sha256']:
            raise ValueError('Cached archive differs from its pin; preserve it for review: ' + str(archive))
        print('fetch: PASS ' + dependency + ' already cached ' + row['sha256'])
        return
    archive.parent.mkdir(parents=True, exist_ok=True)
    staged = archive.with_name('.' + archive.name + '.part')
    with urllib.request.urlopen(row['url'], timeout=120) as response, staged.open('wb') as out:
        shutil.copyfileobj(response, out)
    actual = sha(staged)
    if actual != row['sha256']:
        staged.unlink()
        raise ValueError('Downloaded ' + dependency + ' from ' + row['url'] + ' has SHA256 ' + actual + '; pin ' + row['sha256'] + '; not kept')
    os.replace(staged, archive)
    print('fetch: PASS ' + dependency + ' downloaded ' + row['sha256'])


def record(p, binary, kind):
    if not p['supported']:
        raise ValueError('FBX converter supports Windows x64 only; no source compilation on this platform')
    for name in p['spec']['engine_sources']:
        if not (Path(p['engine']) / name).is_file():
            raise ValueError('Missing matching engine codec source: ' + name)
    required = ['rapidjson', 'yyjson'] if kind == 'converter' else ['cgltf', 'fastgltf', 'simdjson', 'simdutf']
    receipts = {}
    for name in required:
        prepare(p, name)
        source_receipt = Path(p['dependencies'][name]['receipt'])
        receipts[name] = dict(path=str(source_receipt), sha256=sha(source_receipt))
    path = Path(binary).resolve()
    if not path.is_file() or not path.is_relative_to(Path(p['data_root'])):
        raise ValueError('Built binary must exist under selected generated root')
    files = {str(HERE / name): sha(HERE / name) for name in p['spec'][kind + '_sources']}
    files.update({str(x): sha(x) for x in (HERE / 'src').glob('*.hpp')})
    if kind == 'converter':
        files.update({str(Path(p['engine']) / name): sha(Path(p['engine']) / name) for name in p['spec']['engine_sources'] + ['thirdparty/ufbx/ufbx.h', 'thirdparty/meshoptimizer/meshoptimizer.h']})
    result = dict(binary=str(path), binary_sha256=sha(path), kind=kind, plan=p, sources=files,
                  dependency_receipts=receipts, runtime_executed=False, qualification="Build artifact receipt; matching xmake compiler log required for acceptance")
    dest = Path(p['base']) / (kind + '-receipt.json')
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(result, indent=2) + '\n')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['plan', 'fetch', 'prepare', 'receipt', 'install'])
    parser.add_argument('--workspace', required=True)
    parser.add_argument('--data-root')
    parser.add_argument('--cache')
    parser.add_argument('--engine')
    parser.add_argument('--prefix')
    parser.add_argument('--plat', default='windows')
    parser.add_argument('--arch', default='x64')
    parser.add_argument('--mode', choices=['debug', 'release'], default='release')
    parser.add_argument('--dependency', choices=['rapidjson', 'yyjson', 'cgltf', 'fastgltf', 'simdjson', 'simdutf'])
    parser.add_argument('--binary')
    parser.add_argument('--kind', choices=['converter', 'benchmark'], default='converter')
    args = parser.parse_args()
    p = plan(args)
    if args.action == 'plan':
        print(json.dumps(p))
    elif args.action == 'fetch':
        for dependency in [args.dependency] if args.dependency else sorted(p['dependencies']):
            fetch(p, dependency)
    elif args.action == 'prepare':
        if not args.dependency:
            parser.error('prepare requires --dependency')
        prepare(p, args.dependency)
    else:
        result = record(p, args.binary, args.kind)
        if args.action == 'install':
            if args.kind != 'converter':
                raise ValueError('Legacy install contract installs converter only')
            prefix = Path(p['prefix'])
            binary = prefix / 'bin/egp-fbx2gltf.exe'
            binary.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(result['binary'], binary)
            for source, dest in p['spec']['license_install'].items():
                first, rest = source.split('/', 1)
                src = Path(p['engine']) / source if first == 'thirdparty' else Path(p['dependencies'][first]['source']) / rest
                target = prefix / 'share/egp-fbx2gltf' / dest
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, target)
            installed = {str(x.relative_to(prefix)): sha(x) for x in prefix.rglob('*') if x.is_file()}
            (Path(p['base']) / 'install-receipt.json').write_text(json.dumps(dict(prefix=str(prefix), files=installed), indent=2) + '\n')
        print(json.dumps(result))


if __name__ == '__main__':
    main()
