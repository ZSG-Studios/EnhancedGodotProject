#!/usr/bin/env python3
"""Read-only ELF/package interface receipts; no editor/runtime launch."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def command(argv):
    p = subprocess.run(argv, capture_output=True, text=True)
    return {'command': argv, 'exit': p.returncode, 'stdout': p.stdout, 'stderr': p.stderr}


def inspect(editor, packages):
    result = {'schema': 1, 'editor': None, 'packages': [], 'limitations': [
        'ELF exported symbols and loader metadata do not prove gameplay or managed ABI compatibility.',
        'Package XML documentation member names are interface clues, not CLR metadata signatures.',
        'Native binary hash equality is not required; execute actual managed consumers separately.']}
    if editor:
        item = {'path': str(editor), 'sha256': digest(editor.read_bytes()), 'size': editor.stat().st_size}
        item['checks'] = [command(['readelf', '-h', str(editor)]),
                          command(['readelf', '-d', str(editor)]),
                          command(['nm', '-D', '--defined-only', str(editor)])]
        item['exported_symbols'] = sorted(line.split()[-1] for line in item['checks'][2]['stdout'].splitlines() if line.split())
        item['loader_lines'] = sorted(line.strip() for line in item['checks'][1]['stdout'].splitlines()
                                      if any(x in line for x in ['NEEDED', 'RPATH', 'RUNPATH']))
        result['editor'] = item
    for p in sorted(packages.glob('*.nupkg')) if packages else []:
        item = {'path': str(p), 'sha256': digest(p.read_bytes()), 'files': [], 'nuspec': [], 'documented_members': {}}
        with zipfile.ZipFile(p) as z:
            for name in sorted(z.namelist()):
                if name.endswith('/'):
                    continue
                data = z.read(name)
                item['files'].append({'name': name, 'size': len(data), 'sha256': digest(data)})
                if name.endswith('.nuspec'):
                    item['nuspec'].append({'name': name, 'xml': data.decode('utf-8-sig')})
                if name.endswith('.xml'):
                    try:
                        xml = ET.fromstring(data)
                    except ET.ParseError:
                        continue
                    members = sorted(n.attrib['name'] for n in xml.findall('./members/member') if 'name' in n.attrib)
                    if members:
                        item['documented_members'][name] = members
        result['packages'].append(item)
    return result


def compare(old, new):
    out = {'editor': {}, 'packages': {}, 'status': 'REVIEW_REQUIRED'}
    if old['editor'] and new['editor']:
        for field in ['exported_symbols', 'loader_lines']:
            a, b = set(old['editor'][field]), set(new['editor'][field])
            out['editor'][field] = {'removed': sorted(a-b), 'added': sorted(b-a)}
    a = {Path(p['path']).name: p for p in old['packages']}
    b = {Path(p['path']).name: p for p in new['packages']}
    for name in sorted(a.keys() | b.keys()):
        if name not in a or name not in b:
            out['packages'][name] = 'added' if name in b else 'missing'
            continue
        old_files = {x['name'] for x in a[name]['files']}
        new_files = {x['name'] for x in b[name]['files']}
        out['packages'][name] = {'removed_entries': sorted(old_files-new_files),
                                 'added_entries': sorted(new_files-old_files),
                                 'nuspec_equal': a[name]['nuspec'] == b[name]['nuspec'],
                                 'documented_members_equal': a[name]['documented_members'] == b[name]['documented_members']}
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--editor', type=Path)
    p.add_argument('--packages', type=Path)
    p.add_argument('--previous', type=Path)
    p.add_argument('--out', required=True, type=Path)
    args = p.parse_args()
    root = Path(__file__).resolve().parents[3]
    if not args.out.resolve().is_relative_to((root/'.egp-data').resolve()):
        p.error('output must resolve under workspace .egp-data')
    if not args.editor and not args.packages:
        p.error('at least one artifact input is required')
    if args.packages and not list(args.packages.glob('*.nupkg')):
        p.error('package directory contains no nupkg artifacts')
    result = inspect(args.editor, args.packages)
    if args.previous:
        result['comparison'] = compare(json.loads(args.previous.read_text()), result)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2)+'\n')
    print(args.out)
    return 1 if result['editor'] and any(x['exit'] for x in result['editor']['checks']) else 0


if __name__ == '__main__':
    sys.exit(main())
