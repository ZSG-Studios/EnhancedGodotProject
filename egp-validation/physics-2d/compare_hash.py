#!/usr/bin/env python3
"""T-DET across platforms: the Jolt Physics 2D state hash of the Windows run equals the Linux run's.

Give the summary.txt of a passing physics-2d run from each platform. Prints one line; exit 0
means the two hashes are present and equal (PLAN-B D9, PLAN-C D1).
"""
import argparse
import re
import sys
from pathlib import Path

LINE = re.compile(r'^EGP_PHYSICS_2D_STATE_HASH ([0-9a-f]{16})$', re.M)


def read_hash(path):
    found = LINE.findall(Path(path).read_text(encoding='utf-8', errors='replace'))
    return found[0] if len(found) == 1 else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--linux', type=Path, required=True, help='summary.txt of the Linux run')
    parser.add_argument('--windows', type=Path, required=True, help='summary.txt of the Windows run')
    args = parser.parse_args()
    linux, windows = read_hash(args.linux), read_hash(args.windows)
    ok = linux is not None and linux == windows
    print('PHYSICS_2D_TDET %s linux=%s windows=%s' % ('PASS' if ok else 'FAIL', linux or 'none', windows or 'none'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
