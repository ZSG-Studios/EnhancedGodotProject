#!/usr/bin/env python3
"""Include-coupling proof: the check-only files catch a violation and pass without one.

Give the exact compiler command the engine build ran for
servers/display/display_server_include_check.cpp (one line, copied from the verbose build log
into a file). The check runs that command twice, with the object output sent to --output:
  control:   unchanged; must succeed with no warning line.
  violation: the source replaced by violation.cpp, which includes core/input/input.h before
             asserting that Input is incomplete; must fail, naming "Input was unexpectedly
             fully defined".
Linux (GCC, -o) and Windows (MSVC, /Fo) command lines are both understood. Exit 0 means pass.
"""
import argparse
import re
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tests'))
import host_identity

CHECK = 'display_server_include_check.cpp'
EXPECTED = 'Input was unexpectedly fully defined'


def split(line):
    return shlex.split(line, posix=not re.match(r'^\s*"?[A-Za-z]:\\', line))


def rewrite(argv, source, obj):
    """The same command for another source file and object file; refuses a command it cannot place."""
    sources = [i for i, a in enumerate(argv) if a.strip('"').replace('\\', '/').endswith('servers/display/' + CHECK)]
    if len(sources) != 1:
        raise ValueError('The command must name %s exactly once' % CHECK)
    out = list(argv)
    out[sources[0]] = str(source)
    placed = False
    for i, a in enumerate(out):
        if a == '-o' and i + 1 < len(out):
            out[i + 1] = str(obj); placed = True
        elif re.match(r'^[/-]Fo', a):
            out[i] = a[:3] + str(obj); placed = True
    if not placed:
        raise ValueError('The command names no object output (-o or /Fo)')
    return out


def run(argv, cwd, log):
    with open(log, 'w', encoding='utf-8', errors='replace') as stream:
        code = subprocess.run(argv, cwd=cwd, stdout=stream, stderr=subprocess.STDOUT, timeout=600).returncode
    return code, Path(log).read_text(encoding='utf-8', errors='replace')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--command-file', type=Path, required=True, help='file holding the build command for ' + CHECK)
    parser.add_argument('--cwd', type=Path, required=True, help='folder the build ran that command in')
    parser.add_argument('--output', type=Path, required=True, help='new folder for objects and logs')
    parser.add_argument('--host', type=Path, required=True, help='host.json of this build home')
    args = parser.parse_args()
    try:
        host_identity.admit(args.host, [args.output.absolute()])
        args.output.mkdir(parents=True, exist_ok=False)
        argv = split(args.command_file.read_text(encoding='utf-8').strip())
        windows = any(re.match(r'^[/-]Fo', a) for a in argv)
        suffix = '.obj' if windows else '.o'
        control = rewrite(argv, next(a for a in argv if a.strip('"').replace('\\', '/').endswith('servers/display/' + CHECK)).strip('"'), args.output / ('control' + suffix))
        violation = rewrite(argv, HERE / 'violation.cpp', args.output / ('violation' + suffix))
    except (host_identity.HostRefused, ValueError, OSError, StopIteration) as error:
        print('INCLUDE_COUPLING NOT STARTED: %s' % error)
        return 2
    results = []
    code, text = run(control, args.cwd, args.output / 'control.log')
    warnings = [x for x in text.splitlines() if re.search(r'warning', x, re.I)]
    ok = code == 0 and not warnings
    results.append(ok)
    print('%s  control exit=%d warnings=%d' % ('PASS' if ok else 'FAIL', code, len(warnings)))
    code, text = run(violation, args.cwd, args.output / 'violation.log')
    ok = code != 0 and EXPECTED in text
    results.append(ok)
    print('%s  violation exit=%d expected_message=%s' % ('PASS' if ok else 'FAIL', code, EXPECTED in text))
    passed = all(results)
    print('INCLUDE_COUPLING %s (control compiles clean, violation rejected)' % ('PASS' if passed else 'FAIL'))
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
