"""Offline FBX build inputs/receipts. xmake owns all native compile/link tasks."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def data_root(workspace, explicit):
    data = Path(explicit).resolve() if explicit else workspace / '.egp-data'
    if data.name != '.egp-data' or data.parent == Path(data.anchor):
        raise ValueError('Generated root must be an isolated absolute .egp-data directory')
    return data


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
        source = data / 'cache/fbx2gltf/extracted' / row['id'] / row['sha256'] / 'source'
        deps[row['id']] = dict(row, input_archive=str(cache / row['archive']), source=str(source),
                              receipt=str(source.parent / 'source-receipt.json'))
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
        if saved['archive_sha256'] != row['sha256'] or saved['files'] != files:
            raise ValueError('Qualified source cache changed: ' + str(output))
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='extract-', dir=output.parent) as temporary:
        staged = Path(temporary) / 'source'
        staged.mkdir()
        extract(archive, staged)
        files = {str(x.relative_to(staged)): sha(x) for x in staged.rglob('*') if x.is_file()}
        for name in p['spec'].get('vendor_sources', {}).get(dependency, []):
            if not (staged / name).is_file():
                raise ValueError('Pinned dependency lacks required native source: ' + dependency + '/' + name)
        os.replace(staged, output)
    receipt.write_text(json.dumps(dict(dependency=dependency, archive=str(archive), archive_sha256=row['sha256'],
                                      source=str(output), files=files, network=False), indent=2) + '\n')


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
    parser.add_argument('action', choices=['plan', 'prepare', 'receipt', 'install'])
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
