#!/usr/bin/env python3
"""Consumer project C# copies: egp-project's committed addon C# must equal the debug install prefix.

egp-project keeps a copy of the addons' C# sources. This compares every *.cs under its addons/
folder with the file at the same path under the built debug addon prefix, byte for byte, in both
directions: a changed file, a file the prefix no longer ships and a shipped file the project lacks
all fail. Line ends count. It reads only; it writes nothing. A release prefix fails on
GdeGenerated.cs, which differs by mode (tests/expected/addon-zip-contents.json).

For the gate runner (gates/registry.json, R7-project-cs-equal) the last count line is
"<equal> of <total> passed", where total is every path on either side; the expected total is the
one in tests/expected/gate-counts.json. Exit 0 means pass.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPECTED = HERE.parent / 'tests' / 'expected' / 'gate-counts.json'


def expected_count():
    rows = json.loads(EXPECTED.read_text(encoding='utf-8'))['rows']
    return next(r['expected'] for r in rows if r['gate'] == 'R7-project-cs-equal')


def sources(root):
    return {p.relative_to(root).as_posix(): p for p in (root / 'addons').rglob('*.cs') if p.is_file()}


def compare(prefix, project):
    """Every *.cs path on either side -> None when both have the same bytes, else the reason."""
    built, kept = sources(prefix), sources(project)
    verdicts = {}
    for name in sorted(built.keys() | kept.keys()):
        if name not in kept:
            verdicts[name] = 'missing from the project'
        elif name not in built:
            verdicts[name] = 'not in the install prefix'
        else:
            verdicts[name] = None if built[name].read_bytes() == kept[name].read_bytes() else 'bytes differ'
    return verdicts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', type=Path, required=True, help='built debug addon prefix (holds addons/)')
    parser.add_argument('--project', type=Path, required=True, help='the egp-project folder')
    args = parser.parse_args(argv)
    for folder in (args.prefix, args.project):
        if not (folder / 'addons').is_dir():
            print('CHECK NOT STARTED: no addons/ folder in %s' % folder)
            return 2
    verdicts = compare(args.prefix, args.project)
    bad = {name: why for name, why in verdicts.items() if why}
    for name, why in bad.items():
        print('FAIL  %s: %s' % (name, why))
    total, expected = len(verdicts), expected_count()
    print('%d of %d passed' % (total - len(bad), total))
    ok = not bad and total == expected
    print('PROJECT_CS_EQUAL %s (%d differing, %d files, %d expected)' % ('PASS' if ok else 'FAIL', len(bad), total, expected))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
