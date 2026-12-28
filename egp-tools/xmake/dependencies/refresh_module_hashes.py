"""Rewrite or check engine-modules.json input_sha256 from the vendored files in an engine tree.

engine_modules.lua fails the build when a recorded hash differs from the file (file, expected, actual).
After a reviewed change to a vendored input, refresh the record here on the workstation and commit it:

    python3 -B egp-tools/xmake/dependencies/refresh_module_hashes.py            # rewrite
    python3 -B egp-tools/xmake/dependencies/refresh_module_hashes.py --check    # report only, exit 1 on a difference
    python3 -B egp-tools/xmake/dependencies/refresh_module_hashes.py --rev HEAD # hash committed blobs, not the tree

--rev reads each file as committed in the engine directory (git show REV:./path), so uncommitted edits in a
shared workstation tree never reach the record. A build checkout holds committed bytes, as the check expects.

The recorded set is every file under thirdparty/: headers, a .c or .cpp #included by another source, data
files, recorded patches, and libraries no build group names, so no vendor file can change unseen and a read
across libraries needs no list. Engine directories (such as an exported ".") are not vendored. A file added or
removed shows as added or dropped. A selected file, or a library a group uses (its files, headers, transcoder
or include directories, the optional thorvg loaders and OPTIONAL_LIBRARIES), missing from the tree is an error;
nothing is dropped silently. One line per changed entry, one informational line naming the recorded libraries
no build group uses, then one summary line.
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
    'thirdparty/thorvg/src/modules/jpg/external/tvgJpgLoader.cpp',
    'thirdparty/thorvg/src/modules/webp/external/tvgWebpLoader.cpp',
)
# engine_modules.lua adds include directories from these libraries: Vulkan for libktx, libwebp and libjpeg-turbo
# for thorvg's webp/jpg loaders.
OPTIONAL_LIBRARIES = ('thirdparty/vulkan', 'thirdparty/libwebp', 'thirdparty/libjpeg-turbo')
VENDOR_ROOT = 'thirdparty'
VENDOR_PREFIX = VENDOR_ROOT + '/'


def selectable_inputs(data):
    files = set(OPTIONAL_INPUTS)
    for group in data['groups']:
        files.update(group.get('files') or [])
        files.update(group.get('headers') or [])
        if group.get('transcoder'):
            files.add(group['transcoder'])
    return sorted(files)


def vendor_libraries(data):
    """The thirdparty/<library> directories the build groups use: from its selected files and its include directories
    (own and exported), the optional loaders and OPTIONAL_LIBRARIES. Paths outside thirdparty/ are engine source."""
    paths = set(OPTIONAL_LIBRARIES) | set(OPTIONAL_INPUTS)
    for group in data['groups']:
        paths.update(group.get('files') or [])
        paths.update(group.get('headers') or [])
        if group.get('transcoder'):
            paths.add(group['transcoder'])
        paths.update(group.get('includedirs') or [])
        paths.update((group.get('exports') or {}).get('includedirs') or [])
    return sorted({'/'.join(path.split('/')[:2]) for path in paths
                   if path.startswith(VENDOR_PREFIX) and len(path.split('/')) >= 2 and path.split('/')[1]})


def vendored_files(engine, roots, rev=None):
    """Every file under each root, recursively, as engine-relative POSIX names; and the roots that are absent."""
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
    return set(listed), absent


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def blob_sha256s(engine, rev, names):
    """SHA256 of each name's blob at rev through one git cat-file --batch process; None for a name that is absent."""
    request = b''.join(f'{rev}:./{name}\n'.encode('utf-8') for name in names)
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


def unused_libraries(data, names):
    """Recorded thirdparty/<library> directories that no build group uses (informational)."""
    present = {'/'.join(name.split('/')[:2]) for name in names if name.count('/') >= 2}
    return sorted(present - set(vendor_libraries(data)))


def compute(data, engine, rev=None):
    hashes = {}
    vendored, _ = vendored_files(engine, [VENDOR_ROOT], rev)
    missing = [library + '/' for library in vendor_libraries(data)
               if not any(name.startswith(library + '/') for name in vendored)]
    names = sorted(set(selectable_inputs(data)) | vendored)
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
    unused = unused_libraries(data, hashes)
    if unused:
        print(f'info: {len(unused)} recorded libraries used by no build group: {" ".join(unused)}')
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
