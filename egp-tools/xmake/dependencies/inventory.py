#!/usr/bin/env python3
"""Explicit maintainer inventory refresh. Does not acquire sources or change pins.

    inventory.py                     refresh every row from the working tree (a build host's checkout)
    inventory.py --engine-rev REV    refresh only the engine-* rows from the committed egp-engine subtree at REV, byte-exact
                                     on any checkout (this PC converts line endings in the working tree); the other
                                     rows and sections are kept as reviewed
    --refresh-recipes                with --engine-rev, also refresh vendor recipes and FastSIMD metadata without
                                     rehashing the vendor worktrees
"""
import argparse
import hashlib
import json
import os
import stat
import tempfile
from pathlib import Path
import re
import subprocess
import sys
sys.dont_write_bytecode = True
from provenance import source_receipt, qualify_source
from runner import recipes


def git_revision(source):
    if not (source/'.git').exists():
        return {'revision': None, 'error': 'no vendor .git marker; content hash is a local source receipt, not published provenance'}
    p=subprocess.run(['git','--no-optional-locks','-C',str(source),'rev-parse','HEAD'],capture_output=True,text=True)
    return {'revision':p.stdout.strip() if p.returncode==0 else None,'error':p.stderr.strip() or None}



def retain_reviewed_identity(entry, observed, reviewed):
    """Refresh observations without silently changing reviewed pins or policies."""
    if reviewed is None:
        return entry
    if reviewed.get('source') != entry['source']:
        raise ValueError('reviewed vendor source path changed: ' + entry['id'])
    revision = reviewed.get('revision')
    if revision:
        if entry.get('revision') not in (None, revision):
            raise ValueError('reviewed vendor revision changed: ' + entry['id'])
        entry['revision_origin'] = 'observed-git' if entry.get('revision') else 'reviewed-registry; Git metadata unavailable'
        entry['revision'] = revision
    if 'source_qualification' in reviewed:
        entry['source_qualification'] = reviewed['source_qualification']
        entry['observed_source_qualification'] = qualify_source(reviewed, observed)
        entry['observed_source_sha256'] = observed['sha256']
        entry['source_sha256'] = reviewed['source_sha256']
    elif revision and observed['sha256'] != reviewed['source_sha256']:
        raise ValueError('reviewed vendor source bytes changed: ' + entry['id'])
    return entry


def engine_inventory_receipt(source, relative):
    """Exclude only the named EGP-produced ICU header; retain its raw receipt."""
    receipt = source_receipt(source)
    if relative != 'egp-engine/thirdparty/icu4c':
        return receipt, {}
    excluded = [row for row in receipt['files'] if row['path'] == 'icudata.gen.h']
    if not excluded:
        return receipt, {}
    files = [row for row in receipt['files'] if row['path'] != 'icudata.gen.h']
    digest = hashlib.sha256()
    for row in files:
        digest.update(f"{row['kind']}\0{row['path']}\0{row['sha256']}\n".encode())
    metadata = {'raw_source_sha256':receipt['sha256'],
        'excluded_generated_files':[dict(row,
            path=relative + '/' + row['path'],
            producer='egp-engine/xmake/generate.py:193',
            consumer='egp-tools/xmake/dependencies/engine.lua:70') for row in excluded]}
    return {'sha256':digest.hexdigest(), 'files':files}, metadata


def git_tree_files(engine, rev, prefix):
    """{path: (kind, bytes)} for every blob under prefix at rev; a symlink's bytes are its target, as os.readlink."""
    listing = subprocess.run(['git', '--no-lazy-fetch', '--no-optional-locks', '-C', str(engine), 'ls-tree', '-r', '-z', rev, '--', prefix],
                             capture_output=True, check=True).stdout
    rows = []
    for record in listing.split(b'\0'):
        if not record:
            continue
        meta, _, name = record.partition(b'\t')
        mode, kind, object_id = meta.split()
        if kind != b'blob':
            raise ValueError('unsupported tree entry under ' + prefix + ': ' + name.decode() + ' (' + kind.decode() + ')')
        rows.append((name.decode(), 'symlink' if mode == b'120000' else 'file', object_id.decode()))
    batch = subprocess.run(['git', '--no-lazy-fetch', '--no-optional-locks', '-C', str(engine), 'cat-file', '--batch'],
                           input=''.join(oid + '\n' for _, _, oid in rows).encode(), capture_output=True, check=True).stdout
    files, offset = {}, 0
    for name, kind, object_id in rows:
        end = batch.index(b'\n', offset)
        header = batch[offset:end].split()
        if header[0].decode() != object_id:
            raise ValueError('git cat-file returned ' + header[0].decode() + ' for ' + object_id)
        size = int(header[2])
        files[name] = (kind, batch[end + 1:end + 1 + size])
        offset = end + 1 + size + 1
    return files


