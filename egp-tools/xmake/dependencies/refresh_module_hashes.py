"""Rewrite or check engine-modules.json input_sha256 from the vendored files in an engine tree.

engine_modules.lua fails the build when a recorded hash differs from the file (file, expected, actual).
After a reviewed change to a vendored input, refresh the record here on the workstation and commit it:

    python3 -B egp-tools/xmake/dependencies/refresh_module_hashes.py            # rewrite
    python3 -B egp-tools/xmake/dependencies/refresh_module_hashes.py --check    # report only, exit 1 on a difference
    python3 -B egp-tools/xmake/dependencies/refresh_module_hashes.py --rev HEAD # hash committed blobs, not the tree

--rev reads each file as committed in the engine repository (git show REV:path), so uncommitted edits in a
shared workstation tree never reach the record. A build checkout holds committed bytes, as the check expects.

The recorded set is every file a group can select: its files, headers and transcoder, plus the optional thorvg
external loaders that engine_modules.lua adds. A selected file that is missing from the tree is an error;
nothing is dropped silently. One line per changed entry, then one summary line.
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


def selectable_inputs(data):
    files = set(OPTIONAL_INPUTS)
    for group in data['groups']:
        files.update(group.get('files') or [])
        files.update(group.get('headers') or [])
        if group.get('transcoder'):
            files.add(group['transcoder'])
    return sorted(files)


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def blob_sha256(engine, rev, name):
    process = subprocess.run(['git', '-C', str(engine), 'cat-file', 'blob', f'{rev}:{name}'], capture_output=True)
    return hashlib.sha256(process.stdout).hexdigest() if process.returncode == 0 else None


def compute(data, engine, rev=None):
    hashes, missing = {}, []
    for name in selectable_inputs(data):
        if rev:
            digest = blob_sha256(engine, rev, name)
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
