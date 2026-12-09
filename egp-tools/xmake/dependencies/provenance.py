"""Deterministic byte receipts for local vendor inputs; never contact a remote.

acquire.py owns extraction and the one explicit download command.
"""
import hashlib
import os
import json
import subprocess
from pathlib import Path


def source_receipt(source):
    source = Path(source)
    if not source.is_dir():
        raise ValueError(f"missing pinned vendor source: {source}; acquisition is disabled")
    digest = hashlib.sha256()
    files = []
    for folder, dirs, names in os.walk(source):
        dirs[:] = sorted(d for d in dirs if d != '.git')
        for name in sorted(names):
            p = Path(folder) / name
            if name == '.git':
                continue
            rel = p.relative_to(source).as_posix()
            data = os.readlink(p).encode() if p.is_symlink() else p.read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            kind = 'symlink' if p.is_symlink() else 'file'
            digest.update(f'{kind}\0{rel}\0{sha}\n'.encode())
            files.append({'path': rel, 'sha256': sha, 'kind': kind})
    return {'sha256': digest.hexdigest(), 'files': files}



def qualify_source(entry, observed):
    """Select an enumerated complete raw tree, never normalize input bytes."""
    policy = entry.get('source_qualification')
    if policy is not None:
        qualified_pins = {
            'opus': ('egp-gde/gde-opus/opus', '20d68ddd27e124a046f77b27c9cc7b97e9605044'),
            'box2d': ('egp-gde/gde-box2d/box2d', 'a394b5b698e40bdd3e14f005018deb44d7630f6c'),
            'box3d': ('egp-gde/gde-box3d/box3d', 'c49bcc63b0a4adabab43042cdcafd6cf9d5cedf3'),
            'fastnoise2': ('egp-gde/gde-fastnoise2/FastNoise2', 'c35d6041ce7efc05bc84e26d762f6a38d2dcc71e'),
        }
        source, pin = qualified_pins.get(entry.get('id'), (None, None))
        if (pin is None or entry.get('source') != source
                or entry.get('revision') != pin or policy.get('revision') != pin
                or policy.get('kind') != 'exact-pin-complete-raw-trees-v1'):
            raise ValueError('source qualification requires an exact qualified vendor pin and path')
        for row in policy['representations']:
            if (observed['sha256'] == row['sha256']
                    and len(observed['files']) == row['file_count'] == entry['file_count']):
                return {'kind':policy['kind'], 'revision':pin,
                        'representation':row['name'], 'source_sha256':observed['sha256'],
                        'file_count':len(observed['files'])}
    elif observed['sha256'] == entry['source_sha256']:
        return None
    raise ValueError(f'pinned source hash mismatch: expected {entry["source_sha256"]}, '
                     f'observed {observed["sha256"]}; coordinator must review source/pin change')


def cache_input(root, data_root, relative):
    """Prefer selected cache inputs, retaining source-root caches read-only."""
    relative = Path(relative)
    if relative.parts and relative.parts[0] == '.egp-data':
        preferred = Path(data_root).joinpath(*relative.parts[1:])
        if preferred.exists() or not (Path(root)/relative).exists():
            return preferred
    return Path(root)/relative


def verify_dependency(root, data_root, dep):
    source = cache_input(root,data_root,dep['source'])
    observed = source_receipt(source)
    proof_path = cache_input(root,data_root,dep['provenance']) if dep.get('provenance') else None
    proof = json.loads(proof_path.read_text()) if proof_path and proof_path.is_file() else None
    git_verified = False
    if (source/'.git').exists():
        git = ['git','--no-optional-locks','-c',f'safe.directory={source}','-C',str(source)]
        rev = subprocess.check_output(git+['rev-parse','HEAD'],text=True).strip()
        dirty = subprocess.check_output(git+['status','--porcelain','--untracked-files=all'],text=True).strip()
        if rev != dep['revision'] or dirty:
            raise ValueError(f'{dep["name"]} requires clean exact revision {dep["revision"]}; observed {rev}, dirty={bool(dirty)}')
        git_verified = True
    if proof:
        archive = cache_input(root,data_root,proof['archive'])
        expected_url = dep['url'].removesuffix('.git')+'/archive/'+dep['revision']+'.tar.gz'
        if (proof.get('kind')!='exact-commit-archive-v1' or proof.get('revision')!=dep['revision']
                or proof.get('verified_git_revision')!=dep['revision']
                or proof.get('expected_source_url')!=dep['url'] or proof.get('url')!=expected_url
                or hashlib.sha256(archive.read_bytes()).hexdigest()!=proof.get('archive_sha256')
                or observed['sha256']!=proof.get('source_tree_sha256')):
            raise ValueError(f'{dep["name"]} exact-commit archive provenance/source hash mismatch')
        # Pins committed in the recipe outrank a receipt found in a cache.
        for field in ('archive_sha256','source_tree_sha256'):
            if dep.get(field) and proof.get(field)!=dep[field]:
                raise ValueError(f'{dep["name"]} {field} differs from the pinned recipe value {dep[field]}')
    if not git_verified and not proof:
        raise ValueError(f'{dep["name"]} needs genuine clean exact Git input or qualified exact-commit archive receipt; never fabricate Git metadata: {source}')
    return source, {'name':dep['name'],'revision':dep['revision'],'url':dep.get('url'),
        'source_tree_sha256':observed['sha256'],'clean_git_verified':git_verified,
        'archive_qualified':bool(proof),'archive_sha256':proof.get('archive_sha256') if proof else None}
