#!/usr/bin/env python3
"""Assemble verified component CAS ZIPs into a receive-graph packet; no Git/source writes."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import tempfile
import zipfile

CHUNK = 1024 * 1024
MAX_JSON = 16 * CHUNK
MAX_COMPONENTS = 2048
MAX_ENTRIES = 100000


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON field: ' + key)
        result[key] = value
    return result


def canonical(value):
    return json.dumps({k: v for k, v in value.items() if k not in ('candidate_id', 'manifest')},
                      sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')


def sha(value):
    return hashlib.sha256(value).hexdigest()


def no_links(path):
    for entry in [*reversed(path.parents), path]:
        try:
            info = entry.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError('Symlink/reparse path forbidden: ' + str(entry))


def identity(st):
    # Windows fstat reports change-time while lstat reports creation-time as ctime.
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns,
            st.st_ctime_ns if os.name != 'nt' else None, st.st_mode)


def checked_file(path):
    no_links(path)
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    stream = os.fdopen(os.open(path, flags), 'rb')
    st = os.fstat(stream.fileno())
    if not stat.S_ISREG(st.st_mode) or identity(st) != identity(path.lstat()):
        stream.close()
        raise ValueError('Nonregular/changed file')
    return stream


def checked_end(stream, path, start):
    no_links(path)
    if identity(os.fstat(stream.fileno())) != start or identity(path.lstat()) != start:
        raise ValueError('Input changed during assembly')


def small(stream):
    data = stream.read(MAX_JSON + 1)
    if len(data) > MAX_JSON:
        raise ValueError('Metadata limit exceeded')
    return data


def json_file(path):
    with checked_file(path) as stream:
        before = identity(os.fstat(stream.fileno()))
        data = small(stream)
        checked_end(stream, path, before)
    return json.loads(data, object_pairs_hook=unique), data


def relative(name, platform, registry=None):
    # POSIX byte names include controls and surrogateescaped non-UTF8 bytes.
    # Match the receiver's path boundary; Windows adds its own alias rules.
    if (not isinstance(name, str) or not name or '\0' in name
            or any(x in ('', '.', '..') or x.casefold() == '.git' for x in name.split('/'))):
        raise ValueError('Unsafe relative path')
    if platform == 'windows':
        name.encode('utf-8', 'strict')
        for part in name.split('/'):
            stem = part.split('.')[0].casefold()
            if (part.endswith(('.', ' ')) or any(ord(c) < 32 or c in '<>:"\\|?*' for c in part)
                    or stem in {'con', 'prn', 'aux', 'nul', 'conin$', 'conout$', 'clock$'}
                    or re.fullmatch(r'(com|lpt)[1-9¹²³]', stem) or re.search(r'~[0-9]', part)):
                raise ValueError('Windows alias/reserved path')
    if registry is not None:
        for i in range(1, len(name.split('/')) + 1):
            prefix = '/'.join(name.split('/')[:i])
            key = prefix.casefold() if platform == 'windows' else prefix
            if key in registry and registry[key] != prefix:
                raise ValueError('Path alias collision')
            registry[key] = prefix
    return name


def descriptor(value, name=None):
    if (not isinstance(value, dict) or set(value) != {'path', 'sha256', 'bytes'}
            or type(value['bytes']) is not int or value['bytes'] < 0
            or not re.fullmatch('[0-9a-f]{64}', value['sha256']) or name is not None and value['path'] != name):
        raise ValueError('Invalid exact file descriptor')


def hashed_stream(inp, out=None, expected=None):
    digest, count = hashlib.sha256(), 0
    while block := inp.read(CHUNK):
        digest.update(block)
        count += len(block)
        if expected is not None and count > expected['bytes']:
            raise ValueError('Input exceeds declared size')
        if out is not None:
            out.write(block)
    result = {'sha256': digest.hexdigest(), 'bytes': count}
    if expected is not None and (result['sha256'] != expected['sha256'] or count != expected['bytes']):
        raise ValueError('Input SHA256/size mismatch')
    return result


def zip_metadata_limit(stream):
    # Admit bounded central-directory metadata before ZipFile allocates it.
    stream.seek(0, 2)
    size = stream.tell()
    stream.seek(max(0, size - 65557))
    tail = stream.read(65557)
    offset = tail.rfind(b'PK\x05\x06')
    if offset < 0 or offset + 22 > len(tail):
        raise ValueError('ZIP end record missing')
    eocd = struct.unpack_from('<4s4H2LH', tail, offset)
    if offset + 22 + eocd[-1] != len(tail) or eocd[1] or eocd[2]:
        raise ValueError('Multipart/trailing ZIP data rejected')
    entries, directory_size = eocd[4], eocd[5]
    if entries == 0xffff or directory_size == 0xffffffff or eocd[6] == 0xffffffff:
        endpos = size - len(tail) + offset
        stream.seek(endpos - 20)
        locator = struct.unpack('<4sLQL', stream.read(20))
        if locator[0] != b'PK\x06\x07' or locator[1] or locator[3] != 1:
            raise ValueError('Invalid ZIP64 locator')
        stream.seek(locator[2])
        record = struct.unpack('<4sQ2H2L4Q', stream.read(56))
        if record[0] != b'PK\x06\x06' or record[4] or record[5]:
            raise ValueError('Invalid ZIP64 record')
        entries, directory_size = record[7], record[8]
    if entries > MAX_ENTRIES or directory_size > MAX_JSON:
        raise ValueError('ZIP metadata limit exceeded')
    stream.seek(0)


def zip_entries(archive, platform):
    infos, registry, names = archive.infolist(), {}, {}
    if len(infos) > MAX_ENTRIES:
        raise ValueError('ZIP entry limit exceeded')
    for info in infos:
        name = info.filename
        relative(name, platform, registry)
        if info.orig_filename != name or name in names or info.is_dir():
            raise ValueError('Duplicate/directory/NUL ZIP member')
        mode = info.external_attr >> 16
        if stat.S_IFMT(mode) not in (0, stat.S_IFREG) or (info.external_attr & 0x400):
            raise ValueError('ZIP symlink/reparse/nonregular member')
        if info.flag_bits & 1:
            raise ValueError('Encrypted ZIP rejected')
        names[name] = info
    return names


def zip_json(archive, name):
    with archive.open(name) as stream:
        raw = small(stream)
    return json.loads(raw, object_pairs_hook=unique), raw


def manifest_check(receipt, candidate, prefix):
    raw = canonical(receipt)
    name = prefix + candidate + '.json'
    if (receipt.get('candidate_id') != candidate or sha(raw) != candidate
            or receipt.get('manifest') != {'path': name, 'sha256': candidate, 'bytes': len(raw)}):
        raise ValueError('Candidate/canonical manifest mismatch')
    return raw, name


def verify_component(stream, component, platform):
    zip_metadata_limit(stream)
    with zipfile.ZipFile(stream) as archive:
        names = zip_entries(archive, platform)
        receipt, _ = zip_json(archive, 'receipt.json')
        raw, manifest_name = manifest_check(receipt, component['candidate_id'], 'manifest-')
        if (receipt.get('schema') != 'egp-git-overlay-1' or receipt.get('head') != component['head']
                or not re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}', receipt.get('base', ''))):
            raise ValueError('Component receipt head/schema/base mismatch')
        with archive.open(manifest_name) as inp:
            if small(inp) != raw:
                raise ValueError('Component manifest bytes mismatch')
        descriptor(receipt['bundle'], 'source.bundle')
        expected = {'receipt.json', manifest_name, 'source.bundle'}
        with archive.open('source.bundle') as inp:
            hashed_stream(inp, expected=receipt['bundle'])
        rows, registry, paths = receipt['overlay'], {}, set()
        if not isinstance(rows, list) or receipt['overlay_count'] != len(rows):
            raise ValueError('Overlay count mismatch')
        for row in rows:
            rawpath = base64.b64decode(row['path_b64'], validate=True)
            name = rawpath.decode('utf-8', 'strict') if platform == 'windows' else rawpath.decode('utf-8', 'surrogateescape')
            if name != row['path'] or name == '.egp-workspace-root' or name in paths:
                raise ValueError('Overlay path identity/duplicate')
            relative(name, platform, registry)
            paths.add(name)
            if row['action'] == 'delete':
                if row['mode'] is not None or row['sha256'] is not None or row['bytes'] != 0:
                    raise ValueError('Deletion metadata mismatch')
                continue
            if row['action'] not in ('add', 'replace') or type(row['mode']) is not int or not 0 <= row['mode'] <= 0o7777:
                raise ValueError('Overlay action/mode mismatch')
            try:
                member = 'overlay/' + rawpath.decode('utf-8', 'strict')
            except UnicodeError:
                member = 'overlay-bytes/' + sha(rawpath) + '.blob'
            descriptor({'path': member, 'sha256': row['sha256'], 'bytes': row['bytes']})
            with archive.open(member) as inp:
                hashed_stream(inp, expected=row)
            expected.add(member)
        if set(names) != expected:
            raise ValueError('Unexpected/missing component ZIP entries')


def boundary_path(value, boundary):
    path = Path(value)
    if '..' in path.parts or not path.is_absolute():
        raise ValueError('Absolute nontraversing server path required')
    path = Path(os.path.abspath(path))
    no_links(path)
    if path == boundary or boundary not in path.parents:
        raise ValueError('Project host boundary mismatch')
    return path


def assemble(headerdir, casdir, outputzip, candidate, *, project='egp', platform='windows', owner=None):
    """Read-only input verification and atomic exclusive ZIP publication. Returns receipt."""
    if project not in ('egp', 'dwp') or platform not in ('windows', 'linux') or not re.fullmatch('[0-9a-f]{64}', candidate):
        raise ValueError('Exact project/platform/candidate required')
    owner = owner or project.upper() + '-Sync'
    if not re.fullmatch(project.upper() + r'-[A-Za-z0-9][A-Za-z0-9_.-]*(?:/[A-Za-z0-9][A-Za-z0-9_.-]*)*', owner):
        raise ValueError('Project owner mismatch')
    boundary = Path('C:/DevBuild/' + project if os.name == 'nt' else '/srv/devbuild/' + project)
    headerdir, casdir, outputzip = [boundary_path(v, boundary) for v in (headerdir, casdir, outputzip)]
    expected_cas = boundary / ('source-packets/sha256' if os.name == 'nt' else 'cache/source-packets/sha256')
    if casdir != expected_cas:
        raise ValueError('Exact project CAS directory required')
    if not headerdir.is_dir() or not casdir.is_dir() or not outputzip.parent.is_dir():
        raise ValueError('Staged header/CAS/output parent required')
    if os.path.lexists(outputzip):
        raise FileExistsError('Output ZIP already exists')
    if outputzip.is_relative_to(casdir) or outputzip in (headerdir / 'graph.json', headerdir / ('graph-manifest-' + candidate + '.json')):
        raise ValueError('Output must not replace header/CAS inputs')
    graph, graph_bytes = json_file(headerdir / 'graph.json')
    canonical_graph, manifest_name = manifest_check(graph, candidate, 'graph-manifest-')
    if graph.get('schema') != 'egp-git-graph-1':
        raise ValueError('Graph schema mismatch')
    _, manifest_bytes = json_file(headerdir / manifest_name)
    if manifest_bytes != canonical_graph:
        raise ValueError('Graph manifest bytes mismatch')
    components = graph['components']
    if (not isinstance(components, list) or not 0 < len(components) <= MAX_COMPONENTS
            or graph['component_count'] != len(components) or graph['head'] != components[0]['head']):
        raise ValueError('Graph component count/head mismatch')
    paths, registry, packets = {}, {}, []
    for i, component in enumerate(components):
        name = component['path']
        if base64.b64decode(component['path_b64'], validate=True) != name.encode('utf-8', 'surrogateescape'):
            raise ValueError('Graph component path bytes mismatch')
        if not all(re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}', component.get(k, '')) for k in ('head',)):
            raise ValueError('Graph Git OID mismatch')
        if i == 0:
            if name != '.' or any(component[k] is not None for k in ('parent', 'gitlink', 'expected', 'pin_overlay')):
                raise ValueError('Graph root mismatch')
        else:
            relative(name, platform, registry)
            relative(component['gitlink'], platform)
            if name in paths or component['parent'] not in paths:
                raise ValueError('Duplicate/unordered graph component')
            prefix = '' if component['parent'] == '.' else component['parent'] + '/'
            if name != prefix + component['gitlink']:
                raise ValueError('Graph parent/gitlink mismatch')
            if not re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}', component['expected']):
                raise ValueError('Graph expected OID mismatch')
            pin = component['pin_overlay']
            if component['head'] != component['expected']:
                if (not isinstance(pin, dict) or any(pin.get(k) != component[k] for k in ('path', 'head', 'expected'))
                        or not isinstance(pin.get('reason'), str) or not pin['reason'].strip()):
                    raise ValueError('Graph pin override mismatch')
            elif pin is not None:
                raise ValueError('Unused graph pin override')
        paths[name] = component
        desc = component['packet']
        descriptor(desc, f'components/{i:04d}.zip')
        path = casdir / (desc['sha256'] + '.zip')
        with checked_file(path) as stream:
            before = identity(os.fstat(stream.fileno()))
            hashed_stream(stream, expected=desc)
            stream.seek(0)
            verify_component(stream, component, platform)
            checked_end(stream, path, before)
        packets.append((path, desc, before))
    with tempfile.TemporaryDirectory(prefix='.source-transport-', dir=outputzip.parent) as temporary:
        pending = Path(temporary) / 'source.zip'
        with zipfile.ZipFile(pending, 'x', compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
            archive.writestr('graph.json', graph_bytes)
            archive.writestr(manifest_name, manifest_bytes)
            for path, desc, before in packets:
                with checked_file(path) as stream, archive.open(desc['path'], 'w', force_zip64=True) as out:
                    if identity(os.fstat(stream.fileno())) != before:
                        raise ValueError('CAS changed after verification')
                    hashed_stream(stream, out, desc)
                    checked_end(stream, path, before)
        with pending.open('r+b') as owned_output:
            os.fsync(owned_output.fileno())
        with checked_file(pending) as stream:
            result = hashed_stream(stream)
        no_links(outputzip)
        os.link(pending, outputzip)  # Atomic publish, fails if destination exists. No replacement.
    return {'schema': 'egp-source-transport-1', 'candidate_id': candidate, 'project': project,
            'platform': platform, 'owner': owner, 'host_os': os.name, 'pid': os.getpid(),
            'output': {'path': str(outputzip), **result}, 'component_count': len(components),
            'components': [d for _, d, _ in packets], 'buffer_bytes': CHUNK, 'source_mutation': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--header-dir', type=Path, required=True)
    parser.add_argument('--cas-dir', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--candidate', required=True)
    parser.add_argument('--platform', choices=('windows', 'linux'), required=True)
    parser.add_argument('--project', choices=('egp', 'dwp'), required=True)
    parser.add_argument('--owner')
    args = parser.parse_args()
    try:
        receipt = assemble(args.header_dir, args.cas_dir, args.output, args.candidate,
                           platform=args.platform, project=args.project, owner=args.owner)
        print(json.dumps(receipt, indent=2, ensure_ascii=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as error:
        parser.exit(1, str(error) + '\n')


if __name__ == '__main__':
    raise SystemExit(main())
