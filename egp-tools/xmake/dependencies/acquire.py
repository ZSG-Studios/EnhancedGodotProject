"""Materialize a pinned dependency source from its exact-commit archive.

Vendor builds call materialize() with network=False: they verify and extract an
archive that is already in the cache, and never contact a remote. Only the
explicit `runner.py <library> --fetch-dependencies` command passes network=True.
Every byte is checked against pins committed in the recipe: the archive digest,
the commit recorded in the archive and the complete extracted source tree.
"""
import hashlib
import json
import os
import shutil
import tarfile
import urllib.request
import uuid
from pathlib import Path, PurePosixPath

from provenance import cache_input, source_receipt

MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
PIN_FIELDS = ('archive', 'archive_sha256', 'source_tree_sha256', 'file_count')


def archive_url(dep):
    return dep['url'].removesuffix('.git') + '/archive/' + dep['revision'] + '.tar.gz'


def generated_path(data_root, relative):
    """Writable location of a cache-relative path; the source root stays read-only."""
    relative = Path(relative)
    if not relative.parts or relative.parts[0] != '.egp-data' or '..' in relative.parts:
        raise ValueError(f'pinned dependency cache path must be under .egp-data: {relative}')
    return Path(data_root).joinpath(*relative.parts[1:])


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def publish(temporary, final):
    """Move a complete file or directory into place; a concurrent equal result wins."""
    final.parent.mkdir(parents=True, exist_ok=True)
    try:
        if temporary.is_dir():
            os.rename(temporary, final)
        else:
            os.replace(temporary, final)
    except OSError:
        if not final.exists():
            raise
        if temporary.is_dir():
            shutil.rmtree(temporary, ignore_errors=True)
        else:
            temporary.unlink(missing_ok=True)


def download(dep, target):
    url = archive_url(dep)
    if not url.startswith('https://'):
        raise ValueError(f'{dep["name"]} archive URL must use https: {url}')
    temporary = target.with_name(f'.{target.name}.{uuid.uuid4().hex}.tmp')
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(url, timeout=120) as response, open(temporary, 'wb') as out:
            size = 0
            for block in iter(lambda: response.read(1 << 20), b''):
                size += len(block)
                if size > MAX_ARCHIVE_BYTES:
                    raise ValueError(f'{dep["name"]} archive exceeds {MAX_ARCHIVE_BYTES} bytes: {url}')
                out.write(block)
        observed = sha256_file(temporary)
        if observed != dep['archive_sha256']:
            raise ValueError(f'{dep["name"]} downloaded archive sha256 mismatch: expected '
                             f'{dep["archive_sha256"]}, observed {observed}; nothing was kept. '
                             f'Seed the qualified archive at {target} instead')
        publish(temporary, target)
    except OSError as exc:
        raise ValueError(f'{dep["name"]} archive download failed ({url}): {exc}') from exc
    finally:
        temporary.unlink(missing_ok=True)


def extract(dep, archive, destination):
    """Extract regular files below the single exact-commit top directory."""
    top = dep['name'] + '-' + dep['revision']
    with tarfile.open(archive, 'r:gz') as tar:
        # `git archive` (and so a GitHub commit archive) records the commit here.
        recorded = tar.pax_headers.get('comment')
        if recorded != dep['revision']:
            raise ValueError(f'{dep["name"]} archive records commit {recorded}, expected {dep["revision"]}')
        for member in tar:
            if member.type == tarfile.XGLTYPE:
                continue
            name = PurePosixPath(member.name)
            if (name.is_absolute() or '..' in name.parts or '\\' in member.name
                    or ':' in member.name or not name.parts or name.parts[0] != top):
                raise ValueError(f'{dep["name"]} archive member outside {top}: {member.name}')
            target = destination.joinpath(*name.parts[1:])
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.isreg():
                target.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(member) as source, open(target, 'wb') as out:
                    shutil.copyfileobj(source, out)
            else:
                raise ValueError(f'{dep["name"]} archive member type is unsupported: {member.name}')
    return recorded


def materialize(root, data_root, dep, network=False):
    """Ensure dep['source'] exists, from the pinned archive when it does not.

    An existing source directory is left exactly as it is; verify_dependency
    decides whether it qualifies. Returns a small report for logs and receipts.
    """
    report = {'name': dep['name'], 'revision': dep['revision']}
    source = cache_input(root, data_root, dep['source'])
    if source.is_dir():
        return {**report, 'action': 'present'}
    missing = [field for field in PIN_FIELDS if not dep.get(field)]
    if missing:
        raise ValueError(f'{dep["name"]} recipe lacks archive pins {missing}; '
                         f'place a clean exact-revision checkout at {source}')
    archive = cache_input(root, data_root, dep['archive'])
    action = 'extracted-cached-archive'
    if not archive.is_file():
        archive = generated_path(data_root, dep['archive'])
        if not network:
            raise ValueError(
                f'{dep["name"]} {dep["revision"]} is not in the cache and builds never download. '
                f'Run `runner.py <library> --root <workspace> --fetch-dependencies` once on a '
                f'networked host, or place {archive_url(dep)} (sha256 {dep["archive_sha256"]}) at {archive}')
        download(dep, archive)
        action = 'downloaded-and-extracted'
    observed_archive = sha256_file(archive)
    if observed_archive != dep['archive_sha256']:
        raise ValueError(f'{dep["name"]} archive sha256 mismatch at {archive}: expected '
                         f'{dep["archive_sha256"]}, observed {observed_archive}')
    final = generated_path(data_root, dep['source'])
    temporary = final.with_name(f'.{final.name}.{uuid.uuid4().hex}.tmp')
    temporary.mkdir(parents=True)
    try:
        recorded = extract(dep, archive, temporary)
        observed = source_receipt(temporary)
        if (observed['sha256'] != dep['source_tree_sha256']
                or len(observed['files']) != dep['file_count']):
            raise ValueError(f'{dep["name"]} extracted source tree mismatch: expected '
                             f'{dep["source_tree_sha256"]} ({dep["file_count"]} files), observed '
                             f'{observed["sha256"]} ({len(observed["files"])} files)')
        publish(temporary, final)
    finally:
        shutil.rmtree(temporary, ignore_errors=True)
    # Portable receipt: pins and cache-relative paths only, no host paths or times.
    proof = {'kind': 'exact-commit-archive-v1', 'revision': dep['revision'],
             'verified_git_revision': recorded, 'expected_source_url': dep['url'],
             'url': archive_url(dep), 'archive': Path(dep['archive']).as_posix(),
             'archive_sha256': dep['archive_sha256'],
             'source_tree_sha256': dep['source_tree_sha256'], 'file_count': dep['file_count'],
             'qualification': 'Archive digest, recorded commit and extracted tree match the pins '
                              'committed in the vendor recipe; no fabricated Git metadata'}
    proof_path = generated_path(data_root, dep['provenance'])
    staged = proof_path.with_name(f'.{proof_path.name}.{uuid.uuid4().hex}.tmp')
    proof_path.parent.mkdir(parents=True, exist_ok=True)
    staged.write_text(json.dumps(proof, indent=2) + '\n')
    os.replace(staged, proof_path)
    return {**report, 'action': action, 'archive_sha256': dep['archive_sha256'],
            'source_tree_sha256': dep['source_tree_sha256']}