def canonical_vendor_patches(root, entry, reviewed):
    """Pinned declarations use Git blobs after independent raw-source validation."""
    if not reviewed or not reviewed.get('revision'):
        return entry['patches']
    if not entry['patches'] and not reviewed.get('patches'):
        return []
    files = git_tree_files(root / entry['source'], reviewed['revision'], '.')
    patches = []
    for relative, (kind, data) in sorted(files.items()):
        if relative.endswith('.patch'):
            if kind != 'file':
                raise ValueError('pinned vendor patch is not a file: ' + relative)
            patches.append({'path':entry['source'] + '/' + relative,
                            'sha256':hashlib.sha256(data).hexdigest()})
    expected = sorted(p['path'] for p in reviewed.get('patches', []))
    if [p['path'] for p in patches] != expected:
        raise ValueError('reviewed vendor patch paths changed: ' + entry['id'])
    if sorted(p['path'] for p in entry['patches']) != expected:
        raise ValueError('working vendor patch paths changed: ' + entry['id'])
    return patches


def walk_receipt(files):
    """source_receipt over {relative path: (kind, sha256)}, in os.walk order: a folder's sorted files, then its
    sorted subfolders."""
    tree = {}
    for rel, value in files.items():
        node = tree
        *folders, name = rel.split('/')
        for folder in folders:
            node = node.setdefault(folder + '/', {})
        node[name] = value
    digest, ordered = hashlib.sha256(), []
    def visit(node, base):
        for name in sorted(n for n in node if not n.endswith('/')):
            kind, sha = node[name]
            rel = base + name
            digest.update(f'{kind}\0{rel}\0{sha}\n'.encode())
            ordered.append({'path': rel, 'sha256': sha, 'kind': kind})
        for name in sorted(n[:-1] for n in node if n.endswith('/')):
            visit(node[name + '/'], base + name + '/')
    visit(tree, '')
    return {'sha256': digest.hexdigest(), 'files': ordered}


def engine_rows_at(root, rev, reviewed_libraries):
    """The engine-* rows from the committed egp-engine subtree at rev, as main() builds them from the working tree. The
    one generated file (icudata.gen.h) is not in Git. Retain its reviewed hash only for unchanged source bytes."""
    engine = root / 'egp-engine'
    readme = subprocess.run(['git', '-C', str(engine), 'show', rev + ':./thirdparty/README.md'],
                            capture_output=True, check=True).stdout.decode()
    sections = {}
    for section in readme.split('\n## ')[1:]:
        name, _, body = section.partition('\n')
        sections[name.strip()] = body
    blobs = git_tree_files(engine, rev, 'thirdparty/')
    folders = {}
    for name, (kind, data) in blobs.items():
        parts = name.split('/')
        if len(parts) > 2:
            folders.setdefault(parts[1], {})['/'.join(parts[2:])] = (kind, hashlib.sha256(data).hexdigest())
    rows = []
    for folder in sorted(folders):
        relative = 'egp-engine/thirdparty/' + folder
        files = folders[folder]
        receipt = walk_receipt(files)
        reviewed = reviewed_libraries.get('engine-' + folder, {})
        generated = {}
        if reviewed.get('source_sha256') == receipt['sha256'] and reviewed.get('excluded_generated_files'):
            extra = {row['path'][len(relative) + 1:]: (row['kind'], row['sha256']) for row in reviewed['excluded_generated_files']}
            generated = {'raw_source_sha256': walk_receipt({**files, **extra})['sha256'],
                         'excluded_generated_files': reviewed['excluded_generated_files']}
        text = sections.get(folder, '')
        patches = sorted(rel for rel in files if rel.endswith('.patch'))
        rows.append({'id': 'engine-' + folder, 'owner': 'vendor', 'source': relative,
            'source_sha256': receipt['sha256'], 'file_count': len(receipt['files']),
            **generated,
            'declared_upstream': re.findall(r'^- Upstream: (.*)$', text, re.M),
            'declared_version': re.findall(r'^- Version: (.*)$', text, re.M),
            'backend': 'embedded-source' if 'CMakeLists.txt' not in files else 'cmake-available',
            'integration_owner': 'EGP-WORKER-1 engine native graph',
            'patches': [{'path': relative + '/' + rel, 'sha256': files[rel][1]} for rel in patches],
            'patch_notes': text[text.index('Patches:'):] if 'Patches:' in text else '',
            'revision': None, 'error': 'no vendor .git marker; content hash is a local source receipt, not published provenance'})
    for entry in rows:
        observed = {'sha256': entry['source_sha256'], 'files': [None] * entry['file_count']}
        retain_reviewed_identity(entry, observed, reviewed_libraries.get(entry['id']))
    return rows


