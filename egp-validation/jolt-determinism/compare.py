#!/usr/bin/env python3
"""R6 Jolt cross-platform determinism (owner decision D1): compare two per-step hash files.

Give the hashes.txt of a passing jolt-determinism run from each platform. The files must have the
same header (seed, steps, scenes) and the same line at every step. Exact comparison: no tolerance,
no skipped step or scene. Prints one line; on a difference it names the first step that differs
and every hash that differs at that step, with both values. Exit 0 means equal.
"""
import argparse
import re
import sys
from pathlib import Path

HEADER = re.compile(r'^EGP_JOLT_DET_FILE version=1 seed=(\d+) steps=(\d+) scenes=([a-z0-9,-]+)$')
ROW = re.compile(r'^step=(\d+) all=([0-9a-f]{16})((?: [a-z0-9-]+=[0-9a-f]{16})+)$')


class Bad(Exception):
    pass


def parse(text, label):
    """(header, [(step, {name: hash})]) of one file; raises Bad naming the first malformed line."""
    lines = text.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    if not lines:
        raise Bad('%s is empty' % label)
    head = HEADER.match(lines[0])
    if not head:
        raise Bad('%s line 1 is not a jolt-determinism header' % label)
    seed, steps, scenes = int(head.group(1)), int(head.group(2)), head.group(3).split(',')
    names = ['all'] + [n for s in scenes for n in (s, s + '-jolt')]
    rows = []
    for number, line in enumerate(lines[1:], start=2):
        match = ROW.match(line)
        if not match:
            raise Bad('%s line %d is malformed' % (label, number))
        step = int(match.group(1))
        values = {'all': match.group(2)}
        for pair in match.group(3).split():
            key, value = pair.split('=')
            values[key] = value
        if step != len(rows) or list(values) != names:
            raise Bad('%s line %d: expected step %d with %s' % (label, number, len(rows), ' '.join(names)))
        rows.append((step, values))
    if len(rows) != steps + 1:
        raise Bad('%s has %d step lines, its header says %d (steps 0 to %d)' % (label, len(rows), steps + 1, steps))
    return (seed, steps, tuple(scenes)), rows


def compare(first_text, second_text, first='linux', second='windows'):
    """(ok, line): one result line for the pair."""
    try:
        head_a, rows_a = parse(first_text, first)
        head_b, rows_b = parse(second_text, second)
    except Bad as error:
        return False, 'JOLT_DET FAIL %s' % error
    if head_a != head_b:
        return False, 'JOLT_DET FAIL headers differ: %s seed=%d steps=%d scenes=%s; %s seed=%d steps=%d scenes=%s' % (
            first, head_a[0], head_a[1], ','.join(head_a[2]), second, head_b[0], head_b[1], ','.join(head_b[2]))
    for (step, a), (_, b) in zip(rows_a, rows_b):
        if a != b:
            differ = [n for n in a if n != 'all' and a[n] != b[n]] or ['all']
            return False, 'JOLT_DET FAIL first difference at step %d of %d: %s' % (
                step, head_a[1], '; '.join('%s %s=%s %s=%s' % (n, first, a[n], second, b[n]) for n in differ))
    seed, steps, scenes = head_a
    return True, 'JOLT_DET PASS seed=%d steps=%d scenes=%s final=%s' % (seed, steps, ','.join(scenes), rows_a[-1][1]['all'])


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--linux', type=Path, required=True, help='hashes.txt of the Linux run')
    parser.add_argument('--windows', type=Path, required=True, help='hashes.txt of the Windows run')
    args = parser.parse_args()
    try:
        texts = [p.read_text(encoding='utf-8') for p in (args.linux, args.windows)]
    except (OSError, UnicodeDecodeError) as error:
        print('JOLT_DET FAIL cannot read: %s' % error)
        return 1
    ok, line = compare(*texts)
    print(line)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
