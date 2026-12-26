#!/usr/bin/env python3
"""R6 Jolt cross-platform determinism: runs the two engine test cases that print a determinism hash and prints the lines the
gate runner reads: "HASH <name> <lowercase hex>" once per name, then "<passed> of 2 passed". Exit 0 only when both are there."""
import argparse
import re
import subprocess
import sys
from pathlib import Path

NAMES = ('EGP_JOLT2D_MATH_HASH', 'EGP_JOLT3D_TDET_STATE_HASH')
CASES = '*Deterministic math prints a hash for the cross-platform gate,*T-DET 3D gate*'
RUNNER = Path(__file__).resolve().parents[2] / 'egp-tools/xmake/build/run_doctests.py'


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--binary', required=True, help='the engine test binary')
    ap.add_argument('--cwd', required=True, help="the build's generated source tree")
    ap.add_argument('--out', required=True, help='result folder, new or empty')
    args = ap.parse_args()
    code = subprocess.run([sys.executable, "-B", str(RUNNER), "--binary", args.binary, "--cwd", args.cwd, "--out", args.out,
                           "--label", "jolt-determinism", f"--test-case={CASES}"], check=False).returncode
    console = Path(args.out) / 'console.txt'
    text = console.read_text(encoding='utf-8', errors='replace') if console.is_file() else ''
    passed = 0
    for name in NAMES:
        found = re.findall(rf'^{name} .*\bhash=([0-9a-f]+)\s*$', text, re.MULTILINE)
        if len(found) == 1:
            passed += 1
            print(f'HASH {name} {found[0]}')
        else:
            print(f'{name}: printed {len(found)} time(s), expected once')
    print(f'{passed} of {len(NAMES)} passed')
    return 0 if code == 0 and passed == len(NAMES) else 1


if __name__ == '__main__':
    sys.exit(main())