def publish_inventory(output, result):
    """Commit complete JSON beside its predecessor; never truncate reviewed data."""
    mode = stat.S_IMODE(output.stat().st_mode)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='\n',
                prefix=output.name + '.', suffix='.tmp', dir=output.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(result, stream, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, output)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def fastsimd_inventory(root, native_recipes):
    # Pins committed in the recipe are authoritative; a cache receipt is optional.
    fastsimd_pin=next(d for d in native_recipes['fastnoise2']['requires'] if d['name']=='FastSIMD')
    fastsimd_cache=root/fastsimd_pin['source']
    fastsimd_proof=root/fastsimd_pin['provenance']
    fastsimd_qualified=json.loads(fastsimd_proof.read_text()) if fastsimd_proof.is_file() else {}
    return {'id':'fastsimd','revision':fastsimd_pin['revision'],'present':fastsimd_cache.is_dir(),
             'source':fastsimd_cache.relative_to(root).as_posix(),
             'archive_url':(fastsimd_pin['url'].removesuffix('.git')+'/archive/'+fastsimd_pin['revision']+'.tar.gz') if fastsimd_pin.get('archive_sha256') else fastsimd_qualified.get('url'),
             'archive_sha256':fastsimd_pin.get('archive_sha256') or fastsimd_qualified.get('archive_sha256'),
             'source_tree_sha256':fastsimd_pin.get('source_tree_sha256') or fastsimd_qualified.get('source_tree_sha256'),
             'qualification_receipt':fastsimd_proof.relative_to(root).as_posix() if fastsimd_proof.is_file() else None,
             'pin_source':'egp-tools/xmake/dependencies/recipes/optional.py'}


