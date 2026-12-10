"""Rewrite or check engine-modules.json input_sha256 from the vendored files in an engine tree.

engine_modules.lua fails the build when a recorded hash differs from the file (file, expected, actual).
After a reviewed change to a vendored input, refresh the record here on the workstation and commit it:

    python3 -B egp-tools/xmake/dependencies/refresh_module_hashes.py            # rewrite
    python3 -B egp-tools/xmake/dependencies/refresh_module_hashes.py --check    # report only, exit 1 on a difference
    python3 -B egp-tools/xmake/dependencies/refresh_module_hashes.py --rev HEAD # hash committed blobs, not the tree

--rev reads each file as committed in the engine repository (git show REV:path), so uncommitted edits in a
shared workstation tree never reach the record. A build checkout holds committed bytes, as the check expects.

The recorded set is every file a group can select: its files, headers and transcoder, plus the optional thorvg
external loaders that engine_modules.lua adds, plus every vendored header (HEADER_SUFFIXES) under thirdparty/
in a group's include directories, the directories of its files and OPTIONAL_HEADER_ROOTS, since a compiled
file reads those too. A header added or removed there shows as added or dropped. A selected file or header
root that is missing from the tree is an error; nothing is dropped silently. One line per changed entry, then one summary line.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[2]
# engine_modules.lua adds these to the thorvg group when the webp/jpg loaders are enabled.
OPTIONAL_INPUTS = (
    'thirdparty/thorvg/src/loaders/external_jpg/tvgJpgLoader.cpp',
    'thirdparty/thorvg/src/loaders/external_webp/tvgWebpLoader.cpp',
)
# engine_modules.lua adds these include directories: libktx with Vulkan, thorvg with the webp/jpg loaders.
OPTIONAL_HEADER_ROOTS = (
    'thirdparty/vulkan/include',
    'thirdparty/thorvg/src/loaders/external_webp', 'thirdparty/libwebp/src',
    'thirdparty/thorvg/src/loaders/external_jpg', 'thirdparty/libjpeg-turbo/src',
)
HEADER_SUFFIXES = ('.h', '.hh', '.hpp', '.hxx', '.inl', '.inc', '.ipp')
VENDOR_PREFIX = 'thirdparty/'


def selectable_inputs(data):
    files = set(OPTIONAL_INPUTS)
    for group in data['groups']:
        files.update(group.get('files') or [])
        files.update(group.get('headers') or [])
        if group.get('transcoder'):
            files.add(group['transcoder'])
    return sorted(files)


def header_roots(data):
    """Vendored directories whose headers a group's compilation can read: its include directories (own and
    exported), the directory of each selected file, and the ones engine_modules.lua adds. Only thirdparty/ is
    vendored: an exported engine directory such as "." is engine source, not a vendor input."""
    roots = set(OPTIONAL_HEADER_ROOTS)
    for group in data['groups']:
        roots.update(group.get('includedirs') or [])
        roots.update((group.get('exports') or {}).get('includedirs') or [])
        for name in [*(group.get('files') or []), *(group.get('headers') or [])]:
            roots.add(name.rsplit('/', 1)[0])
    return sorted(root for root in roots if root.startswith(VENDOR_PREFIX))


def vendored_headers(engine, roots, rev=None):
    """Header files under each root, recursively, as engine-relative POSIX names; and the roots that are absent."""
    if rev:
        # One listing for every root: -z keeps names exact, core.quotepath does not apply.
        process = subprocess.run(['git', '-C', str(engine), 'ls-tree', '-r', '-z', '--name-only', rev, '--', *roots],
                                 capture_output=True)
        if process.returncode:
            raise SystemExit(f'refresh: FAIL git ls-tree {rev}: {process.stderr.decode(errors="replace").strip()}')
        listed = [name for name in process.stdout.decode('utf-8').split('\0') if name]
    else:
        listed = []
        for root in roots:
            base = engine / root
            if base.is_dir():
                listed.extend(path.relative_to(engine).as_posix() for path in base.rglob('*') if path.is_file())
    absent = [root + '/' for root in roots if not any(name.startswith(root + '/') for name in listed)]
    return {name for name in listed if name.endswith(HEADER_SUFFIXES)}, absent


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def blob_sha256s(engine, rev, names):
    """SHA256 of each name's blob at rev through one git cat-file --batch process; None for a name that is absent."""
    request = b''.join(f'{rev}:{name}\n'.encode('utf-8') for name in names)
    process = subprocess.run(['git', '-C', str(engine), 'cat-file', '--batch'], input=request, capture_output=True)
    if process.returncode:
        raise SystemExit(f'refresh: FAIL git cat-file --batch: {process.stderr.decode(errors="replace").strip()}')
    out, position, digests = process.stdout, 0, {}
    for name in names:
        end = out.index(b'\n', position)
        header = out[position:end].split()
        position = end + 1
        digests[name] = None
        if len(header) == 3:  # "<oid> <type> <size>", then the content; otherwise "<name> missing"
            size = int(header[2])
            if header[1] == b'blob':
                digests[name] = hashlib.sha256(out[position:position + size]).hexdigest()
            position += size + 1
    return digests


def compute(data, engine, rev=None):
    hashes = {}
    headers, missing = vendored_headers(engine, header_roots(data), rev)
    names = sorted(set(selectable_inputs(data)) | headers)
    blobs = blob_sha256s(engine, rev, names) if rev else {}
    for name in names:
        if rev:
            digest = blobs[name]
        else:
            path = engine / name
            digest = file_sha256(path) if path.is_file() else None
        if digest:
            hashes[name] = digest
        else:
            missing.append(name)
    return hashes, missing


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, default=WORKSPACE / 'egp-engine', help='engine source root')
    parser.add_argument('--manifest', type=Path, default=HERE / 'engine-modules.json')
    parser.add_argument('--check', action='store_true', help='report differences without writing; exit 1 on any')
    parser.add_argument('--rev', help='hash the files committed at this engine revision instead of the working tree')
    args = parser.parse_args(argv)
    raw = args.manifest.read_bytes()
    data = json.loads(raw)
    hashes, missing = compute(data, args.engine, args.rev)
    for name in missing:
        print(f'missing {name}')
    if missing:
        print(f'refresh: FAIL {len(missing)} selected input(s) missing under {args.engine}' + (f' at {args.rev}' if args.rev else ''))
        return 1
    recorded = data.get('input_sha256') or {}
    changed = [name for name in hashes if name in recorded and recorded[name] != hashes[name]]
    added = [name for name in hashes if name not in recorded]
    dropped = sorted(name for name in recorded if name not in hashes)
    for name in changed:
        print(f'{"mismatch" if args.check else "changed"} {name} expected {recorded[name]} actual {hashes[name]}')
    for name in added:
        print(f'{"unrecorded" if args.check else "added"} {name} actual {hashes[name]}')
    for name in dropped:
        print(f'{"unselected" if args.check else "dropped"} {name}')
    differences = len(changed) + len(added) + len(dropped)
    summary = f'{len(hashes)} inputs, {len(changed)} changed, {len(added)} added, {len(dropped)} dropped'
    if args.check:
        print(f'check: {"FAIL" if differences else "PASS"} {summary}')
        return 1 if differences else 0
    if differences or list(recorded) != list(hashes):
        data['input_sha256'] = hashes
        newline = b'\r\n' if b'\r\n' in raw else b'\n'
        text = json.dumps(data, indent=2, ensure_ascii=False) + '\n'
        args.manifest.write_bytes(text.encode('utf-8').replace(b'\n', newline))
    print(f'refresh: PASS {summary}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
