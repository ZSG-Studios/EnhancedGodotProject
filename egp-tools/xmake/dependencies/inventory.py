#!/usr/bin/env python3
"""Explicit maintainer inventory refresh. Does not acquire sources or change pins."""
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


def sdk_identity(entry, observed, recipe):
    """SDK build identity is its pinned archive, never an extracted tree digest."""
    entry['source_tree_sha256'] = observed['sha256']
    entry['source_sha256'] = recipe['source_sha256']
    entry['archive_sha256'] = recipe['source_sha256']
    entry['source_identity_kind'] = 'pinned-sdk-archive'
    return entry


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


def main():
    root=Path(__file__).resolve().parents[3]
    output=Path(__file__).parent/'inventory.json'
    reviewed=json.loads(output.read_text())
    reviewed_libraries={row['id']:row for row in reviewed['libraries']}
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
    extra={'gpui-source':'egp-gde/gde-gpui/gpui-kit-cpp',
           'limboai':'egp-gde/gde-limboai/limboai',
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
        recipe=native_recipes.get(entry['id'], {})
        if recipe.get('backend') == 'pinned-sdk':
            sdk_identity(entry, observed, recipe)
        else:
            retain_reviewed_identity(entry, observed, reviewed_libraries.get(entry['id']))
    bridge=root/'egp-gde/gde-box3d/src/spaces/box3d_live_snapshot.c'
    fastsimd_cache=root/'.egp-data/cache/fastsimd/f7e9ce6fca475731c0a3c115ec29dcfd36886b2a'
    fastsimd_proof=root/'.egp-data/cache/fastsimd-provenance/f7e9ce6fca475731c0a3c115ec29dcfd36886b2a.json'
    fastsimd_qualified=json.loads(fastsimd_proof.read_text()) if fastsimd_proof.is_file() else {}
    duckdb_archive=root/'.egp-data/cache/xmake/dependencies/duckdb/2.0.1/duckdb-shared-libs-windows-amd64.tar.gz'
    duckdb_sha=hashlib.sha256(duckdb_archive.read_bytes()).hexdigest() if duckdb_archive.is_file() else None
    result={'schema_version':1,'hash_algorithm':'sha256 over sorted file-kind/NUL/relative-path/NUL/file-sha256/newline; excludes .git and explicit per-row excluded_generated_files',
        'network':'disabled; explicit exact-pin acquisition requires coordinator assignment',
        'provenance':'Local content receipts; root/GDE Git metadata missing; no revision fabricated.',
        'engine_pin_document':'egp-engine/thirdparty/README.md',
        'libraries':libraries,
        'first_party_boundaries':[{'source':'egp-gde/godot-cpp','owner':'EGP-WORKER-2','note':'EGP-CPP is first-party; only include/godot_cpp/thirdparty is vendor'},
            {'source':bridge.relative_to(root).as_posix(),'owner':'EGP-WORKER-2','sha256':hashlib.sha256(bridge.read_bytes()).hexdigest(),
             'note':'Current first-party parent adds live snapshot bridge to Box3D library; compile with same vendor C flags/defines/private src includes. No disposable patch exists in this checkout.'}],
        'external_pinned_inputs':[{'id':'fastsimd','revision':'f7e9ce6fca475731c0a3c115ec29dcfd36886b2a','present':fastsimd_cache.is_dir(),
             'source':fastsimd_cache.relative_to(root).as_posix(),
             'archive_url':fastsimd_qualified.get('url'),
             'archive_sha256':fastsimd_qualified.get('archive_sha256'),
             'source_tree_sha256':fastsimd_qualified.get('source_tree_sha256'),
             'qualification_receipt':fastsimd_proof.relative_to(root).as_posix() if fastsimd_proof.is_file() else None,
             'pin_source':'egp-gde/gde-fastnoise2/FastNoise2/src/CMakeLists.txt'},
            {'id':'duckdb','version':'2.0.1','platform':'windows/x86_64','backend':'prebuilt-sdk',
             'archive':'duckdb-shared-libs-windows-amd64.tar.gz','sha256':'d51f23831423b82418ee1d5bae324484f9fbe4a2c2424fa5b6be3392453c62ce',
             'pin_source':'egp-tools/xmake/dependencies/recipes/optional.py','outputs':['duckdb.lib','duckdb.dll','duckdb.h','licenses/DuckDB.txt'],
             'cached_archive':duckdb_archive.relative_to(root).as_posix(),'observed_archive_sha256':duckdb_sha,
             'present':duckdb_sha=='d51f23831423b82418ee1d5bae324484f9fbe4a2c2424fa5b6be3392453c62ce'}]}
    publish_inventory(output, result)
    print(f'{len(libraries)} vendor source receipts -> {output}')


if __name__=='__main__': main()