def main(argv=()):
    parser=argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--engine-rev')
    parser.add_argument('--refresh-recipes', action='store_true')
    args=parser.parse_args(list(argv))
    if args.refresh_recipes and not args.engine_rev:
        parser.error('--refresh-recipes requires --engine-rev')
    root=Path(__file__).resolve().parents[3]
    output=Path(__file__).parent/'inventory.json'
    reviewed=json.loads(output.read_text())
    reviewed_libraries={row['id']:row for row in reviewed['libraries']}
    if args.engine_rev:
        engine_rows=engine_rows_at(root, args.engine_rev, reviewed_libraries)
        kept=[row for row in reviewed['libraries'] if not row['id'].startswith('engine-')]
        old={row['id']:row for row in reviewed['libraries'] if row['id'].startswith('engine-')}
        new={row['id']:row for row in engine_rows}
        changed=sorted(i for i in new.keys() & old.keys() if new[i]!=old[i])
        result=dict(reviewed, libraries=engine_rows+kept)
        if args.refresh_recipes:
            native_recipes=recipes()
            for row in kept:
                recipe=native_recipes.get(row['id'])
                if recipe is None:
                    continue
                if recipe['source'] != row['source']:
                    raise ValueError('reviewed vendor source path changed: ' + row['id'])
                row['recipe']=recipe
                row['backend']=recipe['backend']
            result['external_pinned_inputs']=[
                fastsimd_inventory(root, native_recipes) if row['id']=='fastsimd' else row
                for row in reviewed['external_pinned_inputs']]
        publish_inventory(output, result)
        print(f"engine rows at {args.engine_rev}: {len(engine_rows)}; changed {len(changed)}, added {sorted(new.keys()-old.keys())}, "
              f"dropped {sorted(old.keys()-new.keys())}; other source rows kept as reviewed -> {output}")
        return
    readme=(root/'egp-engine/thirdparty/README.md').read_text()
    sections={}
    for section in readme.split('\n## ')[1:]:
        name,_,body=section.partition('\n')
        sections[name.strip()]=body
    libraries=[]
    for source in sorted((root/'egp-engine/thirdparty').iterdir()):
        if not source.is_dir(): continue
        receipt, generated_metadata=engine_inventory_receipt(source, source.relative_to(root).as_posix())
        text=sections.get(source.name,'')
        libraries.append({'id':'engine-'+source.name,'owner':'vendor','source':source.relative_to(root).as_posix(),
            'source_sha256':receipt['sha256'],'file_count':len(receipt['files']),
            **generated_metadata,
            'declared_upstream':re.findall(r'^- Upstream: (.*)$',text,re.M),
            'declared_version':re.findall(r'^- Version: (.*)$',text,re.M),
            'backend':'embedded-source' if not (source/'CMakeLists.txt').exists() else 'cmake-available',
            'integration_owner':'EGP-WORKER-1 engine native graph',
            'patches':[{'path':p.relative_to(root).as_posix(),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(source.rglob('*.patch'))],
            'patch_notes':text[text.index('Patches:'):] if 'Patches:' in text else '',
            **git_revision(source)})
    native_recipes=recipes()
    extra={'limboai':'egp-gde/gde-limboai/limboai',
           'egp-cpp-external-headers':'egp-gde/godot-cpp/include/godot_cpp/thirdparty'}
    for name,path in {**{n:r['source'] for n,r in native_recipes.items()},**extra}.items():
        source=root/path
        if not source.is_dir(): continue
        receipt=source_receipt(source)
        libraries.append({'id':name,'owner':'vendor','source':path,'source_sha256':receipt['sha256'],
            'file_count':len(receipt['files']),'backend':native_recipes.get(name,{}).get('backend','source-only'),
            'recipe':native_recipes.get(name),'patches':[{'path':p.relative_to(root).as_posix(),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(source.rglob('*.patch'))],
            **git_revision(source)})
    missing_pins=set(row['id'] for row in reviewed['libraries'] if row.get('revision') or 'source_qualification' in row) - set(row['id'] for row in libraries)
    if missing_pins:
        raise ValueError('reviewed pinned sources are missing: ' + ', '.join(sorted(missing_pins)))
    for entry in libraries:
        observed={'sha256':entry['source_sha256'], 'files':[None] * entry['file_count']}
        retain_reviewed_identity(entry, observed, reviewed_libraries.get(entry['id']))
        if entry['owner'] == 'vendor':
            entry['patches'] = canonical_vendor_patches(root, entry, reviewed_libraries.get(entry['id']))
    result={'schema_version':1,'hash_algorithm':'sha256 over sorted file-kind/NUL/relative-path/NUL/file-sha256/newline; excludes .git and explicit per-row excluded_generated_files',
        'network':'disabled during builds; runner.py --fetch-dependencies is the only acquisition command and keeps only recipe-pinned archive bytes',
        'provenance':'Local content receipts; root/GDE Git metadata missing; no revision fabricated.',
        'engine_pin_document':'egp-engine/thirdparty/README.md',
        'libraries':libraries,
        'first_party_boundaries':[{'source':'egp-gde/godot-cpp','owner':'EGP-WORKER-2','note':'EGP-CPP is first-party; only include/godot_cpp/thirdparty is vendor'}],
        'external_pinned_inputs':[fastsimd_inventory(root, native_recipes)]}
    publish_inventory(output, result)
    print(f'{len(libraries)} vendor source receipts -> {output}')


if __name__=='__main__': main(sys.argv[1:])
