"""Produce the requested CI matrix before jobs expand; default is supported."""
import argparse
import json
from pathlib import Path
import sys


def select(platform, scope='supported'):
    scope = scope or 'supported'
    if scope not in ('supported', 'all'):
        raise ValueError('egp_ci_scope must be supported or all')
    data = json.loads(Path(__file__).with_name('profiles.json').read_text())
    rows = data['platforms'][platform]
    return {'include': [row for row in rows if scope == 'all' or row.get('xmake-profile') in data['supported_profiles']]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--platform', required=True, choices=['linux', 'windows'])
    p.add_argument('--scope', default='supported')
    p.add_argument('--output', help='GitHub output file; omit for read-only JSON')
    a = p.parse_args()
    try:
        result = json.dumps(select(a.platform, a.scope), separators=(',', ':'))
        if a.output:
            with open(a.output, 'a') as stream:
                stream.write('matrix=' + result + '\n')
        print(result)
        return 0
    except (ValueError, KeyError, OSError) as error:
        print('CI profile selection failed: ' + str(error), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
